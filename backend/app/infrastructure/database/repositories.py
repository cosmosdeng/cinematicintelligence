from uuid import UUID

from sqlalchemy.orm import Session

from app.domain.media import MediaAsset
from app.domain.projects import Project, ProjectStatus
from app.domain.annotations import Annotation, ReviewAction
from app.domain.entities import (
    Entity,
    EntityOccurrence,
    EpistemicStatus,
    Evidence,
    Observation,
)
from app.domain.media import MediaAsset
from app.domain.modeling import ModelExecution
from app.domain.projects import Project, ProjectStatus
from app.domain.transcription import (
    TranscriptSegment,
    Transcription,
    TranscriptStatus,
)
from app.domain.timeline import (
    AnalysisRun,
    Frame,
    ReviewStatus,
    RunStatus,
    Scene,
    Shot,
)
from app.infrastructure.database.models import (
    AnalysisRunORM,
    AnnotationORM,
    EntityOccurrenceORM,
    EntityORM,
    EvidenceORM,
    FilmsensImportORM,
    FrameORM,
    MediaAssetORM,
    ModelExecutionORM,
    ObservationORM,
    ProjectORM,
    SceneORM,
    SequenceORM,
    ShotORM,
    TranscriptSegmentORM,
    TranscriptionORM,
)


def _project_to_domain(row: ProjectORM) -> Project:
    return Project(
        id=row.id,
        name=row.name,
        description=row.description,
        status=ProjectStatus(row.status),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _media_to_domain(row: MediaAssetORM) -> MediaAsset:
    return MediaAsset(
        id=row.id,
        project_id=row.project_id,
        source_uri=row.source_uri,
        filename=row.filename,
        file_size=row.file_size,
        checksum=row.checksum,
        duration_us=row.duration_us,
        width=row.width,
        height=row.height,
        video_codec=row.video_codec,
        audio_codec=row.audio_codec,
        frame_rate_num=row.frame_rate_num,
        frame_rate_den=row.frame_rate_den,
        has_video=row.has_video,
        has_audio=row.has_audio,
        probe_json=row.probe_json,
        created_at=row.created_at,
    )


class SqlAlchemyProjectRepository:
    def __init__(self, session: Session):
        self._session = session

    def add(self, project: Project) -> Project:
        row = ProjectORM(
            id=project.id,
            name=project.name,
            description=project.description,
            status=project.status.value,
            created_at=project.created_at,
            updated_at=project.updated_at,
        )
        self._session.add(row)
        self._session.flush()
        return project

    def get(self, project_id: UUID) -> Project | None:
        row = self._session.get(ProjectORM, project_id)
        return _project_to_domain(row) if row else None

    def list(self) -> list[Project]:
        rows = self._session.query(ProjectORM).order_by(ProjectORM.created_at.desc()).all()
        return [_project_to_domain(r) for r in rows]


class SqlAlchemyMediaRepository:
    def __init__(self, session: Session):
        self._session = session

    def add(self, media: MediaAsset) -> MediaAsset:
        row = MediaAssetORM(
            id=media.id,
            project_id=media.project_id,
            source_uri=media.source_uri,
            filename=media.filename,
            file_size=media.file_size,
            checksum=media.checksum,
            duration_us=media.duration_us,
            width=media.width,
            height=media.height,
            video_codec=media.video_codec,
            audio_codec=media.audio_codec,
            frame_rate_num=media.frame_rate_num,
            frame_rate_den=media.frame_rate_den,
            has_video=media.has_video,
            has_audio=media.has_audio,
            probe_json=media.probe_json,
            created_at=media.created_at,
        )
        self._session.add(row)
        self._session.flush()
        return media

    def get(self, media_id: UUID) -> MediaAsset | None:
        row = self._session.get(MediaAssetORM, media_id)
        return _media_to_domain(row) if row else None

    def list_by_project(self, project_id: UUID) -> list[MediaAsset]:
        rows = (
            self._session.query(MediaAssetORM)
            .filter_by(project_id=project_id)
            .order_by(MediaAssetORM.created_at.desc())
            .all()
        )
        return [_media_to_domain(r) for r in rows]

    def save(self, media: MediaAsset) -> MediaAsset:
        row = self._session.get(MediaAssetORM, media.id)
        if row is None:
            raise ValueError(f"MediaAsset not found: {media.id}")
        row.duration_us = media.duration_us
        row.width = media.width
        row.height = media.height
        row.video_codec = media.video_codec
        row.audio_codec = media.audio_codec
        row.frame_rate_num = media.frame_rate_num
        row.frame_rate_den = media.frame_rate_den
        row.has_video = media.has_video
        row.has_audio = media.has_audio
        row.probe_json = media.probe_json
        self._session.flush()
        return media


def _run_to_domain(row: AnalysisRunORM) -> AnalysisRun:
    return AnalysisRun(
        id=row.id,
        media_asset_id=row.media_asset_id,
        status=RunStatus(row.status),
        pipeline_version=row.pipeline_version,
        model_manifest=row.model_manifest or {},
        config_json=row.config_json or {},
        started_at=row.started_at,
        completed_at=row.completed_at,
        error_json=row.error_json,
    )


def _scene_to_domain(row: SceneORM) -> Scene:
    return Scene(
        id=row.id,
        analysis_run_id=row.analysis_run_id,
        index=row.index,
        start_us=row.start_us,
        end_us=row.end_us,
        boundary_confidence=row.boundary_confidence,
        summary=row.summary,
        review_status=ReviewStatus(row.review_status),
    )


def _shot_to_domain(row: ShotORM) -> Shot:
    return Shot(
        id=row.id,
        scene_id=row.scene_id,
        analysis_run_id=row.analysis_run_id,
        index=row.index,
        start_us=row.start_us,
        end_us=row.end_us,
        duration_us=row.duration_us,
        representative_frame_id=row.representative_frame_id,
        shot_type=row.shot_type,
        camera_angle=row.camera_angle,
        camera_movement=row.camera_movement,
        composition_json=row.composition_json,
        color_analysis_json=row.color_analysis_json,
        source_key=row.source_key,
        source_detector=row.source_detector,
        review_status=ReviewStatus(row.review_status),
    )


def _frame_to_domain(row: FrameORM) -> Frame:
    return Frame(
        id=row.id,
        shot_id=row.shot_id,
        timestamp_us=row.timestamp_us,
        image_uri=row.image_uri,
        width=row.width,
        height=row.height,
        extraction_config=row.extraction_config or {},
    )


class SqlAlchemyAnalysisRunRepository:
    def __init__(self, session: Session):
        self._session = session

    def add(self, run: AnalysisRun) -> AnalysisRun:
        row = AnalysisRunORM(
            id=run.id,
            media_asset_id=run.media_asset_id,
            status=run.status.value,
            pipeline_version=run.pipeline_version,
            model_manifest=run.model_manifest,
            config_json=run.config_json,
            started_at=run.started_at,
            completed_at=run.completed_at,
            error_json=run.error_json,
        )
        self._session.add(row)
        self._session.flush()
        return run

    def get(self, run_id: UUID) -> AnalysisRun | None:
        row = self._session.get(AnalysisRunORM, run_id)
        return _run_to_domain(row) if row else None

    def save(self, run: AnalysisRun) -> AnalysisRun:
        row = self._session.get(AnalysisRunORM, run.id)
        if row is None:
            raise ValueError(f"AnalysisRun not found: {run.id}")
        row.status = run.status.value
        row.started_at = run.started_at
        row.completed_at = run.completed_at
        row.error_json = run.error_json
        row.config_json = run.config_json
        self._session.flush()
        return run

    def list_by_statuses(self, statuses: tuple[str, ...]) -> list[AnalysisRun]:
        rows = (
            self._session.query(AnalysisRunORM)
            .filter(AnalysisRunORM.status.in_(statuses))
            .all()
        )
        return [_run_to_domain(r) for r in rows]

    def list_by_media(self, media_id: UUID) -> list[AnalysisRun]:
        rows = (
            self._session.query(AnalysisRunORM)
            .filter_by(media_asset_id=media_id)
            .order_by(AnalysisRunORM.created_at.desc())
            .all()
        )
        return [_run_to_domain(r) for r in rows]


class SqlAlchemyTimelineRepository:
    def __init__(self, session: Session):
        self._session = session

    def add_scenes(self, scenes: list[Scene]) -> list[Scene]:
        for s in scenes:
            self._session.add(SceneORM(
                id=s.id,
                analysis_run_id=s.analysis_run_id,
                index=s.index,
                start_us=s.start_us,
                end_us=s.end_us,
                boundary_confidence=s.boundary_confidence,
                summary=s.summary,
                review_status=s.review_status.value,
            ))
        self._session.flush()
        return scenes

    def add_shots(self, shots: list[Shot]) -> list[Shot]:
        for s in shots:
            self._session.add(ShotORM(
                id=s.id,
                scene_id=s.scene_id,
                analysis_run_id=s.analysis_run_id,
                index=s.index,
                start_us=s.start_us,
                end_us=s.end_us,
                duration_us=s.duration_us,
                representative_frame_id=s.representative_frame_id,
                shot_type=s.shot_type,
                camera_angle=s.camera_angle,
                camera_movement=s.camera_movement,
                composition_json=s.composition_json,
                color_analysis_json=s.color_analysis_json,
                source_key=s.source_key,
                source_detector=s.source_detector,
                review_status=s.review_status.value,
            ))
        self._session.flush()
        return shots

    def add_frames(self, frames: list[Frame]) -> list[Frame]:
        for f in frames:
            self._session.add(FrameORM(
                id=f.id,
                shot_id=f.shot_id,
                timestamp_us=f.timestamp_us,
                image_uri=f.image_uri,
                width=f.width,
                height=f.height,
                extraction_config=f.extraction_config,
            ))
        self._session.flush()
        return frames

    def list_scenes(self, run_id: UUID) -> list[Scene]:
        rows = (
            self._session.query(SceneORM)
            .filter_by(analysis_run_id=run_id)
            .order_by(SceneORM.index)
            .all()
        )
        return [_scene_to_domain(r) for r in rows]

    def list_shots(self, run_id: UUID) -> list[Shot]:
        rows = (
            self._session.query(ShotORM)
            .filter_by(analysis_run_id=run_id)
            .order_by(ShotORM.index)
            .all()
        )
        return [_shot_to_domain(r) for r in rows]

    def list_shots_of_scene(self, scene_id: UUID) -> list[Shot]:
        rows = (
            self._session.query(ShotORM)
            .filter_by(scene_id=scene_id)
            .order_by(ShotORM.index)
            .all()
        )
        return [_shot_to_domain(r) for r in rows]

    def get_scene(self, scene_id: UUID) -> Scene | None:
        row = self._session.get(SceneORM, scene_id)
        return _scene_to_domain(row) if row else None

    def get_shot(self, shot_id: UUID) -> Shot | None:
        row = self._session.get(ShotORM, shot_id)
        return _shot_to_domain(row) if row else None

    def save_shot(self, shot: Shot) -> Shot:
        row = self._session.get(ShotORM, shot.id)
        if row is None:
            raise ValueError(f"Shot not found: {shot.id}")
        row.representative_frame_id = shot.representative_frame_id
        self._session.flush()
        return shot

    def delete_timeline(self, run_id: UUID) -> None:
        """删除 run 的 shots/frames（改配置重跑前清场，避免 unique 冲突）。"""
        from app.infrastructure.database.models import FrameORM

        self._session.query(FrameORM).filter(
            FrameORM.shot_id.in_(
                self._session.query(ShotORM.id).filter_by(analysis_run_id=run_id)
            )
        ).delete(synchronize_session=False)
        self._session.query(ShotORM).filter_by(analysis_run_id=run_id).delete(
            synchronize_session=False
        )
        self._session.query(SceneORM).filter_by(analysis_run_id=run_id).delete(
            synchronize_session=False
        )
        self._session.flush()

    def save_profile(self, shot: Shot, profile) -> Shot:
        row = self._session.get(ShotORM, shot.id)
        if row is None:
            raise ValueError(f"Shot not found: {shot.id}")
        row.shot_type = profile.shot_size.value
        row.camera_angle = profile.camera_angle.value
        row.composition_json = (
            profile.composition.model_dump() if profile.composition else None
        )
        self._session.flush()
        return shot

    def save_movement(self, shot: Shot, camera_movement: str) -> None:
        row = self._session.get(ShotORM, shot.id)
        if row is not None:
            row.camera_movement = camera_movement
            self._session.flush()

    def save_color(self, shot: Shot, stats, impression: str) -> None:
        row = self._session.get(ShotORM, shot.id)
        if row is not None:
            row.color_analysis_json = {
                **stats.model_dump(),
                "impression": impression,
            }
            self._session.flush()


def _execution_to_domain(row: ModelExecutionORM) -> ModelExecution:
    return ModelExecution(
        id=row.id,
        analysis_run_id=row.analysis_run_id,
        provider=row.provider,
        model_id=row.model_id,
        model_revision=row.model_revision,
        runtime=row.runtime,
        parameters_json=row.parameters_json or {},
        input_manifest=row.input_manifest or {},
        cache_key=row.cache_key,
        output_uri=row.output_uri,
        started_at=row.started_at,
        completed_at=row.completed_at,
        duration_ms=row.duration_ms,
        status=row.status,
        error_json=row.error_json,
        resource_json=row.resource_json,
    )


class SqlAlchemyModelExecutionRepository:
    def __init__(self, session: Session):
        self._session = session

    def add(self, exec_: ModelExecution) -> ModelExecution:
        row = ModelExecutionORM(
            id=exec_.id,
            analysis_run_id=exec_.analysis_run_id,
            provider=exec_.provider,
            model_id=exec_.model_id,
            model_revision=exec_.model_revision,
            runtime=exec_.runtime,
            parameters_json=exec_.parameters_json,
            input_manifest=exec_.input_manifest,
            cache_key=exec_.cache_key,
            output_uri=exec_.output_uri,
            started_at=exec_.started_at,
            completed_at=exec_.completed_at,
            duration_ms=exec_.duration_ms,
            status=exec_.status,
            error_json=exec_.error_json,
            resource_json=exec_.resource_json,
        )
        self._session.add(row)
        self._session.flush()
        return exec_

    def get(self, exec_id: UUID) -> ModelExecution | None:
        row = self._session.get(ModelExecutionORM, exec_id)
        return _execution_to_domain(row) if row else None

    def find_succeeded_by_cache_key(self, cache_key: str) -> ModelExecution | None:
        row = (
            self._session.query(ModelExecutionORM)
            .filter_by(cache_key=cache_key, status="succeeded")
            .order_by(ModelExecutionORM.created_at.desc())
            .first()
        )
        return _execution_to_domain(row) if row else None

    def save(self, exec_: ModelExecution) -> ModelExecution:
        row = self._session.get(ModelExecutionORM, exec_.id)
        if row is None:
            raise ValueError(f"ModelExecution not found: {exec_.id}")
        row.status = exec_.status
        row.output_uri = exec_.output_uri
        row.started_at = exec_.started_at
        row.completed_at = exec_.completed_at
        row.duration_ms = exec_.duration_ms
        row.error_json = exec_.error_json
        row.resource_json = exec_.resource_json
        self._session.flush()
        return exec_


def _entity_to_domain(row: EntityORM) -> Entity:
    return Entity(
        id=row.id,
        project_id=row.project_id,
        entity_type=row.entity_type,
        canonical_name=row.canonical_name,
        description=row.description,
        attributes_json=row.attributes_json or {},
        created_at=row.created_at,
    )


def _evidence_to_domain(row: EvidenceORM) -> Evidence:
    return Evidence(
        id=row.id,
        media_asset_id=row.media_asset_id,
        evidence_type=row.evidence_type,
        start_us=row.start_us,
        end_us=row.end_us,
        frame_uri=row.frame_uri,
        audio_uri=row.audio_uri,
        text_excerpt=row.text_excerpt,
        source_description=row.source_description,
    )


def _occurrence_to_domain(row: EntityOccurrenceORM) -> EntityOccurrence:
    return EntityOccurrence(
        id=row.id,
        entity_id=row.entity_id,
        analysis_run_id=row.analysis_run_id,
        start_us=row.start_us,
        end_us=row.end_us,
        shot_id=row.shot_id,
        confidence=row.confidence,
        evidence_ids=list(row.evidence_ids or []),
    )


def _observation_to_domain(row: ObservationORM) -> Observation:
    return Observation(
        id=row.id,
        analysis_run_id=row.analysis_run_id,
        target_type=row.target_type,
        target_id=row.target_id,
        category=row.category,
        content=row.content,
        confidence=row.confidence,
        evidence_ids=list(row.evidence_ids or []),
        model_execution_id=row.model_execution_id,
        epistemic_status=EpistemicStatus(row.epistemic_status),
        review_status=ReviewStatus(row.review_status),
        created_at=row.created_at,
    )


class SqlAlchemyEntityRepository:
    def __init__(self, session: Session):
        self._session = session

    def add(self, entity: Entity) -> Entity:
        self._session.add(EntityORM(
            id=entity.id,
            project_id=entity.project_id,
            entity_type=entity.entity_type,
            canonical_name=entity.canonical_name,
            description=entity.description,
            attributes_json=entity.attributes_json,
            created_at=entity.created_at,
        ))
        self._session.flush()
        return entity

    def get(self, entity_id: UUID) -> Entity | None:
        row = self._session.get(EntityORM, entity_id)
        return _entity_to_domain(row) if row else None

    def list_by_project(self, project_id: UUID) -> list[Entity]:
        rows = self._session.query(EntityORM).filter_by(project_id=project_id).all()
        return [_entity_to_domain(r) for r in rows]


class SqlAlchemyEvidenceRepository:
    def __init__(self, session: Session):
        self._session = session

    def add(self, evidence: Evidence) -> Evidence:
        self._session.add(EvidenceORM(
            id=evidence.id,
            media_asset_id=evidence.media_asset_id,
            evidence_type=evidence.evidence_type,
            start_us=evidence.start_us,
            end_us=evidence.end_us,
            frame_uri=evidence.frame_uri,
            audio_uri=evidence.audio_uri,
            text_excerpt=evidence.text_excerpt,
            source_description=evidence.source_description,
        ))
        self._session.flush()
        return evidence

    def get(self, evidence_id: UUID) -> Evidence | None:
        row = self._session.get(EvidenceORM, evidence_id)
        return _evidence_to_domain(row) if row else None


class SqlAlchemyOccurrenceRepository:
    def __init__(self, session: Session):
        self._session = session

    def add(self, occ: EntityOccurrence) -> EntityOccurrence:
        self._session.add(EntityOccurrenceORM(
            id=occ.id,
            entity_id=occ.entity_id,
            analysis_run_id=occ.analysis_run_id,
            start_us=occ.start_us,
            end_us=occ.end_us,
            shot_id=occ.shot_id,
            confidence=occ.confidence,
            evidence_ids=occ.evidence_ids,
        ))
        self._session.flush()
        return occ

    def list_by_run(self, run_id: UUID) -> list[EntityOccurrence]:
        rows = self._session.query(EntityOccurrenceORM).filter_by(analysis_run_id=run_id).all()
        return [_occurrence_to_domain(r) for r in rows]


class SqlAlchemyObservationRepository:
    def __init__(self, session: Session):
        self._session = session

    def add(self, obs: Observation) -> Observation:
        self._session.add(ObservationORM(
            id=obs.id,
            analysis_run_id=obs.analysis_run_id,
            target_type=obs.target_type,
            target_id=obs.target_id,
            category=obs.category,
            content=obs.content,
            confidence=obs.confidence,
            evidence_ids=obs.evidence_ids,
            model_execution_id=obs.model_execution_id,
            epistemic_status=obs.epistemic_status.value,
            review_status=obs.review_status.value,
            created_at=obs.created_at,
        ))
        self._session.flush()
        return obs

    def list_by_run(self, run_id: UUID, category: str | None = None) -> list[Observation]:
        q = self._session.query(ObservationORM).filter_by(analysis_run_id=run_id)
        if category:
            q = q.filter_by(category=category)
        rows = q.order_by(ObservationORM.created_at).all()
        return [_observation_to_domain(r) for r in rows]

    def list_by_target(self, target_type: str, target_id: UUID) -> list["Observation"]:
        rows = (
            self._session.query(ObservationORM)
            .filter_by(target_type=target_type, target_id=target_id)
            .order_by(ObservationORM.created_at)
            .all()
        )
        return [_observation_to_domain(r) for r in rows]

    def get(self, obs_id: UUID) -> Observation | None:
        row = self._session.get(ObservationORM, obs_id)
        return _observation_to_domain(row) if row else None

    def set_review_status(self, obs_id: UUID, status: str) -> None:
        row = self._session.get(ObservationORM, obs_id)
        if row is not None:
            row.review_status = status
            self._session.flush()


class SqlAlchemySequenceRepository:
    def __init__(self, session: Session):
        self._session = session

    def delete_by_run(self, run_id: UUID) -> None:
        self._session.query(SequenceORM).filter_by(analysis_run_id=run_id).delete(
            synchronize_session=False
        )
        self._session.flush()

    def add(self, seq, run_id: UUID):
        self._session.add(SequenceORM(
            analysis_run_id=run_id,
            index=seq.index,
            label=seq.label,
            start_us=seq.start_us,
            end_us=seq.end_us,
        ))
        self._session.flush()
        return seq

    def list_by_run(self, run_id: UUID):
        rows = (
            self._session.query(SequenceORM)
            .filter_by(analysis_run_id=run_id)
            .order_by(SequenceORM.index)
            .all()
        )
        return rows


def _annotation_to_domain(row: AnnotationORM) -> Annotation:
    return Annotation(
        id=row.id,
        observation_id=row.observation_id,
        analysis_run_id=row.analysis_run_id,
        action=ReviewAction(row.action),
        corrected_content=row.corrected_content,
        note=row.note,
        author=row.author,
        created_at=row.created_at,
    )


class SqlAlchemyAnnotationRepository:
    def __init__(self, session: Session):
        self._session = session

    def add(self, ann: Annotation) -> Annotation:
        self._session.add(AnnotationORM(
            id=ann.id,
            observation_id=ann.observation_id,
            analysis_run_id=ann.analysis_run_id,
            action=ann.action.value,
            corrected_content=ann.corrected_content,
            note=ann.note,
            author=ann.author,
            created_at=ann.created_at,
        ))
        self._session.flush()
        return ann

    def get(self, ann_id: UUID) -> Annotation | None:
        row = self._session.get(AnnotationORM, ann_id)
        return _annotation_to_domain(row) if row else None

    def list_by_observation(self, observation_id: UUID) -> list[Annotation]:
        rows = (
            self._session.query(AnnotationORM)
            .filter_by(observation_id=observation_id)
            .order_by(AnnotationORM.created_at)
            .all()
        )
        return [_annotation_to_domain(r) for r in rows]

    def list_by_run(self, run_id: UUID) -> list[Annotation]:
        rows = (
            self._session.query(AnnotationORM)
            .filter_by(analysis_run_id=run_id)
            .order_by(AnnotationORM.created_at)
            .all()
        )
        return [_annotation_to_domain(r) for r in rows]

    def save(self, ann: Annotation) -> Annotation:
        row = self._session.get(AnnotationORM, ann.id)
        if row is None:
            raise ValueError(f"Annotation not found: {ann.id}")
        row.corrected_content = ann.corrected_content
        row.note = ann.note
        self._session.flush()
        return ann


class SqlAlchemyTranscriptionRepository:
    """FilmSens/Whisper 转入的对白证据；按 Run 只保留一份，不覆盖已有内容。"""

    def __init__(self, session: Session):
        self._session = session

    def add(self, transcription: Transcription) -> Transcription:
        self._session.add(TranscriptionORM(
            id=transcription.id,
            analysis_run_id=transcription.analysis_run_id,
            status=transcription.status.value,
            language=transcription.language,
            model=transcription.model,
            source=transcription.source,
            error=transcription.error,
            created_at=transcription.created_at,
        ))
        # 显式先写父表；不依赖无 relationship 的 Unit-of-Work 跨表排序。
        self._session.flush()
        for index, segment in enumerate(transcription.segments):
            self._session.add(TranscriptSegmentORM(
                id=segment.id,
                transcription_id=transcription.id,
                sequence_index=index,
                shot_index=segment.shot_index,
                start_us=segment.start_us,
                end_us=segment.end_us,
                text=segment.text,
                confidence=segment.confidence,
                attributes_json=segment.attributes_json,
            ))
        self._session.flush()
        return transcription

    def get_by_run(self, run_id: UUID) -> Transcription | None:
        row = (
            self._session.query(TranscriptionORM)
            .filter_by(analysis_run_id=run_id)
            .one_or_none()
        )
        if row is None:
            return None
        segment_rows = (
            self._session.query(TranscriptSegmentORM)
            .filter_by(transcription_id=row.id)
            .order_by(TranscriptSegmentORM.sequence_index)
            .all()
        )
        segments = [
            TranscriptSegment(
                id=item.id,
                sequence_index=item.sequence_index,
                shot_index=item.shot_index,
                start_us=item.start_us,
                end_us=item.end_us,
                text=item.text,
                confidence=item.confidence,
                attributes_json=item.attributes_json or {},
            )
            for item in segment_rows
        ]
        return Transcription(
            id=row.id,
            analysis_run_id=row.analysis_run_id,
            status=TranscriptStatus(row.status),
            language=row.language,
            model=row.model,
            source=row.source,
            error=row.error,
            created_at=row.created_at,
            segments=segments,
        )


class SqlAlchemyFilmsensImportRepository:
    def __init__(self, session: Session):
        self._session = session

    def add(self, record: FilmsensImportORM) -> FilmsensImportORM:
        self._session.add(record)
        self._session.flush()
        return record

    def get(self, export_id: str) -> FilmsensImportORM | None:
        return self._session.get(FilmsensImportORM, export_id)

    def latest_for_upstream_project(self, upstream_project_id: str) -> FilmsensImportORM | None:
        return (
            self._session.query(FilmsensImportORM)
            .filter_by(upstream_project_id=upstream_project_id)
            .order_by(FilmsensImportORM.created_at.desc())
            .first()
        )
