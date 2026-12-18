"""Add duration_months column to projects."""

import sqlalchemy as sa
from alembic import op

revision = "0002_project_duration"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("projects")}
    if "duration_months" not in cols:
        op.add_column("projects", sa.Column("duration_months", sa.Integer(), server_default="18", nullable=False))


def downgrade() -> None:
    op.drop_column("projects", "duration_months")
