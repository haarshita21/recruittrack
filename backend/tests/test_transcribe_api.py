"""
Step 9: voice input. POST /api/transcribe and the STT service (backend/services/stt.py).
Fast tests replace the transcriber with a fake; Groq is NEVER called (httpx.post is faked).
The real local Whisper test runs only with RUN_WHISPER=1 (it loads a ~145 MB model).
"""
import io
import os
import wave

import pytest

from conftest import ADMIN, ALUMNI, STUDENT, TEST_DRIVE_ID, needs_databases

from backend.database.mongo import get_experiences_collection
from backend.routes import transcribe as transcribe_route
from backend.services import stt


def wav_bytes(seconds=1):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * 16000 * seconds)  # silence
    return buf.getvalue()


def post_audio(client, data=None, content_type="audio/webm", headers=ALUMNI):
    return client.post(
        "/api/transcribe",
        content=wav_bytes() if data is None else data,
        headers={**headers, "Content-Type": content_type},
    )


@pytest.fixture
def fake_stt(monkeypatch):
    """Replace stt.transcribe; records what it was called with."""
    calls = []

    def fake(audio_bytes, content_type="audio/webm"):
        calls.append((audio_bytes, content_type))
        return fake.result

    fake.result = "They asked me to explain SQL joins and normalization."
    monkeypatch.setattr(transcribe_route.stt, "transcribe", fake)
    return fake, calls


# --- the endpoint -------------------------------------------------------------

def test_returns_transcript_for_review(client, fake_stt):
    fake, calls = fake_stt
    audio = wav_bytes()
    r = post_audio(client, audio, "audio/webm;codecs=opus")
    assert r.status_code == 200
    assert r.json() == {"transcript": fake.result, "input_mode": "audio"}
    assert calls == [(audio, "audio/webm")]  # raw bytes passed through, codec parameter stripped


def test_only_alumni_and_admin(client, fake_stt):
    assert post_audio(client, headers={}).status_code == 401
    assert post_audio(client, headers=STUDENT).status_code == 403
    assert post_audio(client, headers=ADMIN).status_code == 200


def test_rejects_non_audio_empty_and_too_large(client, fake_stt, monkeypatch):
    assert post_audio(client, b"hello", "text/plain").status_code == 415
    assert post_audio(client, b"", "audio/wav").status_code == 422
    monkeypatch.setattr(transcribe_route, "MAX_AUDIO_BYTES", 100)
    assert post_audio(client, b"x" * 101, "audio/wav").status_code == 413
    assert fake_stt[1] == []  # the transcriber was never called for any of these


def test_no_speech_is_400(client, fake_stt):
    fake_stt[0].result = ""
    r = post_audio(client)
    assert r.status_code == 400 and "No speech" in r.json()["detail"]


@pytest.mark.parametrize("error, status", [
    (stt.AudioUnreadable("bad"), 400),   # the user's audio
    (stt.STTUnavailable("no key"), 503),  # our configuration
    (stt.STTUpstreamError("groq 500"), 502),  # the hosted service
])
def test_errors_map_to_status_codes(client, monkeypatch, error, status):
    def failing(audio_bytes, content_type="audio/webm"):
        raise error

    monkeypatch.setattr(transcribe_route.stt, "transcribe", failing)
    r = post_audio(client)
    assert r.status_code == status
    assert "no key" not in r.text and "groq 500" not in r.text  # internal details are not leaked


# --- the service: backend switch, local in-memory, Groq request shape ----------

def test_backend_is_chosen_by_stt_backend(monkeypatch):
    used = []
    monkeypatch.setattr(stt, "_transcribe_local", lambda b: used.append("local") or "x")
    monkeypatch.setattr(stt, "_transcribe_groq", lambda b, ct: used.append("groq") or "x")
    monkeypatch.delenv("STT_BACKEND", raising=False)
    stt.transcribe(b"a")  # default
    monkeypatch.setenv("STT_BACKEND", "groq")
    stt.transcribe(b"a")
    assert used == ["local", "groq"]
    monkeypatch.setenv("STT_BACKEND", "azure")
    with pytest.raises(stt.STTUnavailable):
        stt.transcribe(b"a")


def test_local_path_hands_audio_over_in_memory(monkeypatch):
    seen = {}

    class FakeSegment:
        text = " hello there "

    class FakeModel:
        def transcribe(self, audio, **kwargs):
            seen["audio"], seen["kwargs"] = audio, kwargs
            return iter([FakeSegment(), FakeSegment()]), None

    monkeypatch.setattr(stt, "_get_model", lambda: FakeModel())
    assert stt._transcribe_local(b"abc") == "hello there hello there"
    assert isinstance(seen["audio"], io.BytesIO)  # a memory buffer, not a file path
    assert seen["audio"].getvalue() == b"abc"
    assert seen["kwargs"]["language"] == "en"
    assert seen["kwargs"]["initial_prompt"] == stt.VOCAB_PROMPT  # domain vocabulary passed through
    assert seen["kwargs"]["vad_filter"] is True


def test_vocabulary_prompt_follows_the_tagger_keywords():
    from backend.nlp.tagger import TOPIC_KEYWORDS

    terms = [t.strip() for t in stt.VOCAB_PROMPT.split("Terms:")[1].rstrip(".").split(",")]
    keys = {stt._same_term(t) for t in terms}
    for keywords in TOPIC_KEYWORDS.values():  # every topic keyword is covered (plural/case aside)
        for k in keywords:
            assert stt._same_term(stt._written(k)) in keys, k
    for extra in ["RVCE", "HackerRank", "Mettl", "AMCAT", "OA", "HR round"]:
        assert extra in terms
    assert "SQL" in terms and "sql" not in terms  # acronyms written in capitals
    assert len(keys) == len(terms)  # no term listed twice (it would waste Whisper's ~224-token budget)


def test_groq_request_is_built_correctly_without_calling_groq(monkeypatch):
    sent = {}

    class FakeResponse:
        status_code = 200

        def json(self):
            return {"text": "  joins and indexes  "}

    def fake_post(url, **kwargs):
        sent["url"] = url
        sent.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr(stt.httpx, "post", fake_post)
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.delenv("GROQ_STT_MODEL", raising=False)

    assert stt._transcribe_groq(b"audio-bytes", "audio/mp4") == "joins and indexes"
    assert sent["url"] == stt.GROQ_URL
    assert sent["headers"] == {"Authorization": "Bearer test-key"}
    assert sent["files"]["file"] == ("audio.m4a", b"audio-bytes", "audio/mp4")  # bytes from memory
    assert sent["data"]["model"] == "whisper-large-v3"
    assert sent["data"]["language"] == "en"
    assert sent["data"]["prompt"] == stt.VOCAB_PROMPT


def test_groq_errors(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(stt.STTUnavailable):
        stt._transcribe_groq(b"a", "audio/wav")  # no key configured

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    for code, error in [(400, stt.AudioUnreadable), (429, stt.STTUpstreamError), (500, stt.STTUpstreamError)]:
        monkeypatch.setattr(stt.httpx, "post", lambda url, code=code, **kw: type("R", (), {"status_code": code})())
        with pytest.raises(error):
            stt._transcribe_groq(b"a", "audio/wav")


# --- end to end: reviewed transcript goes through the normal submit ------------

@needs_databases
def test_reviewed_transcript_is_submitted_as_audio_and_redacted(client, fake_stt, created):
    fake_stt[0].result = "Rahul Sharma asked me about SQL joins. Call me on 9876543210."
    transcript = post_audio(client).json()["transcript"]

    edited = transcript + " Then they asked about indexing."  # the user's review/edit step
    r = client.post("/api/experiences", headers=ALUMNI, json={
        "drive_id": TEST_DRIVE_ID, "round_name": "Technical 1", "experience_date": "2025-08-19",
        "experience_text": edited, "input_mode": "audio"})
    assert r.status_code == 201
    created.append(r.json()["experience_id"])

    doc = get_experiences_collection().find_one({"experience_id": r.json()["experience_id"]})
    assert doc["input_mode"] == "audio"
    assert "Rahul" not in doc["text"] and "9876543210" not in doc["text"]  # redacted like typed text
    assert "indexing" in doc["text"] and "DBMS" in doc["topics"]


# --- real local Whisper (opt-in) ---------------------------------------------

@pytest.mark.skipif(os.getenv("RUN_WHISPER") != "1", reason="set RUN_WHISPER=1 to load the real Whisper model")
def test_real_local_whisper_on_silence(monkeypatch):
    monkeypatch.setenv("STT_BACKEND", "local")
    assert stt.transcribe(wav_bytes(2), "audio/wav") == ""  # pipeline runs; silence gives no text
    with pytest.raises(stt.AudioUnreadable):
        stt.transcribe(b"definitely not audio", "audio/webm")


@pytest.mark.skipif(os.getenv("RUN_WHISPER") != "1", reason="set RUN_WHISPER=1 to load the real Whisper tokenizer")
def test_vocabulary_prompt_fits_whisper_token_limit():
    # faster-whisper keeps only the LAST 223 prompt tokens: an overlong prompt silently loses its start
    tokens = stt._get_model().hf_tokenizer.encode(" " + stt.VOCAB_PROMPT, add_special_tokens=False).ids
    assert len(tokens) <= 223, f"prompt is {len(tokens)} tokens; trim it"
