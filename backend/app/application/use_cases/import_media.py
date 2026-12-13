import hashlib
from pathlib import Path
from uuid import UUID

from app.application.errors import InvalidMediaError, NotFoundError
from app.application.ports import MediaRepository, ProjectRepository
from app.domain.media import MediaAsset, MediaImportRequest

_CHUNK_SIZE = 1024 * 1024


def _checksum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def import_media(
    project_repo: ProjectRepository,
    media_repo: MediaRepository,
    project_id: UUID,
    data: MediaImportRequest,
) -> MediaAsset:
    """导入本地媒体文件：校验、登记源路径/大小/校验和（PRD FR-002/FR-004）。"""
    if project_repo.get(project_id) is None:
        raise NotFoundError("Project", str(project_id))

    path = Path(data.source_uri).expanduser()
    if not path.exists():
        raise InvalidMediaError(f"文件不存在: {path}")
    if not path.is_file():
        raise InvalidMediaError(f"不是普通文件: {path}")
    try:
        stat = path.stat()
    except OSError as exc:
        raise InvalidMediaError(f"无法读取文件: {exc}") from exc
    if stat.st_size == 0:
        raise InvalidMediaError(f"文件为空: {path}")

    media = MediaAsset(
        project_id=project_id,
        source_uri=str(path.resolve()),
        filename=path.name,
        file_size=stat.st_size,
        checksum=_checksum(path),
    )
    return media_repo.add(media)
