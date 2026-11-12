"""Grant a test operator role only in the disposable module-browser database."""

import re
import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend import models as m  # noqa: E402
from backend.config import settings  # noqa: E402
from backend.db import SessionLocal  # noqa: E402
from backend.rbac import assign_role_to_user  # noqa: E402


def main():
    config = settings()
    url = make_url(config.database_url)
    if config.app_env != "testing" or url.get_backend_name() != "sqlite":
        raise SystemExit("Module fixture requires the isolated testing SQLite database")
    database = Path(url.database or "").resolve()
    if not database.is_relative_to((ROOT / ".runtime" / "tests").resolve()):
        raise SystemExit("Refusing to modify a database outside .runtime/tests")
    email = sys.argv[1] if len(sys.argv) == 2 else ""
    if not re.fullmatch(r"module-browser-[0-9]+@example\.com", email):
        raise SystemExit("Expected a disposable module-browser test account")
    with SessionLocal() as db:
        user = db.scalar(select(m.User).where(m.User.email == email))
        if not user or user.name != "Module Browser Operator" or user.organization_id:
            raise SystemExit("The isolated test must register its operator first")
        assign_role_to_user(db, user.id, "super_admin", is_primary=True)
        db.commit()


if __name__ == "__main__":
    main()
