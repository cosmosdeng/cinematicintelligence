from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.application.use_cases.probe_media import probe_media
from app.config import get_settings
from app.domain.media import MediaAsset
from app.infrastructure.database.base import get_db
from app.infrastructure.database.repositories import SqlAlchemyMediaRepository
from app.infrastructure.media.ffprobe_adapter import FFprobeAdapter

router = APIRouter(prefix="/media", tags=["media"])


@router.get("/{media_id}", response_model=MediaAsset)
def get_media(media_id: UUID, db: Session = Depends(get_db)) -> MediaAsset:
    media = SqlAlchemyMediaRepository(db).get(media_id)
    if media is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="MediaAsset not found")
    return media


@router.post("/{media_id}/probe", response_model=MediaAsset)
def post_media_probe(media_id: UUID, db: Session = Depends(get_db)) -> MediaAsset:
    adapter = FFprobeAdapter(get_settings().ffprobe_path)
    return probe_media(SqlAlchemyMediaRepository(db), adapter, media_id)
