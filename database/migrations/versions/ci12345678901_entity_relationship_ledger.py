"""Add the cross-module entity relationship ledger."""

import sqlalchemy as sa
from alembic import op

revision = "ci12345678901"
down_revision = "ch12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "entity_relationships",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="SET NULL")),
        sa.Column("agency_id", sa.String(36), sa.ForeignKey("agencies.id", ondelete="SET NULL")),
        sa.Column("subject_type", sa.String(40), nullable=False),
        sa.Column("subject_id", sa.String(36), nullable=False),
        sa.Column("relationship_type", sa.String(60), nullable=False),
        sa.Column("target_type", sa.String(40), nullable=False),
        sa.Column("target_id", sa.String(36), nullable=False),
        sa.Column("scope_type", sa.String(40)),
        sa.Column("scope_id", sa.String(36)),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("source_type", sa.String(40), nullable=False, server_default="USER_ACTION"),
        sa.Column("source_id", sa.String(36)),
        sa.Column("consent_id", sa.String(36), sa.ForeignKey("candidate_share_consents.id", ondelete="SET NULL")),
        sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("revoked_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("valid_from", sa.DateTime(), nullable=False),
        sa.Column("valid_until", sa.DateTime()),
        sa.Column("revoked_at", sa.DateTime()),
        sa.Column("reason", sa.String(1000), nullable=False, server_default=""),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("dedupe_key", sa.String(128)),
        sa.UniqueConstraint("dedupe_key", name="uq_entity_relationship_dedupe_key"),
    )
    for name, columns in {
        "organization_id": ["organization_id"],
        "agency_id": ["agency_id"],
        "subject": ["subject_type", "subject_id", "status"],
        "target": ["target_type", "target_id", "status"],
        "scope": ["scope_type", "scope_id", "status"],
        "tenant_status": ["organization_id", "agency_id", "status"],
        "source_id": ["source_id"],
        "consent_id": ["consent_id"],
        "created_by": ["created_by_user_id"],
        "revoked_by": ["revoked_by_user_id"],
        "valid_from": ["valid_from"],
        "valid_until": ["valid_until"],
        "dedupe_key": ["dedupe_key"],
    }.items():
        op.create_index(f"ix_entity_relationships_{name}", "entity_relationships", columns)


def downgrade():
    op.drop_table("entity_relationships")
