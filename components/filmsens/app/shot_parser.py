"""FilmSens parsing layer: structure + visual/audio parsing, no semantic LLM.

The output is a parsed shot with timecode, keyframes, low-level audio features
and Whisper transcript. Semantic visual fields (description, shot size,
camera language, objects, emotion, narrative...) are explicitly delegated to
FilmMind; their absence must never make parsing fail.
"""

from __future__ import annotations

from typing import Any, Dict, List

from app.audio_analysis import analyze_shot_audio
from app.config import CONFIG
from app.shot_schema import (
    Evidence,
    FieldAnnotation,
    FieldStatus,
    Narrative,
    Shot,
    Timecode,
    Visual,
)
from app.transcription import transcribe_shot
from app.visual_analysis import measure_shot_motion


def _field_status(status: str) -> FieldStatus:
    return {
        "estimated": FieldStatus.ESTIMATED,
        "unverified": FieldStatus.UNCERTAIN,
        "unavailable": FieldStatus.UNAVAILABLE,
        "failed": FieldStatus.UNAVAILABLE,
    }.get(status, FieldStatus.UNKNOWN)


def normalize_parsed_shot(shot: Dict[str, Any]) -> Dict[str, Any]:
    """Annotate old all-in-one project records with parse status without redoing work.

    Older FilmSens projects marked visual semantic absence as analysis_status=failed.
    If structure + keyframes exist, that shot is still a completed parse. This is a
    read-time normalization; the next detect/save persists the new fields.
    """
    if not isinstance(shot, dict):
        return shot
    if not shot.get("parse_status"):
        tc = shot.get("timecode") or {}
        has_structure = tc.get("start_frame") is not None and tc.get("end_frame") is not None
        has_keyframes = bool(shot.get("keyframes"))
        tx = shot.get("transcription") if isinstance(shot.get("transcription"), dict) else {}
        tx_failed = tx.get("status") in ("unavailable", "failed") or any(
            str(err).startswith("transcription:") for err in shot.get("analysis_errors") or []
        )
        shot["parse_status"] = "completed" if has_structure and has_keyframes and not tx_failed else "partial"
    shot["semantic_status"] = "delegated_to_filmind"
    return shot


def build_parsed_shots(
    detections: List[Dict[str, Any]],
    project_id: str,
    video_path: str,
    config: Dict[str, Any] | None = None,
) -> List[Dict[str, Any]]:
    cfg = config or CONFIG
    analysis_cfg = cfg.get("analysis", {})
    enable_transcription = bool(analysis_cfg.get("transcription_enabled", False))
    trans_cfg = analysis_cfg.get("transcription", {}) or {}
    trans_model = str(trans_cfg.get("model", "base"))
    trans_language = trans_cfg.get("language") or None
    trans_task = str(trans_cfg.get("task", "transcribe"))
    shots: List[Dict[str, Any]] = []

    for detection in detections:
        start, end = detection["start"], detection["end"]
        # Visual layer parsing = low-level optical flow measurement only.
        try:
            motion_measurement = measure_shot_motion(video_path, start, end)
        except Exception as exc:
            motion_measurement = {"value": "unknown", "confidence": None, "error": str(exc)}

        # Auditory layer parsing = librosa acoustic features + Whisper transcript.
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
            evidence.append(
                Evidence(type="transcription", timestamp=mid, description="Whisper 对白转写")
            )

        # Semantic visual placeholders intentionally stay unknown until FilmMind runs.
        visual = Visual(
            description=None,
            shot_size="unknown",
            camera_angle="unknown",
            camera_motion="unknown",
            depth_of_field="unknown",
            focus=None,
            focus_shift=None,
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
            narrative=Narrative(),
            evidence=evidence,
            transcription=transcription_result,
            detector_source=detection.get("source", "frame_diff"),
            detection_verification=detection.get("verification", {}),
        )

        # Semantic fields explicitly delegated to FilmMind (not "missing" or "failed").
        for field in (
            "description", "shot_size", "camera_angle", "camera_motion",
            "depth_of_field", "focus", "focus_shift",
        ):
            shot.annotations[field] = FieldAnnotation.make(
                getattr(visual, field),
                "FilmMind", FieldStatus.DELEGATED, None, visual_evidence,
            )
        shot.annotations["camera_motion_measurement"] = FieldAnnotation.make(
            motion_measurement.get("value", "unknown"),
            "heuristic_cv2_optical_flow",
            FieldStatus.ESTIMATED if motion_measurement.get("confidence") else FieldStatus.UNKNOWN,
            motion_measurement.get("confidence"),
        )
        a_status = _field_status(audio_result.get("status", "failed"))
        a_source = str(audio_result.get("source", "librosa_heuristic"))
        dialog_from_transcript = bool(transcript_segments and transcription_result.get("status") == "estimated")
        dialog_status = _field_status(transcription_result.get("status", "disabled")) if dialog_from_transcript else a_status
        dialog_source = str(transcription_result.get("source", "disabled")) if dialog_from_transcript else a_source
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

        # Only parsing failures count; visual semantics belong to FilmMind.
        parsing_errors: List[str] = []
        if audio_result.get("error"):
            parsing_errors.append(f"audio: {audio_result['error']}")
        if transcription_result.get("error"):
            parsing_errors.append(f"transcription: {transcription_result['error']}")
        shot.analysis_errors = parsing_errors
        shot.analysis_status = "completed" if not parsing_errors else "partial"
        shot.parse_status = "completed" if not parsing_errors else "partial"
        shot.semantic_status = "delegated_to_filmind"
        shots.append(shot.model_dump(mode="json"))
    return shots
