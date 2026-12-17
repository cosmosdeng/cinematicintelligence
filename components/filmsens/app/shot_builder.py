"""Build versioned Shot objects from detection results and analyses."""

from __future__ import annotations

from typing import Any, Dict, List

from app.audio_analysis import analyze_shot_audio
from app.config import CONFIG
from app.models import get_provider
from app.shot_schema import (
    CharacterDetail,
    Color,
    EmotionalState,
    Evidence,
    FieldAnnotation,
    FieldStatus,
    Lighting,
    Motion,
    Narrative,
    SceneObjects,
    Shot,
    Timecode,
    Visual,
    VisualComposition,
)
from app.transcription import transcribe_shot
from app.visual_analysis import analyze_shot_visual


def _field_status(status: str) -> FieldStatus:
    return {
        "estimated": FieldStatus.ESTIMATED,
        "unverified": FieldStatus.UNCERTAIN,
        "unavailable": FieldStatus.UNAVAILABLE,
        "failed": FieldStatus.UNAVAILABLE,
    }.get(status, FieldStatus.UNKNOWN)


def _model_validate(model, value):
    if isinstance(value, dict):
        return model.model_validate(value)
    return None


def build_shots_from_detection(
    detections: List[Dict[str, Any]], project_id: str, video_path: str,
    config: Dict[str, Any] | None = None,
) -> List[Dict[str, Any]]:
    cfg = config or CONFIG
    provider = get_provider(cfg)
    analysis_cfg = cfg.get("analysis", {})
    enable_transcription = bool(analysis_cfg.get("transcription_enabled", False))
    trans_cfg = analysis_cfg.get("transcription", {}) or {}
    trans_model = str(trans_cfg.get("model", "base"))
    trans_language = trans_cfg.get("language") or None
    trans_task = str(trans_cfg.get("task", "transcribe"))
    shots: List[Dict[str, Any]] = []

    for detection in detections:
        start, end = detection["start"], detection["end"]
        visual_result = analyze_shot_visual(video_path, start, end, provider, cfg)
        audio_result = analyze_shot_audio(video_path, start, end)
        transcription_result = (
            transcribe_shot(
                video_path, start, end,
                model_name=trans_model,
                language=trans_language,
                task=trans_task,
            )
            if enable_transcription
            else {
                "text": "", "language": None, "segments": [],
                "status": "disabled", "source": "disabled", "error": None,
            }
        )
        transcript_segments = transcription_result.get("segments") or []
        if transcript_segments and transcription_result.get("status") == "estimated":
            dialogue = [
                {
                    "text": segment.get("text", ""),
                    "start": segment.get("start"),
                    "end": segment.get("end"),
                    "confidence": segment.get("confidence"),
                    "source": transcription_result.get("source"),
                }
                for segment in transcript_segments
            ]
        else:
            dialogue = list(audio_result.get("dialogue", []))

        mid = round((start + end) / 2, 3)
        visual_evidence = [Evidence(type="video_frame", timestamp=mid, description="代表帧")]
        audio_evidence = [Evidence(type="audio_segment", timestamp=start, description="镜头音频区间")]
        evidence = visual_evidence + audio_evidence
        if transcript_segments:
            evidence.append(Evidence(type="transcription", timestamp=mid, description="Whisper 对白转写"))

        visual = Visual(
            description=visual_result.get("description"),
            shot_size=visual_result.get("shot_size", "unknown"),
            camera_angle=visual_result.get("camera_angle", "unknown"),
            camera_motion=visual_result.get("camera_motion", "unknown"),
            depth_of_field=visual_result.get("depth_of_field", "unknown"),
            focus=visual_result.get("focus", "unknown"),
            focus_shift=visual_result.get("focus_shift"),
            composition=_model_validate(VisualComposition, visual_result.get("composition")),
            lighting=_model_validate(Lighting, visual_result.get("lighting")),
            color=_model_validate(Color, visual_result.get("color")),
            motion=_model_validate(Motion, visual_result.get("motion")),
            objects=_model_validate(SceneObjects, visual_result.get("objects")),
        )
        emotion = visual_result.get("emotion") or {}
        narrative = Narrative(
            characters=[str(c) for c in visual_result.get("characters", []) if c],
            character_details=[
                CharacterDetail.model_validate(item)
                for item in visual_result.get("characters_detail", [])
                if isinstance(item, dict)
            ],
            actions=[str(a) for a in visual_result.get("actions", []) if a],
            emotional_state=EmotionalState(
                category=[str(c) for c in emotion.get("category", [])],
                tension=emotion.get("tension") if isinstance(emotion.get("tension"), int) else None,
            ),
        )
        shot = Shot(
            project_id=project_id,
            shot_id=detection["shot_id"],
            timecode=Timecode(
                start=start,
                end=end,
                duration=detection["duration"],
                start_frame=detection.get("start_frame"),
                end_frame=detection.get("end_frame"),
                start_tc=detection.get("start_tc"),
                end_tc=detection.get("end_tc"),
                fps=detection.get("fps"),
            ),
            visual=visual,
            audio={
                "dialogue": dialogue,
                "music": list(audio_result.get("music", [])),
                "sound_effects": list(audio_result.get("sound_effects", [])),
                "ambience": list(audio_result.get("ambience", [])),
            },
            narrative=narrative,
            evidence=evidence,
            transcription=transcription_result,
            detector_source=detection.get("source", "frame_diff"),
            detection_verification=detection.get("verification", {}),
        )

        v_status = _field_status(visual_result["status"])
        v_source = str(visual_result["source"])
        v_confidence = visual_result.get("confidence")
        for field in ("description", "shot_size", "camera_angle", "camera_motion", "depth_of_field", "focus"):
            shot.annotations[field] = FieldAnnotation.make(
                getattr(visual, field), v_source, v_status, v_confidence, visual_evidence
            )
        measurement = visual_result.get("motion_measurement", {})
        shot.annotations["camera_motion_measurement"] = FieldAnnotation.make(
            measurement.get("value", "unknown"),
            "heuristic_cv2_optical_flow",
            FieldStatus.ESTIMATED if measurement.get("confidence") else FieldStatus.UNKNOWN,
            measurement.get("confidence"),
        )
        a_status = _field_status(audio_result.get("status", "failed"))
        a_source = str(audio_result.get("source", "librosa_heuristic"))
        dialog_status = _field_status(transcription_result.get("status", "disabled")) if transcript_segments else a_status
        dialog_source = str(transcription_result.get("source", "disabled")) if transcript_segments else a_source
        for field in ("dialogue", "music", "sound_effects", "ambience"):
            shot.annotations[field] = FieldAnnotation.make(
                getattr(shot.audio, field),
                dialog_source if field == "dialogue" else a_source,
                dialog_status if field == "dialogue" else a_status,
                audio_result.get("confidence"),
                evidence if field == "dialogue" else audio_evidence,
            )
        shot.annotations["transcription"] = FieldAnnotation.make(
            transcription_result.get("text", ""),
            str(transcription_result.get("source", "disabled")),
            _field_status(transcription_result.get("status", "disabled")),
        )

        errors: List[str] = []
        if visual_result.get("error"):
            errors.append(f"visual: {visual_result['error']}")
        if audio_result.get("error"):
            errors.append(f"audio: {audio_result['error']}")
        if transcription_result.get("error"):
            errors.append(f"transcription: {transcription_result['error']}")
        shot.analysis_errors = errors
        shot.analysis_status = (
            "completed" if not errors else ("partial" if visual_result.get("description") else "failed")
        )
        shots.append(shot.model_dump(mode="json"))
    return shots
