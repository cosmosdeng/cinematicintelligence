"""Video probing, shot detection, keyframe extraction and Markdown export.

Failures raise typed errors. There is no synthetic "default shot": an unreadable
video must never produce a report that looks successful.
"""

from __future__ import annotations

import csv
import hashlib
import html as html_lib
import io
import json
from pathlib import Path
from typing import Any, Dict, List

from app.config import CONFIG
from app.errors import DetectionError, MediaError
from app.ffmpeg_utils import run_ffprobe


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def get_media_info(path: Path) -> Dict[str, Any]:
    """Collect all media fields required by PRD 4.1."""
    if not path.exists() or not path.is_file():
        raise MediaError(f"video file not found: {path}")

    stat = path.stat()
    info: Dict[str, Any] = {
        "path": str(path.resolve()),
        "name": path.name,
        "size": stat.st_size,
        "sha256": _file_sha256(path),
        "duration": None,
        "fps": None,
        "width": None,
        "height": None,
        "frame_count": None,
        "audio_tracks": [],
        "warnings": [],
    }

    try:
        probe = run_ffprobe(
            [
                "-show_entries",
                "format=duration:stream=index,codec_type,codec_name,width,height,avg_frame_rate,channels,sample_rate",
                "-i",
                str(path),
            ]
        )
    except MediaError as exc:
        info["warnings"].append(f"ffprobe unavailable: {exc.message}")
        probe = {}

    streams = probe.get("streams", []) if isinstance(probe, dict) else []
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    if video_stream:
        info["width"] = video_stream.get("width")
        info["height"] = video_stream.get("height")
        rate = str(video_stream.get("avg_frame_rate", "0/1"))
        try:
            num, den = rate.split("/")
            info["fps"] = round(float(num) / float(den), 6) if float(den) else None
        except (ValueError, ZeroDivisionError):
            info["fps"] = None
    for stream in streams:
        if stream.get("codec_type") == "audio":
            info["audio_tracks"].append(
                {
                    "index": stream.get("index"),
                    "codec": stream.get("codec_name"),
                    "channels": stream.get("channels"),
                    "sample_rate": stream.get("sample_rate"),
                }
            )
    fmt = probe.get("format", {}) if isinstance(probe, dict) else {}
    if fmt.get("duration"):
        try:
            info["duration"] = round(float(fmt["duration"]), 3)
        except (TypeError, ValueError):
            pass

    # OpenCV is the authoritative decoder check: PRD 4.2 requires decodability.
    import cv2

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        cap.release()
        raise MediaError(f"OpenCV could not open video for decoding: {path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or info["fps"] or 30.0
    frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    ok, first_frame = cap.read()
    if not ok or first_frame is None:
        cap.release()
        raise MediaError(f"video is not decodable: {path}")
    info.setdefault("fps", None)
    if not info["fps"]:
        info["fps"] = round(fps, 6)
    if not info["duration"] and frames > 0:
        info["duration"] = round(frames / fps, 3)
    if not info["width"] or not info["height"]:
        info["width"], info["height"] = int(first_frame.shape[1]), int(first_frame.shape[0])
    info["frame_count"] = frames or None
    cap.release()
    return info


def format_timecode(frame_index: int, fps: float) -> str:
    """SMPTE-like non-drop-frame timecode: HH:MM:SS:FF."""
    frames_per_second = max(1, int(round(fps)))
    hours = frame_index // (3600 * frames_per_second)
    minutes = (frame_index // (60 * frames_per_second)) % 60
    seconds = (frame_index // frames_per_second) % 60
    frames = frame_index % frames_per_second
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}:{frames:02d}"


def _small_gray(frame, width: int):
    import cv2

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    if gray.shape[1] > width:
        scale = width / gray.shape[1]
        gray = cv2.resize(gray, (width, max(1, int(gray.shape[0] * scale))))
    return gray


def _frame_difference(first, second) -> float:
    import cv2

    if first is None or second is None or first.shape != second.shape:
        return 1.0
    return float(cv2.mean(cv2.absdiff(first, second))[0]) / 255.0


def _read_small_frame(cap, frame_index: int, width: int):
    import cv2

    cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
    ok, frame = cap.read()
    return _small_gray(frame, width) if ok else None


def _refine_cut(
    video_path: str, coarse_index: int, step: int, fps: float, width: int
) -> int:
    """Binary-search the exact first frame of the new shot within a coarse gap."""
    import cv2

    if step <= 1:
        return coarse_index
    low, high = max(0, coarse_index - step), coarse_index
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        cap.release()
        return coarse_index
    left = _read_small_frame(cap, low, width)
    right = _read_small_frame(cap, high, width)
    while high - low > 1 and left is not None and right is not None:
        middle = (low + high) // 2
        candidate = _read_small_frame(cap, middle, width)
        if candidate is None:
            break
        if _frame_difference(left, candidate) < _frame_difference(candidate, right):
            low, left = middle, candidate
        else:
            high, right = middle, candidate
    cap.release()
    return high


def detect_shots_cv2(video_path: str, config: Dict[str, Any] | None = None) -> List[Dict[str, Any]]:
    """Detect cuts from per-frame differences with peak and motion filtering."""
    import cv2

    settings = ((config or CONFIG).get("analysis", {})).get("shot_detection", {})
    step = max(1, int(settings.get("frame_step", 1)))
    threshold = float(settings.get("diff_threshold", 0.30))
    peak_ratio = max(1.0, float(settings.get("peak_ratio", 1.25)))
    suppression_seconds = float(settings.get("suppression_seconds", 0.4))
    sustained_ratio = float(settings.get("sustained_ratio", 0.55))
    width = max(32, int(settings.get("analysis_width", 160)))
    min_duration = float(settings.get("min_shot_seconds", 0.5))

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        cap.release()
        raise DetectionError(f"cannot open video for shot detection: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if not fps or fps <= 0 or total_frames <= 0:
        cap.release()
        raise DetectionError(f"invalid video stream metadata: fps={fps}, frames={total_frames}")

    differences: List[tuple[int, float]] = []
    previous = None
    for frame_index in range(total_frames):
        ok, frame = cap.read()
        if not ok:
            break
        if frame_index % step:
            continue
        current = _small_gray(frame, width)
        if previous is not None:
            differences.append((frame_index, _frame_difference(previous, current)))
        previous = current
    cap.release()

    if not differences:
        raise DetectionError(f"no decodable frames found in {video_path}")

    diff_by_index = dict(differences)
    window = max(2, int(round(fps * suppression_seconds / step)))
    candidates: List[int] = []
    for position, (frame_index, value) in enumerate(differences):
        if value < threshold:
            continue
        neighbours = [
            neighbour
            for offset, (_, neighbour) in enumerate(differences)
            if offset != position and abs(offset - position) <= window
        ]
        if neighbours and max(neighbours) > value / peak_ratio:
            continue
        before = [v for _, v in differences[max(0, position - window):position]]
        after = [v for _, v in differences[position + 1:position + 1 + window]]
        if before and after:
            before_mean = sum(before) / len(before)
            after_mean = sum(after) / len(after)
            if before_mean > threshold * sustained_ratio and after_mean > threshold * sustained_ratio:
                continue
        candidates.append(frame_index)

    min_frames = max(1, int(min_duration * fps))
    filtered: List[int] = []
    for frame_index in candidates:
        if filtered and frame_index - filtered[-1] < min_frames:
            if diff_by_index.get(frame_index, 0) > diff_by_index.get(filtered[-1], 0):
                filtered[-1] = frame_index
            continue
        filtered.append(frame_index)

    boundaries = [0]
    for coarse_index in filtered:
        exact = _refine_cut(video_path, coarse_index, step, fps, width)
        if exact - boundaries[-1] >= min_frames and exact < total_frames:
            boundaries.append(exact)
    boundaries.append(total_frames)

    shots: List[Dict[str, Any]] = []
    for start_frame, end_frame in zip(boundaries, boundaries[1:]):
        if end_frame - start_frame >= min_frames:
            shots.append(_shot_record(len(shots) + 1, start_frame, end_frame, fps))

    if not shots:
        raise DetectionError(
            f"no shots detected in {video_path}; check diff_threshold={threshold}"
        )
    return shots


def _shot_record(number: int, start_frame: int, end_frame: int, fps: float) -> Dict[str, Any]:
    start, end = start_frame / fps, end_frame / fps
    return {
        "shot_id": f"shot_{number:03d}",
        "start": round(start, 3),
        "end": round(end, 3),
        "duration": round(end - start, 3),
        "start_frame": start_frame,
        "end_frame": end_frame,
        "start_tc": format_timecode(start_frame, fps),
        "end_tc": format_timecode(end_frame, fps),
        "fps": round(fps, 6),
    }


def detect_shots(video_path: str, config: Dict[str, Any] | None = None) -> List[Dict[str, Any]]:
    """Public entry point. Errors propagate so callers can mark tasks failed."""
    return detect_shots_cv2(video_path, config)


def extract_keyframes_for_shot(
    video_path: str, start: float, end: float, shot_id: str, out_dir: Path,
    config: Dict[str, Any] | None = None,
) -> List[str]:
    import cv2

    settings = ((config or CONFIG).get("analysis", {}))
    interval = float(settings.get("keyframe_interval_seconds", 0.5))
    limit = int(settings.get("max_keyframes_per_shot", 120))

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        cap.release()
        raise MediaError(f"cannot open video for keyframe extraction: {video_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: List[str] = []
    t = start
    while t <= end and len(paths) < limit:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
        ok, frame = cap.read()
        if not ok:
            break
        out_path = out_dir / f"{shot_id}_{t:.1f}s.jpg"
        if not cv2.imwrite(str(out_path), frame):
            cap.release()
            raise MediaError(f"failed to write keyframe: {out_path}")
        paths.append(str(out_path))
        t += interval
    cap.release()
    if not paths:
        raise MediaError(f"no keyframes extracted for {shot_id} [{start}, {end}]")
    return paths


def export_markdown(project_id: str, project_dir: Path) -> str:
    def load(name: str, default):
        path = project_dir / name
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default

    meta = load("meta.json", {})
    shots = load("shots.json", [])
    narrative = load("narrative.json", {})
    editing = load("editing.json", {})
    emotion = load("emotion.json", {})

    tension_map = {e["shot_id"]: e["tension"] for e in emotion.get("shots", [])}
    scene_by_shot = {}
    for scene in narrative.get("scenes", []):
        for shot_id in scene.get("shot_ids", []):
            scene_by_shot[shot_id] = scene["scene_id"]

    lines = ["# FilmSens Report", "", f"- Project: {meta.get('project_id', project_id)}"]
    meta_info = meta.get("info", {})
    lines.append(f"- File: {meta_info.get('name', '')}")
    if meta_info.get("duration"):
        lines.append(f"- Duration: {meta_info['duration']}s")
    if meta_info.get("warnings"):
        lines.append(f"- Warnings: {'; '.join(meta_info['warnings'])}")
    lines.append("")

    rhythm = editing.get("rhythm", {})
    if rhythm:
        lines += [
            "## Summary",
            f"- 镜头数: {rhythm.get('shot_count')}",
            f"- 平均时长: {rhythm.get('avg_duration')}s",
            f"- 平均张力: {emotion.get('summary', {}).get('avg_tension')}",
            "",
        ]
    characters = load("characters.json", {})
    if characters.get("characters"):
        lines.append("## 人物档案")
        for character in characters["characters"]:
            lines.append(
                f"- {character.get('character_id')} {character.get('name')} "
                f"| 别名: {', '.join(character.get('aliases', [])) or '-'} "
                f"| 镜头: {character.get('shot_count', len(character.get('shot_ids', [])))} "
                f"| 首现: {character.get('first_seen_tc') or character.get('first_seen')} "
                f"| 状态: {character.get('status')}"
            )
            if character.get("appearance") and character.get("appearance") != "unknown":
                lines.append(f"  - 外观: {character['appearance']}")
        lines.append("")

    causality = load("causality.json", {})
    if causality.get("relations"):
        lines.append("## 事件因果关系（推断）")
        for relation in causality["relations"]:
            lines.append(
                f"- {relation.get('from')} → {relation.get('to')} "
                f"[{relation.get('relation')}] {relation.get('rationale')} "
                f"| 证据: {', '.join(e.get('shot_id', '') for e in relation.get('evidence', []))}"
            )
        lines.append("")

    if narrative.get("scenes"):
        lines.append("## Scenes")
        for scene in narrative["scenes"]:
            lines.append(f"### {scene['scene_id']}  {scene['start']}s - {scene['end']}s")
            lines.append(f"- Shots: {', '.join(scene['shot_ids'])}")
            lines.append("")
    lines.append("## Shots")
    for shot in shots:
        shot_id = shot.get("shot_id", "")
        tc = shot.get("timecode", {})
        visual = shot.get("visual", {})
        audio = shot.get("audio", {})
        annotations = shot.get("annotations", {})
        description = visual.get("description") or "（语义分析不可用：未配置视觉模型或模型调用失败）"
        status = annotations.get("description", {}).get("status", "unknown")
        lines.append(f"### {shot_id}  ·  {scene_by_shot.get(shot_id, '-')}")
        lines.append(
            f"- 时码: {tc.get('start_tc') or '-'} → {tc.get('end_tc') or '-'} "
            f"| 秒: {tc.get('start')}s - {tc.get('end')}s | 时长: {tc.get('duration')}s "
            f"| 帧: {tc.get('start_frame')}-{tc.get('end_frame')} | 张力: {tension_map.get(shot_id, '-')}"
        )
        lines.append(f"- 语义 [{status}]: {description}")
        lines.append(
            f"- 景别: {visual.get('shot_size')} | 角度: {visual.get('camera_angle')} "
            f"| 运动: {visual.get('camera_motion')} | 景深: {visual.get('depth_of_field')}"
        )
        audio_types = [k for k in ("dialogue", "music", "sound_effects", "ambience") if audio.get(k)]
        lines.append(f"- 音频: {', '.join(audio_types) if audio_types else 'none'}")
        transcript = (shot.get("transcription") or {}).get("text", "")
        if transcript:
            lines.append(f"- 对白: {transcript}")
        lines.append(f"- 证据: {', '.join(e.get('type', '') for e in shot.get('evidence', [])) or 'none'}")
        lines.append("")

    report = "\n".join(lines)
    (project_dir / "report.md").write_text(report, encoding="utf-8")
    return report


def _load_project_data(project_dir: Path) -> Dict[str, Any]:
    def load(name: str, default):
        path = project_dir / name
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default

    shots = load("shots.json", [])
    narrative = load("narrative.json", {})
    emotion = load("emotion.json", {})
    scene_by_shot = {
        shot_id: scene["scene_id"]
        for scene in narrative.get("scenes", [])
        for shot_id in scene.get("shot_ids", [])
    }
    tension_map = {e["shot_id"]: e["tension"] for e in emotion.get("shots", [])}
    return {
        "meta": load("meta.json", {}),
        "shots": shots,
        "narrative": narrative,
        "editing": load("editing.json", {}),
        "emotion": emotion,
        "characters": load("characters.json", {}),
        "causality": load("causality.json", {}),
        "scene_by_shot": scene_by_shot,
        "tension_map": tension_map,
    }


def export_csv(project_id: str, project_dir: Path) -> str:
    data = _load_project_data(project_dir)
    columns = [
        "shot_id", "scene_id", "start_tc", "end_tc", "start_s", "end_s", "duration_s",
        "start_frame", "end_frame", "fps", "description", "shot_size", "camera_angle",
        "camera_motion", "depth_of_field", "focus", "lighting", "color", "characters",
        "actions", "dialogue", "music_events", "sfx_events", "ambience_events",
        "tension", "emotion", "detector", "analysis_status", "evidence_count", "keyframe",
    ]
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(columns)
    for shot in data["shots"]:
        tc = shot.get("timecode", {})
        visual = shot.get("visual", {})
        narrative = shot.get("narrative", {})
        audio = shot.get("audio", {})
        annotations = shot.get("annotations", {})
        transcript = (shot.get("transcription") or {}).get("text", "")
        dialogue = transcript or " ".join(
            str(event.get("text", "")) for event in audio.get("dialogue", [])
        )
        emotion_state = narrative.get("emotional_state") or {}
        writer.writerow(
            [
                shot.get("shot_id", ""),
                shot.get("scene_id") or data["scene_by_shot"].get(shot.get("shot_id"), ""),
                tc.get("start_tc", ""),
                tc.get("end_tc", ""),
                tc.get("start", ""),
                tc.get("end", ""),
                tc.get("duration", ""),
                tc.get("start_frame", ""),
                tc.get("end_frame", ""),
                tc.get("fps", ""),
                visual.get("description", ""),
                visual.get("shot_size", ""),
                visual.get("camera_angle", ""),
                visual.get("camera_motion", ""),
                visual.get("depth_of_field", ""),
                visual.get("focus", ""),
                json.dumps(visual.get("lighting") or {}, ensure_ascii=False),
                json.dumps(visual.get("color") or {}, ensure_ascii=False),
                " | ".join(narrative.get("characters", [])),
                " | ".join(narrative.get("actions", [])),
                dialogue,
                len(audio.get("music", [])),
                len(audio.get("sound_effects", [])),
                len(audio.get("ambience", [])),
                data["tension_map"].get(shot.get("shot_id"), emotion_state.get("tension", "")),
                " | ".join(emotion_state.get("category", [])),
                shot.get("detector_source", ""),
                shot.get("analysis_status", ""),
                len(shot.get("evidence", [])),
                shot.get("keyframes", [""])[len(shot.get("keyframes", [""])) // 2],
            ]
        )
    content = "\ufeff" + buffer.getvalue()
    (project_dir / "shots.csv").write_text(content, encoding="utf-8")
    return content


def export_html(project_id: str, project_dir: Path) -> str:
    data = _load_project_data(project_dir)
    def esc(value: Any) -> str:
        return html_lib.escape(str(value if value is not None else ""))

    info = data["meta"].get("info", {})
    rhythm = data["editing"].get("rhythm", {})
    emotion_summary = data["emotion"].get("summary", {})
    parts = [
        "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>",
        "<title>FilmSens Report</title>",
        "<style>",
        "body{font:14px/1.6 'Segoe UI','Microsoft YaHei',sans-serif;background:#0d1017;color:#e6ebf2;margin:0}",
        ".wrap{max-width:1100px;margin:auto;padding:24px}h1{font-size:24px}section{margin:24px 0}",
        ".card{background:#151a24;border:1px solid #2a3344;border-radius:10px;padding:12px;margin:10px 0}",
        ".grid{display:grid;grid-template-columns:150px 1fr;gap:4px 12px}",
        ".label{color:#8b97a8}.shot{display:grid;grid-template-columns:180px 1fr;gap:14px}",
        "img{width:180px;border-radius:6px;background:#000}table{border-collapse:collapse;width:100%}",
        "td,th{border:1px solid #2a3344;padding:6px 8px;text-align:left}th{background:#1b2230}",
        ".tc{color:#5eead4;font-family:Consolas,monospace}.muted{color:#8b97a8}",
        "</style></head><body><div class='wrap'>",
        f"<h1>FilmSens · {esc(info.get('name', project_id))}</h1>",
        f"<p class='muted'>项目 {esc(project_id)} · 时长 {esc(info.get('duration', '?'))}s · "
        f"镜头 {esc(rhythm.get('shot_count', len(data['shots'])))} · "
        f"平均张力 {esc(emotion_summary.get('avg_tension', '-'))}</p>",
    ]

    characters = (data["characters"].get("characters") or [])
    if characters:
        parts.append("<section><h2>人物档案</h2><table><tr><th>ID</th><th>名称</th><th>别名</th><th>镜头数</th><th>首次出现</th></tr>")
        for character in characters:
            parts.append(
                "<tr><td>{id}</td><td>{name}</td><td>{aliases}</td><td>{count}</td><td class='tc'>{first}</td></tr>".format(
                    id=esc(character.get("character_id", "")),
                    name=esc(character.get("name", "")),
                    aliases=esc(" / ".join(character.get("aliases", []))),
                    count=len(character.get("shot_ids", [])),
                    first=esc(character.get("first_seen_tc") or character.get("first_seen", "")),
                )
            )
        parts.append("</table></section>")

    causality = (data["causality"].get("relations") or [])
    if causality:
        parts.append("<section><h2>事件因果关系（推断）</h2><table><tr><th>前因</th><th>后果</th><th>关系</th><th>依据</th></tr>")
        for relation in causality:
            parts.append(
                "<tr><td>{src}</td><td>{dst}</td><td>{kind}</td><td>{why}</td></tr>".format(
                    src=esc(relation.get("from", "")),
                    dst=esc(relation.get("to", "")),
                    kind=esc(relation.get("relation", "")),
                    why=esc(relation.get("rationale", "")),
                )
            )
        parts.append("</table></section>")

    for scene in data["narrative"].get("scenes", []):
        parts.append(
            f"<section><h2>{esc(scene['scene_id'])} · {esc(scene['start'])}s-{esc(scene['end'])}s</h2>"
        )
        for shot_id in scene.get("shot_ids", []):
            shot = next((s for s in data["shots"] if s.get("shot_id") == shot_id), None)
            if not shot:
                continue
            tc = shot.get("timecode", {})
            visual = shot.get("visual", {})
            narrative = shot.get("narrative", {})
            transcript = (shot.get("transcription") or {}).get("text", "")
            chars = " / ".join(narrative.get("characters", []))
            parts.append(
                "<div class='card shot'><img src='/project/{pid}/keyframe/{sid}' alt=''>"
                "<div><div class='tc'>{sid} · {tc}</div>"
                "<p>{desc}</p><div class='grid'>"
                "<span class='label'>景别/角度/运动</span><span>{size} / {angle} / {motion}</span>"
                "<span class='label'>人物</span><span>{chars}</span>"
                "<span class='label'>动作</span><span>{actions}</span>"
                "<span class='label'>对白</span><span>{transcript}</span>"
                "<span class='label'>张力</span><span>{tension}</span>"
                "</div></div></div>".format(
                    pid=esc(project_id),
                    sid=esc(shot_id),
                    tc=esc(f"{tc.get('start_tc', '')} → {tc.get('end_tc', '')}"),
                    desc=esc(visual.get("description") or "（语义分析不可用）"),
                    size=esc(visual.get("shot_size", "")),
                    angle=esc(visual.get("camera_angle", "")),
                    motion=esc(visual.get("camera_motion", "")),
                    chars=esc(chars),
                    actions=esc(" / ".join(narrative.get("actions", []))),
                    transcript=esc(transcript),
                    tension=esc(data["tension_map"].get(shot_id, "-")),
                )
            )
        parts.append("</section>")
    parts.append("</div></body></html>")
    content = "\n".join(parts)
    (project_dir / "report.html").write_text(content, encoding="utf-8")
    return content
