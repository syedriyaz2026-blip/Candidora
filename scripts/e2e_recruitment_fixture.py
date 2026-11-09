"""Narrow local fixture for recruitment browser journeys.

This helper never creates users or grants roles. It may only approve disposable
accounts that the Playwright test has already registered, moderate jobs owned by
those accounts, or remove that synthetic data afterwards.
"""

import argparse
import re
import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.engine import make_url

WORKSPACE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKSPACE))

from backend import models as m  # noqa: E402
from backend.config import ROOT, settings  # noqa: E402
from backend.db import Base, SessionLocal  # noqa: E402

TEST_EMAIL = re.compile(r"^recruitment-browser-[a-z0-9-]+@example\.com$")
DISPOSABLE_NAME_PREFIX = "Recruitment Browser "


def require_safe_database() -> None:
    config = settings()
    if config.app_env.casefold() == "production":
        raise SystemExit("Recruitment E2E fixtures are forbidden in production")

    url = make_url(config.database_url)
    database = url.database or ""
    if url.get_backend_name() == "sqlite":
        target = Path(database)
        if not target.is_absolute():
            target = ROOT / target
        target = target.resolve()
        development_db = (ROOT / ".runtime" / "dev.db").resolve()
        test_directory = (ROOT / ".runtime" / "tests").resolve()
        if target != development_db and not target.is_relative_to(test_directory):
            raise SystemExit(f"Refusing recruitment fixture database: {target}")
    elif not database.endswith("_test"):
        raise SystemExit("Recruitment fixtures require a database name ending in _test")


def require_test_user(db, email: str) -> m.User:
    normalized = email.strip().casefold()
    if not TEST_EMAIL.fullmatch(normalized):
        raise SystemExit("Fixture email must match recruitment-browser-*@example.com")
    user = db.scalar(select(m.User).where(m.User.email == normalized))
    if not user:
        raise SystemExit("The disposable browser user must be registered before fixture setup")
    return user


def require_disposable_organization(db, user: m.User) -> m.Organization:
    organization = db.get(m.Organization, user.organization_id) if user.organization_id else None
    if not organization or not organization.name.startswith(DISPOSABLE_NAME_PREFIX):
        raise SystemExit("Company fixture requires a disposable Recruitment Browser organization")
    tenant_users = db.scalars(select(m.User).where(m.User.organization_id == organization.id)).all()
    if any(member.id != user.id or not TEST_EMAIL.fullmatch(member.email.casefold()) for member in tenant_users):
        raise SystemExit("Refusing to mutate an organization shared with another user")
    return organization


def require_disposable_agency(db, user: m.User) -> m.Agency:
    agency = db.scalar(select(m.Agency).where(m.Agency.owner_user_id == user.id))
    if not agency or not agency.name.startswith(DISPOSABLE_NAME_PREFIX):
        raise SystemExit("Agency fixture requires a disposable Recruitment Browser agency")
    memberships = db.scalars(select(m.AgencyMember).where(m.AgencyMember.agency_id == agency.id)).all()
    if any(member.user_id != user.id for member in memberships):
        raise SystemExit("Refusing to mutate an agency shared with another member")
    return agency


def approve_employer(db, email: str, kind: str) -> None:
    user = require_test_user(db, email)
    if user.account_type != kind:
        raise SystemExit(f"Expected {kind} account, found {user.account_type}")
    if kind == "company":
        organization = require_disposable_organization(db, user)
        organization.status = "APPROVED"
    else:
        agency = require_disposable_agency(db, user)
        agency.status = "APPROVED"
        user.agency_status = "APPROVED"
    db.commit()


def moderate_job(db, email: str, job_id: str, state: str) -> None:
    user = require_test_user(db, email)
    job = db.scalar(select(m.Job).where(m.Job.id == job_id, m.Job.user_id == user.id))
    if not job or job.posting_type not in {"COMPANY", "AGENCY"}:
        raise SystemExit("Fixture job is not owned by the disposable employer")
    if job.lifecycle_status != "PENDING_REVIEW":
        raise SystemExit(f"Expected PENDING_REVIEW job, found {job.lifecycle_status}")

    job.approval_status = "APPROVED"
    if state == "APPROVED":
        job.lifecycle_status = "APPROVED"
        job.reviewed_at = m.utcnow()
    else:
        job.lifecycle_status = "PUBLISHED"
        job.published_at = m.utcnow()
    db.commit()


def cleanup(db, email: str) -> None:
    user = require_test_user(db, email)
    organization = require_disposable_organization(db, user) if user.organization_id else None
    agency = (
        require_disposable_agency(db, user)
        if db.scalar(select(m.Agency.id).where(m.Agency.owner_user_id == user.id))
        else None
    )
    subscriber_ids = [row.id for row in (organization, agency) if row]
    for subscription in db.scalars(
        select(m.Subscription).where(m.Subscription.subscriber_id.in_(subscriber_ids))
    ).all():
        db.delete(subscription)
    # Disposable browser users can be reviewers, decision actors, recruiters,
    # or contract authors. Those audit/provenance FKs intentionally use
    # RESTRICT, so remove only the user's restricted child rows before the
    # user itself is deleted. Cascading rows remain owned by their normal
    # parent records and are handled by the database.
    for table in Base.metadata.tables.values():
        for foreign_key in table.foreign_keys:
            if foreign_key.target_fullname != "users.id" or foreign_key.ondelete not in {None, "RESTRICT", "NO ACTION"}:
                continue
            db.execute(table.delete().where(table.c[foreign_key.parent.name] == user.id))
    db.delete(user)
    db.flush()
    if organization and db.get(m.Organization, organization.id):
        db.delete(organization)
    db.commit()


def main() -> None:
    parser = argparse.ArgumentParser()
    subcommands = parser.add_subparsers(dest="command", required=True)

    subcommands.add_parser("check-environment")

    approve = subcommands.add_parser("approve-employer")
    approve.add_argument("--email", required=True)
    approve.add_argument("--kind", choices=("company", "agency"), required=True)

    moderate = subcommands.add_parser("moderate-job")
    moderate.add_argument("--email", required=True)
    moderate.add_argument("--job-id", required=True)
    moderate.add_argument("--state", choices=("APPROVED", "PUBLISHED"), required=True)

    remove = subcommands.add_parser("cleanup")
    remove.add_argument("--email", required=True)

    args = parser.parse_args()
    require_safe_database()
    print("recruitment fixture: environment guard passed", file=sys.stderr, flush=True)
    if args.command == "check-environment":
        return
    with SessionLocal() as db:
        print("recruitment fixture: database session opened", file=sys.stderr, flush=True)
        if args.command == "approve-employer":
            approve_employer(db, args.email, args.kind)
        elif args.command == "moderate-job":
            moderate_job(db, args.email, args.job_id, args.state)
        else:
            cleanup(db, args.email)
        print("recruitment fixture: commit completed", file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
