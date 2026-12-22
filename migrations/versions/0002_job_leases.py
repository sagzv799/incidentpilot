"""Let workers claim, retry and recover investigations."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("incidents", sa.Column("decision", sa.JSON(), nullable=True))
    op.add_column(
        "incidents",
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("incidents", sa.Column("lease_owner", sa.String(36), nullable=True))
    op.add_column(
        "incidents",
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
    )
    # Older versions didn't save the decision before resuming, so a stuck
    # approval has to be made again.
    op.execute(
        "UPDATE incidents SET status = 'awaiting_approval' WHERE status = 'resuming'"
    )


def downgrade() -> None:
    for column in ("lease_until", "lease_owner", "attempts", "decision"):
        op.drop_column("incidents", column)
