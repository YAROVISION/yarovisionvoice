"""Project revision history snapshots and audio reference tracking.

Revision ID: 0021_project_revisions
Revises: 0020_pronunciation_context
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0021_project_revisions"
down_revision: str | None = "0020_pronunciation_context"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS project_revisions (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            project_kind TEXT NOT NULL DEFAULT 'dub',
            revision_number INTEGER NOT NULL,
            label TEXT,
            note TEXT,
            source TEXT NOT NULL DEFAULT 'user',
            state_json TEXT NOT NULL,
            audio_refs_json TEXT NOT NULL DEFAULT '[]',
            created_at REAL NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_project_revisions_lookup
        ON project_revisions (project_id, revision_number DESC)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_project_revisions_lookup")
    op.execute("DROP TABLE IF EXISTS project_revisions")
