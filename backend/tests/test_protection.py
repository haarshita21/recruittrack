"""Memory protection for the 512 MB server, and clear errors when a database is down. No database needed."""
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pymysql
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from backend.main import app
from backend.nlp import tagger
from backend.routes import experiences, transcribe
from backend.services import body_limit

ALUMNI = {"X-Debug-Role": "alumni", "X-Debug-User": "2"}
MB = body_limit.MB


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DEBUG_AUTH", "1")
    return TestClient(app, raise_server_exceptions=False)


def chunks(total, size=64 * 1024, sent=None):
    """A chunked body: no Content-Length, so only counting can stop it."""
    for _ in range(total // size):
        if sent is not None:
            sent.append(size)
        yield b"\0" * size


AUDIO = {"Content-Type": "audio/webm"}


def test_declared_too_large_is_413_even_when_not_logged_in(client):
    r = client.post("/api/transcribe", content=b"\0" * (25 * MB + 1), headers=AUDIO)
    assert r.status_code == 413  # not 401: refused before the body was read
    assert client.post("/api/experiences", content=b"x" * (MB + 1), headers=ALUMNI).status_code == 413


def test_chunked_upload_without_a_declared_size_is_413(client):
    assert client.post("/api/transcribe", content=chunks(26 * MB), headers={**ALUMNI, **AUDIO}).status_code == 413
    r = client.post("/api/experiences", content=chunks(2 * MB), headers={**ALUMNI, "Content-Type": "application/json"})
    assert r.status_code == 413


def test_allowed_sizes_still_work(client, monkeypatch):
    monkeypatch.setattr(transcribe.stt, "transcribe", lambda audio, content_type: str(len(audio)))
    r = client.post("/api/transcribe", content=b"\0" * (25 * MB), headers={**ALUMNI, **AUDIO})
    assert r.json()["transcript"] == str(25 * MB)  # every byte arrived
    r = client.post("/api/transcribe", content=chunks(3 * MB), headers={**ALUMNI, **AUDIO})
    assert r.json()["transcript"] == str(3 * MB)


def test_413_still_carries_the_cors_header(client):
    r = client.post("/api/experiences", content=b"x" * (MB + 1), headers={"Origin": "http://localhost:5173"})
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"  # else the page can't read it


def test_third_recording_at_once_is_503_and_slots_are_given_back(client, monkeypatch):
    inside, release = threading.Semaphore(0), threading.Event()

    def slow(audio, content_type):
        inside.release()
        release.wait(20)
        return "text"

    monkeypatch.setattr(transcribe.stt, "transcribe", slow)
    post = lambda: client.post("/api/transcribe", content=b"abc", headers={**ALUMNI, **AUDIO}).status_code
    with client, ThreadPoolExecutor(2) as pool:  # `with`: one shared event loop, like a real server
        running = [pool.submit(post) for _ in range(2)]
        try:
            assert inside.acquire(timeout=10) and inside.acquire(timeout=10)
            assert post() == 503
        finally:
            release.set()
        assert [f.result(20) for f in running] == [200, 200]
        assert post() == 200
        monkeypatch.setattr(transcribe.stt, "transcribe", lambda *a, **k: 1 / 0)
        assert [post() for _ in range(3)] == [500, 500, 500]  # a crash gives its slot back too


def test_spacy_handles_one_text_at_a_time(monkeypatch):
    real, now, most = tagger._get_nlp(), [], []

    def watched(text):
        now.append(1)
        most.append(len(now))
        time.sleep(0.02)
        doc = real(text)
        now.pop()
        return doc

    monkeypatch.setattr(tagger, "_get_nlp", lambda: watched)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(tagger.tag_experience, ["Priya asked SQL joins."] * 6))
        list(pool.map(tagger.possible_names, ["Zubin asked SQL joins."] * 6))
    assert len(most) == 12 and max(most) == 1


def test_mysql_down_is_503_with_cors_header(client, monkeypatch):
    def down():
        raise OperationalError("SELECT 1", {}, pymysql.err.OperationalError(2003, "Can't connect to MySQL server on 'secret-host'"))

    monkeypatch.setattr(experiences, "get_engine", down)
    r = client.get("/api/experiences", headers={"Origin": "http://localhost:5173"})
    assert r.status_code == 503 and r.json()["detail"] == "The database is not available right now. Try again later."
    assert "secret-host" not in r.text
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_other_database_errors_stay_500(client, monkeypatch):
    def broken():
        raise OperationalError("X", {}, pymysql.err.OperationalError(3819, "Check constraint violated"))

    monkeypatch.setattr(experiences, "get_engine", broken)
    assert client.get("/api/experiences").status_code == 500
