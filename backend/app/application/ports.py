from pathlib import Path
from typing import Protocol
from uuid import UUID

from app.domain.media import MediaAsset, ProbeResult
from app.domain.modeling import (
    AudioAnalysisConfig,
    AudioAnalysisResult,
    ImageAnalysisConfig,
    ImageAnalysisResult,
    VideoAnalysisConfig,
    VideoAnalysisResult,
)
from app.domain.projects import Project
from app.domain.timeline import AnalysisRun, Frame, Scene, Shot, ShotBoundary


class MediaProbePort(Protocol):
    def probe(self, path: Path) -> ProbeResult:
        """探测媒体文件并返回结构化元数据。失败时抛出 ValueError。"""
        ...


class ProjectRepository(Protocol):
    def add(self, project: Project) -> Project: ...

    def get(self, project_id: UUID) -> Project | None: ...

    def list(self) -> list[Project]: ...


class MediaRepository(Protocol):
    def add(self, media: MediaAsset) -> MediaAsset: ...

    def get(self, media_id: UUID) -> MediaAsset | None: ...

    def save(self, media: MediaAsset) -> MediaAsset: ...


class AnalysisRunRepository(Protocol):
    def add(self, run: AnalysisRun) -> AnalysisRun: ...

    def get(self, run_id: UUID) -> AnalysisRun | None: ...

    def save(self, run: AnalysisRun) -> AnalysisRun: ...


class TimelineRepository(Protocol):
    def add_scenes(self, scenes: list[Scene]) -> list[Scene]: ...

    def add_shots(self, shots: list[Shot]) -> list[Shot]: ...

    def add_frames(self, frames: list[Frame]) -> list[Frame]: ...

    def list_scenes(self, run_id: UUID) -> list[Scene]: ...

    def list_shots(self, run_id: UUID) -> list[Shot]: ...

    def list_shots_of_scene(self, scene_id: UUID) -> list[Shot]: ...

    def get_scene(self, scene_id: UUID) -> Scene | None: ...

    def get_shot(self, shot_id: UUID) -> Shot | None: ...

    def save_shot(self, shot: Shot) -> Shot: ...


class SceneDetectionPort(Protocol):
    def detect_boundaries(self, path: Path, threshold: float) -> list[ShotBoundary]:
        """检测镜头边界候选（PRD FR-013）。返回按时间升序的边界列表。"""
        ...


class FrameExtractionPort(Protocol):
    def extract_frame(
        self, path: Path, timestamp_us: int, out_path: Path
    ) -> tuple[int, int]:
        """在 timestamp_us 处抽一帧保存到 out_path，返回 (width, height)。"""
        ...


class VideoUnderstandingPort(Protocol):
    """视频/图片理解模型的统一接口（PRD Phase 3）。

    同步约定：调用方须在后台线程执行，不得在 API 请求线程中调用。
    模型加载由实现层复用（不得每次调用重新加载）。
    失败抛 ModelExecutionError，不得返回空结果。
    """

    def analyze_video(
        self,
        media_uri: str,
        prompt: str,
        config: VideoAnalysisConfig,
    ) -> VideoAnalysisResult: ...

    def analyze_images(
        self,
        image_uris: list[str],
        prompt: str,
        config: ImageAnalysisConfig,
    ) -> ImageAnalysisResult: ...

    def analyze_audio(
        self,
        audio_uri: str,
        prompt: str,
        config: AudioAnalysisConfig,
    ) -> AudioAnalysisResult: ...
