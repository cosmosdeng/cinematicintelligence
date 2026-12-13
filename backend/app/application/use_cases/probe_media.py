from pathlib import Path
from uuid import UUID

from app.application.errors import InvalidMediaError, NotFoundError
from app.application.ports import MediaProbePort, MediaRepository
from app.domain.media import MediaAsset


def probe_media(
    media_repo: MediaRepository,
    probe_port: MediaProbePort,
    media_id: UUID,
) -> MediaAsset:
    """探测媒体元数据并落库（PRD FR-003/FR-010）。"""
    media = media_repo.get(media_id)
    if media is None:
        raise NotFoundError("MediaAsset", str(media_id))

    path = Path(media.source_uri)
    if not path.is_file():
        raise InvalidMediaError(f"源文件不可用: {path}")

    try:
        result = probe_port.probe(path)
    except ValueError as exc:
        raise InvalidMediaError(f"FFprobe 探测失败: {exc}") from exc

    if not result.has_video and not result.has_audio:
        raise InvalidMediaError(f"未探测到音视频流: {path}")

    media.duration_us = result.duration_us
    media.width = result.width
    media.height = result.height
    media.video_codec = result.video_codec
    media.audio_codec = result.audio_codec
    media.frame_rate_num = result.frame_rate_num
    media.frame_rate_den = result.frame_rate_den
    media.has_video = result.has_video
    media.has_audio = result.has_audio
    media.probe_json = result.raw
    return media_repo.save(media)
