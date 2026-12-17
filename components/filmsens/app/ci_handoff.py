"""FilmSens → Cinematic Intelligence 的只读交接包。

这里不导入 FilmSens 的 FastAPI 应用或机器学习依赖，只用标准库从项目目录
构造 ``filmsens-to-ci/1.0``。FilmSens 界面/API 和离线 CLI 共用同一套构建、发送逻辑。
"""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from typing import Any
from uuid import uuid4

CONTRACT_VERSION = "filmsens-to-ci/1.0"
IMPORT_PATH = "/api/integrations/filmsens/imports"


class HandoffError(RuntimeError):
    """交接包不完整或 CI 拒绝导入。"""


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise HandoffError(f"无法读取 FilmSens 项目文件 {path}: {exc}") from exc


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _fps_rational(info: dict[str, Any], shots: list[dict[str, Any]]) -> tuple[int, int]:
    if info.get("fps_num") and info.get("fps_den"):
        num, den = int(info["fps_num"]), int(info["fps_den"])
    else:
        raw = info.get("fps")
        if raw is None and shots:
            raw = (shots[0].get("timecode") or {}).get("fps")
        if raw is None:
            raise HandoffError("项目缺少 fps，无法建立帧级交接时间轴")
        rate = float(raw)
        if rate <= 0:
            raise HandoffError(f"非法 fps: {raw}")
        # FilmSens 旧项目只保存了六位小数 fps；23.976/29.97/59.94 等先映回
        # 标准 NTSC 有理帧率，其他帧率再约分恢复。不能对 23.976 直接约分，
        # 否则会得到 2997/125 而非 24000/1001。
        standard_rates = [
            (24000, 1001), (30000, 1001), (60000, 1001),
            (24, 1), (25, 1), (30, 1), (50, 1), (60, 1),
        ]
        matched = next(
            ((n, d) for n, d in standard_rates if abs(rate - n / d) <= 0.005),
            None,
        )
        if matched is not None:
            num, den = matched
        else:
            frac = Fraction(str(rate)).limit_denominator(1001)
            num, den = frac.numerator, frac.denominator
    if num <= 0 or den <= 0:
        raise HandoffError(f"非法帧率: {num}/{den}")
    return num, den


def _aggregate_transcription(
    shots: list[dict[str, Any]],
) -> dict[str, Any]:
    states: list[str] = []
    languages: list[str] = []
    models: list[str] = []
    sources: list[str] = []
    errors: list[str] = []
    segments: list[dict[str, Any]] = []

    for shot_index, shot in enumerate(shots):
        tx = shot.get("transcription")
        if not isinstance(tx, dict) or not tx:
            states.append("disabled")
            continue
        state = str(tx.get("status") or "unavailable")
        states.append(state)
        if tx.get("language"):
            languages.append(str(tx["language"]))
        if tx.get("model"):
            models.append(str(tx["model"]))
        if tx.get("source"):
            sources.append(str(tx["source"]))
        if tx.get("error"):
            errors.append(f"shot {shot_index + 1}: {tx['error']}")
        if state == "estimated":
            for segment in tx.get("segments") or []:
                text = str(segment.get("text") or "").strip()
                if not text:
                    continue
                start_s = float(segment.get("start", 0.0))
                end_s = float(segment.get("end", start_s))
                if end_s <= start_s:
                    continue
                confidence = segment.get("confidence")
                if not isinstance(confidence, (int, float)) or isinstance(confidence, bool):
                    confidence = None
                else:
                    confidence = max(0.0, min(1.0, float(confidence)))
                segments.append({
                    "shot_index": shot_index,
                    "start_us": round(start_s * 1_000_000),
                    "end_us": round(end_s * 1_000_000),
                    "text": text,
                    "confidence": confidence,
                })

    if not states or all(state in ("disabled", "unavailable") for state in states):
        if states and all(state == "unavailable" for state in states):
            status = "unavailable"
        else:
            status = "disabled"
    elif all(state == "estimated" for state in states):
        status = "estimated"
    elif any(state == "estimated" for state in states):
        status = "partial"
    else:
        status = "unavailable"

    return {
        "status": status,
        "language": languages[0] if languages else None,
        "model": models[0] if models else None,
        "source": sources[0] if sources else None,
        "error": "; ".join(errors[:10]) or None,
        "segments": segments,
    }


def build_handoff(
    project_dir: str | Path,
    *,
    export_id: str | None = None,
    exported_at: str | None = None,
    media_uri: str | None = None,
) -> dict[str, Any]:
    """从 FilmSens 项目目录构造交接包；时间轴无效时明确拒绝而不是修补猜测。"""
    root = Path(project_dir)
    meta = _load_json(root / "meta.json", None)
    if not isinstance(meta, dict):
        raise HandoffError(f"不是有效的 FilmSens 项目目录（缺 meta.json）: {root}")
    shots = _load_json(root / "shots.json", None)
    if not isinstance(shots, list) or not shots:
        raise HandoffError("尚未完成镜头侦测，不能发送到 CI")

    info = meta.get("info") or {}
    raw_video = Path(str(media_uri or meta.get("video_path") or info.get("path") or ""))
    if not str(raw_video) or not raw_video.is_file():
        raise HandoffError(f"源视频文件不存在: {raw_video}")
    video_path = raw_video.resolve()
    fps_num, fps_den = _fps_rational(info, shots)
    frame_count = info.get("frame_count")
    if frame_count is None:
        frame_count = int(shots[-1].get("timecode", {}).get("end_frame") or 0)
    frame_count = int(frame_count)
    if frame_count <= 0:
        raise HandoffError("项目缺少有效 frame_count，请重新创建项目/运行镜头侦测")

    sha256 = str(info.get("sha256") or "").lower()
    if len(sha256) != 64:
        sha256 = _sha256(video_path)
    stat = video_path.stat()
    if info.get("size") is not None and int(info["size"]) != stat.st_size:
        raise HandoffError("源视频文件大小与 FilmSens 项目登记不一致，请勿混合不同版本素材")

    parsed_frames: list[tuple[int, int]] = []
    expected_start = 0
    for index, shot in enumerate(shots):
        tc = shot.get("timecode") or {}
        start_frame = tc.get("start_frame")
        end_frame = tc.get("end_frame")
        if start_frame is None:
            start_frame = round(float(tc.get("start", 0.0)) * fps_num / fps_den)
        if end_frame is None:
            end_frame = round(float(tc.get("end", 0.0)) * fps_num / fps_den)
        start_frame, end_frame = int(start_frame), int(end_frame)
        if start_frame != expected_start or end_frame <= start_frame:
            raise HandoffError(
                f"镜头 {index + 1} 的帧区间不连续或为空: "
                f"[{start_frame}, {end_frame})，期望从 {expected_start} 开始。"
                "请先在 FilmSens 调整相邻切点使镜头首尾相接。"
            )
        if end_frame > frame_count:
            raise HandoffError(f"镜头 {index + 1} 超出视频总帧数 {frame_count}")
        parsed_frames.append((start_frame, end_frame))
        expected_start = end_frame
    if expected_start != frame_count:
        raise HandoffError(
            f"镜头区间的末帧 {expected_start} 未覆盖视频总帧数 {frame_count}；"
            "请先修正末镜头范围再发送到 CI"
        )

    current_boundaries = [start for start, _ in parsed_frames[1:]]
    exported_shots: list[dict[str, Any]] = []
    for index, shot in enumerate(shots):
        start_frame, end_frame = parsed_frames[index]
        verification = shot.get("detection_verification") or {}
        accepted = verification.get("accepted_boundaries") or []
        raw_boundaries = verification.get("raw_boundaries") or []
        manual_edited = bool(accepted) and [int(x) for x in accepted] != current_boundaries
        exported_shots.append({
            "index": index,
            "shot_id": str(shot.get("shot_id") or f"shot_{index + 1:03d}"),
            "start_frame": start_frame,
            "end_frame": end_frame,
            "detector": str(shot.get("detector_source") or "frame_diff"),
            "raw_boundaries": [int(x) for x in raw_boundaries],
            "accepted_boundaries": [int(x) for x in accepted],
            "manual_edited": manual_edited,
        })

    audio_tracks = info.get("audio_tracks") or []
    duration_us = round(frame_count * fps_den * 1_000_000 / fps_num)
    return {
        "contract_version": CONTRACT_VERSION,
        "export_id": str(uuid4()) if export_id is None else str(export_id),
        "source": {
            "system": "filmsens",
            "project_id": str(meta.get("project_id") or root.name),
            "project_name": str(info.get("name") or video_path.name),
            "exported_at": exported_at or datetime.now(timezone.utc).isoformat(),
        },
        "media": {
            "uri": str(video_path),
            "sha256": sha256,
            "size_bytes": stat.st_size,
            "duration_us": duration_us,
            "width": info.get("width"),
            "height": info.get("height"),
            "video_codec": info.get("video_codec"),
            "audio_codec": info.get("audio_codec")
            or (audio_tracks[0].get("codec") if audio_tracks else None),
            "fps_num": fps_num,
            "fps_den": fps_den,
            "frame_count": frame_count,
            "has_audio": bool(audio_tracks),
        },
        "shots": exported_shots,
        "transcription": _aggregate_transcription(shots),
    }


def _request_json(
    url: str,
    *,
    token: str | None = None,
    payload: dict[str, Any] | None = None,
    timeout: float = 30,
) -> dict[str, Any]:
    headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json; charset=utf-8"
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if token:
        headers["X-Filmsens-Token"] = token
    request = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        raise HandoffError(f"CI 接口返回 HTTP {exc.code}: {body[:1500]}") from exc
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
        raise HandoffError(f"无法连接 CI ({url}): {exc}") from exc


def send_to_ci(
    payload: dict[str, Any],
    ci_url: str,
    *,
    token: str | None = None,
    timeout: float = 30,
) -> dict[str, Any]:
    url = ci_url.rstrip("/") + IMPORT_PATH
    return _request_json(url, token=token, payload=payload, timeout=timeout)


def get_ci_import(
    export_id: str,
    ci_url: str,
    *,
    token: str | None = None,
    timeout: float = 15,
) -> dict[str, Any]:
    url = ci_url.rstrip("/") + IMPORT_PATH + "/" + urllib.parse.quote(export_id, safe="")
    return _request_json(url, token=token, timeout=timeout)


def export_handoff_file(
    project_dir: str | Path,
    output: str | Path,
    *,
    media_uri: str | None = None,
) -> dict[str, Any]:
    """离线导出可审计的交接 JSON（不发网络请求）。"""
    payload = build_handoff(project_dir, media_uri=media_uri)
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(f".{target.name}.{uuid4().hex[:8]}.tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(target)
    return payload
