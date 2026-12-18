"""Publishing gold in one transaction (scripts/publish.py, v2 Phase 8 part C). No workspace: fakes only."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

import publish  # noqa: E402

PAIRS = [("gold_next.a", "gold.a"), ("gold_next.b", "gold.b")]
COLUMNS = {"a": [("id", "int", "the id"), ("n", "bigint", "rows")], "b": [("id", "int", "")]}


class FakeWarehouse:
    """Answers the metadata queries publish.run asks, and records every statement it executes."""

    def __init__(self, staged=None, live=None, managed=("a", "b"), staged_keys=(), live_keys=()):
        self.schemas = {"gold_next": staged or COLUMNS, "gold": live or COLUMNS}
        self.keys = {"gold_next": list(staged_keys), "gold": list(live_keys)}
        self.managed = set(managed)
        self.table_comments = {"gold_next": {"a": "table a", "b": ""}, "gold": {"a": "table a", "b": ""}}
        self.executed = []

    def query(self, sql):
        schema = sql.split("table_schema = '")[1].split("'")[0] if "table_schema" in sql else None
        if "information_schema.columns" in sql:
            return [
                [table, column, str(i + 1), dtype, comment]
                for table, cols in self.schemas[schema].items()
                for i, (column, dtype, comment) in enumerate(cols)
            ]
        if "information_schema.tables" in sql:
            return [[t, c] for t, c in self.table_comments[schema].items() if t in self.schemas[schema]]
        if "information_schema.table_constraints" in sql:
            return [list(k) for k in self.keys[schema]]
        if sql.startswith("SHOW TBLPROPERTIES"):
            table = sql.split(".")[-1].split()[0]
            return [["delta.feature.catalogManaged", "supported"]] if table in self.managed else []
        raise AssertionError(f"unexpected query: {sql}")

    def execute(self, sql):
        self.executed.append(sql)


def test_matching_schemas_publish_every_table_in_one_transaction():
    fake = FakeWarehouse()
    mode, reason = publish.run(PAIRS, fake.query, fake.execute)
    assert mode == "atomic", reason
    [block] = [s for s in fake.executed if s.startswith("BEGIN ATOMIC")]
    assert block == (
        "BEGIN ATOMIC\n"
        "  INSERT OVERWRITE gold.a SELECT * FROM gold_next.a;\n"
        "  INSERT OVERWRITE gold.b SELECT * FROM gold_next.b;\n"
        "END"
    )
    assert not any("DEEP CLONE" in s for s in fake.executed)


def test_tables_without_the_feature_get_it_before_the_transaction():
    fake = FakeWarehouse(managed=("a",))
    mode, _ = publish.run(PAIRS, fake.query, fake.execute)
    assert mode == "atomic"
    enable = "ALTER TABLE gold.b SET TBLPROPERTIES ('delta.feature.catalogManaged' = 'supported')"
    assert enable in fake.executed
    assert fake.executed.index(enable) < next(i for i, s in enumerate(fake.executed) if "BEGIN ATOMIC" in s)


def test_a_changed_column_a_missing_table_or_changed_keys_publish_table_by_table():
    changed = {**COLUMNS, "b": [("id", "bigint", "")]}
    missing = {"a": COLUMNS["a"]}
    for kwargs, why in [
        ({"staged": changed}, "columns of b"),
        ({"live": missing}, "b"),
        ({"staged_keys": [("a", "a_pk", "PRIMARY KEY")]}, "keys"),
    ]:
        mode, reason = publish.plan(*_metadata(FakeWarehouse(**kwargs)))
        assert mode == "table_by_table" and why in reason, (kwargs, reason)


def test_a_new_column_comment_is_copied_to_the_live_table():
    staged = {**COLUMNS, "a": [("id", "int", "the school's id"), ("n", "bigint", "rows")]}
    fake = FakeWarehouse(staged=staged)
    fake.table_comments["gold_next"]["b"] = "new table comment"
    publish.run(PAIRS, fake.query, fake.execute)
    assert "COMMENT ON COLUMN gold.a.id IS 'the school''s id'" in fake.executed
    assert "COMMENT ON TABLE gold.b IS 'new table comment'" in fake.executed
    assert not any("COMMENT ON COLUMN gold.a.n" in s for s in fake.executed)  # unchanged: left alone


def test_comments_change_only_after_the_data():
    staged = {**COLUMNS, "a": [("id", "int", "new"), ("n", "bigint", "rows")]}
    fake = FakeWarehouse(staged=staged)
    publish.run(PAIRS, fake.query, fake.execute)
    block = next(i for i, s in enumerate(fake.executed) if "BEGIN ATOMIC" in s)
    assert all(i > block for i, s in enumerate(fake.executed) if s.startswith("COMMENT"))


def _metadata(fake):
    return publish.read_metadata(PAIRS, fake.query)


def test_comments_naming_the_staging_schema_name_the_live_one_once_published():
    """Gold is staged by rewriting gold. to gold_next., comments included (rebuild rehearsal, 2026-12-18)."""
    staged = {**COLUMNS, "a": [("id", "int", "Join to gold_next.b."), ("n", "bigint", "rows")]}
    fake = FakeWarehouse(staged=staged)
    fake.table_comments["gold_next"]["b"] = "Built from gold_next.a; see gold_next.a."
    publish.run(PAIRS, fake.query, fake.execute)
    comments = [s for s in fake.executed if s.startswith("COMMENT")]
    assert comments == [
        "COMMENT ON COLUMN gold.a.id IS 'Join to gold.b.'",
        "COMMENT ON TABLE gold.b IS 'Built from gold.a; see gold.a.'",
    ]
    live = {**COLUMNS, "a": [("id", "int", "Join to gold.b."), ("n", "bigint", "rows")]}
    fake = FakeWarehouse(staged=staged, live=live)  # already published: nothing to change
    publish.run(PAIRS, fake.query, fake.execute)
    assert not any(s.startswith("COMMENT") for s in fake.executed)


def test_a_prefixed_staging_name_is_rewritten_but_a_longer_one_is_left_alone():
    assert publish.live_wording("see r8_gold_next.a", "r8_gold_next", "r8_gold") == "see r8_gold.a"
    assert publish.live_wording("see r8_gold_next.a", "gold_next", "gold") == "see r8_gold_next.a"


def test_table_by_table_names_the_live_schema_in_the_copied_comments():
    staged = {"a": [("id", "bigint", "Join to gold_next.b.")], "b": [("id", "int", "")]}
    fake = FakeWarehouse(staged=staged)

    def deep_clone():  # the copy brings gold_next's comments along as they are
        fake.schemas["gold"] = {table: list(cols) for table, cols in staged.items()}

    mode, _ = publish.run(PAIRS, fake.query, fake.execute, table_by_table=deep_clone)
    assert mode == "table_by_table"
    assert "COMMENT ON COLUMN gold.a.id IS 'Join to gold.b.'" in fake.executed


def test_table_by_table_runs_the_old_copy_then_switches_the_feature_on():
    fake = FakeWarehouse(staged={**COLUMNS, "b": [("id", "bigint", "")]}, managed=())
    copied = []
    mode, reason = publish.run(PAIRS, fake.query, fake.execute, table_by_table=lambda: copied.append(True))
    assert mode == "table_by_table" and copied == [True]
    assert not any("BEGIN ATOMIC" in s for s in fake.executed)
    assert fake.executed == [
        "ALTER TABLE gold.a SET TBLPROPERTIES ('delta.feature.catalogManaged' = 'supported')",
        "ALTER TABLE gold.b SET TBLPROPERTIES ('delta.feature.catalogManaged' = 'supported')",
    ]
