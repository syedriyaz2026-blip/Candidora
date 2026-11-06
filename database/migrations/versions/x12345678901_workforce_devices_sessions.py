"""Add consent-gated workforce device and offline session primitives."""

import sqlalchemy as sa
from alembic import op

revision = "x12345678901"
down_revision = "w12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "workforce_devices",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("device_key", sa.String(120), nullable=False),
        sa.Column("name", sa.String(160), nullable=False, server_default=""),
        sa.Column("platform", sa.String(40), nullable=False, server_default="unknown"),
        sa.Column("agent_version", sa.String(40), nullable=False, server_default=""),
        sa.Column("status", sa.String(30), nullable=False, server_default="PENDING_CONSENT"),
        sa.Column("last_seen_at", sa.DateTime()),
        sa.UniqueConstraint("organization_id", "device_key"),
    )
    op.create_index("ix_workforce_devices_organization_id", "workforce_devices", ["organization_id"])
    op.create_index("ix_workforce_devices_employee_id", "workforce_devices", ["employee_id"])
    op.create_index("ix_workforce_devices_status", "workforce_devices", ["status"])
    op.create_table(
        "workforce_work_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "device_id", sa.String(36), sa.ForeignKey("workforce_devices.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("client_event_id", sa.String(120), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("ended_at", sa.DateTime()),
        sa.Column("active_minutes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("source", sa.String(30), nullable=False, server_default="DESKTOP_AGENT"),
        sa.UniqueConstraint("device_id", "client_event_id"),
    )
    op.create_index("ix_workforce_work_sessions_organization_id", "workforce_work_sessions", ["organization_id"])
    op.create_index("ix_workforce_work_sessions_employee_id", "workforce_work_sessions", ["employee_id"])
    op.create_index("ix_workforce_work_sessions_device_id", "workforce_work_sessions", ["device_id"])


def downgrade():
    op.drop_table("workforce_work_sessions")
    op.drop_table("workforce_devices")
