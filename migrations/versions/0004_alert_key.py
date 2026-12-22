"""Recognize an alert that already has an incident."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("incidents", sa.Column("alert_key", sa.String(64), nullable=True))
    op.create_index("ix_incidents_alert_key", "incidents", ["alert_key"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_incidents_alert_key", "incidents")
    op.drop_column("incidents", "alert_key")
