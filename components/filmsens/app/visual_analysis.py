"""Vision analysis through the configured ModelProvider.

The old heuristic implementation returned a constant "medium_shot" and the
builder wrote "待分析" into every description. Here the model supplies the
semantic fields; optical flow is kept as a separate, explicitly low-confidence
measurement. Model failures are returned as structured errors, never as fake
analysis.
"""

from __future__ import annotations

import io
from typing import Any, Dict, List

from app.config import CONFIG
from app.errors import ModelError
from app.models import ModelProvider, get_provider

VISUAL_PROMPT = """你是电影视听语言分析助手。根据提供的镜头画面帧，输出严格 JSON（不要 Markdown 代码块），字段如下：
{
  "description": "具体描述画面中实际发生的行为、人物、空间与可见细节，中文，不要推测不可见内容",
  "shot_size": "big_long|long|full|medium|medium_close_up|close_up|extreme_close_up|unknown",
  "camera_angle": "eye_level|high|low|tilted|overhead|unknown",
  "camera_motion": "static|push_in|pull_out|pan|tilt|tracking|crane|handheld|unknown",
  "depth_of_field": "shallow|deep|mixed|unknown",
  "focus": "简要描述主焦点或 unknown",
  "focus_shift": "焦点是否转移：none|within_shot|unknown，并简述变化",
  "composition": {"subject_position": "left|center|right|unknown", "visual_balance": "symmetric|asymmetric|unknown", "guiding_line": "描述可见的视觉引导线（道路、视线、光线、线条等）或 unknown"},
  "lighting": {"quality": "hard|soft|mixed|unknown", "direction": "front|side|back|top|unknown", "contrast": "low|medium|high|unknown", "brightness_distribution": "明亮/暗部占比与位置", "highlight": "高光位置与范围或 unknown", "shadow": "阴影位置与范围或 unknown", "midtones": "中间调分布或 unknown", "dynamic_change": "镜头内光线是否变化，如何变化，或 unknown"},
  "color": {"dominant_tone": "warm|cool|neutral|unknown", "warm_cool_relation": "描述冷暖关系或 unknown", "visual_color_temperature": "仅根据画面视觉感受估计：warm|neutral|cool|unknown，禁止推测灯具实际色温", "visual_color_temperature_basis": "给出画面依据（如天空、肤色、光源颜色）"},
  "motion": {"subject_motion": "none|low|medium|high|unknown", "camera_motion_intensity": "none|low|medium|high|unknown", "background_motion": "none|low|medium|high|unknown", "motion_trend": "运动强度变化趋势：increasing|decreasing|stable|unknown"},
  "objects": {"props": ["重要道具"], "visual_elements": ["重要视觉元素"], "spatial_relations": ["重要空间关系，如前后景、内外、上下位"]},
  "characters_detail": [{"description": "人物描述", "position": "画面中的位置", "expression": "表情或 unknown", "state": "状态或变化"}],
  "characters": ["可见人物编号或描述"],
  "actions": ["可见动作"],
  "emotion": {"category": ["紧张|恐惧|悲伤|愤怒|喜悦|平静|悬疑|压迫|荒诞|温情|不确定"], "tension": 0-5},
  "confidence": 0.0-1.0
}
只输出 JSON。"""


def _read_frames(
    video_path: str, start: float, end: float, count: int,
    max_edge: int = 960, jpeg_quality: int = 80,
) -> List[bytes]:
    import cv2

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        cap.release()
        raise ModelError(f"cannot open video for visual analysis: {video_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    frames: List[bytes] = []
    for t in [start + (end - start) * i / max(1, count - 1) for i in range(count)]:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
        ok, frame = cap.read()
        if ok:
            height, width = frame.shape[:2]
            scale = min(1.0, max_edge / max(height, width))
            if scale < 1.0:
                frame = cv2.resize(frame, (int(width * scale), int(height * scale)))
            success, buffer = cv2.imencode(
                ".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, jpeg_quality]
            )
            if success:
                frames.append(buffer.tobytes())
    cap.release()
    if not frames:
        raise ModelError(f"no decodable frames in shot [{start}, {end}]")
    return frames


def measure_shot_motion(video_path: str, start: float, end: float) -> Dict[str, Any]:
    """Deterministic low-level visual parsing measurement (no semantic model)."""
    import cv2

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        cap.release()
        raise ModelError(f"cannot open video for motion measurement: {video_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    samples = []
    for t in (start, end):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
        ok, frame = cap.read()
        if ok:
            samples.append(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
    cap.release()
    if len(samples) < 2:
        return {"value": "unknown", "confidence": None, "mean_magnitude": None}
    flow = cv2.calcOpticalFlowFarneback(samples[0], samples[1], None, 0.5, 3, 15, 3, 5, 1.2, 0)
    magnitude = float(cv2.mean(flow[..., 0] ** 2 + flow[..., 1] ** 2)[0])
    value = "static" if magnitude < 10 else ("slow_motion" if magnitude < 100 else "fast_motion")
    return {"value": value, "confidence": 0.3, "mean_magnitude": round(magnitude, 3)}


def analyze_shot_visual(
    video_path: str, start: float, end: float, provider: ModelProvider | None = None,
    config: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    """Analyze one shot. Returns a result dict with explicit status and errors."""
    cfg = config or CONFIG
    provider = provider or get_provider(cfg)
    result: Dict[str, Any] = {
        "source": provider.name,
        "status": "unavailable",
        "confidence": None,
        "error": None,
        "description": None,
    }
    try:
        resolution = cfg.get("analysis", {}).get("analysis_resolution", {})
        count = int(
            resolution.get("sample_frames")
            or cfg.get("model", {}).get("sample_frames", 3)
        )
        frames = _read_frames(
            video_path, start, end, max(2, count),
            max_edge=int(resolution.get("max_edge", 960)),
            jpeg_quality=int(resolution.get("jpeg_quality", 80)),
        )
        parsed = provider.analyze_video(frames, VISUAL_PROMPT)
        confidence = parsed.get("confidence")
        result.update(
            {
                "status": "estimated" if confidence is not None else "unverified",
                "confidence": float(confidence) if isinstance(confidence, (int, float)) else None,
                "description": parsed.get("description"),
                "shot_size": parsed.get("shot_size", "unknown"),
                "camera_angle": parsed.get("camera_angle", "unknown"),
                "camera_motion": parsed.get("camera_motion", "unknown"),
                "depth_of_field": parsed.get("depth_of_field", "unknown"),
                "focus": parsed.get("focus", "unknown"),
                "composition": parsed.get("composition"),
                "lighting": parsed.get("lighting"),
                "color": parsed.get("color"),
                "motion": parsed.get("motion"),
                "objects": parsed.get("objects"),
                "focus_shift": parsed.get("focus_shift"),
                "characters_detail": parsed.get("characters_detail", []),
                "characters": parsed.get("characters", []),
                "actions": parsed.get("actions", []),
                "emotion": parsed.get("emotion"),
            }
        )
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"

    # The optical-flow measurement is independent of the vision model.
    try:
        result["motion_measurement"] = measure_shot_motion(video_path, start, end)
    except Exception as exc:
        result["motion_measurement"] = {"value": "unknown", "confidence": None, "error": str(exc)}
    return result
