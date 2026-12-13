from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.application.use_cases.create_project import create_project
from app.application.use_cases.import_media import import_media
from app.domain.media import MediaAsset, MediaImportRequest
from app.domain.projects import Project, ProjectCreate
from app.infrastructure.database.base import get_db
from app.infrastructure.database.repositories import (
    SqlAlchemyMediaRepository,
    SqlAlchemyProjectRepository,
)

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=Project, status_code=status.HTTP_201_CREATED)
def post_projects(data: ProjectCreate, db: Session = Depends(get_db)) -> Project:
    return create_project(SqlAlchemyProjectRepository(db), data)


@router.get("", response_model=list[Project])
def get_projects(db: Session = Depends(get_db)) -> list[Project]:
    return SqlAlchemyProjectRepository(db).list()


@router.get("/{project_id}", response_model=Project)
def get_project(project_id: UUID, db: Session = Depends(get_db)) -> Project:
    project = SqlAlchemyProjectRepository(db).get(project_id)
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Project not found")
    return project


@router.post(
    "/{project_id}/media",
    response_model=MediaAsset,
    status_code=status.HTTP_201_CREATED,
)
def post_project_media(
    project_id: UUID,
    data: MediaImportRequest,
    db: Session = Depends(get_db),
) -> MediaAsset:
    return import_media(
        SqlAlchemyProjectRepository(db),
        SqlAlchemyMediaRepository(db),
        project_id,
        data,
    )

@router.get("/{project_id}/media", response_model=list)
def list_project_media(project_id: UUID, db: Session = Depends(get_db)):
    from app.infrastructure.database.repositories import SqlAlchemyMediaRepository as R

    if SqlAlchemyProjectRepository(db).get(project_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Project not found")
    return R(db).list_by_project(project_id)

