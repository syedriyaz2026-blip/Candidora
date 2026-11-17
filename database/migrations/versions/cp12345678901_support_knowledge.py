"""Add tenant-scoped support knowledge articles and immutable versions."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import DATETIME

revision = "cp12345678901"
down_revision = "co12345678901"
branch_labels = None
depends_on = None


def record_columns():
    timestamp = sa.DateTime().with_variant(DATETIME(fsp=6), "mysql")
    return [sa.Column("id", sa.String(36), primary_key=True), sa.Column("created_at", timestamp, nullable=False), sa.Column("updated_at", timestamp, nullable=False)]


def upgrade():
    timestamp = sa.DateTime().with_variant(DATETIME(fsp=6), "mysql")
    op.create_table(
        "support_knowledge_articles", *record_columns(),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE")),
        sa.Column("agency_id", sa.String(36), sa.ForeignKey("agencies.id", ondelete="CASCADE")),
        sa.Column("author_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("title", sa.String(180), nullable=False), sa.Column("slug", sa.String(180), nullable=False),
        sa.Column("category", sa.String(60), nullable=False, server_default="GENERAL"),
        sa.Column("status", sa.String(20), nullable=False, server_default="DRAFT"),
        sa.Column("visibility", sa.String(10), nullable=False, server_default="TENANT"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.UniqueConstraint("organization_id", "agency_id", "slug"),
        sa.CheckConstraint("status IN ('DRAFT','IN_REVIEW','PUBLISHED','ARCHIVED')", name="ck_support_knowledge_status"),
        sa.CheckConstraint("visibility IN ('TENANT','PUBLIC')", name="ck_support_knowledge_visibility"),
        sa.CheckConstraint("version >= 1", name="ck_support_knowledge_version"),
        sa.CheckConstraint("organization_id IS NULL OR agency_id IS NULL", name="ck_support_knowledge_single_tenant"),
    )
    for name, columns in {
        "ix_support_knowledge_articles_created_at": ["created_at"],
        "ix_support_knowledge_articles_organization_id": ["organization_id"],
        "ix_support_knowledge_articles_agency_id": ["agency_id"],
        "ix_support_knowledge_articles_author_id": ["author_id"],
        "ix_support_knowledge_tenant_status": ["organization_id", "agency_id", "status", "updated_at"],
    }.items(): op.create_index(name, "support_knowledge_articles", columns)
    op.create_table(
        "support_knowledge_versions", *record_columns(),
        sa.Column("article_id", sa.String(36), sa.ForeignKey("support_knowledge_articles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False), sa.Column("summary", sa.String(320), nullable=False, server_default=""),
        sa.Column("body", sa.Text(), nullable=False), sa.Column("published_at", timestamp),
        sa.UniqueConstraint("article_id", "version_number"),
    )
    for name, columns in {
        "ix_support_knowledge_versions_created_at": ["created_at"],
        "ix_support_knowledge_versions_article_id": ["article_id"],
        "ix_support_knowledge_versions_author_id": ["author_id"],
        "ix_support_knowledge_versions_article": ["article_id", "version_number"],
    }.items(): op.create_index(name, "support_knowledge_versions", columns)


def downgrade():
    op.drop_table("support_knowledge_versions")
    op.drop_table("support_knowledge_articles")
