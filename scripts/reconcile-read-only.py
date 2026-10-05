"""Read-only cross-domain reconciliation for an explicitly approved target.

This command never repairs, deletes, migrates, or writes application data. It
requires two explicit environment confirmations before opening a database
session and emits identifiers/counts only, never resume contents or secrets.
"""

import json
import os
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
if os.environ.get("RECONCILE_READ_ONLY") != "YES":
    raise SystemExit("Refusing to run: set RECONCILE_READ_ONLY=YES explicitly")
target = os.environ.get("RECONCILE_TARGET_LABEL", "")
if not target:
    raise SystemExit("Refusing to run: set RECONCILE_TARGET_LABEL to an approved environment label")
if os.environ.get("RECONCILE_APPROVAL") != "READ_ONLY_APPROVED":
    raise SystemExit("Refusing to run: set RECONCILE_APPROVAL=READ_ONLY_APPROVED explicitly")

from backend import models as m  # noqa: E402
from backend.config import settings  # noqa: E402
from backend.db import SessionLocal  # noqa: E402


def count(db, model):
    return int(db.scalar(select(func.count()).select_from(model)) or 0)


def main():
    config = settings()
    url = make_url(config.database_url)
    result = {
        "target": target,
        "database": {
            "backend": url.get_backend_name(),
            "host": url.host or "local",
            "port": url.port,
            "database": url.database,
        },
        "mode": "read-only",
        "checks": [],
    }
    with SessionLocal() as db:
        for name, model in (
            ("users", m.User),
            ("agencies", m.Agency),
            ("agency_members", m.AgencyMember),
            ("jobs", m.Job),
            ("applications", m.Application),
            ("resumes", m.Resume),
            ("resume_versions", m.ResumeVersion),
            ("interviews", m.InterviewSession),
            ("notifications", m.Notification),
            ("tasks", m.Task),
            ("audit", m.Audit),
        ):
            result["checks"].append({"rule": f"count:{name}", "status": "OBSERVED", "count": count(db, model)})

        missing_files = []
        for row in db.scalars(select(m.Resume.id, m.Resume.storage_key)).yield_per(200):
            resume_id, storage_key = row
            if not (config.storage_path / storage_key).is_file():
                missing_files.append({"resume_id": resume_id, "storage_key": storage_key})
        result["checks"].append(
            {
                "rule": "resume.metadata_requires_storage_object",
                "status": "VIOLATION" if missing_files else "PASS",
                "count": len(missing_files),
                "records": missing_files[:100],
                "truncated": len(missing_files) > 100,
            }
        )

        duplicate_memberships = db.execute(
            select(m.AgencyMember.agency_id, m.AgencyMember.user_id, func.count())
            .group_by(m.AgencyMember.agency_id, m.AgencyMember.user_id)
            .having(func.count() > 1)
        ).all()
        result["checks"].append(
            {
                "rule": "agency_membership.unique_agency_user",
                "status": "VIOLATION" if duplicate_memberships else "PASS",
                "count": len(duplicate_memberships),
            }
        )
    print(json.dumps(result, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
