"""Audio classification using shared ffmpeg extraction and librosa features."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any, Dict

from app.ffmpeg_utils import extract_audio_segment

EMPTY_AUDIO = {"dialogue": [], "music": [], "sound_effects": [], "ambience": []}


def classify_audio_segment(wav_path: Path, start: float, end: float) -> Dict[str, Any]:
    try:
        import librosa
    except ImportError as exc:
        return {
            **EMPTY_AUDIO,
            "status": "unavailable",
            "error": f"librosa not installed: {exc}",
        }
    try:
        y, sr = librosa.load(str(wav_path), sr=16000, mono=True)
        if len(y) == 0:
            return {**EMPTY_AUDIO, "status": "unavailable", "error": "empty audio segment"}
        rms = float(librosa.feature.rms(y=y)[0].mean())
        zcr = float(librosa.feature.zero_crossing_rate(y)[0].mean())
        centroid = float(librosa.feature.spectral_centroid(y=y, sr=sr)[0].mean())
        metrics = {"rms": round(rms, 5), "zcr": round(zcr, 5), "spectral_centroid": round(centroid, 2)}
        events: Dict[str, list] = {key: [] for key in EMPTY_AUDIO}

        if rms < 0.01:
            events["ambience"].append(
                {"type": "silence", "start": start, "end": end, "confidence": 0.9, "metrics": metrics}
            )
        else:
            if 0.02 < rms < 0.2 and zcr > 0.05:
                events["dialogue"].append({"start": start, "end": end, "confidence": 0.6, "metrics": metrics})
            if centroid > 2000 and rms > 0.03:
                events["music"].append({"start": start, "end": end, "confidence": 0.5, "metrics": metrics})
            if zcr > 0.1 and rms > 0.05:
                events["sound_effects"].append({"start": start, "end": end, "confidence": 0.5, "metrics": metrics})
            if rms < 0.04:
                events["ambience"].append({"start": start, "end": end, "confidence": 0.5, "metrics": metrics})
        return {**events, "status": "estimated", "confidence": 0.5, "source": "librosa_heuristic", "error": None}
    except Exception as exc:
        return {**EMPTY_AUDIO, "status": "failed", "error": f"{type(exc).__name__}: {exc}"}


def analyze_shot_audio(video_path: str, start: float, end: float) -> Dict[str, Any]:
    try:
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "segment.wav"
            extract_audio_segment(video_path, start, end, wav)
            return classify_audio_segment(wav, start, end)
    except Exception as exc:
        return {**EMPTY_AUDIO, "status": "failed", "error": f"{type(exc).__name__}: {exc}"}
