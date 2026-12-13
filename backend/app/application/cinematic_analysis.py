"""模型类影视分析服务（PRD Phase 6）。

能力：静态镜头档案（构图/景别/视角/色彩印象/可观察情绪）、
时序运动（摄影机运动/主体运动）、声音事件。
证据规则：只描述输入可见/可听内容；情绪推断必须显式标记不确定。
"""

import json
import re
from typing import Any

from pydantic import ValidationError

from app.application.ports import VideoUnderstandingPort
from app.domain.cinematic import (
    AudioEvent,
    CameraAngle,
    CameraMovement,
    CompositionAnalysis,
    MovementSegment,
    ShotProfile,
    ShotSize,
)
from app.domain.modeling import (
    AudioAnalysisConfig,
    ImageAnalysisConfig,
    ModelExecutionError,
    VideoAnalysisConfig,
)

_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)

SHOT_PROFILE_PROMPT = """Analyze this single film frame for cinematography. Describe ONLY what is visible.
Respond with a single JSON object only:
{
  "shot_size": "extreme_wide|wide|medium|close_up|extreme_close_up|unknown",
  "camera_angle": "eye_level|high|low|dutch|overhead|unknown",
  "composition": {"subject_position": "...", "visual_organization": "...", "notes": ""},
  "visible_action": "what the subject(s) are visibly doing",
  "observable_cues": ["visible facts: gaze, posture, hands, props, lighting direction"],
  "emotion_observable": "visible expression/posture in neutral terms, or null",
  "emotion_inferred": "possible feeling, phrased as an uncertain interpretation, or null",
  "color_impression": "dominant colors, warm/cool, contrast in words",
  "setting": "location/setting label",
  "confidence": 0.0
}
Rules:
- Distinguish observable facts from interpretation: emotion_observable is visible
  behaviour only; emotion_inferred must carry uncertainty wording (e.g. "appears to",
  "possibly").
- Use "unknown" for enum values you cannot determine from this single frame.
- Do not infer speech content, identity, or plot."""

MOVEMENT_PROMPT = """This video has NO audio. Analyze CAMERA movement and SUBJECT movement over time.
Respond with a single JSON object only:
{
  "segments": [
    {"start_s": 0.0, "end_s": 5.0,
     "camera_movement": "static|pan|tilt|dolly|handheld|zoom|aerial_drift|unknown",
     "camera_movement_note": "evidence for the movement type",
     "subject_movement": "what moves in frame (e.g. vehicle drives along road)",
     "confidence": 0.0}
  ]
}
Cover the whole duration with contiguous segments. Base every claim on visible
motion cues. Use "unknown" when movement type cannot be determined."""

AUDIO_EVENTS_PROMPT = """This is audio-only input. List all sound events in chronological order.
Respond with a single JSON object only:
{
  "events": [
    {"start_s": 0.0, "end_s": 5.0,
     "category": "speech|music|ambient|noise|silence",
     "description": "brief description"}
  ]
}
Include speech blocks and non-speech sounds. Times in seconds, approximate is fine."""


def _extract_json(text: str) -> dict[str, Any]:
    m = _JSON_RE.search(text)
    if not m:
        raise ModelExecutionError(f"输出中找不到 JSON: {text[:200]}")
    return json.loads(m.group(0))


def parse_shot_profile(text: str) -> ShotProfile:
    data = _extract_json(text)
    try:
        comp = data.get("composition")
        return ShotProfile(
            shot_size=ShotSize(data.get("shot_size", "unknown")),
            camera_angle=CameraAngle(data.get("camera_angle", "unknown")),
            composition=CompositionAnalysis(**comp) if isinstance(comp, dict) else None,
            visible_action=str(data.get("visible_action", "")),
            observable_cues=[str(c) for c in data.get("observable_cues") or []],
            emotion_observable=data.get("emotion_observable"),
            emotion_inferred=data.get("emotion_inferred"),
            color_impression=str(data.get("color_impression", "")),
            setting=str(data.get("setting", "")),
            confidence=data.get("confidence"),
        )
    except (ValidationError, ValueError, TypeError) as exc:
        raise ModelExecutionError(f"ShotProfile 解析失败: {exc}") from exc


def parse_movement_segments(text: str) -> list[MovementSegment]:
    data = _extract_json(text)
    segments = []
    for seg in data.get("segments") or []:
        try:
            segments.append(MovementSegment(
                start_s=float(seg["start_s"]),
                end_s=float(seg["end_s"]),
                camera_movement=CameraMovement(seg.get("camera_movement", "unknown")),
                camera_movement_note=str(seg.get("camera_movement_note", "")),
                subject_movement=str(seg.get("subject_movement", "")),
                confidence=seg.get("confidence"),
            ))
        except (KeyError, ValueError, TypeError) as exc:
            raise ModelExecutionError(f"MovementSegment 解析失败: {exc}") from exc
    segments.sort(key=lambda s: s.start_s)
    return segments


def parse_audio_events(text: str) -> list[AudioEvent]:
    data = _extract_json(text)
    events = []
    for ev in data.get("events") or []:
        try:
            events.append(AudioEvent(
                start_s=float(ev["start_s"]),
                end_s=float(ev["end_s"]),
                category=str(ev.get("category", "unknown")),
                description=str(ev.get("description", "")),
            ))
        except (KeyError, ValueError, TypeError) as exc:
            raise ModelExecutionError(f"AudioEvent 解析失败: {exc}") from exc
    events.sort(key=lambda e: e.start_s)
    return events


class CinematicModelServices:
    """基于 VideoUnderstandingPort 的影视分析能力。"""

    def __init__(self, port: VideoUnderstandingPort):
        self._port = port

    def analyze_shot_profile(
        self, frame_uri: str, config: ImageAnalysisConfig | None = None
    ) -> ShotProfile:
        result = self._port.analyze_images(
            [frame_uri], SHOT_PROFILE_PROMPT,
            config or ImageAnalysisConfig(max_new_tokens=640),
        )
        return parse_shot_profile(result.raw_text)

    def analyze_movement(
        self, video_uri: str, config: VideoAnalysisConfig | None = None
    ) -> list[MovementSegment]:
        cfg = config or VideoAnalysisConfig(include_audio=False, max_new_tokens=1024)
        cfg.include_audio = False
        result = self._port.analyze_video(video_uri, MOVEMENT_PROMPT, cfg)
        return parse_movement_segments(result.raw_text)

    def analyze_audio_events(
        self, audio_uri: str, config: AudioAnalysisConfig | None = None
    ) -> list[AudioEvent]:
        result = self._port.analyze_audio(
            audio_uri, AUDIO_EVENTS_PROMPT,
            config or AudioAnalysisConfig(max_new_tokens=768),
        )
        return parse_audio_events(result.raw_text)
