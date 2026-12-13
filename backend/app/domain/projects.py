from datetime import datetime, timezone
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class ProjectStatus(StrEnum):
    active = "active"
    archived = "archived"


class Project(BaseModel):
    """分析项目。字段依据 PRD §8.3。"""

    id: UUID = Field(default_factory=uuid4)
    name: str
    description: str | None = None
    status: ProjectStatus = ProjectStatus.active
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
