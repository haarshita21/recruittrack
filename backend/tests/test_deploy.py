"""
The deployed setup: no faster-whisper installed, TLS to MySQL, CORS for the Vercel address.
Each test starts a fresh Python process, because these settings are read when the app is imported.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parents[2]

# Makes "import faster_whisper" / "import av" fail as if they were not installed.
BLOCK = """
import sys
class Block:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in {"faster_whisper", "av", "ctranslate2", "onnxruntime"}:
            raise ModuleNotFoundError(name)
sys.meta_path.insert(0, Block())
"""


def run(code, **env):
    full = {**os.environ, "PYTHONPATH": str(ROOT), "MONGO_URI": "mongodb://127.0.0.1:1/", **env}
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=full, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


POST_AUDIO = BLOCK + """
import json
from fastapi.testclient import TestClient
from backend.main import app
r = TestClient(app).post("/api/transcribe", content=b"abc",
    headers={"Content-Type": "audio/webm", "X-Debug-Role": "alumni", "X-Debug-User": "2"})
print(json.dumps([r.status_code, r.json()["detail"], [m for m in ("faster_whisper", "av") if m in sys.modules]]))
"""


def test_app_starts_without_whisper_when_backend_is_groq():
    out = run(POST_AUDIO, STT_BACKEND="groq", GROQ_API_KEY="", DEBUG_AUTH="1")
    assert out == [503, "Transcription is not available right now.", []]  # 503: no key; the app itself runs


def test_local_backend_without_whisper_is_503_not_a_crash():
    out = run(POST_AUDIO, STT_BACKEND="local", DEBUG_AUTH="1")
    assert out[:2] == [503, "Transcription is not available right now."]


def test_prod_requirements_have_no_whisper_and_exact_versions():
    lines = [l.strip() for l in (ROOT / "requirements-prod.txt").read_text().splitlines()]
    reqs = [l for l in lines if l and not l.startswith("#")]
    assert not [r for r in reqs if re.match(r"(faster-whisper|av|ctranslate2|pytest)\b", r)]
    assert all("==" in r or r.startswith("https://") for r in reqs)
    assert "-r requirements-prod.txt" in (ROOT / "requirements.txt").read_text()


def test_render_config_never_enables_the_debug_login_and_holds_no_secrets():
    lines = [l for l in (ROOT / "render.yaml").read_text().splitlines() if not l.strip().startswith("#")]
    text = "\n".join(lines)
    assert "DEBUG_AUTH" not in text
    for secret in ("MYSQL_URL", "MONGO_URI", "GROQ_API_KEY"):
        assert re.search(rf"key: {secret}\n\s+sync: false", text), secret


CORS = """
import json
from fastapi.testclient import TestClient
from backend.main import app
def allowed(origin):
    r = TestClient(app).options("/api/experiences/1/status", headers={"Origin": origin,
        "Access-Control-Request-Method": "PATCH", "Access-Control-Request-Headers": "content-type,x-debug-role"})
    return r.headers.get("access-control-allow-origin")
print(json.dumps([allowed(o) for o in ("https://a.vercel.app", "http://localhost:5173", "https://evil.example")]))
"""


def test_cors_allows_only_the_configured_sites_and_forgives_a_trailing_slash():
    # browsers send the origin WITHOUT a slash, but people paste the address WITH one
    out = run(CORS, CORS_ORIGINS="https://a.vercel.app/, http://localhost:5173")
    assert out == ["https://a.vercel.app", "http://localhost:5173", None]


TLS = """
import json, ssl
import backend.database.mysql as m
seen = {}
m.create_engine = lambda url, **kw: seen.update(kw)
m.get_engine()
ctx = seen.get("connect_args", {}).get("ssl")
print(json.dumps(None if ctx is None else [ctx.verify_mode == ssl.CERT_REQUIRED, ctx.check_hostname]))
"""


def test_mysql_tls_verifies_the_server_and_is_off_by_default():
    assert run(TLS, MYSQL_TLS="1") == [True, True]
    assert run(TLS, MYSQL_TLS="") is None


def test_debug_login_is_refused_on_render_even_with_debug_auth(monkeypatch):
    from fastapi.testclient import TestClient
    from backend.main import app

    admin = {"X-Debug-Role": "admin", "X-Debug-User": "1"}
    call = lambda: TestClient(app).patch("/api/experiences/999999999/status", headers=admin, json={"status": "wrong"}).status_code
    monkeypatch.setenv("DEBUG_AUTH", "1")
    monkeypatch.delenv("RENDER", raising=False)
    assert call() == 422  # login accepted (then the body is refused)
    monkeypatch.setenv("RENDER", "true")
    assert call() == 401
