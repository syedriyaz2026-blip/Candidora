"""Enforce semantic question uniqueness at the database boundary."""

from alembic import op
from sqlalchemy import inspect

revision = "cg12345678901"
down_revision = "bf12345678901"
branch_labels = None
depends_on = None


def upgrade():
    # SQLite cannot add a table constraint with ALTER TABLE. Test databases
    # receive the constraint from Base.metadata; production MySQL receives it
    # here during the deploy migration.
    if op.get_bind().dialect.name == "sqlite":
        return
    inspector = inspect(op.get_bind())
    question_constraints = {item.get("name") for item in inspector.get_unique_constraints("question_bank")}
    fingerprint_constraints = {item.get("name") for item in inspector.get_unique_constraints("question_fingerprints")}
    if "uq_question_bank_semantic_fingerprint" not in question_constraints:
        op.create_unique_constraint(
            "uq_question_bank_semantic_fingerprint", "question_bank", ["semantic_fingerprint"]
        )
    if "uq_question_fingerprints_semantic_fingerprint" not in fingerprint_constraints:
        op.create_unique_constraint(
            "uq_question_fingerprints_semantic_fingerprint", "question_fingerprints", ["semantic_fingerprint"]
        )


def downgrade():
    if op.get_bind().dialect.name == "sqlite":
        return
    op.drop_constraint("uq_question_fingerprints_semantic_fingerprint", "question_fingerprints", type_="unique")
    op.drop_constraint("uq_question_bank_semantic_fingerprint", "question_bank", type_="unique")
