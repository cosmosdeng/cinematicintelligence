import re
import subprocess
from pathlib import Path
from app.config import default_ffmpeg_path

from app.domain.timeline import ShotBoundary

def _timeout_s() -> int:
    from app.config import get_settings

    return get_settings().scene_detect_timeout_s

_PTS_RE = re.compile(r"pts_time:([0-9.]+)")
_SCORE_RE = re.compile(r"lavfi\.scene_score=([0-9.]+)")


class FFmpegSceneDetector:
    """场景切换检测 Adapter（PRD FR-013），基于 FFmpeg scene filter。

    输出边界为新镜头首帧的时间戳。threshold 对应 scene score 阈值，
    分数越高于阈值越可能是硬切。实现 SceneDetectionPort。
    """

    def __init__(self, ffmpeg_path: str = default_ffmpeg_path()):
        self._ffmpeg_path = ffmpeg_path

    def detect_boundaries(self, path: Path, threshold: float = 0.3) -> list[ShotBoundary]:
        if not 0 < threshold < 1:
            raise ValueError(f"threshold 必须在 (0,1) 区间: {threshold}")
        cmd = [
            self._ffmpeg_path,
            "-hide_banner",
            "-i", str(path),
            "-filter:v", f"select='gt(scene,{threshold})',metadata=print:file=-",
            "-an",
            "-f", "null",
            "-",
        ]
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=_timeout_s()
            )
        except FileNotFoundError as exc:
            raise ValueError(f"找不到 ffmpeg: {self._ffmpeg_path}") from exc
        except subprocess.TimeoutExpired as exc:
            raise ValueError(f"场景检测超时（>{_timeout_s()}s）: {path}") from exc

        # metadata=print 走 stdout；ffmpeg 退出码在该用法下不可靠，以解析为准
        return self._parse(proc.stdout)

    def _parse(self, output: str) -> list[ShotBoundary]:
        boundaries: list[ShotBoundary] = []
        pending_ts: float | None = None
        for line in output.splitlines():
            m_ts = _PTS_RE.search(line)
            if m_ts:
                pending_ts = float(m_ts.group(1))
                continue
            m_score = _SCORE_RE.search(line)
            if m_score and pending_ts is not None:
                boundaries.append(
                    ShotBoundary(
                        timestamp_us=int(round(pending_ts * 1_000_000)),
                        score=float(m_score.group(1)),
                    )
                )
                pending_ts = None
        boundaries.sort(key=lambda b: b.timestamp_us)
        return boundaries
