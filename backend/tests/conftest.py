"""
Shared test setup. pytest loads this file automatically; its fixtures are available to
every test file without importing them.

The API tests use the REAL local MySQL and MongoDB (from .env), because the point is to
prove the databases stay consistent. They need sql/dev_stubs.sql, sql/person2_tables.sql
and sql/person2_programs.sql loaded (drive_id 1, users 1 = admin, 2 = alumni).
Every row a test creates is deleted afterwards.
"""
import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.main import app
from backend.database.mongo import get_experiences_collection
from backend.database.mysql import get_engine

ALUMNI = {"X-Debug-Role": "alumni", "X-Debug-User": "2"}
STUDENT = {"X-Debug-Role": "student", "X-Debug-User": "3"}
ADMIN = {"X-Debug-Role": "admin", "X-Debug-User": "1"}


def databases_ready():
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1 FROM student_experiences LIMIT 1"))
            conn.execute(text("SELECT 1 FROM moderation_log LIMIT 1"))
            conn.execute(text("SELECT 1 FROM v_assessment_details LIMIT 1"))
            if conn.execute(text(
                "SELECT 1 FROM information_schema.ROUTINES "
                "WHERE ROUTINE_SCHEMA = DATABASE() AND ROUTINE_NAME = 'sp_fallback_companies'"
            )).first() is None:
                return False
            if conn.execute(text("SELECT 1 FROM placement_drives WHERE drive_id = 1")).first() is None:
                return False
            if conn.execute(text("SHOW TRIGGERS LIKE 'student_experiences'")).first() is None:
                return False
        get_experiences_collection().database.client.admin.command("ping")
        return True
    except Exception:
        return False


# API test files use:  pytestmark = needs_databases
needs_databases = pytest.mark.skipif(
    not databases_ready(),
    reason="MySQL/MongoDB not reachable, or the sql/ files (stubs, tables, programs) not loaded",
)


@pytest.fixture(autouse=True)
def no_groq(monkeypatch):
    """No test may reach Groq, even when .env holds a real key. Tests that need it install a fake."""
    def blocked(*args, **kwargs):
        raise AssertionError("a test tried to call Groq")

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(httpx, "post", blocked)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DEBUG_AUTH", "1")
    with TestClient(app) as c:
        yield c


@pytest.fixture
def created():
    """Collects experience_ids made by a test, then removes them from both databases."""
    ids = []
    yield ids
    if not ids:
        return
    get_experiences_collection().delete_many({"experience_id": {"$in": ids}})
    with get_engine().begin() as conn:
        for eid in ids:
            source_id = conn.execute(
                text("SELECT source_id FROM student_experiences WHERE experience_id = :id"), {"id": eid}
            ).scalar()
            conn.execute(text("DELETE FROM moderation_log WHERE experience_id = :id"), {"id": eid})
            conn.execute(text("DELETE FROM student_experiences WHERE experience_id = :id"), {"id": eid})
            if source_id is not None:
                conn.execute(text("DELETE FROM sources WHERE source_id = :id"), {"id": source_id})


@pytest.fixture
def submit(client, created):
    """submit(text, headers) -> response; remembers the new id so `created` cleans it up."""

    def _submit(text_="I explained SQL joins and normalization.", headers=ALUMNI):
        r = client.post(
            "/api/experiences",
            headers=headers,
            json={
                "drive_id": 1, "round_name": "Technical 1",
                "experience_date": "2025-08-19", "experience_text": text_,
            },
        )
        if r.status_code == 201:
            created.append(r.json()["experience_id"])
        return r

    return _submit


@pytest.fixture
def approve(client):
    def _approve(experience_id, status="approved", headers=ADMIN):
        return client.patch(
            f"/api/experiences/{experience_id}/status", headers=headers, json={"status": status}
        )

    return _approve


def query(sql, **params):
    """Run one SQL query and return all rows (for checking the database directly)."""
    with get_engine().connect() as conn:
        return conn.execute(text(sql), params).all()
