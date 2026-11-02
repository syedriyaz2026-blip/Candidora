from alembic.config import Config
from alembic.script import ScriptDirectory


def test_migration_graph_has_one_deployable_head():
    config = Config("alembic.ini")
    script = ScriptDirectory.from_config(config)

    assert script.get_heads() == ["aq12345678901"]
    merge = script.get_revision("an12345678901")
    assert set(merge.down_revision) == {"am12345678901", "b12345678901"}
