"""Add task execution events."""

import sqlalchemy as sa
from alembic import op

revision = "f103a8bec927"
down_revision = "e73a95d204bf"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "task_execution_events",
        sa.Column("seq", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("task_id", sa.String(), sa.ForeignKey("tasks.task_id", ondelete="CASCADE"), nullable=False),
        sa.Column("stage", sa.String(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_task_execution_events_task_seq", "task_execution_events", ["task_id", "seq"])


def downgrade() -> None:
    op.drop_table("task_execution_events")
