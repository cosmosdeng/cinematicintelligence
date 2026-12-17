import json
import subprocess
from pathlib import Path
from app.config import default_ffprobe_path

from app.domain.media import ProbeResult

def _timeout_s() -> int:
    from app.config import get_settings

    return get_settings().ffprobe_timeout_s


def _parse_frame_rate(value: str | None) -> tuple[int, int] | None:
    """解析 ffprobe 帧率字符串（如 '24000/1001'、'25/1'）。无效则返回 None。"""
    if not value or "/" not in value:
        return None
    num_s, den_s = value.split("/", 1)
    try:
        num, den = int(num_s), int(den_s)
    except ValueError:
        return None
    if num <= 0 or den <= 0:
        return None
    return num, den


class FFprobeAdapter:
    """FFprobe 封装（PRD FR-010）。实现 MediaProbePort。"""

    def __init__(self, ffprobe_path: str = default_ffprobe_path()):
        self._ffprobe_path = ffprobe_path

    def probe(self, path: Path) -> ProbeResult:
        cmd = [
            self._ffprobe_path,
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=_timeout_s(),
                check=False,
            )
        except FileNotFoundError as exc:
            raise ValueError(f"找不到 ffprobe: {self._ffprobe_path}") from exc
        except subprocess.TimeoutExpired as exc:
            raise ValueError(f"ffprobe 超时（>{_timeout_s()}s）: {path}") from exc

        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()
            raise ValueError(
                f"ffprobe 退出码 {proc.returncode} for {path}: {detail[:500]}"
            )

        try:
            payload = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            raise ValueError(f"ffprobe 输出不是合法 JSON: {path}") from exc

        return self._to_result(path, payload)

    def _to_result(self, path: Path, payload: dict) -> ProbeResult:
        streams = payload.get("streams") or []
        fmt = payload.get("format") or {}

        duration_us = None
        raw_duration = fmt.get("duration")
        if raw_duration is not None:
            try:
                duration_us = int(round(float(raw_duration) * 1_000_000))
            except (TypeError, ValueError):
                duration_us = None

        video = next((s for s in streams if s.get("codec_type") == "video"), None)
        audio = next((s for s in streams if s.get("codec_type") == "audio"), None)

        frame_rate = None
        if video is not None:
            frame_rate = _parse_frame_rate(video.get("avg_frame_rate"))
            if frame_rate is None:
                frame_rate = _parse_frame_rate(video.get("r_frame_rate"))

        return ProbeResult(
            duration_us=duration_us,
            width=video.get("width") if video else None,
            height=video.get("height") if video else None,
            video_codec=video.get("codec_name") if video else None,
            audio_codec=audio.get("codec_name") if audio else None,
            frame_rate_num=frame_rate[0] if frame_rate else None,
            frame_rate_den=frame_rate[1] if frame_rate else None,
            has_video=video is not None,
            has_audio=audio is not None,
            raw=payload,
        )
