"""
Demo scripts. Uses its own throwaway databases (recruittrack_test_xxxxxxxx_demo), never recruittrack_merged_demo itself.
The demo passwords here are made up for the tests (TEST_PASSWORDS), not the ones in .env.
"""
import os
import re
import subprocess
import sys
import uuid

import pytest
from pymongo import MongoClient
from sqlalchemy import create_engine

from conftest import needs_databases

from scripts import demo
from scripts.demo_data import EXPECTED

ROOT = demo.ROOT


def drop(db):
    url, mongo, db = demo.settings(db)
    e = create_engine(url.set(database="information_schema"), isolation_level="AUTOCOMMIT")
    with e.connect() as c:
        c.exec_driver_sql(f"DROP DATABASE IF EXISTS `{db}`")
    e.dispose()
    MongoClient(mongo).drop_database(db)


TEST_PASSWORDS = {"SEED_ADMIN_PASSWORD": "admin-test-pw-1", "SEED_ALUMNI_PASSWORD": "alumni-test-pw-2",
                  "SEED_STUDENT_PASSWORD": "student-test-pw-3"}


@pytest.fixture(scope="module")
def demo_passwords():
    with pytest.MonkeyPatch.context() as mp:
        for name, value in TEST_PASSWORDS.items():
            mp.setenv(name, value)
        yield


@pytest.fixture(scope="module")
def demo_db(demo_passwords):
    db = f"recruittrack_test_{uuid.uuid4().hex[:8]}_demo"
    try:
        demo.reset(db)
        yield db
    finally:
        drop(db)


def rows(db, sql):
    e = create_engine(demo.settings(db)[0].set(database=db))
    with e.connect() as c:
        out = [tuple(r) for r in c.exec_driver_sql(sql)]
    e.dispose()
    return out


# --- safety ---------------------------------------------------------------------

@pytest.mark.parametrize("db", ["recruittrack", "recruittrack_merged", "recruittrack_demo", "mysql", "",
                                "recruittrack_merged_demo2", "recruittrack_merged_demo`; DROP DATABASE x", "admin"])
def test_only_demo_databases_can_be_reset(db, monkeypatch):
    # If the guard ever broke, this test must FAIL, not drop a real database: no connection can be opened here.
    def blocked(*args, **kwargs):
        raise AssertionError("the guard let a forbidden database through")

    monkeypatch.setattr(demo, "create_engine", blocked)
    monkeypatch.setattr("pymongo.MongoClient", blocked)
    with pytest.raises(demo.Refused):
        demo.reset(db)


@pytest.mark.parametrize("name, value", [
    ("MYSQL_URL", "mysql+pymysql://u:p@x.mysql.database.azure.com/recruittrack"),
    ("MONGO_URI", "mongodb+srv://u:p@cluster.mongodb.net/"), ("MONGO_URI", "mongodb://localhost:27017,evil.example:27017/"),
    ("MONGO_URI", "mongodb://u:p@evil.example:27017/"),
])
def test_databases_on_other_computers_are_refused(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(demo.Refused):
        demo.settings()


def start_config(**env):
    full = {**os.environ, "PYTHONPATH": str(ROOT), **env}
    return subprocess.run([sys.executable, "-c", "import backend.config as c; print(c.DEMO)"], cwd=ROOT, env=full,
                          capture_output=True, text=True)


def test_half_demo_configuration_is_refused():
    demo_url, dev_url = "mysql+pymysql://u:p@localhost/recruittrack_demo", "mysql+pymysql://u:p@localhost/recruittrack"
    assert start_config(MYSQL_URL=demo_url, MONGO_DB="recruittrack_demo").stdout.strip() == "True"
    assert start_config(MYSQL_URL=dev_url, MONGO_DB="recruittrack").stdout.strip() == "False"
    for url, mongo in ((demo_url, "recruittrack"), (dev_url, "recruittrack_demo")):
        r = start_config(MYSQL_URL=url, MONGO_DB=mongo)
        assert r.returncode != 0 and "both" in r.stderr and "u:p" not in r.stderr


def test_health_says_whether_this_is_the_demo(client):
    assert client.get("/api/health").json()["demo"] is False


def test_the_demo_is_the_merged_demo_pair_and_never_an_old_or_development_database():
    assert demo.DEMO_DB == "recruittrack_merged_demo"
    assert demo.settings()[2] == "recruittrack_merged_demo"


def test_reset_without_demo_passwords_is_refused_before_anything_is_dropped(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("nothing may be opened without the passwords")

    monkeypatch.setattr(demo, "create_engine", blocked)
    monkeypatch.setattr(demo, "dotenv_values", lambda *a, **k: {"MYSQL_URL": "mysql+pymysql://u:p@localhost/x"})
    for name in TEST_PASSWORDS:
        monkeypatch.setenv(name, "x" * 8)
    monkeypatch.setenv("SEED_STUDENT_PASSWORD", "short")
    with pytest.raises(demo.Refused, match="SEED_STUDENT_PASSWORD"):
        demo.reset("recruittrack_test_00000000_demo")


def test_serve_uses_the_real_login_not_the_debug_login(monkeypatch):
    monkeypatch.setenv("DEBUG_AUTH", "1")
    monkeypatch.setattr(demo, "whisper_cached", lambda: False)
    for name in ("MYSQL_URL", "MONGO_URI", "MONGO_DB", "MYSQL_TLS", "STT_BACKEND"):
        monkeypatch.setenv(name, os.environ.get(name, ""))  # restored after the test
    monkeypatch.delenv("MONGO_URI")
    demo.use_demo_environment()
    assert "DEBUG_AUTH" not in os.environ
    assert os.environ["MONGO_DB"] == "recruittrack_merged_demo"
    assert os.environ["MYSQL_URL"].endswith("/recruittrack_merged_demo")


@needs_databases
def test_reset_and_check_work_on_a_laptop_without_the_development_database(monkeypatch, capsys, demo_passwords):
    url, _, _ = demo.settings()
    missing = f"recruittrack_missing_{uuid.uuid4().hex[:8]}"
    monkeypatch.setenv("MYSQL_URL", url.set(database=missing).render_as_string(hide_password=False))
    db = f"recruittrack_test_{uuid.uuid4().hex[:8]}_demo"
    try:
        demo.reset(db)
        assert demo.run_queries(db) == EXPECTED
    finally:
        drop(db)
    demo.check()  # reads only
    assert "[OK  ] MySQL is running" in capsys.readouterr().out


# --- splitting SQL files ---------------------------------------------------------

def test_split_sql_understands_quotes_comments_and_delimiter():
    text = "-- a; comment\nINSERT INTO t VALUES ('a;b', \"c;d\", 'it''s', '-- no');\n" \
           "SELECT 1; -- after; this\nDELIMITER $$\nCREATE TRIGGER x BEGIN SELECT 1; END$$\nDELIMITER ;\nSELECT 5 -- 2\n-1"
    assert demo.split_sql(text) == [
        "INSERT INTO t VALUES ('a;b', \"c;d\", 'it''s', '-- no')", "SELECT 1",
        "CREATE TRIGGER x BEGIN SELECT 1; END", "SELECT 5 \n-1"]


# --- the demo data ----------------------------------------------------------------

@needs_databases
def test_q1_to_q10_give_exactly_the_reports_outputs(demo_db):
    got = demo.run_queries(demo_db)
    assert list(got) == list(EXPECTED) == [f"Q{i}" for i in range(1, 11)]
    for q in EXPECTED:
        assert got[q] == EXPECTED[q], q


@needs_databases
def test_expected_outputs_really_are_the_reports():
    """Compare demo_data.py with the Word file itself."""
    import zipfile
    from xml.etree import ElementTree
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    xml = zipfile.ZipFile(ROOT / "docs/RecruitTrack_MidTerm_Report.docx").read("word/document.xml")
    text = lambda el: "".join(t.text or "" for t in el.iter(w + "t"))
    body = ElementTree.fromstring(xml).find(w + "body")
    table_rows = {" | ".join(text(c) for c in r.findall(w + "tc")) for r in body.iter(w + "tr")}
    for q in [f"Q{i}" for i in range(1, 8)]:
        for row in EXPECTED[q]:
            assert row in table_rows, (q, row)


@needs_databases
def test_demo_has_the_reports_rows_and_our_programs_and_nothing_else(demo_db):
    counts = {t: rows(demo_db, f"SELECT COUNT(*) FROM {t}")[0][0] for t in (
        "companies", "placement_drives", "assessments", "assessment_topics", "students", "applications",
        "app_users", "sources", "student_experiences", "moderation_log")}
    assert list(counts.values()) == [4, 5, 9, 15, 5, 8, 4, 4, 4, 0]  # app_users: the report's 3 + the demo student
    assert rows(demo_db, "SELECT name FROM companies WHERE name IN ('Example Tech', 'Sample Systems')") == []
    assert [r[1] for r in rows(demo_db, "CALL sp_fallback_companies()")] == ["Bosch", "Goldman Sachs", "Infosys"]
    mongo = MongoClient(demo.settings(demo_db)[1])[demo_db]["experiences"]
    assert mongo.count_documents({}) == 4 and "validator" in mongo.options()
    assert mongo.index_information()["uq_experience_id"]["unique"]


@needs_databases
def test_demo_is_built_from_the_merged_schema(demo_db):
    cols = [r[0] for r in rows(demo_db, "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
                                        f"WHERE TABLE_SCHEMA = '{demo_db}' AND TABLE_NAME = 'app_users'")]
    assert "account_status" in cols
    assert len(rows(demo_db, "SHOW FULL TABLES WHERE Table_type = 'BASE TABLE'")) == 11


@needs_databases
def test_demo_accounts_have_real_hashes_for_the_env_passwords(demo_db):
    from werkzeug.security import check_password_hash
    users = {r[0]: r[1:] for r in rows(demo_db, "SELECT user_id, email, role, account_status, password_hash FROM app_users")}
    for user_id, email, role, variable in demo.DEMO_USERS:
        assert users[user_id][:3] == (email, role, "active")
        assert check_password_hash(users[user_id][3], TEST_PASSWORDS[variable])
        assert not check_password_hash(users[user_id][3], "wrong-password")
    assert sorted(r for _, _, r, _ in demo.DEMO_USERS) == ["admin", "alumni", "alumni", "student"]


@needs_databases
def test_check_says_the_demo_accounts_can_log_in(demo_db, monkeypatch, capsys):
    monkeypatch.setattr(demo, "DEMO_DB", demo_db)
    monkeypatch.setattr(demo, "settings", lambda db=demo_db, _s=demo.settings: _s(db))
    demo.check()
    assert "[OK  ] Demo accounts can log in" in capsys.readouterr().out


@needs_databases
def test_reset_undoes_everything(demo_db):
    url, mongo, db = demo.settings(demo_db)
    e = create_engine(url.set(database=db))
    with e.begin() as c:
        c.exec_driver_sql("UPDATE student_experiences SET moderation_status='approved', moderated_by=1 WHERE experience_id=2")
    e.dispose()
    MongoClient(mongo)[db]["experiences"].delete_one({"experience_id": 4})
    assert demo.run_queries(db) != EXPECTED
    demo.reset(db)
    assert demo.run_queries(db) == EXPECTED


# --- sql/demo_day.sql --------------------------------------------------------------

DAY = (ROOT / "sql/demo_day.sql").read_text(encoding="utf-8")


def test_demo_day_uses_the_demo_database_and_the_reports_queries_word_for_word():
    assert DAY.startswith("USE recruittrack_merged_demo;")
    assert not re.search(r"USE recruittrack(_merged|_demo)?\s*;", DAY)
    statements = demo.split_sql(DAY)
    for name, sql in demo.report_queries().items():
        assert sql in statements, name


@needs_databases
def test_demo_day_shows_what_its_comments_promise_and_changes_nothing(demo_db):
    e = create_engine(demo.settings(demo_db)[0].set(database=demo_db), isolation_level="AUTOCOMMIT")  # like Workbench
    results = []
    with e.connect() as c:
        for s in demo.split_sql(DAY):
            if s.upper().startswith("USE "):
                continue
            r = c.exec_driver_sql(s)
            if r.returns_rows:
                results.append((s, [tuple(x) for x in r]))
    e.dispose()
    after = [(s, r) for s, r in results if "moderation_log WHERE" in s]
    assert [len(r) for _, r in after] == [1, 0]  # inside the transaction, then after ROLLBACK
    assert after[0][1][0][2:5] == ("pending", "approved", 1)
    calls = [[x[1] for x in r] for s, r in results if s.startswith("CALL")]
    assert calls == [["Bosch", "Goldman Sachs", "Infosys"], ["Bosch", "Goldman Sachs"], ["Bosch", "Goldman Sachs", "Infosys"]]
    assert demo.run_queries(demo_db) == EXPECTED
    assert rows(demo_db, "SELECT COUNT(*) FROM moderation_log")[0][0] == 0


# --- the PowerShell script ----------------------------------------------------------

@pytest.mark.skipif(sys.platform != "win32", reason="Windows PowerShell only")
def test_start_script_has_no_syntax_errors_and_is_plain_ascii():
    path = ROOT / "scripts/start_demo.ps1"
    path.read_text(encoding="ascii")  # Windows PowerShell 5.1 misreads other characters without a BOM
    cmd = ("$e = $null; [void][System.Management.Automation.Language.Parser]::ParseFile('%s', [ref]$null, [ref]$e); $e.Count" % path)
    r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True)
    assert r.stdout.strip() == "0", r.stdout + r.stderr
