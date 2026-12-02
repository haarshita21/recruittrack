"""
Restore the DEVELOPMENT data from a backup made by scripts/backup.py. REPLACES the current "recruittrack_merged" data.

    python scripts/restore.py latest
    python scripts/restore.py recruittrack_merged_2026-12-01_143000
    python scripts/restore.py latest --check      only check that the backup can be restored; changes nothing

Before anything is replaced: checksums are compared, the dump is test-loaded into a scratch database, and the
current data is backed up (name ends in _before_restore). It shows what would change, and you must type
REPLACE MY DATA exactly; anything else, or Ctrl+C, changes nothing.
The demo databases are never read or written here (recruittrack_merged_demo is rebuilt by scripts/demo.py reset).
"""
import json
import signal
import subprocess
import sys
import uuid
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
from bson import json_util
from pymongo import MongoClient
from sqlalchemy import create_engine

from scripts.backup import CANONICAL, COLLECTION, DB, FOLDER, Refused, backup, connections, count_rows, mysql_command, sha256, stamps


PHRASE = "REPLACE MY DATA"  # nobody types this by habit, unlike the project's name


@contextmanager
def uninterrupted():
    """Ignore Ctrl+C for the few seconds in which the data is replaced: stopping there would leave half of it."""
    old = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, old)


def server_is_running():
    """The app must not write while its data is being replaced."""
    # 8000/8001: the merged FastAPI app; 5000: Person 1's old Flask app or Person 2's archived backend
    for port in (8000, 8001, 5000):
        try:
            httpx.get(f"http://127.0.0.1:{port}/openapi.json", timeout=2)
            return True
        except httpx.HTTPError:
            pass
    return False


def load_dump(url, path):
    cmd, env = mysql_command("mysql", url, "--init-command=SET SESSION lock_wait_timeout=10", url.database)
    with path.open("rb") as f:
        # its own process group, so Ctrl+C in this window doesn't stop mysql half-way (Windows)
        r = subprocess.run(cmd, env=env, stdin=f, capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    if r.returncode != 0:
        raise Refused("MySQL refused the dump: " + r.stderr.decode(errors="replace").strip()[-300:])


def recreate(url):
    server = create_engine(url.set(database="information_schema"), isolation_level="AUTOCOMMIT")
    with server.connect() as c:
        c.exec_driver_sql("SET SESSION lock_wait_timeout = 10")  # fail instead of hanging on an open Workbench transaction
        c.exec_driver_sql(f"DROP DATABASE IF EXISTS `{url.database}`")
        c.exec_driver_sql(f"CREATE DATABASE `{url.database}` CHARACTER SET utf8mb4")
    server.dispose()


def drop(url):
    server = create_engine(url.set(database="information_schema"), isolation_level="AUTOCOMMIT")
    with server.connect() as c:
        c.exec_driver_sql(f"DROP DATABASE IF EXISTS `{url.database}`")
    server.dispose()


def contents(url):
    """({table: Counter of rows}, programs), or empty if the database does not exist."""
    server = create_engine(url.set(database="information_schema"))
    with server.connect() as c:
        exists = c.exec_driver_sql("SELECT 1 FROM SCHEMATA WHERE SCHEMA_NAME = %s", (url.database,)).first()
    server.dispose()
    if not exists:
        return {}, []
    counts, programs, _ = count_rows(url)
    engine = create_engine(url)
    with engine.connect() as c:
        rows = {t: Counter(map(repr, c.exec_driver_sql(f"SELECT * FROM `{t}`").all())) for t in counts}
    engine.dispose()
    return rows, programs


def differences(scratch, url, docs, mongo):
    """Lines saying what a restore would change, and whether anything would."""
    then, then_programs = contents(scratch)
    now, now_programs = contents(url)
    back = lambda n: f"{n} come{'s' if n == 1 else ''} back"
    lines, changed = [], False

    def line(name, removed, returning):
        nonlocal changed
        changed |= bool(removed or returning)
        lines.append(f"{name}: " + (f"{removed} removed, {back(returning)}" if removed or returning else "no difference"))

    for t in sorted(then):
        line(t, (now.get(t, Counter()) - then[t]).total(), (then[t] - now.get(t, Counter())).total())
    for t in sorted(set(now) - set(then)):
        changed = True
        lines.append(f"{t}: the whole table is removed ({now[t].total()} rows)")
    client = MongoClient(mongo, serverSelectionTimeoutMS=3000)
    as_text = lambda ds: Counter(json_util.dumps(d, json_options=CANONICAL) for d in ds)
    doc_now, doc_then = as_text(client[url.database][COLLECTION].find()), as_text(docs)
    client.close()
    line(f"MongoDB {COLLECTION}", (doc_now - doc_then).total(), (doc_then - doc_now).total())
    for label, names in (("comes back", set(then_programs) - set(now_programs)), ("is removed", set(now_programs) - set(then_programs))):
        if names:
            changed = True
            lines.append(f"{label}: {', '.join(sorted(names))}")
    return lines, changed


def read_backup(stamp, db=DB, folder=FOLDER):
    """Check the files; returns (info, path of the dump, documents, differences). Changes nothing."""
    url, mongo = connections(db)
    paths = {k: folder / f"{stamp}_{k}" for k in ("mysql.sql", "experiences.jsonl", "info.json")}
    missing = [p.name for p in paths.values() if not p.exists()]
    if missing:
        raise Refused(f"missing: {', '.join(missing)}")
    info = json.loads(paths["info.json"].read_text(encoding="utf-8"))
    if info["database"] != db:
        raise Refused(f"this backup is of '{info['database']}', not of '{db}'.")
    for k, expected in info["sha256"].items():
        if sha256(paths[k]) != expected:
            raise Refused(f"{paths[k].name} was changed or is damaged.")
    lines = paths["experiences.jsonl"].read_text(encoding="utf-8").splitlines()
    docs = [json_util.loads(line, json_options=CANONICAL) for line in lines]
    if len(docs) != info["documents"]:
        raise Refused("the number of MongoDB documents does not match.")

    # a dump that names its database explicitly could write somewhere else than intended
    dump = paths["mysql.sql"].read_text(encoding="utf-8")
    if any(line.upper().startswith(("USE ", "CREATE DATABASE", "DROP DATABASE")) for line in dump.splitlines()):
        raise Refused("the dump switches databases.")

    # test-load into a scratch database
    scratch = url.set(database=f"recruittrack_test_{uuid.uuid4().hex[:8]}_bak")
    try:
        recreate(scratch)
        load_dump(scratch, paths["mysql.sql"])
        counts, programs, _ = count_rows(scratch)
        diff = differences(scratch, url, docs, mongo)
    finally:
        drop(scratch)
    if counts != info["tables"] or programs != info["programs"]:
        raise Refused("the test-load did not give the recorded tables and row counts.")
    return info, paths["mysql.sql"], docs, diff


def restore(stamp, confirmation, db=DB, folder=FOLDER):
    """Returns the stamp of the automatic backup of what was replaced."""
    url, mongo = connections(db)
    if confirmation != PHRASE:
        raise Refused("not confirmed; nothing was changed.")
    if server_is_running():
        raise Refused("a backend is running on port 8000, 8001 or 5000: close it first.")
    info, dump, docs, _ = read_backup(stamp, db, folder)
    if not contents(url)[0]:
        recreate(url)  # nothing there to back up; mysqldump needs the (empty) database to exist
    before, _ = backup(db, folder, note="_before_restore")

    with uninterrupted():
        _replace(url, mongo, db, info, dump, docs, before)
    return before


def _replace(url, mongo, db, info, dump, docs, before):
    from backend.database.mongo import EXPERIENCES_VALIDATOR

    try:
        recreate(url)
        load_dump(url, dump)
        # MongoDB: fill a temporary collection, then swap it in as one step
        client = MongoClient(mongo, serverSelectionTimeoutMS=3000)
        mdb = client[db]
        mdb.drop_collection(COLLECTION + "_restoring")
        new = mdb.create_collection(COLLECTION + "_restoring", validator=EXPERIENCES_VALIDATOR)
        new.create_index("experience_id", unique=True, name="uq_experience_id")
        new.create_index("topics", name="idx_topics")
        if docs:
            new.insert_many(docs)
        new.rename(COLLECTION, dropTarget=True)
        client.close()
    except Exception as exc:
        raise Refused(f"the restore stopped half-way ({type(exc).__name__}: {exc}). Your data from before is in {before}; "
                      f"restore that.") from None
    if count_rows(url)[0] != info["tables"]:
        raise Refused(f"row counts differ after the restore. Your data from before is in {before}.")


def main(argv, db=DB, folder=FOLDER, ask=input):
    args = [a for a in argv if not a.startswith("--")]
    known = [s for s in stamps(folder, db) if "_before_restore" not in s]
    if len(args) != 1:
        print(__doc__, "\nBackups:", *(stamps(folder, db) or ["none"]), sep="\n  ")
        return 2
    stamp = (known[-1] if known else None) if args[0] == "latest" else args[0]
    if stamp is None:
        print("There is no backup yet.")
        return 1
    try:
        info, _, docs, (lines, changed) = read_backup(stamp, db, folder)
        print(f"{stamp}: files are undamaged and the dump loads.")
        print("  " + ", ".join(f"{t} {n}" for t, n in info["tables"].items()))
        print(f"  {len(docs)} MongoDB documents; {', '.join(info['programs'])}")
        print("\nWhat a restore would change:")
        print("\n".join("  " + l for l in lines) if changed else "  Nothing would change: 0 rows and 0 documents differ.")
        if "--check" in argv:
            return 0
        print(f"\nThis REPLACES all current data in '{db}' (MySQL) and '{db}.{COLLECTION}' (MongoDB).")
        print("Press Enter (or Ctrl+C) to stop. AUTO_INCREMENT counters also go back to the backup's values.")
        try:
            answer = ask(f"To continue, type {PHRASE}: ")
        except (KeyboardInterrupt, EOFError):
            print()
            answer = ""
        before = restore(stamp, answer, db, folder)
    except KeyboardInterrupt:  # only possible before the replacement starts, see uninterrupted()
        print("\nSTOPPED by Ctrl+C; nothing was changed.")
        return 1
    except Refused as exc:
        print("STOPPED:", exc)
        return 1
    print(f"Restored. What was there before is in backups\\{before}_*")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
