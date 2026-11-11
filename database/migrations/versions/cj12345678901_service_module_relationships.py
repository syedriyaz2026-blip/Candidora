"""Add the governed service module relationship graph."""

import sqlalchemy as sa
from alembic import op

revision = "cj12345678901"
down_revision = "ci12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "service_module_relationships",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("source_service_id", sa.String(length=36), nullable=False),
        sa.Column("target_service_id", sa.String(length=36), nullable=False),
        sa.Column("relationship_type", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
        # MySQL rejects defaults on TEXT/BLOB columns.  The ORM supplies the
        # empty-string client default when a relationship is created.
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["source_service_id"], ["service_catalogue_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_service_id"], ["service_catalogue_items.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_service_id",
            "target_service_id",
            "relationship_type",
            name="uq_service_module_relationship",
        ),
    )
    op.create_index(
        "ix_service_module_relationships_source",
        "service_module_relationships",
        ["source_service_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_service_module_relationships_target",
        "service_module_relationships",
        ["target_service_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_service_module_relationships_type",
        "service_module_relationships",
        ["relationship_type", "status"],
        unique=False,
    )


def downgrade():
    for name in (
        "ix_service_module_relationships_type",
        "ix_service_module_relationships_target",
        "ix_service_module_relationships_source",
    ):
        op.drop_index(name, table_name="service_module_relationships")
    op.drop_table("service_module_relationships")
