"""add FilmSens imports, transcript tables and imported-shot provenance

Revision ID: b7c1d9e2f4a6
Revises: 39aa69918808
Create Date: 2026-12-17
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "b7c1d9e2f4a6"
down_revision: str | None = "39aa69918808"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("shots", sa.Column("source_key", sa.String(length=64), nullable=True))
    op.add_column(
        "shots", sa.Column("source_detector", sa.String(length=128), nullable=True)
    )

    op.create_table(
        "filmsens_imports",
        sa.Column("export_id", sa.String(length=64), nullable=False),
        sa.Column("contract_version", sa.String(length=32), nullable=False),
        sa.Column("upstream_project_id", sa.String(length=128), nullable=False),
        sa.Column("payload_sha256", sa.String(length=64), nullable=False),
        sa.Column("payload_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("ci_project_id", sa.UUID(), nullable=False),
        sa.Column("media_asset_id", sa.UUID(), nullable=False),
        sa.Column("analysis_run_id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["analysis_run_id"], ["analysis_runs.id"]),
        sa.ForeignKeyConstraint(["ci_project_id"], ["projects.id"]),
        sa.ForeignKeyConstraint(["media_asset_id"], ["media_assets.id"]),
        sa.PrimaryKeyConstraint("export_id"),
    )
    op.create_index(
        op.f("ix_filmsens_imports_upstream_project_id"),
        "filmsens_imports",
        ["upstream_project_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_filmsens_imports_analysis_run_id"),
        "filmsens_imports",
        ["analysis_run_id"],
        unique=True,
    )
    op.create_index(
        op.f("ix_filmsens_imports_media_asset_id"),
        "filmsens_imports",
        ["media_asset_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_filmsens_imports_ci_project_id"),
        "filmsens_imports",
        ["ci_project_id"],
        unique=False,
    )

    op.create_table(
        "transcriptions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("analysis_run_id", sa.UUID(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("language", sa.String(length=32), nullable=True),
        sa.Column("model", sa.String(length=128), nullable=True),
        sa.Column("source", sa.String(length=128), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["analysis_run_id"], ["analysis_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_transcriptions_analysis_run_id"),
        "transcriptions",
        ["analysis_run_id"],
        unique=True,
    )

    op.create_table(
        "transcript_segments",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("transcription_id", sa.UUID(), nullable=False),
        sa.Column("sequence_index", sa.Integer(), nullable=False),
        sa.Column("shot_index", sa.Integer(), nullable=True),
        sa.Column("start_us", sa.BigInteger(), nullable=False),
        sa.Column("end_us", sa.BigInteger(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column(
            "attributes_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["transcription_id"], ["transcriptions.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "transcription_id", "sequence_index", name="uq_transcript_segments_order"
        ),
    )
    op.create_index(
        op.f("ix_transcript_segments_transcription_id"),
        "transcript_segments",
        ["transcription_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_transcript_segments_transcription_id"),
        table_name="transcript_segments",
    )
    op.drop_table("transcript_segments")
    op.drop_index(op.f("ix_transcriptions_analysis_run_id"), table_name="transcriptions")
    op.drop_table("transcriptions")
    op.drop_index(op.f("ix_filmsens_imports_ci_project_id"), table_name="filmsens_imports")
    op.drop_index(op.f("ix_filmsens_imports_media_asset_id"), table_name="filmsens_imports")
    op.drop_index(op.f("ix_filmsens_imports_analysis_run_id"), table_name="filmsens_imports")
    op.drop_index(
        op.f("ix_filmsens_imports_upstream_project_id"), table_name="filmsens_imports"
    )
    op.drop_table("filmsens_imports")
    op.drop_column("shots", "source_detector")
    op.drop_column("shots", "source_key")
