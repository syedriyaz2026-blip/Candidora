"""Harden candidate onboarding documents and messaging controls."""

import sqlalchemy as sa
from alembic import op


revision = "aw12345678901"
down_revision = "av12345678901"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    existing_columns = {column["name"] for column in inspector.get_columns("employee_documents")}
    existing_indexes = {index["name"] for index in inspector.get_indexes("employee_documents")}
    existing_foreign_keys = {fk["name"] for fk in inspector.get_foreign_keys("employee_documents")}
    with op.batch_alter_table("employee_documents") as batch:
        if "onboarding_case_id" not in existing_columns:
            batch.add_column(sa.Column("onboarding_case_id", sa.String(36), nullable=True))
        if "version" not in existing_columns:
            batch.add_column(sa.Column("version", sa.Integer(), nullable=False, server_default="1"))
        if "supersedes_id" not in existing_columns:
            batch.add_column(sa.Column("supersedes_id", sa.String(36), nullable=True))
        # MySQL does not permit defaults on TEXT columns. Existing rows can
        # safely receive NULL; application writes normalize review notes to a
        # string when the document is reviewed.
        if "review_note" not in existing_columns:
            batch.add_column(sa.Column("review_note", sa.Text(), nullable=True))
        if "fk_employee_documents_onboarding_case_id" not in existing_foreign_keys:
            batch.create_foreign_key(
                "fk_employee_documents_onboarding_case_id",
                "candidate_onboarding_cases",
                ["onboarding_case_id"],
                ["id"],
                ondelete="SET NULL",
            )
        if "ix_employee_documents_onboarding_case_id" not in existing_indexes:
            batch.create_index("ix_employee_documents_onboarding_case_id", ["onboarding_case_id"], unique=False)
        if "ix_employee_documents_supersedes_id" not in existing_indexes:
            batch.create_index("ix_employee_documents_supersedes_id", ["supersedes_id"], unique=False)

    op.create_table(
        "candidate_onboarding_item_reviews",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("case_id", sa.String(36), nullable=False),
        sa.Column("item_key", sa.String(60), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("reviewer_user_id", sa.String(36), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["candidate_onboarding_cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewer_user_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index(
        "ix_onboarding_item_reviews_case_item",
        "candidate_onboarding_item_reviews",
        ["case_id", "item_key", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_candidate_onboarding_item_reviews_case_id",
        "candidate_onboarding_item_reviews",
        ["case_id"],
        unique=False,
    )
    op.create_index(
        "ix_candidate_onboarding_item_reviews_item_key",
        "candidate_onboarding_item_reviews",
        ["item_key"],
        unique=False,
    )
    op.create_index(
        "ix_candidate_onboarding_item_reviews_status",
        "candidate_onboarding_item_reviews",
        ["status"],
        unique=False,
    )
    op.create_index(
        "ix_candidate_onboarding_item_reviews_reviewer_user_id",
        "candidate_onboarding_item_reviews",
        ["reviewer_user_id"],
        unique=False,
    )

    op.create_table(
        "message_relationship_controls",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("other_user_id", sa.String(36), nullable=False),
        sa.Column("muted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("blocked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("reported", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("report_reason", sa.String(1000), nullable=False, server_default=""),
        sa.Column("reported_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["other_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "other_user_id"),
    )
    op.create_index("ix_message_relationship_controls_user_id", "message_relationship_controls", ["user_id"], unique=False)
    op.create_index(
        "ix_message_relationship_controls_other_user_id",
        "message_relationship_controls",
        ["other_user_id"],
        unique=False,
    )


def downgrade():
    op.drop_table("message_relationship_controls")
    op.drop_table("candidate_onboarding_item_reviews")
    inspector = sa.inspect(op.get_bind())
    existing_columns = {column["name"] for column in inspector.get_columns("employee_documents")}
    existing_indexes = {index["name"] for index in inspector.get_indexes("employee_documents")}
    existing_foreign_keys = {fk["name"] for fk in inspector.get_foreign_keys("employee_documents")}
    with op.batch_alter_table("employee_documents") as batch:
        if "fk_employee_documents_onboarding_case_id" in existing_foreign_keys:
            batch.drop_constraint("fk_employee_documents_onboarding_case_id", type_="foreignkey")
        for index_name in ("ix_employee_documents_supersedes_id", "ix_employee_documents_onboarding_case_id"):
            if index_name in existing_indexes:
                batch.drop_index(index_name)
        for name in ("review_note", "supersedes_id", "version", "onboarding_case_id"):
            if name in existing_columns:
                batch.drop_column(name)
