import subprocess
from pathlib import Path
from app.config import default_ffmpeg_path, default_ffprobe_path

def _timeout_s() -> int:
    from app.config import get_settings

    return get_settings().frame_extract_timeout_s


class FFmpegFrameExtractor:
    """FFmpeg 抽帧服务（PRD FR-011：按时间点 / FPS 抽帧）。实现 FrameExtractionPort。"""

    def __init__(
        self,
        ffmpeg_path: str = default_ffmpeg_path(),
        ffprobe_path: str = default_ffprobe_path(),
    ):
        self._ffmpeg_path = ffmpeg_path
        self._ffprobe_path = ffprobe_path

    def extract_frame(
        self, path: Path, timestamp_us: int, out_path: Path
    ) -> tuple[int, int]:
        """在 timestamp_us 处抽一帧，返回图片 (width, height)。"""
        out_path.parent.mkdir(parents=True, exist_ok=True)
        sec = timestamp_us / 1_000_000
        cmd = [
            self._ffmpeg_path,
            "-hide_banner",
            "-loglevel", "error",
            "-ss", f"{sec:.6f}",
            "-i", str(path),
            "-frames:v", "1",
            "-q:v", "2",
            "-y", str(out_path),
        ]
        self._run(cmd, path)
        if not out_path.exists() or out_path.stat().st_size == 0:
            raise ValueError(f"抽帧失败，未生成输出: {path} @ {timestamp_us}us")
        return self._image_size(out_path)

    def extract_frames_by_fps(
        self, path: Path, fps: float, out_dir: Path, pattern: str = "frame_%05d.jpg"
    ) -> list[Path]:
        """按固定 FPS 抽帧（PRD FR-011）。返回生成文件路径列表（按时间升序）。"""
        if fps <= 0:
            raise ValueError(f"fps 必须为正数: {fps}")
        out_dir.mkdir(parents=True, exist_ok=True)
        cmd = [
            self._ffmpeg_path,
            "-hide_banner",
            "-loglevel", "error",
            "-i", str(path),
            "-vf", f"fps={fps}",
            "-q:v", "2",
            "-y", str(out_dir / pattern),
        ]
        self._run(cmd, path)
        frames = sorted(out_dir.glob(pattern.replace("%05d", "*")))
        if not frames:
            raise ValueError(f"按 fps={fps} 抽帧未生成输出: {path}")
        return frames

    def _run(self, cmd: list[str], src: Path) -> None:
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=_timeout_s()
            )
        except FileNotFoundError as exc:
            raise ValueError(f"找不到 ffmpeg: {self._ffmpeg_path}") from exc
        except subprocess.TimeoutExpired as exc:
            raise ValueError(f"ffmpeg 超时（>{_timeout_s()}s）: {src}") from exc
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()
            raise ValueError(
                f"ffmpeg 退出码 {proc.returncode} for {src}: {detail[:500]}"
            )

    def _image_size(self, image: Path) -> tuple[int, int]:
        cmd = [
            self._ffprobe_path,
            "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height",
            "-of", "csv=p=0",
            str(image),
        ]
        proc = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=30
        )
        if proc.returncode != 0:
            raise ValueError(f"无法读取图片尺寸: {image}")
        w_str, _, h_str = proc.stdout.strip().partition(",")
        return int(w_str), int(h_str)
