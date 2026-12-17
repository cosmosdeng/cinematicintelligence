"""FilmSens local API: projects, tasks, analysis, validation and agent access."""

from __future__ import annotations

import html
import json
import logging
import mimetypes
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from threading import Thread
from typing import Any, Dict

from fastapi import Body, FastAPI, Form, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.agent import AGENT_PROMPT, build_agent_context, build_narrative_graph, search_shots
from app.causality_analysis import build_causality
from app.character_analysis import build_character_profiles
from app.ci_handoff import (
    HandoffError,
    build_handoff,
    get_ci_import,
    send_to_ci as send_handoff_to_ci,
)
from app.config import CONFIG, ROOT
from app.editing_analysis import build_editing_graph
from app.emotion_analysis import build_emotion_analysis
from app.errors import FilmSensError, InvalidRequest
from app.log_buffer import LOG_RING, install_log_buffer
from app.media_stream import stream_file_response
from app.media_pipeline import (
    export_csv,
    export_html,
    export_markdown,
    extract_keyframes_for_shot,
    get_media_info,
)
from app.models import OpenAICompatibleProvider, get_provider
from app.shot_parser import build_parsed_shots, normalize_parsed_shot
from app.shot_detector import detect_shots
from app.sound_relationship import build_sound_relationship
from app.storage import STORAGE
from app.validation import validate_project

app = FastAPI(title="FilmSens", version="0.2")
install_log_buffer()
logger = logging.getLogger("filmsens.tasks")
_interrupted = STORAGE.fail_interrupted_tasks(
    "service restarted while task was in flight; completed shots were kept and can be reused"
)
if _interrupted:
    logger.warning("recovered %s interrupted FilmSens task(s) after startup", _interrupted)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:8000", "http://localhost:8000",
        "http://127.0.0.1:5173", "http://localhost:5173",
    ],
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=ROOT / "frontend"), name="static")

ALLOWED_SUFFIXES = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
EDITABLE_FIELDS = {
    "description": "visual",
    "shot_size": "visual",
    "camera_angle": "visual",
    "camera_motion": "visual",
    "depth_of_field": "visual",
    "focus": "visual",
    "focus_shift": "visual",
    "guiding_line": "composition",
    "subject_position": "composition",
    "visual_balance": "composition",
    "quality": "lighting",
    "direction": "lighting",
    "contrast": "lighting",
    "brightness_distribution": "lighting",
    "highlight": "lighting",
    "shadow": "lighting",
    "midtones": "lighting",
    "dynamic_change": "lighting",
    "dominant_tone": "color",
    "warm_cool_relation": "color",
    "visual_color_temperature": "color",
    "visual_color_temperature_basis": "color",
    "subject_motion": "motion",
    "camera_motion_intensity": "motion",
    "background_motion": "motion",
    "motion_trend": "motion",
    "tension": "emotion",
    "emotion_category": "emotion",
    "dialogue": "audio",
    "music": "audio",
    "sound_effects": "audio",
    "ambience": "audio",
}


@app.exception_handler(FilmSensError)
async def filmsens_error_handler(_request, exc: FilmSensError):
    return JSONResponse(status_code=400, content=exc.to_dict())


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _validate_video_path(raw: str) -> Path:
    path = Path(raw).expanduser()
    if not path.is_absolute():
        raise InvalidRequest("video_path must be an absolute path")
    if path.suffix.lower() not in ALLOWED_SUFFIXES:
        raise InvalidRequest(f"unsupported video format: {path.suffix}")
    if not path.is_file():
        raise InvalidRequest(f"video file not found: {path}")
    return path


def _start_task(project_id: str, kind: str, worker) -> Dict[str, Any]:
    task = STORAGE.create_task(project_id, kind)
    logger.info("task created id=%s kind=%s project=%s", task["id"], kind, project_id)
    Thread(target=worker, args=(task["id"],), daemon=True, name=f"filmsens-{kind}").start()
    return task


def _run_detect(task_id: str) -> None:
    task = STORAGE.get_task(task_id)
    project_id = task["project_id"]
    project_dir = STORAGE.require_project(project_id)
    started = time.perf_counter()
    try:
        meta = STORAGE.get_project(project_id)
        video_path = meta["video_path"]
        logger.info("shot detection started task=%s project=%s video=%s", task_id, project_id, video_path)
        STORAGE.update_task(task_id, status="running", stage="shot_detection", progress=0.02)
        detections = detect_shots(video_path, CONFIG)
        logger.info(
            "OmniShotCut returned %s raw shots for task=%s in %.2fs",
            len(detections), task_id, time.perf_counter() - started,
        )
        analysis_range = meta.get("analysis_range") or {}
        if analysis_range:
            range_start = float(analysis_range.get("start", 0))
            range_end = float(analysis_range.get("end", 0))
            detections = [
                detection
                for detection in detections
                if float(detection.get("end", 0)) > range_start
                and float(detection.get("start", 0)) < range_end
            ]
            if not detections:
                raise InvalidRequest("no shots overlap the requested time range")
        total = len(detections)
        STORAGE.update_task(task_id, total=total, stage="shot_analysis", progress=0.05)

        shots_path = project_dir / "shots.json"
        previous = [
            normalize_parsed_shot(item)
            for item in STORAGE.load_json(shots_path, [])
            if isinstance(item, dict)
        ]
        by_id = {s["shot_id"]: s for s in previous} if isinstance(previous, list) else {}
        shots: list[Dict[str, Any]] = []

        for index, detection in enumerate(detections, start=1):
            cached = by_id.get(detection["shot_id"])
            if cached and cached.get("parse_status") == "completed" and cached.get("keyframes"):
                shots.append(cached)
            else:
                shot = build_parsed_shots([detection], project_id, video_path, CONFIG)[0]
                keyframes = extract_keyframes_for_shot(
                    video_path,
                    detection["start"],
                    detection["end"],
                    detection["shot_id"],
                    project_dir / "keyframes",
                    CONFIG,
                )
                shot["keyframes"] = [str(Path(p).relative_to(project_dir)) for p in keyframes]
                representative = shot["keyframes"][len(keyframes) // 2]
                for evidence in shot["evidence"]:
                    if evidence["type"] == "video_frame":
                        evidence["path"] = representative
                for annotation in shot.get("annotations", {}).values():
                    for evidence in annotation.get("evidence", []):
                        if evidence.get("type") == "video_frame":
                            evidence["path"] = representative
                shots.append(shot)
            STORAGE.update_task(
                task_id, done=index, progress=round(0.05 + 0.9 * index / max(1, total), 4)
            )
            STORAGE.save_json(shots_path, shots)
            if index == 1 or index == total or index % max(1, total // 10) == 0:
                logger.info(
                    "shot analysis progress task=%s %s/%s (%s, %.1fs)",
                    task_id, index, total, detection.get("shot_id", "?"),
                    time.perf_counter() - started,
                )

        STORAGE.set_project_status(project_id, "parsed")
        STORAGE.update_task(task_id, status="completed", stage="done", progress=1.0)
        completed_shots = sum(1 for item in shots if item.get("parse_status") == "completed")
        partial_shots = len(shots) - completed_shots
        logger.info(
            "video parsing completed task=%s shots=%s parsed=%s partial=%s elapsed=%.2fs",
            task_id, len(shots), completed_shots, partial_shots,
            time.perf_counter() - started,
        )
        if partial_shots:
            partial = next(item for item in shots if item.get("parse_status") != "completed")
            first_error = (partial.get("analysis_errors") or ["unknown"])[0]
            logger.warning(
                "video parsing incomplete for %s/%s shots; first error: %s",
                partial_shots, len(shots), first_error,
            )
    except Exception as exc:
        logger.exception("shot detection failed task=%s project=%s", task_id, project_id)
        STORAGE.set_project_status(project_id, "failed")
        STORAGE.update_task(
            task_id, status="failed", error=f"{type(exc).__name__}: {exc}"
        )


def _run_analyze(task_id: str) -> None:
    task = STORAGE.get_task(task_id)
    project_id = task["project_id"]
    started = time.perf_counter()
    logger.info("narrative analysis started task=%s project=%s", task_id, project_id)
    try:
        STORAGE.update_task(task_id, status="running", stage="narrative", progress=0.07, total=6)
        build_narrative_graph(STORAGE, project_id)
        STORAGE.update_task(task_id, done=1, stage="editing", progress=0.23)
        build_editing_graph(STORAGE, project_id)
        STORAGE.update_task(task_id, done=2, stage="emotion", progress=0.40)
        build_emotion_analysis(STORAGE, project_id)
        STORAGE.update_task(task_id, done=3, stage="characters", progress=0.56)
        build_character_profiles(STORAGE, project_id)
        STORAGE.update_task(task_id, done=4, stage="causality", progress=0.72)
        build_causality(STORAGE, project_id)
        STORAGE.update_task(task_id, done=5, stage="sound_relationship", progress=0.88)
        build_sound_relationship(STORAGE, project_id)
        STORAGE.set_project_status(project_id, "analyzed")
        STORAGE.update_task(task_id, status="completed", stage="done", done=6, progress=1.0)
        logger.info(
            "narrative analysis completed task=%s elapsed=%.2fs",
            task_id, time.perf_counter() - started,
        )
    except Exception as exc:
        logger.exception("narrative analysis failed task=%s project=%s", task_id, project_id)
        STORAGE.set_project_status(project_id, "failed")
        STORAGE.update_task(
            task_id, status="failed", error=f"{type(exc).__name__}: {exc}"
        )


@app.get("/")
def index():
    return FileResponse(ROOT / "frontend" / "index.html")


@app.get("/health")
def health():
    return {"status": "ok", "project": "FilmSens", "version": app.version}


@app.get("/logs")
def runtime_logs(
    after: int = Query(default=0, ge=0),
    limit: int = Query(default=300, ge=1, le=800),
):
    """网页 Console 拉取的服务端运行日志（进程内环形缓冲，重启清空）。"""
    return LOG_RING.since(after=after, limit=limit)


@app.get("/config")
def get_config():
    safe = json.loads(json.dumps(CONFIG))
    if safe.get("model", {}).get("api_key"):
        safe["model"]["api_key"] = "***"
    return safe


def _integration_kwargs() -> Dict[str, Any]:
    values = CONFIG.get("integration") or {}
    token = str(values.get("ci_token") or "") or None
    return {
        "ci_url": str(values.get("ci_url") or "http://127.0.0.1:8000"),
        "token": token,
        "timeout": float(values.get("send_timeout_seconds") or 30),
        "media_uri": values.get("media_uri") or None,
    }


@app.get("/project/{project_id}/handoff")
def export_project_handoff(project_id: str):
    """导出只读 filmsens-to-ci/1.0 交接包（供审计/离线传输）。"""
    try:
        return build_handoff(
            STORAGE.require_project(project_id),
            media_uri=_integration_kwargs()["media_uri"],
        )
    except HandoffError as exc:
        raise InvalidRequest(str(exc)) from exc


@app.post("/project/{project_id}/send-to-filmind")
@app.post("/project/{project_id}/send-to-ci")
def send_project_to_filmind(project_id: str):
    """用户手动触发：把 FilmSens 解析结果交给 CI 平台，由 FilmMind 开始理解。"""
    project_dir = STORAGE.require_project(project_id)
    active = [
        t for t in STORAGE.list_tasks(project_id)
        if t.get("status") in ("queued", "running")
    ]
    if active:
        raise InvalidRequest("项目仍有解析任务在运行，完成后再发送给 FilmMind")
    settings = _integration_kwargs()
    try:
        payload = build_handoff(project_dir, media_uri=settings["media_uri"])
        response = send_handoff_to_ci(
            payload,
            settings["ci_url"],
            token=settings["token"],
            timeout=settings["timeout"],
        )
    except HandoffError as exc:
        raise InvalidRequest(str(exc)) from exc
    record = {
        "export_id": payload["export_id"],
        "sent_at": _now(),
        "ci_url": settings["ci_url"],
        "target_engine": "FilmMind",
        "shot_count": len(payload["shots"]),
        "transcription_status": payload["transcription"]["status"],
        "response": response,
    }
    STORAGE.save_json(project_dir / "ci_handoff.json", record)
    return record


@app.get("/project/{project_id}/ci-status")
def project_ci_status(project_id: str):
    """查询最近一次发送到 CI 的导入/Run 状态。"""
    project_dir = STORAGE.require_project(project_id)
    saved = STORAGE.load_json(project_dir / "ci_handoff.json", None)
    if not isinstance(saved, dict):
        raise InvalidRequest("该项目尚未发送到 CI")
    settings = _integration_kwargs()
    try:
        state = get_ci_import(
            str(saved["export_id"]),
            settings["ci_url"],
            token=settings["token"],
        )
    except HandoffError as exc:
        raise InvalidRequest(str(exc)) from exc
    return {"export_id": saved["export_id"], "ci": state}


@app.get("/projects")
def list_projects():
    return {"projects": STORAGE.list_projects()}


@app.post("/project/create")
def create_project(video_path: str = Form(...)):
    path = _validate_video_path(video_path)
    info = get_media_info(path)
    meta = STORAGE.create_project(str(path), info)
    return {"project_id": meta["project_id"], "meta": meta}


@app.get("/project/{project_id}")
def get_project(project_id: str):
    meta = STORAGE.get_project(project_id)
    tasks = STORAGE.list_tasks(project_id)
    return {"project_id": project_id, "meta": meta, "tasks": tasks}


@app.post("/project/{project_id}/detect")
def detect(
    project_id: str,
    video_path: str | None = Form(None),
    start_time: float | None = Form(None),
    end_time: float | None = Form(None),
):
    """FR-003: full-film batch or a specified time range."""
    STORAGE.require_project(project_id)
    raw = video_path or STORAGE.get_project(project_id)["video_path"]
    _validate_video_path(raw)
    if start_time is not None or end_time is not None:
        if start_time is None or end_time is None or end_time <= start_time or start_time < 0:
            raise InvalidRequest("require 0 <= start_time < end_time")
        project_dir = STORAGE.require_project(project_id)
        meta = STORAGE.load_json(project_dir / "meta.json", {})
        meta["analysis_range"] = {"start": start_time, "end": end_time}
        STORAGE.save_json(project_dir / "meta.json", meta)
    else:
        project_dir = STORAGE.require_project(project_id)
        meta = STORAGE.load_json(project_dir / "meta.json", {})
        meta.pop("analysis_range", None)
        STORAGE.save_json(project_dir / "meta.json", meta)
    return _start_task(project_id, "detect", _run_detect)


@app.post("/project/{project_id}/analyze")
def analyze(project_id: str):
    STORAGE.require_project(project_id)
    raise InvalidRequest(
        "FilmSens 只负责视觉/听觉解析；请点击「发送给 FilmMind」，由 FilmMind 完成语义理解"
    )


@app.post("/project/{project_id}/reanalyze")
def reanalyze(project_id: str, shot_id: str | None = Form(None)):
    STORAGE.require_project(project_id)
    raise InvalidRequest(
        "FilmSens 不再逐镜头调用视觉模型；请重新解析或发送给 FilmMind 理解"
    )


@app.get("/task/{task_id}")
def get_task(task_id: str):
    return STORAGE.get_task(task_id)


@app.get("/project/{project_id}/tasks")
def list_tasks(project_id: str):
    return {"project_id": project_id, "tasks": STORAGE.list_tasks(project_id)}


@app.get("/project/{project_id}/shots")
def get_shots(project_id: str):
    project_dir = STORAGE.require_project(project_id)
    shots = STORAGE.load_json(project_dir / "shots.json", [])
    shots = [normalize_parsed_shot(item) for item in shots if isinstance(item, dict)]
    return {"project_id": project_id, "shots": shots}


@app.get("/project/{project_id}/characters")
def get_characters(project_id: str):
    project_dir = STORAGE.require_project(project_id)
    return STORAGE.load_json(project_dir / "characters.json", {})


@app.get("/project/{project_id}/causality")
def get_causality(project_id: str):
    project_dir = STORAGE.require_project(project_id)
    return STORAGE.load_json(project_dir / "causality.json", {})


@app.get("/project/{project_id}/media")
def get_media(project_id: str, request: Request):
    meta = STORAGE.get_project(project_id)
    path = Path(meta["video_path"])
    if not path.is_file():
        raise InvalidRequest(f"source video missing: {path}")
    return stream_file_response(
        path, request, mimetypes.guess_type(path.name)[0] or "video/mp4"
    )


@app.get("/project/{project_id}/keyframe/{shot_id}")
def get_keyframe(project_id: str, shot_id: str):
    project_dir = STORAGE.require_project(project_id)
    shots = STORAGE.load_json(project_dir / "shots.json", [])
    shot = next((s for s in shots if s.get("shot_id") == shot_id), None)
    if not shot or not shot.get("keyframes"):
        raise InvalidRequest(f"no keyframe for shot {shot_id}")
    path = (project_dir / shot["keyframes"][len(shot["keyframes"]) // 2]).resolve()
    if path.parent != (project_dir / "keyframes").resolve():
        raise InvalidRequest("keyframe path escapes project directory")
    if not path.is_file():
        raise InvalidRequest("keyframe file missing")
    return FileResponse(str(path), media_type="image/jpeg")


@app.get("/project/{project_id}/export/md")
def export_md(project_id: str):
    project_dir = STORAGE.require_project(project_id)
    markdown = export_markdown(project_id, project_dir)
    return {"markdown": markdown, "path": str(project_dir / "report.md")}


@app.get("/project/{project_id}/export/csv")
def export_csv_file(project_id: str):
    project_dir = STORAGE.require_project(project_id)
    export_csv(project_id, project_dir)
    return FileResponse(
        str(project_dir / "shots.csv"),
        media_type="text/csv; charset=utf-8",
        filename=f"{project_id}_shots.csv",
    )


@app.get("/project/{project_id}/export/html")
def export_html_report(project_id: str):
    project_dir = STORAGE.require_project(project_id)
    return HTMLResponse(export_html(project_id, project_dir))


@app.get("/project/{project_id}/export/json")
def export_json(project_id: str):
    project_dir = STORAGE.require_project(project_id)
    data = STORAGE.load_json(project_dir / "shots.json", [])
    return {"project_id": project_id, "shots": data}


@app.post("/project/{project_id}/validate")
def validate(project_id: str):
    return validate_project(STORAGE, project_id)


@app.post("/project/{project_id}/agent/search")
def agent_search(project_id: str, query: str = Form(...)):
    matches = search_shots(STORAGE, project_id, query)
    return {"project_id": project_id, "query": query, "matches": matches}


@app.get("/project/{project_id}/agent/shot/{shot_id}/evidence")
def get_shot_evidence(project_id: str, shot_id: str):
    project_dir = STORAGE.require_project(project_id)
    shots = STORAGE.load_json(project_dir / "shots.json", [])
    for shot in shots:
        if shot.get("shot_id") == shot_id:
            return {
                "project_id": project_id,
                "shot_id": shot_id,
                "evidence": shot.get("evidence", []),
                "annotations": shot.get("annotations", {}),
                "transcription": shot.get("transcription", {}),
            }
    raise InvalidRequest(f"shot not found: {shot_id}")


@app.post("/project/{project_id}/agent/ask")
def agent_ask(project_id: str, question: str = Form(...)):
    matches = search_shots(STORAGE, project_id, question, limit=8)
    provider = get_provider(CONFIG)
    try:
        raw = provider.analyze_text(build_agent_context(matches), AGENT_PROMPT)
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.IGNORECASE)
        answer = json.loads(cleaned)
        if not isinstance(answer, dict):
            raise ValueError("agent answer must be a JSON object")
        return {"status": "ok", "answer": answer.get("answer", raw), "references": answer.get("references", []), "matches": matches}
    except Exception as exc:
        return {
            "status": "unavailable",
            "error": f"{type(exc).__name__}: {exc}",
            "matches": matches,
        }


@app.patch("/project/{project_id}/shot/{shot_id}")
def revise_shot(project_id: str, shot_id: str, revision: Dict[str, Any] = Body(...)):
    field = revision.get("field")
    if field not in EDITABLE_FIELDS:
        raise InvalidRequest(f"field not editable: {field!r}. Allowed: {sorted(EDITABLE_FIELDS)}")
    if "value" not in revision:
        raise InvalidRequest("revision requires a 'value' field")
    project_dir = STORAGE.require_project(project_id)
    shots = STORAGE.load_json(project_dir / "shots.json", [])
    target = next((s for s in shots if s.get("shot_id") == shot_id), None)
    if not target:
        raise InvalidRequest(f"shot not found: {shot_id}")

    section = EDITABLE_FIELDS[field]
    containers = {
        "visual": target.setdefault("visual", {}),
        "composition": target.setdefault("visual", {}).setdefault("composition", {}),
        "lighting": target.setdefault("visual", {}).setdefault("lighting", {}),
        "color": target.setdefault("visual", {}).setdefault("color", {}),
        "motion": target.setdefault("visual", {}).setdefault("motion", {}),
        "audio": target.setdefault("audio", {}),
        "emotion": target.setdefault("narrative", {}).setdefault("emotional_state", {}),
    }
    container = containers[section]
    key = "tension" if field == "tension" else ("category" if field == "emotion_category" else field)
    old_value = container.get(key)
    container[key] = revision["value"]

    annotation = target.setdefault("annotations", {}).setdefault(field, {})
    annotation.setdefault("original_value", old_value)
    annotation.update(
        {
            "value": revision["value"],
            "source": "human",
            "status": "human_edited",
            "confidence": 1.0,
            "updated_at": _now(),
        }
    )
    target["updated_at"] = _now()
    STORAGE.record_revision(project_id, shot_id, field, old_value, revision["value"])
    STORAGE.save_json(project_dir / "shots.json", shots)
    return {"project_id": project_id, "shot_id": shot_id, "field": field, "value": revision["value"]}


@app.get("/project/{project_id}/revisions")
def get_revisions(project_id: str, shot_id: str | None = None):
    STORAGE.require_project(project_id)
    return {"project_id": project_id, "revisions": STORAGE.list_revisions(project_id, shot_id)}


@app.patch("/project/{project_id}/shot/{shot_id}/timecode")
def revise_timecode(
    project_id: str, shot_id: str, revision: Dict[str, Any] = Body(...)
):
    """FR-002: manually adjust a cut point, then regenerate keyframes and indices."""
    project_dir = STORAGE.require_project(project_id)
    shots = STORAGE.load_json(project_dir / "shots.json", [])
    target = next((s for s in shots if s.get("shot_id") == shot_id), None)
    if not target:
        raise InvalidRequest(f"shot not found: {shot_id}")
    start = revision.get("start")
    end = revision.get("end")
    if start is None and end is None:
        raise InvalidRequest("revision requires 'start' and/or 'end'")
    meta = STORAGE.get_project(project_id)
    tc = target.setdefault("timecode", {})
    fps = float(tc.get("fps") or meta.get("info", {}).get("fps") or 24)
    old = {"start": tc.get("start"), "end": tc.get("end"), "start_frame": tc.get("start_frame"), "end_frame": tc.get("end_frame")}
    try:
        if start is not None:
            tc["start"] = float(start)
            tc["start_frame"] = int(round(float(start) * fps))
        if end is not None:
            tc["end"] = float(end)
            tc["end_frame"] = int(round(float(end) * fps))
    except (TypeError, ValueError) as exc:
        raise InvalidRequest(f"invalid timecode value: {exc}") from exc
    if tc["start"] < 0 or tc["end"] <= tc["start"]:
        raise InvalidRequest("timecode must satisfy 0 <= start < end")

    from app.agent import group_scenes
    from app.media_pipeline import format_timecode

    tc["duration"] = round(tc["end"] - tc["start"], 3)
    tc["start_tc"] = format_timecode(tc["start_frame"], fps)
    tc["end_tc"] = format_timecode(tc["end_frame"], fps)
    keyframes = extract_keyframes_for_shot(
        meta["video_path"], tc["start"], tc["end"], shot_id,
        project_dir / "keyframes", CONFIG,
    )
    target["keyframes"] = [str(Path(p).relative_to(project_dir)) for p in keyframes]
    if keyframes:
        representative = target["keyframes"][len(keyframes) // 2]
        for evidence in target.get("evidence", []):
            if evidence.get("type") == "video_frame":
                evidence["path"] = representative
    for shot in shots:
        shot["scene_id"] = None
    scenes = group_scenes(shots)
    by_shot = {sid: scene["scene_id"] for scene in scenes for sid in scene["shot_ids"]}
    for shot in shots:
        shot["scene_id"] = by_shot.get(shot["shot_id"])
    STORAGE.save_json(project_dir / "shots.json", shots)
    STORAGE.save_json(project_dir / "timecode_index.json", _build_timecode_index(shots))
    STORAGE.record_revision(project_id, shot_id, "timecode", old, {
        "start": tc["start"], "end": tc["end"],
        "start_frame": tc["start_frame"], "end_frame": tc["end_frame"],
    })
    return {
        "project_id": project_id, "shot_id": shot_id,
        "timecode": tc, "keyframes": len(keyframes),
        "note": "下一条 narration/editing/emotion 分析需在时间线变更后重跑",
    }


def _build_timecode_index(shots: list[Dict[str, Any]]) -> Dict[str, Any]:
    """4.2-6: a standalone timecode index over all shots."""
    entries = []
    for shot in shots:
        tc = shot.get("timecode", {})
        entries.append(
            {
                "shot_id": shot.get("shot_id"),
                "start": tc.get("start"),
                "end": tc.get("end"),
                "start_frame": tc.get("start_frame"),
                "end_frame": tc.get("end_frame"),
                "start_tc": tc.get("start_tc"),
                "end_tc": tc.get("end_tc"),
                "fps": tc.get("fps"),
                "keyframe_count": len(shot.get("keyframes") or []),
                "analysis_status": shot.get("analysis_status"),
            }
        )
    return {
        "schema_version": "0.2",
        "shot_count": len(entries),
        "entries": entries,
        "note": "重建镜头后自动更新；切点人工调整后即时更新",
    }


@app.get("/project/{project_id}/timecode-index")
def get_timecode_index(project_id: str):
    project_dir = STORAGE.require_project(project_id)
    path = project_dir / "timecode_index.json"
    if path.is_file():
        return STORAGE.load_json(path, {})
    index = _build_timecode_index(STORAGE.load_json(project_dir / "shots.json", []))
    STORAGE.save_json(path, index)
    return index


@app.post("/project/{project_id}/proxy")
def build_proxy_video(project_id: str):
    """4.2-5: generate a low-resolution proxy for browsing."""
    import subprocess

    from app.ffmpeg_utils import run_ffmpeg

    project_dir = STORAGE.require_project(project_id)
    meta = STORAGE.get_project(project_id)
    proxy = project_dir / "proxy.mp4"
    if proxy.is_file():
        return {"project_id": project_id, "proxy": "/proxy.mp4", "cached": True}
    width = int(CONFIG.get("analysis", {}).get("proxy_width", 480))
    try:
        run_ffmpeg(
            [
                "-y", "-i", meta["video_path"],
                "-vf", f"scale={width}:-2", "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "28", "-c:a", "aac", "-b:a", "64k", str(proxy),
            ]
        )
    except Exception as exc:
        raise InvalidRequest(f"proxy generation failed: {type(exc).__name__}: {exc}") from exc
    return {"project_id": project_id, "proxy": "/proxy.mp4", "width": width, "cached": False}


@app.get("/project/{project_id}/proxy.mp4")
def get_proxy_video(project_id: str, request: Request):
    project_dir = STORAGE.require_project(project_id)
    proxy = project_dir / "proxy.mp4"
    if not proxy.is_file():
        raise InvalidRequest("proxy video not built; call POST /proxy first")
    return stream_file_response(proxy, request, "video/mp4")


@app.get("/project/{project_id}/script")
def get_script(project_id: str):
    """PRD chapter 11: structured act/scene/shot script."""
    from app.script_export import build_structured_script

    return build_structured_script(STORAGE, project_id)


@app.get("/project/{project_id}/export/script")
def export_script(project_id: str):
    from app.script_export import build_structured_script, export_script_markdown

    script = build_structured_script(STORAGE, project_id)
    return HTMLResponse(
        "<pre>" + html.escape(export_script_markdown(script)) + "</pre>",
        media_type="text/html; charset=utf-8",
    )


@app.get("/project/{project_id}/sound-relationship")
def get_sound_relationship(project_id: str):
    project_dir = STORAGE.require_project(project_id)
    path = project_dir / "sound_relationship.json"
    if not path.is_file():
        raise InvalidRequest("sound relationship not analyzed yet; run analyze first")
    return STORAGE.load_json(path, {})


@app.get("/project/{project_id}/agent/tools/{tool_name}")
def agent_tool(
    project_id: str,
    tool_name: str,
    shot_id: str | None = None,
    scene_id: str | None = None,
    character_id: str | None = None,
    start_time: float | None = None,
    end_time: float | None = None,
):
    """PRD chapter 8: expose the main Agent's tool interfaces."""
    kwargs = {
        "shot_id": shot_id,
        "scene_id": scene_id,
        "character_id": character_id,
        "start_time": start_time,
        "end_time": end_time,
    }
    from app.agent_tools import (
        get_adjacent_shots,
        get_audio_events,
        get_character,
        get_project_info,
        get_scene,
        get_shot,
        get_shot_evidence,
        get_shots_by_time_range,
    )

    tools = {
        "get_project_info": lambda: get_project_info(STORAGE, project_id),
        "get_shot": lambda: get_shot(STORAGE, project_id, kwargs["shot_id"]),
        "get_shots_by_time_range": lambda: get_shots_by_time_range(
            STORAGE, project_id, float(kwargs["start_time"]), float(kwargs["end_time"])
        ),
        "get_scene": lambda: get_scene(STORAGE, project_id, kwargs["scene_id"]),
        "get_character": lambda: get_character(STORAGE, project_id, kwargs["character_id"]),
        "get_audio_events": lambda: get_audio_events(
            STORAGE, project_id, float(kwargs["start_time"]), float(kwargs["end_time"])
        ),
        "get_adjacent_shots": lambda: get_adjacent_shots(STORAGE, project_id, kwargs["shot_id"]),
        "get_shot_evidence": lambda: get_shot_evidence(STORAGE, project_id, kwargs["shot_id"]),
    }
    if tool_name not in tools:
        raise InvalidRequest(f"unknown agent tool: {tool_name!r}. Allowed: {sorted(tools)}")
    try:
        return {"tool": tool_name, "result": tools[tool_name]()}
    except KeyError as exc:
        raise InvalidRequest(f"missing required parameter: {exc}") from exc


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
