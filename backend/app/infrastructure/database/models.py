from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import ARRAY, BigInteger, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.base import Base


class ProjectORM(Base):
    __tablename__ = "projects"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class MediaAssetORM(Base):
    __tablename__ = "media_assets"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("projects.id"), index=True
    )
    source_uri: Mapped[str] = mapped_column(Text)
    filename: Mapped[str] = mapped_column(String(512))
    file_size: Mapped[int] = mapped_column(BigInteger)
    checksum: Mapped[str] = mapped_column(String(64))
    duration_us: Mapped[int | None] = mapped_column(BigInteger)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    video_codec: Mapped[str | None] = mapped_column(String(64))
    audio_codec: Mapped[str | None] = mapped_column(String(64))
    frame_rate_num: Mapped[int | None] = mapped_column(Integer)
    frame_rate_den: Mapped[int | None] = mapped_column(Integer)
    has_video: Mapped[bool] = mapped_column(Boolean, default=False)
    has_audio: Mapped[bool] = mapped_column(Boolean, default=False)
    probe_json: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AnalysisRunORM(Base):
    __tablename__ = "analysis_runs"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    media_asset_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("media_assets.id"), index=True
    )
    status: Mapped[str] = mapped_column(String(32), default="queued")
    pipeline_version: Mapped[str] = mapped_column(String(64))
    model_manifest: Mapped[dict] = mapped_column(JSONB, default=dict)
    config_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_json: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class SceneORM(Base):
    __tablename__ = "scenes"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    analysis_run_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("analysis_runs.id"), index=True
    )
    index: Mapped[int] = mapped_column(Integer)
    start_us: Mapped[int] = mapped_column(BigInteger)
    end_us: Mapped[int] = mapped_column(BigInteger)
    boundary_confidence: Mapped[float | None] = mapped_column(Float)
    summary: Mapped[str | None] = mapped_column(Text)
    review_status: Mapped[str] = mapped_column(String(32), default="unreviewed")

    __table_args__ = (
        UniqueConstraint("analysis_run_id", "index", name="uq_scenes_run_index"),
    )


class ShotORM(Base):
    __tablename__ = "shots"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    scene_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("scenes.id"), index=True
    )
    analysis_run_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("analysis_runs.id"), index=True
    )
    index: Mapped[int] = mapped_column(Integer)
    start_us: Mapped[int] = mapped_column(BigInteger)
    end_us: Mapped[int] = mapped_column(BigInteger)
    duration_us: Mapped[int] = mapped_column(BigInteger)
    # 与 frames.id 构成循环引用，建表后以 ALTER 补约束
    representative_frame_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("frames.id", use_alter=True, name="fk_shots_rep_frame"), nullable=True
    )
    shot_type: Mapped[str | None] = mapped_column(String(64))
    camera_angle: Mapped[str | None] = mapped_column(String(64))
    camera_movement: Mapped[str | None] = mapped_column(String(64))
    composition_json: Mapped[dict | None] = mapped_column(JSONB)
    color_analysis_json: Mapped[dict | None] = mapped_column(JSONB)
    # FilmSens 导入的快照保留外部 shot_id 与 detector，便于回溯；原生检测保持 NULL。
    source_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_detector: Mapped[str | None] = mapped_column(String(128), nullable=True)
    review_status: Mapped[str] = mapped_column(String(32), default="unreviewed")

    __table_args__ = (
        UniqueConstraint("analysis_run_id", "index", name="uq_shots_run_index"),
    )


class FrameORM(Base):
    __tablename__ = "frames"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    shot_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("shots.id"), index=True)
    timestamp_us: Mapped[int] = mapped_column(BigInteger)
    image_uri: Mapped[str] = mapped_column(Text)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    extraction_config: Mapped[dict] = mapped_column(JSONB, default=dict)


class ModelExecutionORM(Base):
    __tablename__ = "model_executions"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    analysis_run_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("analysis_runs.id"), nullable=True, index=True
    )
    provider: Mapped[str] = mapped_column(String(64))
    model_id: Mapped[str] = mapped_column(String(256))
    model_revision: Mapped[str] = mapped_column(String(128))
    runtime: Mapped[str] = mapped_column(String(128))
    parameters_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    input_manifest: Mapped[dict] = mapped_column(JSONB, default=dict)
    cache_key: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    output_uri: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(32), default="queued")
    error_json: Mapped[dict | None] = mapped_column(JSONB)
    resource_json: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class EntityORM(Base):
    __tablename__ = "entities"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("projects.id"), index=True
    )
    entity_type: Mapped[str] = mapped_column(String(64), default="person")
    canonical_name: Mapped[str] = mapped_column(String(256))
    description: Mapped[str | None] = mapped_column(Text)
    attributes_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class EvidenceORM(Base):
    __tablename__ = "evidence"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    media_asset_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("media_assets.id"), index=True
    )
    evidence_type: Mapped[str] = mapped_column(String(32))
    start_us: Mapped[int | None] = mapped_column(BigInteger)
    end_us: Mapped[int | None] = mapped_column(BigInteger)
    frame_uri: Mapped[str | None] = mapped_column(Text)
    audio_uri: Mapped[str | None] = mapped_column(Text)
    text_excerpt: Mapped[str | None] = mapped_column(Text)
    source_description: Mapped[str | None] = mapped_column(Text)


class EntityOccurrenceORM(Base):
    __tablename__ = "entity_occurrences"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    entity_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("entities.id"), index=True
    )
    analysis_run_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("analysis_runs.id"), index=True
    )
    start_us: Mapped[int] = mapped_column(BigInteger)
    end_us: Mapped[int] = mapped_column(BigInteger)
    shot_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("shots.id"), nullable=True
    )
    confidence: Mapped[float | None] = mapped_column(Float)
    evidence_ids: Mapped[list] = mapped_column(ARRAY(PGUUID(as_uuid=True)), default=list)


class ObservationORM(Base):
    __tablename__ = "observations"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    analysis_run_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("analysis_runs.id"), index=True
    )
    target_type: Mapped[str] = mapped_column(String(32))
    target_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True))
    category: Mapped[str] = mapped_column(String(64))
    content: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float | None] = mapped_column(Float)
    evidence_ids: Mapped[list] = mapped_column(ARRAY(PGUUID(as_uuid=True)), default=list)
    model_execution_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("model_executions.id"), nullable=True
    )
    epistemic_status: Mapped[str] = mapped_column(String(32), default="observed")
    review_status: Mapped[str] = mapped_column(String(32), default="unreviewed")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class SequenceORM(Base):
    __tablename__ = "sequences"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    analysis_run_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("analysis_runs.id"), index=True
    )
    index: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(256))
    start_us: Mapped[int] = mapped_column(BigInteger)
    end_us: Mapped[int] = mapped_column(BigInteger)

    __table_args__ = (
        UniqueConstraint("analysis_run_id", "index", name="uq_sequences_run_index"),
    )


class AnnotationORM(Base):
    __tablename__ = "annotations"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    observation_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("observations.id"), index=True
    )
    analysis_run_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("analysis_runs.id"), index=True
    )
    action: Mapped[str] = mapped_column(String(32))
    corrected_content: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    author: Mapped[str] = mapped_column(String(64), default="human")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class FilmsensImportORM(Base):
    """FilmSens 交接幂等记录；payload_json 是不可变的导入审计副本。"""

    __tablename__ = "filmsens_imports"

    export_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    contract_version: Mapped[str] = mapped_column(String(32))
    upstream_project_id: Mapped[str] = mapped_column(String(128), index=True)
    payload_sha256: Mapped[str] = mapped_column(String(64))
    payload_json: Mapped[dict] = mapped_column(JSONB)
    ci_project_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("projects.id"), index=True
    )
    media_asset_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("media_assets.id"), index=True
    )
    analysis_run_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("analysis_runs.id"), unique=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class TranscriptionORM(Base):
    """一次 AnalysisRun 的转写摘要；没有转写也保留明确的 disabled/unavailable 状态。"""

    __tablename__ = "transcriptions"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    analysis_run_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("analysis_runs.id"), unique=True, index=True
    )
    status: Mapped[str] = mapped_column(String(32))
    language: Mapped[str | None] = mapped_column(String(32), nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class TranscriptSegmentORM(Base):
    __tablename__ = "transcript_segments"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    transcription_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("transcriptions.id"), index=True
    )
    sequence_index: Mapped[int] = mapped_column(Integer)
    shot_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    start_us: Mapped[int] = mapped_column(BigInteger)
    end_us: Mapped[int] = mapped_column(BigInteger)
    text: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    attributes_json: Mapped[dict] = mapped_column(JSONB, default=dict)

    __table_args__ = (
        UniqueConstraint("transcription_id", "sequence_index", name="uq_transcript_segments_order"),
    )
