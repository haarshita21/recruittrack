"""scripts/load_sample_data.py (INTEGRATION_PLAN.md step E2): reading her file, translating values, refusing other
databases, and a dry run that writes nothing. The real load (--apply) is checked by hand, not here."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from backend.database.mongo import get_experiences_collection
from backend.database.mysql import get_engine
from backend.nlp.tagger import TOPIC_KEYWORDS
from backend.routes.experiences import ExperienceIn, save_experience
from conftest import needs_databases, query

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("load_sample_data", ROOT / "scripts" / "load_sample_data.py")
loader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(loader)

TABLES = ("companies", "placement_drives", "assessments", "assessment_topics", "students", "applications",
          "student_experiences", "sources", "moderation_log", "app_users")


# --- reading her file -------------------------------------------------------------------------------------------

def test_parser_keeps_commas_brackets_quotes_null_and_numbers():
    sql = """INSERT INTO t (a, b, c, d) VALUES
    (1, 'Graph Traversal (Dijkstra), fast', NULL, 42.50),
    (2, 'it''s', 'x\\'y', -3);"""
    assert loader.parse_inserts(sql) == {"t": [
        {"a": 1, "b": "Graph Traversal (Dijkstra), fast", "c": None, "d": 42.5},
        {"a": 2, "b": "it's", "c": "x'y", "d": -3},
    ]}


def test_her_whole_file_is_read():
    data = loader.parse_inserts(loader.SAMPLE.read_text(encoding="utf-8"))
    sizes = {table: len(rows) for table, rows in data.items()}
    assert sizes == {"companies": 10, "students": 10, "app_users": 3, "placement_drives": 10, "assessments": 10,
                     "assessment_topics": 25, "applications": 10, "sources": 10, "student_experiences": 10,
                     "import_batches": 1}
    assert data["assessments"][2]["assessment_type"] == "Online Assessment (OA1 + OA2)"


def test_every_topic_in_her_file_is_mapped_to_one_of_the_8_labels_or_skipped_on_purpose():
    data = loader.parse_inserts(loader.SAMPLE.read_text(encoding="utf-8"))
    hers = {t["topic_name"] for t in data["assessment_topics"]}
    assert hers == set(loader.TOPIC_MAP)  # nothing unmapped by accident, nothing invented
    assert {v for v in loader.TOPIC_MAP.values() if v} <= set(TOPIC_KEYWORDS)
    assert [k for k, v in loader.TOPIC_MAP.items() if v is None] == [
        "Pointer Arithmetic & Memory Management", "Microcontrollers & Architecture"]


# --- translating values -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("full, parts", [
    ("Aditya Sharma", ("Aditya", None, "Sharma")),
    ("Karthik N", ("Karthik", None, "N")),
    ("Anil Kumar Rao", ("Anil", "Kumar", "Rao")),
    ("  Ravi  ", ("Ravi", None, None)),
])
def test_split_name(full, parts):
    assert loader.split_name(full) == parts


def test_branch_codes_fit_the_column():
    assert loader.branch_code("Artificial Intelligence and Machine Learning") == "AIML"
    assert loader.branch_code("Information Science and Engineering") == "ISE"
    assert loader.branch_code("cse") == "CSE"
    with pytest.raises(ValueError):
        loader.branch_code("Biotechnology and Something Long")


def test_value_translations_match_the_merged_enums():
    assert set(loader.FINAL_STATUS.values()) == {"selected", "not_selected", "in_progress", "withdrawn"}
    assert loader.FINAL_STATUS["REJECTED"] == "not_selected"
    assert loader.DIFFICULTY["MIXED"] is None
    assert loader.campus("RVCE") == "on-campus" and loader.campus(None) == "on-campus"
    assert "CANCELLED" not in loader.DRIVE_STATUS


# --- refusing other databases ---------------------------------------------------------------------------------------

def fake_conn(database):
    class Conn:
        def execute(self, *_args, **_kw):
            return SimpleNamespace(scalar=lambda: database)
    return Conn()


@pytest.mark.parametrize("mysql_db, mongo_db", [
    ("recruittrack", "recruittrack_merged"),
    ("recruittrack_demo", "recruittrack_merged"),
    ("recruittrack_merged", "recruittrack"),
    (None, "recruittrack_merged"),
])
def test_refuses_any_other_database(monkeypatch, mysql_db, mongo_db):
    monkeypatch.setattr(loader.config, "MONGO_DB", mongo_db)
    with pytest.raises(SystemExit, match="Refused"):
        loader.check_target(fake_conn(mysql_db))


# --- against the real merged database ----------------------------------------------------------------------------

def counts():
    out = {t: query(f"SELECT COUNT(*) FROM {t}")[0][0] for t in TABLES}  # noqa: S608 (fixed table names)
    out["mongo"] = get_experiences_collection().count_documents({})
    return out


@needs_databases
def test_dry_run_writes_nothing(capsys):
    if query("SELECT DATABASE()")[0][0] != loader.TARGET:
        pytest.skip("the dry run only runs on recruittrack_merged")
    before = counts()
    loader.main([])
    assert counts() == before
    assert "Nothing was written" in capsys.readouterr().out


@needs_databases
def test_save_experience_can_take_the_author_student(created):
    """Loaded sample experiences keep their author's anonymous label; the API never passes student_id."""
    student = query("SELECT student_id, branch, graduation_year FROM students ORDER BY student_id LIMIT 1")[0]
    drive = query("SELECT drive_id FROM placement_drives ORDER BY drive_id LIMIT 1")[0][0]

    def new_source(conn):
        return conn.execute(text("INSERT INTO sources (source_type, collection_date) VALUES ('student', CURDATE())")).lastrowid

    body = ExperienceIn(drive_id=drive, round_name="Technical 1", experience_text="They asked SQL joins.",
                        experience_date="2025-08-19")
    saved = save_experience(body, new_source, student_id=student.student_id)
    created.append(saved["experience_id"])
    with get_engine().connect() as conn:
        row = conn.execute(text("SELECT student_id, moderation_status FROM student_experiences WHERE experience_id = :e"),
                           {"e": saved["experience_id"]}).one()
    assert tuple(row) == (student.student_id, "pending")
