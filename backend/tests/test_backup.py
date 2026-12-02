"""
Backup and restore. Uses throwaway databases (recruittrack_test_xxxxxxxx_bak) and a temporary folder;
the development and demo databases are never used here.
"""
import json
import signal
import uuid
from datetime import datetime

import pytest
from pymongo import MongoClient
from sqlalchemy import create_engine

from conftest import needs_databases

from backend.database.mongo import EXPERIENCES_VALIDATOR
from scripts import backup as bk
from scripts import demo, restore as rs
from scripts.demo_data import MONGO_DOCS


@pytest.fixture
def db(monkeypatch):
    name = f"recruittrack_test_{uuid.uuid4().hex[:8]}_bak"
    url, mongo = bk.connections(name)
    monkeypatch.setattr(rs, "server_is_running", lambda: False)  # the development server may be running
    client = MongoClient(mongo)
    try:
        rs.recreate(url)
        engine = create_engine(url)
        with engine.begin() as c:
            kind = lambda s: s.split(None, 1)[0].upper()
            for s in ([s for s in demo.sql_file("sql/dev_stubs.sql") if kind(s) == "CREATE"]
                      + demo.sql_file("sql/person2_tables.sql") + demo.sql_file("sql/person2_programs.sql")
                      + [s for s in demo.sql_file("docs/recruittrack_schema_and_data.sql") if kind(s) == "INSERT"]):
                c.exec_driver_sql(s)
            c.exec_driver_sql("UPDATE companies SET description = 'Ünïcode ₹ ''quote''; -- not a comment' WHERE company_id = 1")
            c.exec_driver_sql("UPDATE student_experiences SET moderation_status='approved', moderated_by=1 WHERE experience_id=2")
        engine.dispose()
        col = client[name].create_collection("experiences", validator=EXPERIENCES_VALIDATOR)
        col.insert_many([{**d, "created_at": datetime(2026, 12, 1, 10, 30, 0, 123000), "questions": ["₹ – “q”"]} for d in MONGO_DOCS])
        yield name
    finally:
        rs.drop(url)
        client.drop_database(name)


def everything(name):
    """Every row and document, plus the programs and the MongoDB rules."""
    url, mongo = bk.connections(name)
    counts, programs, _ = bk.count_rows(url)
    engine = create_engine(url)
    with engine.connect() as c:
        data = {t: sorted(map(repr, c.exec_driver_sql(f"SELECT * FROM `{t}`").all())) for t in counts}
        trigger = c.exec_driver_sql("SELECT ACTION_STATEMENT FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA = DATABASE()").scalar()
    engine.dispose()
    col = MongoClient(mongo)[name]["experiences"]
    return data, programs, trigger, list(col.find().sort("_id", 1))


def wreck(name):
    url, mongo = bk.connections(name)
    engine = create_engine(url)
    with engine.begin() as c:
        for s in ("DROP TRIGGER trg_experience_moderation_log", "DROP VIEW v_assessment_details", "DELETE FROM moderation_log",
                  "DELETE FROM applications", "UPDATE companies SET name = 'Wrong' WHERE company_id = 1", "CREATE TABLE extra (x INT)"):
            c.exec_driver_sql(s)
    engine.dispose()
    col = MongoClient(mongo)[name]["experiences"]
    col.delete_one({"experience_id": 3})
    col.update_one({"experience_id": 1}, {"$set": {"text": "wrong"}})


# --- round trip -----------------------------------------------------------------

@needs_databases
def test_restore_brings_back_exactly_what_was_backed_up(db, tmp_path):
    original = everything(db)
    stamp, unmatched = bk.backup(db, tmp_path)
    assert unmatched == []
    wreck(db)
    wrecked = everything(db)
    assert wrecked != original

    before = rs.restore(stamp, rs.PHRASE, db, tmp_path)

    assert everything(db) == original  # every value, type, date, trigger, view, procedure
    url, mongo = bk.connections(db)
    col = MongoClient(mongo)[db]["experiences"]
    assert col.options()["validator"] == EXPERIENCES_VALIDATOR
    assert col.index_information()["uq_experience_id"]["unique"]
    engine = create_engine(url)
    with engine.begin() as c:  # the trigger works again and AUTO_INCREMENT continues
        c.exec_driver_sql("UPDATE student_experiences SET moderation_status='rejected' WHERE experience_id=4")
        assert c.exec_driver_sql("SELECT COUNT(*) FROM moderation_log WHERE experience_id=4").scalar() == 1
    engine.dispose()

    rs.restore(before, rs.PHRASE, db, tmp_path)  # a wrong restore can itself be undone
    assert everything(db) == wrecked


@needs_databases
def test_backup_file_names_and_content(db, tmp_path):
    stamp, _ = bk.backup(db, tmp_path)
    assert stamp.startswith(f"{db}_{datetime.now():%Y-%m-%d}_")
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(f"{stamp}_{k}" for k in ("mysql.sql", "experiences.jsonl", "info.json"))
    dump = (tmp_path / f"{stamp}_mysql.sql").read_text(encoding="utf-8")
    for needed in ("trg_experience_moderation_log", "v_assessment_details", "sp_fallback_companies"):
        assert needed in dump
    assert f"`{db}`." not in dump and "USE `" not in dump  # tied to no database name
    lines = (tmp_path / f"{stamp}_experiences.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(x)["experience_id"]["$numberInt"] for x in lines] == ["1", "2", "3", "4"]
    url, _ = bk.connections(db)
    for p in tmp_path.iterdir():
        assert not url.password or url.password not in p.read_text(encoding="utf-8")


@needs_databases
def test_ids_in_only_one_database_are_reported(db, tmp_path):
    MongoClient(bk.connections(db)[1])[db]["experiences"].delete_one({"experience_id": 3})
    assert bk.backup(db, tmp_path)[1] == [3]


@needs_databases
def test_checking_a_backup_changes_nothing_and_leaves_no_scratch_database(db, tmp_path):
    stamp, _ = bk.backup(db, tmp_path)
    wreck(db)
    state = everything(db)
    rs.read_backup(stamp, db, tmp_path)
    assert everything(db) == state
    engine = create_engine(bk.connections(db)[0].set(database="information_schema"))
    with engine.connect() as c:
        left = [r[0] for r in c.exec_driver_sql("SHOW DATABASES LIKE 'recruittrack%%bak'")]
    engine.dispose()
    assert left == [db]


# --- refusals: nothing may change -------------------------------------------------

def damage(path, text):
    path.write_text(text, encoding="utf-8")


@needs_databases
@pytest.mark.parametrize("how", ["server running", "changed dump", "changed documents",
                                 "missing file", "other database", "dump switches database", "dump is broken"])
def test_refused_restores_change_nothing(db, tmp_path, monkeypatch, how):
    stamp, _ = bk.backup(db, tmp_path)
    dump, docs, info = (tmp_path / f"{stamp}_{k}" for k in ("mysql.sql", "experiences.jsonl", "info.json"))
    confirmation = rs.PHRASE

    def resign():  # a file that was changed together with its checksum
        data = json.loads(info.read_text())
        data["sha256"]["mysql.sql"] = bk.sha256(dump)
        info.write_text(json.dumps(data))

    if how == "server running":
        monkeypatch.setattr(rs, "server_is_running", lambda: True)
    elif how == "changed dump":
        damage(dump, dump.read_text(encoding="utf-8") + "\nDELETE FROM companies;")
    elif how == "changed documents":
        damage(docs, "")
    elif how == "missing file":
        docs.unlink()
    elif how == "other database":
        info.write_text(info.read_text().replace(f'"database": "{db}"', '"database": "recruittrack"'))
    elif how == "dump switches database":
        damage(dump, "USE recruittrack;\n" + dump.read_text(encoding="utf-8"))
        resign()
    else:
        damage(dump, dump.read_text(encoding="utf-8") + "\nTHIS IS NOT SQL;")
        resign()
    state = everything(db)
    with pytest.raises(bk.Refused):
        rs.restore(stamp, confirmation, db, tmp_path)
    assert everything(db) == state
    assert not list(tmp_path.glob("*_before_restore*"))


@needs_databases
def test_a_failed_backup_leaves_no_files(db, tmp_path, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(bk, "count_rows", broken)
    with pytest.raises(RuntimeError):
        bk.backup(db, tmp_path)
    assert list(tmp_path.iterdir()) == []


# --- safety: no connection may be opened in these tests ----------------------------

FORBIDDEN = ["recruittrack_demo", "recruittrack_merged_demo", "recruittrack", "recruittrack_test_00000000_demo", "mysql", "",
             "recruittrack_merged2", "recruittrack_merged`; DROP DATABASE x"]


@pytest.fixture
def no_connections(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("the guard let a forbidden database through")

    for module in (bk, rs):
        monkeypatch.setattr(module, "create_engine", blocked)
        monkeypatch.setattr(module, "MongoClient", blocked)
        monkeypatch.setattr(module.subprocess, "run", blocked)
    monkeypatch.setattr(rs, "server_is_running", lambda: False)


@pytest.mark.parametrize("name", FORBIDDEN)
def test_demo_and_other_databases_are_refused(name, no_connections, tmp_path):
    with pytest.raises(bk.Refused):
        bk.backup(name, tmp_path)
    with pytest.raises(bk.Refused):
        rs.restore("x", rs.PHRASE, name, tmp_path)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("var, value", [
    ("MYSQL_URL", "mysql+pymysql://u:p@x.mysql.database.azure.com/recruittrack"), ("MONGO_URI", "mongodb+srv://u:p@c.mongodb.net/")])
def test_other_computers_are_refused(monkeypatch, no_connections, tmp_path, var, value):
    monkeypatch.setenv(var, value)
    with pytest.raises(bk.Refused):
        bk.backup(bk.DB, tmp_path)


def test_the_development_database_is_the_merged_one():
    assert bk.DB == "recruittrack_merged"


def test_latest_ignores_backups_of_other_databases(tmp_path):
    for name in ("recruittrack_2026-12-01_143000", "recruittrack_merged_demo_2026-12-01_143000",
                 "recruittrack_merged_2026-11-30_120000", "recruittrack_merged_2026-11-30_120000_before_restore"):
        (tmp_path / f"{name}_info.json").write_text("{}")
    assert bk.stamps(tmp_path) == ["recruittrack_merged_2026-11-30_120000",
                                   "recruittrack_merged_2026-11-30_120000_before_restore"]


def test_backups_folder_is_git_ignored():
    assert "backups/" in (bk.ROOT / ".gitignore").read_text().splitlines()


# --- the confirmation --------------------------------------------------------------

def ctrl_c(*args, **kwargs):
    raise KeyboardInterrupt


def run_main(db, tmp_path, answer, *args):
    """Run the command like a user would; answer is typed at the question."""
    def ask(prompt):
        print(prompt)
        if isinstance(answer, type):
            raise answer
        return answer

    return rs.main(["latest", *args], db, tmp_path, ask)


ANSWERS = ["recruittrack", "no", "", "yes", "replace my data", "REPLACE MY DATA ", " REPLACE MY DATA", "REPLACE  MY DATA",
           "REPLACE MY DATA!", KeyboardInterrupt, EOFError]


@needs_databases
def test_any_other_answer_changes_nothing(db, tmp_path, capsys, monkeypatch):
    stamp, _ = bk.backup(db, tmp_path)
    wreck(db)  # so that a restore WOULD change something
    state, files = everything(db), sorted(tmp_path.iterdir())
    checked = rs.read_backup(stamp, db, tmp_path)  # slow (scratch database) and tested elsewhere: once is enough
    monkeypatch.setattr(rs, "read_backup", lambda *args: checked)
    for answer in ANSWERS:
        assert run_main(db, tmp_path, answer) == 1, answer
        assert everything(db) == state, answer
        assert sorted(tmp_path.iterdir()) == files, answer
        out = capsys.readouterr().out
        assert "STOPPED: not confirmed; nothing was changed." in out and "Restored" not in out, answer


@needs_databases
def test_the_exact_phrase_restores(db, tmp_path, capsys):
    original = everything(db)
    bk.backup(db, tmp_path)
    wreck(db)
    assert run_main(db, tmp_path, "REPLACE MY DATA") == 0
    assert everything(db) == original
    assert "Restored." in capsys.readouterr().out


@needs_databases
def test_the_function_itself_also_needs_the_exact_phrase(db, tmp_path):
    stamp, _ = bk.backup(db, tmp_path)
    state = everything(db)
    for answer in (a for a in ANSWERS if isinstance(a, str)):
        with pytest.raises(bk.Refused):
            rs.restore(stamp, answer, db, tmp_path)
    assert everything(db) == state


@needs_databases
@pytest.mark.parametrize("where", ["load_dump", "backup"])
def test_ctrl_c_during_the_preparation_changes_nothing(db, tmp_path, monkeypatch, capsys, where):
    bk.backup(db, tmp_path)
    wreck(db)
    state, files = everything(db), sorted(tmp_path.iterdir())
    monkeypatch.setattr(rs, where, ctrl_c)
    assert run_main(db, tmp_path, "REPLACE MY DATA") == 1
    assert everything(db) == state and sorted(tmp_path.iterdir()) == files
    assert "nothing was changed" in capsys.readouterr().out


def test_ctrl_c_is_ignored_while_data_is_replaced_and_works_again_afterwards():
    with rs.uninterrupted():
        signal.raise_signal(signal.SIGINT)  # what Ctrl+C sends
    with pytest.raises(KeyboardInterrupt):
        signal.raise_signal(signal.SIGINT)


@needs_databases
def test_the_replacement_runs_inside_the_protected_part(db, tmp_path, monkeypatch):
    original = everything(db)
    stamp, _ = bk.backup(db, tmp_path)
    wreck(db)
    real = rs.recreate

    def recreate_and_press_ctrl_c(url):
        real(url)
        if url.database == db:  # the real one, not the scratch database
            signal.raise_signal(signal.SIGINT)

    monkeypatch.setattr(rs, "recreate", recreate_and_press_ctrl_c)
    rs.restore(stamp, rs.PHRASE, db, tmp_path)
    assert everything(db) == original


# --- what would change ---------------------------------------------------------------

@needs_databases
def test_shows_what_would_change_per_table(db, tmp_path, capsys):
    bk.backup(db, tmp_path)
    wreck(db)
    run_main(db, tmp_path, "no")
    lines = [" ".join(l.split()) for l in capsys.readouterr().out.splitlines()]
    assert "companies: 1 removed, 1 comes back" in lines  # a changed row = old version back, new version removed
    assert "applications: 0 removed, 8 come back" in lines
    assert "moderation_log: 0 removed, 1 comes back" in lines
    assert "MongoDB experiences: 1 removed, 2 come back" in lines  # 1 changed + 1 deleted
    assert "extra: the whole table is removed (0 rows)" in lines
    assert "comes back: trg_experience_moderation_log, v_assessment_details" in lines
    assert "students: no difference" in lines


@needs_databases
def test_says_so_when_nothing_would_change(db, tmp_path, capsys):
    bk.backup(db, tmp_path)
    run_main(db, tmp_path, "no")
    out = capsys.readouterr().out
    assert "Nothing would change: 0 rows and 0 documents differ." in out
    assert "removed," not in out


@needs_databases
def test_check_shows_the_differences_but_never_asks(db, tmp_path, capsys):
    bk.backup(db, tmp_path)
    wreck(db)
    state = everything(db)
    assert run_main(db, tmp_path, AssertionError, "--check") == 0
    assert everything(db) == state
    assert "applications: 0 removed, 8 come back" in " ".join(capsys.readouterr().out.split())


@needs_databases
def test_works_when_the_database_is_gone(db, tmp_path, capsys):
    original = everything(db)
    bk.backup(db, tmp_path)
    rs.drop(bk.connections(db)[0])
    assert run_main(db, tmp_path, "REPLACE MY DATA") == 0
    assert everything(db) == original
