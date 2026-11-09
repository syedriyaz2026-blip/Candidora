"""Prevent duplicate reviewer submissions for one interview session."""

import sqlalchemy as sa
from alembic import op


revision = "bc12345678901"
down_revision = "bb12345678901"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    constraints = {item.get("name") for item in inspector.get_unique_constraints("interview_reviews")}
    if "uq_interview_reviews_session_reviewer" not in constraints:
        with op.batch_alter_table("interview_reviews") as batch:
            batch.create_unique_constraint(
                "uq_interview_reviews_session_reviewer",
                ["session_id", "reviewer_user_id"],
            )


def downgrade():
    inspector = sa.inspect(op.get_bind())
    constraints = {item.get("name") for item in inspector.get_unique_constraints("interview_reviews")}
    if "uq_interview_reviews_session_reviewer" in constraints:
        with op.batch_alter_table("interview_reviews") as batch:
            batch.drop_constraint("uq_interview_reviews_session_reviewer", type_="unique")
