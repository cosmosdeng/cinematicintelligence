"""Whisper transcription with cached model instances and shot-time offsets."""

from __future__ import annotations

import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict

from app.ffmpeg_utils import extract_audio_segment


@lru_cache(maxsize=4)
def _load_model(model_name: str):
    try:
        import whisper
    except ImportError as exc:
        raise RuntimeError(f"openai-whisper is not installed: {exc}") from exc
    return whisper.load_model(model_name)


def transcribe_shot(
    video_path: str,
    start: float,
    end: float,
    model_name: str = "base",
    language: str | None = None,
    task: str = "transcribe",
) -> Dict[str, Any]:
    """Transcribe one shot. Segment timestamps are absolute video seconds.

    Whisper returns timestamps relative to the extracted clip; adding the shot
    start makes them directly usable as evidence/time-coded dialogue.
    """
    source = f"whisper_{model_name}"
    try:
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "segment.wav"
            extract_audio_segment(video_path, start, end, wav)
            kwargs: Dict[str, Any] = {"task": task, "verbose": False}
            if language:
                kwargs["language"] = language
            result = _load_model(model_name).transcribe(str(wav), **kwargs)
            text = str(result.get("text", "")).strip()
            segments: list[Dict[str, Any]] = []
            for segment in result.get("segments", []) or []:
                segment_text = str(segment.get("text", "")).strip()
                if not segment_text:
                    continue
                no_speech_prob = segment.get("no_speech_prob")
                confidence = (
                    round(1.0 - float(no_speech_prob), 4)
                    if no_speech_prob is not None
                    else None
                )
                segments.append(
                    {
                        "text": segment_text,
                        "start": round(float(segment.get("start", 0.0)) + start, 3),
                        "end": round(float(segment.get("end", 0.0)) + start, 3),
                        "confidence": confidence,
                        "avg_logprob": segment.get("avg_logprob"),
                    }
                )
            return {
                "text": text,
                "language": result.get("language"),
                "segments": segments,
                "source": source,
                "model": model_name,
                "status": "estimated",
                "error": None,
            }
    except Exception as exc:
        return {
            "text": "",
            "language": None,
            "segments": [],
            "source": source,
            "model": model_name,
            "status": "unavailable",
            "error": f"{type(exc).__name__}: {exc}",
        }
