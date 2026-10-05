from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from backend.config import settings


class Base(DeclarativeBase):
    pass


_config = settings()
_engine_options = {
    "pool_pre_ping": True,
    "echo": _config.db_echo,
    "connect_args": {"check_same_thread": False} if _config.database_url.startswith("sqlite") else {},
}
if _config.database_url.startswith("mysql"):
    _engine_options.update(
        pool_size=_config.db_pool_size,
        max_overflow=_config.db_max_overflow,
        pool_timeout=_config.db_pool_timeout,
        pool_recycle=_config.db_pool_recycle,
        pool_use_lifo=True,
        isolation_level="READ COMMITTED",
    )

engine = create_engine(_config.database_url, **_engine_options)
if engine.dialect.name == "sqlite":

    @event.listens_for(engine, "connect")
    def sqlite_constraints(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=10000")


SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db():
    with SessionLocal() as session:
        yield session
