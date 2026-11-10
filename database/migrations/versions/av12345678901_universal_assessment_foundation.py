"""Add universal role taxonomy and assessment foundation tables."""

from alembic import op

from backend import models as m

revision = "bf12345678901"
down_revision = "be12345678901"
branch_labels = None
depends_on = None


TABLES = [
    m.UniversalIndustry.__table__,
    m.UniversalJobFamily.__table__,
    m.UniversalJobRole.__table__,
    m.UniversalJobRoleAlias.__table__,
    m.UniversalJobRoleVersion.__table__,
    m.UniversalSubjectCategory.__table__,
    m.UniversalSubject.__table__,
    m.UniversalSubjectTopic.__table__,
    m.UniversalSubjectSubtopic.__table__,
    m.UniversalSkill.__table__,
    m.UniversalSkillAlias.__table__,
    m.UniversalExperienceLevel.__table__,
    m.UniversalRoleSubjectMapping.__table__,
    m.UniversalRoleSkillMapping.__table__,
    m.UniversalRoleExperienceMapping.__table__,
    m.UniversalRoleCompetency.__table__,
    m.AssessmentTemplate.__table__,
    m.AssessmentSection.__table__,
    m.AssessmentRoleMapping.__table__,
    m.AssessmentDifficultyMapping.__table__,
    m.AssessmentExperienceMapping.__table__,
    m.AssessmentScoringRule.__table__,
    m.QuestionType.__table__,
    m.QuestionBank.__table__,
    m.QuestionVersion.__table__,
    m.QuestionOption.__table__,
    m.QuestionFingerprint.__table__,
    m.QuestionRubric.__table__,
    m.QuestionValidationRecord.__table__,
    m.QuestionApprovalRecord.__table__,
    m.QuestionUsageHistory.__table__,
    m.QuestionInventoryTarget.__table__,
    m.QuestionGenerationJob.__table__,
    m.QuestionGenerationLog.__table__,
    m.CodingProblem.__table__,
    m.CodingTestCase.__table__,
    m.PracticalAssessmentTemplate.__table__,
    m.InterviewQuestion.__table__,
    m.CandidateResponse.__table__,
    m.CandidateScore.__table__,
    m.CommunicationAssessment.__table__,
    m.PracticalAssessment.__table__,
    m.ProctoringSession.__table__,
    m.ProctoringIncident.__table__,
    m.CandidateConsentRecord.__table__,
    m.IdentityVerificationRecord.__table__,
    m.HRInterviewReview.__table__,
]


def upgrade():
    bind = op.get_bind()
    for table in TABLES:
        table.create(bind=bind, checkfirst=True)
    # Jobs predate the universal catalogue, so the nullable link is added
    # after the catalogue tables exist.  This keeps existing job records valid.
    from sqlalchemy import Column, String
    from sqlalchemy import inspect

    if "universal_role_id" not in {column["name"] for column in inspect(bind).get_columns("jobs")}: 
        op.add_column("jobs", Column("universal_role_id", String(36), nullable=True))
        op.create_index("ix_jobs_universal_role_id", "jobs", ["universal_role_id"])
        if bind.dialect.name != "sqlite":
            op.create_foreign_key(
                "fk_jobs_universal_role_id",
                "jobs",
                "universal_job_roles",
                ["universal_role_id"],
                ["id"],
                ondelete="SET NULL",
            )


def downgrade():
    bind = op.get_bind()
    from sqlalchemy import inspect

    if "universal_role_id" in {column["name"] for column in inspect(bind).get_columns("jobs")}: 
        if bind.dialect.name != "sqlite":
            op.drop_constraint("fk_jobs_universal_role_id", "jobs", type_="foreignkey")
        op.drop_index("ix_jobs_universal_role_id", table_name="jobs")
        op.drop_column("jobs", "universal_role_id")
    for table in reversed(TABLES):
        table.drop(bind=bind, checkfirst=True)
