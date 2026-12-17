"""导入 FilmSens 只读交接包：创建/复用项目与媒体，建立导入时间轴 Run 和转写证据。

这条用例是 FilmSens 进入 CI 的唯一入口。它不调用 FilmSens 内部代码、不读其 SQLite，
也不接受 FilmSens 的叙事/情绪等语义结论作为 CI Observation。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.application.errors import InvalidMediaError
from app.application.task_runner import set_stage
from app.application.use_cases.run_shot_pipeline import DEFAULT_CONFIG, PIPELINE_VERSION
from app.config import Settings, get_settings
from app.domain.filmsens import FilmsensHandoff, frame_to_us
from app.domain.media import MediaAsset
from app.domain.projects import Project, ProjectStatus
from app.domain.timeline import AnalysisRun
from app.domain.transcription import (
    TranscriptSegment,
    Transcription,
    TranscriptStatus,
)
from app.infrastructure.database.models import FilmsensImportORM
from app.infrastructure.database.repositories import (
    SqlAlchemyAnalysisRunRepository,
    SqlAlchemyFilmsensImportRepository,
    SqlAlchemyMediaRepository,
    SqlAlchemyProjectRepository,
    SqlAlchemyTranscriptionRepository,
)
from app.naming import UNDERSTANDING_COMPONENT


@dataclass
class FilmsensImportOutcome:
    record: FilmsensImportORM
    created: bool


def canonical_payload_sha256(payload: FilmsensHandoff) -> str:
    raw = json.dumps(
        payload.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _timeline_from_handoff(payload: FilmsensHandoff) -> tuple[int, list[dict]]:
    fps_num = payload.media.fps_num
    fps_den = payload.media.fps_den
    timeline: list[dict] = []
    for shot in payload.shots:
        start_us = frame_to_us(shot.start_frame, fps_num, fps_den)
        end_us = frame_to_us(shot.end_frame, fps_num, fps_den)
        if end_us <= start_us:
            raise InvalidMediaError(
                f"镜头 {shot.shot_id} 换算后区间为空（检查帧率/帧号）"
            )
        timeline.append({
            "index": shot.index,
            "source_key": shot.shot_id,
            "source_detector": shot.detector,
            "start_us": start_us,
            "end_us": end_us,
        })
    total_us = timeline[-1]["end_us"]
    return total_us, timeline


def _resolve_media_path(payload: FilmsensHandoff, settings: Settings) -> Path:
    path = Path(payload.media.uri).expanduser().resolve()
    allowed_root = settings.filmsens_import_allowed_root
    if allowed_root is not None:
        root = allowed_root.expanduser().resolve()
        try:
            path.relative_to(root)
        except ValueError as exc:
            raise InvalidMediaError(
                f"FilmSens 媒体路径不在 FILMSENS_IMPORT_ALLOWED_ROOT 内: {path}"
            ) from exc
    if not path.is_file():
        raise InvalidMediaError(f"FilmSens 交接的媒体文件不可用: {path}")
    return path


def _assign_shot_index(
    segment_start: int, segment_end: int, timeline: list[dict]
) -> int | None:
    best: tuple[int, int] | None = None  # (overlap, shot_index)
    for item in timeline:
        overlap = min(segment_end, item["end_us"]) - max(segment_start, item["start_us"])
        if overlap > 0 and (best is None or overlap > best[0]):
            best = (overlap, item["index"])
    return best[1] if best else None


def import_filmsens_handoff(
    session: Session,
    payload: FilmsensHandoff,
    settings: Settings | None = None,
) -> FilmsensImportOutcome:
    """幂等导入：同一 export_id + 同一内容返回原记录；同 ID 不同内容报错。"""
    cfg = settings or get_settings()
    imports = SqlAlchemyFilmsensImportRepository(session)
    export_id = str(payload.export_id)
    payload_hash = canonical_payload_sha256(payload)
    existing = imports.get(export_id)
    if existing is not None:
        if existing.payload_sha256 != payload_hash:
            raise InvalidMediaError(
                f"export_id 已被不同交接内容使用: {export_id}（拒绝覆盖不可变导入）"
            )
        return FilmsensImportOutcome(existing, created=False)

    path = _resolve_media_path(payload, cfg)
    stat = path.stat()
    if stat.st_size != payload.media.size_bytes:
        raise InvalidMediaError(
            f"媒体大小与 FilmSens 交接不一致: actual={stat.st_size}, "
            f"expected={payload.media.size_bytes}"
        )
    actual_sha256 = _file_sha256(path)
    if actual_sha256 != payload.media.sha256:
        raise InvalidMediaError("媒体 SHA-256 与 FilmSens 交接不一致（源文件可能已变化）")

    total_us, timeline = _timeline_from_handoff(payload)
    projects = SqlAlchemyProjectRepository(session)
    media_repo = SqlAlchemyMediaRepository(session)
    runs = SqlAlchemyAnalysisRunRepository(session)

    previous = imports.latest_for_upstream_project(payload.source.project_id)
    project = projects.get(previous.ci_project_id) if previous else None
    if project is None:
        display = payload.source.project_name or payload.source.project_id
        project = projects.add(Project(
            name=f"FilmSens · {display}"[:200],
            description=f"由 FilmSens 项目 {payload.source.project_id} 通过交接协议导入",
            status=ProjectStatus.active,
        ))

    media = next(
        (
            item
            for item in media_repo.list_by_project(project.id)
            if item.checksum == actual_sha256
            and item.source_uri == str(path)
            and item.file_size == stat.st_size
        ),
        None,
    )
    if media is None:
        detectors = sorted({shot.detector for shot in payload.shots})
        media = media_repo.add(MediaAsset(
            project_id=project.id,
            source_uri=str(path),
            filename=path.name,
            file_size=stat.st_size,
            checksum=actual_sha256,
            duration_us=total_us,
            width=payload.media.width,
            height=payload.media.height,
            video_codec=payload.media.video_codec,
            audio_codec=payload.media.audio_codec,
            frame_rate_num=payload.media.fps_num,
            frame_rate_den=payload.media.fps_den,
            has_video=True,
            has_audio=payload.media.has_audio,
            probe_json={
                "source": "filmsens_handoff",
                "contract_version": payload.contract_version,
                "fps_num": payload.media.fps_num,
                "fps_den": payload.media.fps_den,
                "frame_count": payload.media.frame_count,
                "reported_duration_us": payload.media.duration_us,
                "detectors": detectors,
            },
        ))

    auto_downstream = bool(cfg.filmsens_auto_downstream)
    run = runs.add(AnalysisRun(
        media_asset_id=media.id,
        pipeline_version=PIPELINE_VERSION,
        model_manifest={
            "timeline_source": "filmsens_import",
            "detector": ",".join(sorted({shot.detector for shot in payload.shots})),
            "frame_extractor": "ffmpeg",
            "understanding_engine": UNDERSTANDING_COMPONENT,
            "auto_downstream": auto_downstream,
            "filmsens": {
                "project_id": payload.source.project_id,
                "export_id": export_id,
                "contract_version": payload.contract_version,
            },
            # 仅服务端导入路径写入；普通 create-analysis API 无法伪造此字段。
            "imported_timeline": timeline,
        },
        config_json={
            **DEFAULT_CONFIG,
            "scene_grouping": "one_to_one",
            "timeline_source": "filmsens_import",
        },
    ))
    if auto_downstream:
        # 预先占位，CI 手动触发接口会看到 queued 而拒绝重复启动；后台串行 worker 接管。
        set_stage(run, "person", "queued")
        set_stage(run, "cinematic", "queued")
        runs.save(run)

    tx = payload.transcription
    segments: list[TranscriptSegment] = []
    for item in tx.segments:
        shot_index = item.shot_index
        if shot_index is None:
            shot_index = _assign_shot_index(item.start_us, item.end_us, timeline)
        segments.append(TranscriptSegment(
            sequence_index=len(segments),
            shot_index=shot_index,
            start_us=item.start_us,
            end_us=item.end_us,
            text=item.text,
            confidence=item.confidence,
            attributes_json={
                "provider": "filmsens",
                "export_id": export_id,
                "source": tx.source,
            },
        ))
    SqlAlchemyTranscriptionRepository(session).add(Transcription(
        analysis_run_id=run.id,
        status=TranscriptStatus(tx.status),
        language=tx.language,
        model=tx.model,
        source=tx.source,
        error=tx.error,
        segments=segments,
    ))

    record = imports.add(FilmsensImportORM(
        export_id=export_id,
        contract_version=payload.contract_version,
        upstream_project_id=payload.source.project_id,
        payload_sha256=payload_hash,
        payload_json=payload.model_dump(mode="json"),
        ci_project_id=project.id,
        media_asset_id=media.id,
        analysis_run_id=run.id,
        created_at=datetime.now(timezone.utc),
    ))
    return FilmsensImportOutcome(record, created=True)
