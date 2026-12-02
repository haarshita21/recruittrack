"""
Demo database and server. Usually started through scripts/start_demo.ps1.

    python scripts/demo.py reset            drop and rebuild recruittrack_merged_demo (MySQL and MongoDB)
    python scripts/demo.py check            is everything ready? (Groq/internet problems only warn)
    python scripts/demo.py queries          print Q1-Q10 and compare with the report
    python scripts/demo.py serve [--port]   run the backend on the demo database
    python scripts/demo.py warm  [--port]   load spaCy and Whisper now, so the first click in the demo is fast

Only the database named recruittrack_merged_demo, on this computer, is ever dropped. The merged app's development
databases (recruittrack_merged) and the old pre-merge demo (recruittrack_demo) are never touched.

The demo is built like the merged app (sql/schema.sql + Person 2's tables and programs) and filled with the mid-term
report's sample data, so Q1-Q10 still give the report's outputs. Login is the real one (Person 1's token login):
the demo accounts get real password hashes from the SEED_*_PASSWORD values in .env (see DEMO_USERS).
"""
import argparse
import io
import os
import re
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import httpx
from dotenv import dotenv_values
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from scripts.demo_data import EXPECTED, MONGO_DOCS

DEMO_DB = "recruittrack_merged_demo"
LOCAL = {"localhost", "127.0.0.1", "::1"}
# Always exists. SQLAlchemy ignores set(database=None), so that would need the development database to exist.
NO_DB = "information_schema"
# test_... databases are created and removed by backend/tests/test_demo.py
MAY_BE_DROPPED = re.compile(r"recruittrack_(merged_demo|test_[0-9a-f]{8}_demo)")

# The demo accounts. Users 1-3 come from the report's sample data (the report's hashes are fake and can't log in),
# user 4 is added here: the report has no account with role student, and the demo must show "a student can't submit".
# Passwords: the same .env values that backend/seed_users.py uses for the development accounts. Never printed.
DEMO_USERS = [
    (1, "admin@recruittrack.test", "admin", "SEED_ADMIN_PASSWORD"),
    (2, "ananya@recruittrack.test", "alumni", "SEED_ALUMNI_PASSWORD"),
    (3, "divya@recruittrack.test", "alumni", "SEED_ALUMNI_PASSWORD"),
    (4, "student@recruittrack.test", "student", "SEED_STUDENT_PASSWORD"),
]
MIN_PASSWORD = 8


class Refused(Exception):
    pass


# ---------------------------------------------------------------- settings

def settings(db=DEMO_DB):
    """The development settings from .env, pointed at the demo database. Never printed: holds the password."""
    env = {**dotenv_values(ROOT / ".env"), **{k: v for k, v in os.environ.items() if k in ("MYSQL_URL", "MONGO_URI")}}
    url = make_url(env["MYSQL_URL"])
    mongo = env.get("MONGO_URI") or "mongodb://localhost:27017"
    if url.host not in LOCAL:
        raise Refused("MYSQL_URL is not on this computer.")
    hosts = re.match(r"mongodb://(?:[^@/]*@)?([^/?]+)", mongo)
    if not hosts or any(h.rsplit(":", 1)[0] not in LOCAL for h in hosts.group(1).split(",")):
        raise Refused("MONGO_URI is not on this computer.")
    if not MAY_BE_DROPPED.fullmatch(db):
        raise Refused(f"{db} is not a demo database.")
    return url, mongo, db


def use_demo_environment():
    """Must run before anything from backend is imported: config.py reads the environment once."""
    url, mongo, db = settings()
    os.environ.update({
        "MYSQL_URL": url.set(database=db).render_as_string(hide_password=False),
        "MONGO_URI": mongo, "MONGO_DB": db, "MYSQL_TLS": "",
        "STT_BACKEND": "local",  # recorded audio stays on this laptop
    })
    os.environ.pop("DEBUG_AUTH", None)  # real login only (the debug login is not used by the merged app)
    if whisper_cached():
        os.environ["HF_HUB_OFFLINE"] = "1"  # use the downloaded model without asking the internet


def whisper_cached():
    try:
        from faster_whisper.utils import download_model
        size = os.getenv("WHISPER_MODEL") or dotenv_values(ROOT / ".env").get("WHISPER_MODEL") or "base"
        download_model(size, local_files_only=True)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- SQL files

def split_sql(text):
    """Statements of a .sql file: understands quotes ('CGPA >= 8.0; CSE'), -- comments and DELIMITER."""
    out, buf, delim, quote, i = [], "", ";", None, 0
    while i < len(text):
        c = text[i]
        line_start = i == 0 or text[i - 1] == "\n"
        if quote:
            buf += c
            if c == "\\":
                buf += text[i + 1]
                i += 1
            elif c == quote:
                quote = None
        elif line_start and not buf.strip() and text[i:i + 10].upper() == "DELIMITER ":
            end = text.find("\n", i)
            end = len(text) if end < 0 else end
            delim, buf, i = text[i + 10:end].strip(), "", end
        elif text.startswith("--", i) and text[i + 2:i + 3] in (" ", "\t", "\n", "\r", ""):
            end = text.find("\n", i)
            i = len(text) if end < 0 else end
            continue
        elif text.startswith(delim, i):
            if buf.strip():
                out.append(buf.strip())
            buf, i = "", i + len(delim)
            continue
        else:
            if c in "'\"`":
                quote = c
            buf += c
        i += 1
    if buf.strip():
        out.append(buf.strip())
    return out


def sql_file(name):
    return split_sql((ROOT / name).read_text(encoding="utf-8"))


# ---------------------------------------------------------------- demo accounts

def demo_passwords():
    """{user_id: password} from .env (or the environment). Refused before anything is dropped if one is missing."""
    env = {**dotenv_values(ROOT / ".env"), **os.environ}
    out = {}
    for user_id, _, _, variable in DEMO_USERS:
        value = env.get(variable) or ""
        if len(value) < MIN_PASSWORD:
            raise Refused(f"{variable} is missing in .env or shorter than {MIN_PASSWORD} characters.")
        out[user_id] = value
    return out


def set_demo_accounts(conn, passwords):
    """Real hashes for the report's three accounts + the student account. Same hashing as Person 1's login."""
    from werkzeug.security import generate_password_hash  # what backend/auth.py hash_password() uses
    for user_id, email, role, _ in DEMO_USERS:
        row = conn.exec_driver_sql("SELECT email, role FROM app_users WHERE user_id = %s", (user_id,)).first()
        if row is None:
            conn.exec_driver_sql(
                "INSERT INTO app_users (user_id, email, password_hash, role, account_status) VALUES (%s, %s, '', %s, 'active')",
                (user_id, email, role))
        elif tuple(row) != (email, role):
            raise Refused(f"demo user {user_id} is not {email} ({role}) in the report's data.")
        conn.exec_driver_sql("UPDATE app_users SET password_hash = %s WHERE user_id = %s",
                             (generate_password_hash(passwords[user_id], method="pbkdf2:sha256"), user_id))


# ---------------------------------------------------------------- reset

def reset(db=DEMO_DB):
    from pymongo import MongoClient

    url, mongo, db = settings(db)
    passwords = demo_passwords()
    kind = lambda s: s.split(None, 1)[0].upper()
    tables = sql_file("sql/schema.sql")  # the merged schema (report tables + app_users.account_status); no data
    assert all(kind(s) == "CREATE" for s in tables), "sql/schema.sql must only create tables"
    data = [s for s in sql_file("docs/recruittrack_schema_and_data.sql") if kind(s) == "INSERT"]  # the report's data

    server = create_engine(url.set(database=NO_DB), isolation_level="AUTOCOMMIT")
    with server.connect() as c:
        c.exec_driver_sql("SET SESSION lock_wait_timeout = 10")  # fail instead of hanging on an open Workbench transaction
        c.exec_driver_sql(f"DROP DATABASE IF EXISTS `{db}`")
        c.exec_driver_sql(f"CREATE DATABASE `{db}` CHARACTER SET utf8mb4")
    engine = create_engine(url.set(database=db))
    with engine.begin() as c:
        for s in tables + sql_file("sql/person2_tables.sql") + sql_file("sql/person2_programs.sql") + data:
            c.exec_driver_sql(s.replace("%", "%%") if "%" in s else s)
        set_demo_accounts(c, passwords)
    engine.dispose()
    server.dispose()

    from backend.database.mongo import EXPERIENCES_VALIDATOR
    client = MongoClient(mongo, serverSelectionTimeoutMS=3000)
    client.drop_database(db)
    col = client[db].create_collection("experiences", validator=EXPERIENCES_VALIDATOR)
    col.create_index("experience_id", unique=True, name="uq_experience_id")
    col.create_index("topics", name="idx_topics")
    col.insert_many([dict(d) for d in MONGO_DOCS])
    client.close()


# ---------------------------------------------------------------- report queries

def report_queries():
    parts = re.split(r"^-- (Q\d+)\s*$", (ROOT / "docs/recruittrack_report_queries.sql").read_text(encoding="utf-8"), flags=re.M)
    return {parts[i]: split_sql(parts[i + 1])[0] for i in range(1, len(parts), 2)}


def run_queries(db=DEMO_DB):
    """Q1-Q10 on the demo database, rows formatted like the report."""
    from pymongo import MongoClient

    url, mongo, db = settings(db)
    show = lambda row: " | ".join("NULL" if v is None else str(v) for v in row)
    engine = create_engine(url.set(database=db))
    with engine.connect() as c:
        out = {name: [show(r) for r in c.exec_driver_sql(sql)] for name, sql in report_queries().items()}
    engine.dispose()
    client = MongoClient(mongo, serverSelectionTimeoutMS=3000)
    col = client[db]["experiences"]
    approved = [int(r.split(" | ")[0]) for r in out["Q5"]]
    out["Q8"] = [show([d["experience_id"], d["input_mode"], ", ".join(d["topics"])])
                 for d in col.find({"topics": "DBMS"}).sort("experience_id", 1)]
    out["Q9"] = [show([d["_id"], d["n"]]) for d in col.aggregate([
        {"$match": {"experience_id": {"$in": approved}}}, {"$unwind": "$topics"},
        {"$group": {"_id": "$topics", "n": {"$sum": 1}}}, {"$sort": {"n": -1, "_id": 1}}])]
    out["Q10"] = [show([d["_id"], d["n"]]) for d in col.aggregate([
        {"$group": {"_id": "$input_mode", "n": {"$sum": 1}}}, {"$sort": {"_id": 1}}])]
    client.close()
    return out


# ---------------------------------------------------------------- check

def check():
    problems = 0

    def line(state, what, hint=""):
        nonlocal problems
        problems += state == "FAIL"
        print(f"[{state:4}] {what}" + (f"  ->  {hint}" if hint and state != "OK" else ""))

    def test(what, fn, hint):
        try:
            ok = fn()
        except Exception as exc:
            ok, hint = False, f"{hint} ({type(exc).__name__})"
        line("OK" if ok else "FAIL", what, hint)
        return ok

    url, mongo, db = settings()

    def mysql_ready():
        e = create_engine(url.set(database=NO_DB))
        with e.connect() as c:
            c.exec_driver_sql("SELECT 1")
        e.dispose()
        return True

    def mongo_ready():
        from pymongo import MongoClient
        MongoClient(mongo, serverSelectionTimeoutMS=3000).admin.command("ping")
        return True

    def programs():
        e = create_engine(url.set(database=NO_DB))
        with e.connect() as c:
            n = c.exec_driver_sql(
                "SELECT (SELECT COUNT(*) FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=%s)"
                " + (SELECT COUNT(*) FROM information_schema.VIEWS WHERE TABLE_SCHEMA=%s)"
                " + (SELECT COUNT(*) FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA=%s)", (db, db, db)).scalar()
        e.dispose()
        return n == 3

    def logins():
        from werkzeug.security import check_password_hash
        passwords = demo_passwords()
        e = create_engine(url.set(database=db))
        with e.connect() as c:
            users = {r[0]: r[1:] for r in c.exec_driver_sql("SELECT user_id, password_hash, account_status FROM app_users")}
        e.dispose()
        return all(uid in users and users[uid][1] == "active" and check_password_hash(users[uid][0], passwords[uid])
                   for uid in passwords)

    both = test("MySQL is running", mysql_ready, "start the MySQL service")
    both &= test("MongoDB is running", mongo_ready, "start the MongoDB service")
    if both and test("Demo database has the trigger, view and procedure", programs, "run: start_demo.ps1 -Reset"):
        try:
            got = run_queries()
            changed = [q for q in EXPECTED if got[q] != EXPECTED[q]]
            line("WARN" if changed else "OK", "Q1-Q10 give exactly the report's outputs" if not changed
                 else f"{', '.join(changed)} differ from the report", "normal after demo submissions; -Reset restores them")
        except Exception as exc:
            line("FAIL", "Q1-Q10 could not run", type(exc).__name__)
        test("Demo accounts can log in with the SEED_*_PASSWORD values of .env", logins,
             "run: start_demo.ps1 -Reset (after changing a password in .env)")
    test("spaCy model is installed", lambda: __import__("en_core_web_sm") is not None, "pip install -r requirements.txt")
    test("Whisper model is downloaded (works offline)", whisper_cached, "transcribe one recording while online")
    test("Frontend packages are installed", lambda: (ROOT / "frontend/node_modules/vite").exists(), "cd frontend; npm install")

    env = dotenv_values(ROOT / ".env")
    key, model = env.get("GROQ_API_KEY"), env.get("GROQ_LLM_MODEL") or "openai/gpt-oss-20b"
    if not key:
        line("WARN", "No GROQ_API_KEY", "AI suggestions will say 'not available'; everything else works")
    else:
        try:
            r = httpx.get("https://api.groq.com/openai/v1/models", headers={"Authorization": f"Bearer {key}"}, timeout=8)
            if r.status_code != 200:
                line("WARN", f"Groq refused the key (HTTP {r.status_code})", "AI suggestions won't work; everything else does")
            elif model not in [m.get("id") for m in r.json().get("data", [])]:
                line("WARN", f"Groq no longer offers {model}", "set GROQ_LLM_MODEL in .env")
            else:
                line("OK", "Groq answers (AI suggestions)")
        except Exception as exc:
            line("WARN", f"Groq/internet not reachable ({type(exc).__name__})", "AI suggestions and live speech need internet; the rest works")
    print("\nREADY" if not problems else f"\nNOT READY: {problems} problem(s)")
    return 1 if problems else 0


# ---------------------------------------------------------------- server

def demo_server_running(port):
    try:
        return bool(httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=3).json().get("demo"))
    except Exception:
        return False


def warm(port):
    base = f"http://127.0.0.1:{port}"
    if not demo_server_running(port):
        print(f"The backend on port {port} is not running on the demo database.")
        return 1
    login = httpx.post(f"{base}/api/auth/login", timeout=30,
                       json={"email": DEMO_USERS[0][1], "password": demo_passwords()[DEMO_USERS[0][0]]})
    if login.status_code != 200:
        print(f"Admin login failed: HTTP {login.status_code} (run with -Reset after changing a password in .env)")
        return 1
    admin = {"Authorization": "Bearer " + login.json()["token"]}
    r = httpx.get(f"{base}/api/experiences/pending", headers=admin, timeout=120)
    print("spaCy ready" if r.status_code == 200 else f"spaCy: HTTP {r.status_code}")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(bytes(32000))
    r = httpx.post(f"{base}/api/transcribe", content=buf.getvalue(), headers={**admin, "Content-Type": "audio/wav"}, timeout=300)
    print("Whisper ready" if r.status_code == 400 else f"Whisper: HTTP {r.status_code}")  # 400 = silence has no speech
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["reset", "check", "queries", "serve", "warm"])
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    try:
        if args.command == "reset":
            if demo_server_running(args.port):
                raise Refused("the demo backend is running: close it first.")
            reset()
            print(f"{DEMO_DB} rebuilt in MySQL and MongoDB.")
        elif args.command == "check":
            return check()
        elif args.command == "queries":
            got = run_queries()
            for q, rows in got.items():
                print(f"{q}: {'same as the report' if rows == EXPECTED[q] else 'DIFFERENT from the report'}", *rows, sep="\n   ")
            return int(got != EXPECTED)
        elif args.command == "warm":
            return warm(args.port)
        else:
            use_demo_environment()
            import uvicorn
            uvicorn.run("backend.main:app", host="127.0.0.1", port=args.port)
    except Refused as exc:
        print("REFUSED:", exc)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
