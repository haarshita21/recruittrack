"""
Back up the DEVELOPMENT data of the merged app (database "recruittrack_merged" in MySQL, collection "experiences" in
the MongoDB database of the same name).

    python scripts/backup.py           write a new backup into backups/ (git-ignored)
    python scripts/backup.py --list    show the backups

One backup = three files with the same date in their names:
    recruittrack_merged_2026-12-01_143000_mysql.sql           mysqldump: tables, data, trigger, view, procedure
    recruittrack_merged_2026-12-01_143000_experiences.jsonl   one MongoDB document per line (like mongoexport)
    recruittrack_merged_2026-12-01_143000_info.json           row counts and checksums, checked by restore.py

Never the demo databases (recruittrack_merged_demo is rebuilt by scripts/demo.py reset), and no longer the old
pre-merge "recruittrack" (its backups stay in backups/ but are not restored into the merged database).
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bson import json_util
from dotenv import dotenv_values
from pymongo import MongoClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

DB = "recruittrack_merged"
COLLECTION = "experiences"
FOLDER = ROOT / "backups"
# ..._test_xxxxxxxx_bak databases are created and removed by backend/tests/test_backup.py
ALLOWED = re.compile(r"recruittrack_(merged|test_[0-9a-f]{8}_bak)")
LOCAL = {"localhost", "127.0.0.1", "::1"}
CANONICAL = json_util.CANONICAL_JSON_OPTIONS  # keeps exact types (dates, int/long), so a restore is identical


class Refused(Exception):
    pass


def connections(db=DB):
    """(MySQL url for db, MongoDB uri). Refuses any other database and any other computer. Never printed."""
    if not ALLOWED.fullmatch(db) or "demo" in db:
        raise Refused(f"'{db}' is not the development database.")
    env = {**dotenv_values(ROOT / ".env"), **{k: v for k, v in os.environ.items() if k in ("MYSQL_URL", "MONGO_URI")}}
    url = make_url(env["MYSQL_URL"])
    mongo = env.get("MONGO_URI") or "mongodb://localhost:27017"
    hosts = re.match(r"mongodb://(?:[^@/]*@)?([^/?]+)", mongo)
    if url.host not in LOCAL or not hosts or any(h.rsplit(":", 1)[0] not in LOCAL for h in hosts.group(1).split(",")):
        raise Refused("MYSQL_URL or MONGO_URI is not on this computer.")
    return url.set(database=db), mongo


def tool(name):
    found = shutil.which(name) or next(
        (str(p) for p in sorted(Path(r"C:\Program Files\MySQL").glob(rf"MySQL Server*\bin\{name}.exe"), reverse=True)), None)
    if not found:
        raise Refused(f"{name} was not found. It comes with MySQL Server.")
    return found


def mysql_command(program, url, *args):
    """The password goes through the environment, so it is not visible in the process list."""
    cmd = [tool(program), "-h", url.host, "-P", str(url.port or 3306), "-u", url.username, "--default-character-set=utf8mb4", *args]
    return cmd, {**os.environ, "MYSQL_PWD": url.password or ""}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def count_rows(url):
    engine = create_engine(url)
    with engine.connect() as c:
        tables = [r[0] for r in c.exec_driver_sql(
            "SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE() "
            "AND TABLE_TYPE = 'BASE TABLE' ORDER BY TABLE_NAME")]
        counts = {t: c.exec_driver_sql(f"SELECT COUNT(*) FROM `{t}`").scalar() for t in tables}
        programs = sorted(r[0] for r in c.exec_driver_sql(
            "SELECT TRIGGER_NAME FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA = DATABASE() "
            "UNION SELECT TABLE_NAME FROM information_schema.VIEWS WHERE TABLE_SCHEMA = DATABASE() "
            "UNION SELECT ROUTINE_NAME FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA = DATABASE()"))
        ids = [r[0] for r in c.exec_driver_sql("SELECT experience_id FROM student_experiences")] if "student_experiences" in counts else []
    engine.dispose()
    return counts, programs, ids


def backup(db=DB, folder=FOLDER, note=""):
    """Returns the stamp, e.g. recruittrack_merged_2026-12-01_143000. A failed backup leaves no files."""
    url, mongo = connections(db)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = f"{db}_{datetime.now():%Y-%m-%d_%H%M%S}{note}"
    files = {k: folder / f"{stamp}_{k}" for k in ("mysql.sql", "experiences.jsonl", "info.json")}
    if any(p.exists() for p in files.values()):
        raise Refused(f"{stamp} already exists.")
    try:
        # --single-transaction: one consistent picture, without locking the tables
        cmd, env = mysql_command(
            "mysqldump", url, "--single-transaction", "--routines", "--triggers", "--hex-blob", "--no-tablespaces",
            "--set-gtid-purged=OFF", f"--result-file={files['mysql.sql']}", db)
        r = subprocess.run(cmd, env=env, capture_output=True, text=True)
        tail = files["mysql.sql"].read_text(encoding="utf-8")[-200:] if files["mysql.sql"].exists() else ""
        if r.returncode != 0 or "-- Dump completed" not in tail:
            raise Refused("mysqldump failed: " + r.stderr.strip()[-300:])

        client = MongoClient(mongo, serverSelectionTimeoutMS=3000)
        docs = list(client[db][COLLECTION].find().sort("_id", 1))
        client.close()
        with files["experiences.jsonl"].open("w", encoding="utf-8", newline="\n") as f:
            f.writelines(json_util.dumps(d, json_options=CANONICAL) + "\n" for d in docs)

        counts, programs, ids = count_rows(url)
        files["info.json"].write_text(json.dumps({
            "database": db, "created": datetime.now().isoformat(timespec="seconds"), "tables": counts, "programs": programs,
            "documents": len(docs), "sha256": {k: sha256(files[k]) for k in ("mysql.sql", "experiences.jsonl")},
        }, indent=1), encoding="utf-8")
    except BaseException:
        for p in files.values():
            p.unlink(missing_ok=True)
        raise
    unmatched = sorted(set(ids) ^ {d.get("experience_id") for d in docs})
    return stamp, unmatched


def stamps(folder=FOLDER, db=DB):
    """Backups of db only: an old "recruittrack_2026-..." backup is not one of "recruittrack_merged"."""
    own = re.compile(re.escape(db) + r"_\d{4}-\d\d-\d\d_\d{6}")
    names = (p.name[: -len("_info.json")] for p in folder.glob("*_info.json")) if folder.exists() else []
    return sorted(n for n in names if own.match(n))


def main():
    if "--list" in sys.argv[1:]:
        for s in stamps():
            info = json.loads((FOLDER / f"{s}_info.json").read_text(encoding="utf-8"))
            print(f"{s}   {sum(info['tables'].values())} MySQL rows, {info['documents']} MongoDB documents")
        return 0
    try:
        stamp, unmatched = backup()
    except Refused as exc:
        print("FAILED:", exc)
        return 1
    print(f"Backup written: backups\\{stamp}_*")
    if unmatched:  # the two databases can't be read at the very same moment
        print(f"WARNING: experience ids found in only one database: {unmatched}. Stop the server and back up again.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
