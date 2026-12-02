"""
Load Person 1's sample data (database/sample_data.sql, written for HER OLD schema) into the merged database.

    python scripts\\load_sample_data.py           # dry run: shows what would be inserted or skipped, writes NOTHING
    python scripts\\load_sample_data.py --apply   # writes

Only into recruittrack_merged (MySQL AND MongoDB); any other database is refused before anything is read.
Her file is read, never executed: its USE line and old column names don't fit the merged schema, so every row is
translated here (INTEGRATION_PLAN.md step E2):

  companies          name, industry, website, description                       (skipped if the name exists)
  placement_drives   package -> package_lpa, 'RVCE' -> on-campus, status lower-case (skipped if company+year+role exist)
  assessments        assessment_type -> type, duration_minutes -> duration, round_no 1, 2, ... per drive in file order,
                     difficulty lower-case (MIXED -> NULL)                     (skipped if drive+round_no exist)
  assessment_topics  her free text -> one of the 8 NLP labels (TOPIC_MAP below); topics that fit none are skipped and
                     listed; two texts with the same label are stored once (PRIMARY KEY (assessment_id, topic))
  students           "First [Middle] Last" split; long branch names -> CSE/ISE/ECE/EEE/AIML
                     (skipped if name + branch + year + profile URL exist)
  applications       outcome -> final_status (REJECTED -> not_selected); outcome (last round reached) stays NULL,
                     her file doesn't record it                                (skipped if student+drive exist)
  experiences        through Person 2's real submit pipeline, save_experience(): redaction, NLP tags, MySQL + MongoDB
                     in one flow, own source row (student, unverified). Those APPROVED in her file are then approved by
                     admin user 1 through the real moderation code (set_status), so the trigger writes moderation_log.
                     PENDING ones stay pending (they show up in the Verification Queue).
                     (skipped if drive + student + round + date exist)

NOT loaded: her app_users (we have our own seed users with real hashes), her sources (each submission gets its own
source row, decision of 25 Nov 2026) and her import_batches (that history belongs to her old upload code).

Safe to run twice: every row is looked up first and skipped if it exists. Reference data is written in ONE MySQL
transaction (all or nothing); each experience is its own two-database submit, so a rerun after a failure only adds
the experiences that are still missing.
"""
import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import text  # noqa: E402

from backend import config  # noqa: E402
from backend.database.mysql import get_engine  # noqa: E402

SAMPLE = ROOT / "database" / "sample_data.sql"
TARGET = "recruittrack_merged"
ADMIN_USER_ID = 1

BRANCH = {
    "computer science and engineering": "CSE",
    "information science and engineering": "ISE",
    "electronics and communication engineering": "ECE",
    "electrical and electronics engineering": "EEE",
    "artificial intelligence and machine learning": "AIML",
}
FINAL_STATUS = {"SELECTED": "selected", "REJECTED": "not_selected", "IN_PROGRESS": "in_progress", "WITHDRAWN": "withdrawn"}
DIFFICULTY = {"EASY": "easy", "MEDIUM": "medium", "HARD": "hard", "MIXED": None}
CAMPUS = {"rvce": "on-campus", "on-campus": "on-campus", "off-campus": "off-campus", "virtual": "virtual"}
DRIVE_STATUS = {"UPCOMING": "upcoming", "ONGOING": "ongoing", "COMPLETED": "completed"}  # CANCELLED: not in the schema

# Her free-text assessment topics -> the 8 frozen NLP labels (None = fits none of them: skipped and listed).
TOPIC_MAP = {
    "Binary Trees & Graphs": "DSA",
    "Dynamic Programming": "DSA",
    "Sliding Window & Two Pointers": "DSA",
    "Arrays & Hash Maps": "DSA",
    "Breadth First Search": "DSA",
    "Object-Oriented Design": "OOP",
    "Trie Data Structure": "DSA",
    "Dynamic Programming on Grids": "DSA",
    "Graph Traversal (Dijkstra)": "DSA",
    "Computer Networks Protocols": "Computer Networks",
    "Bit Manipulation": "DSA",
    "Array Sorting & Searching": "DSA",
    "Probability & Combinatorics": "Aptitude",
    "Database Management & SQL": "DBMS",
    "Shortest Path Algorithms": "DSA",
    "Stack & Monotonic Queue": "DSA",
    "Disjoint Set Union (DSU)": "DSA",
    "String Hashing": "DSA",
    "Operating Systems Virtual Memory": "Operating Systems",
    "Quantitative Aptitude": "Aptitude",
    "Heaps & Priority Queues": "DSA",
    "Segment Trees": "DSA",
    "Pointer Arithmetic & Memory Management": None,  # C programming; "memory management" here is not the OS topic
    "Microcontrollers & Architecture": None,         # embedded hardware: none of the 8 labels
    "SQL Joins & Aggregations": "DBMS",
}


class New:
    """A row that the dry run would insert: it has no id yet, so nothing that depends on it can exist either."""
    def __repr__(self):
        return "new"


NEW = New()


# ---------------------------------------------------------------- reading her file (never executed)

def parse_inserts(sql):
    """{table: [row dict, ...]} from every 'INSERT INTO t (cols) VALUES (...), (...);' in the file."""
    tables = {}
    for m in re.finditer(r"INSERT INTO\s+`?(\w+)`?\s*\(([^)]*)\)\s*VALUES\s*", sql, re.IGNORECASE):
        columns = [c.strip(" `") for c in m.group(2).split(",")]
        rows, i = _read_tuples(sql, m.end())
        tables.setdefault(m.group(1), []).extend(dict(zip(columns, r, strict=True)) for r in rows)
    return tables


def _read_tuples(sql, i):
    """Read (v, v, ...), (...) up to the closing ';'. Strings may contain commas, brackets and '' (an escaped quote)."""
    rows = []
    while True:
        while sql[i] in " \t\r\n,":
            i += 1
        if sql[i] == ";":
            return rows, i
        assert sql[i] == "(", f"unexpected {sql[i:i + 20]!r}"
        i += 1
        values = []
        while True:
            while sql[i] in " \t\r\n":
                i += 1
            if sql[i] == "'":
                j, chars = i + 1, []
                while True:
                    if sql[j] == "'" and sql[j + 1:j + 2] == "'":
                        chars.append("'")
                        j += 2
                    elif sql[j] == "'":
                        break
                    elif sql[j] == "\\":
                        chars.append(sql[j + 1])
                        j += 2
                    else:
                        chars.append(sql[j])
                        j += 1
                values.append("".join(chars))
                i = j + 1
            else:
                m = re.compile(r"NULL|-?\d+(?:\.\d+)?", re.IGNORECASE).match(sql, i)
                assert m, f"unexpected value at {sql[i:i + 20]!r}"
                token = m.group(0)
                values.append(None if token.upper() == "NULL" else (float(token) if "." in token else int(token)))
                i = m.end()
            while sql[i] in " \t\r\n":
                i += 1
            if sql[i] == ",":
                i += 1
            elif sql[i] == ")":
                i += 1
                rows.append(values)
                break
            else:
                raise AssertionError(f"unexpected {sql[i:i + 20]!r}")


# ---------------------------------------------------------------- translating values

def split_name(full):
    """'Aditya Sharma' -> ('Aditya', None, 'Sharma'); 'A B C' -> ('A', 'B', 'C'); one word -> (word, None, None)."""
    parts = full.split()
    if len(parts) == 1:
        return parts[0], None, None
    return parts[0], " ".join(parts[1:-1]) or None, parts[-1]


def branch_code(name):
    code = BRANCH.get(name.strip().lower(), name.strip().upper())
    if len(code) > 10:
        raise ValueError(f"Unknown branch {name!r}: add it to BRANCH.")
    return code


def campus(value):
    return CAMPUS[(value or "rvce").strip().lower()]


# ---------------------------------------------------------------- safety

def check_target(conn):
    """Only recruittrack_merged, in both databases. Raises SystemExit otherwise, before anything is read or written."""
    mysql_db = conn.execute(text("SELECT DATABASE()")).scalar()
    if mysql_db != TARGET or config.MONGO_DB != TARGET:
        raise SystemExit(f"Refused: this script only loads into {TARGET} "
                         f"(MySQL is {mysql_db!r}, MongoDB is {config.MONGO_DB!r}). Nothing was changed.")
    admin = conn.execute(text("SELECT role FROM app_users WHERE user_id = :u"), {"u": ADMIN_USER_ID}).scalar()
    if admin != "admin":
        raise SystemExit(f"Refused: user {ADMIN_USER_ID} must be the admin who approves the experiences. Nothing was changed.")


# ---------------------------------------------------------------- the load

def load_reference(conn, data, apply, out):
    """Companies, drives, assessments, topics, students, applications. Returns her id -> our id (or NEW) per table."""
    def one(sql, **params):
        return conn.execute(text(sql), params).scalar()

    def insert(sql, **params):
        return conn.execute(text(sql), params).lastrowid if apply else NEW

    ids = {"company": {}, "drive": {}, "assessment": {}, "student": {}}

    for c in data["companies"]:
        found = one("SELECT company_id FROM companies WHERE name = :n", n=c["name"])
        if found:
            out("companies", "skip", c["name"], "name exists")
        else:
            found = insert("INSERT INTO companies (name, industry, company_website, description) "
                           "VALUES (:n, :i, :w, :d)", n=c["name"], i=c["industry"], w=c["company_website"], d=c["description"])
            out("companies", "insert", c["name"])
        ids["company"][c["company_id"]] = found

    for d in data["placement_drives"]:
        company_id = ids["company"][d["company_id"]]
        status = DRIVE_STATUS[d["drive_status"].upper()]
        label = f"{d['year']} {d['role']} ({status}, {d['package']} LPA)"
        found = None if company_id is NEW else one(
            "SELECT drive_id FROM placement_drives WHERE company_id = :c AND year = :y AND role = :r",
            c=company_id, y=d["year"], r=d["role"])
        if found:
            out("placement_drives", "skip", label, "company + year + role exist")
        else:
            found = insert("INSERT INTO placement_drives (company_id, year, role, package_lpa, eligibility_criteria, campus, "
                           "drive_status) VALUES (:c, :y, :r, :p, :e, :cp, :s)", c=company_id, y=d["year"], r=d["role"],
                           p=d["package"], e=d["eligibility_criteria"], cp=campus(d["campus"]), s=status)
            out("placement_drives", "insert", label)
        ids["drive"][d["drive_id"]] = found

    rounds = {}
    for a in data["assessments"]:
        drive_id = ids["drive"][a["drive_id"]]
        round_no = rounds[a["drive_id"]] = rounds.get(a["drive_id"], 0) + 1
        difficulty = DIFFICULTY[a["difficulty_level"].upper()] if a["difficulty_level"] else None
        label = f"drive {a['drive_id']} round {round_no}: {a['assessment_type']} ({difficulty}, {a['platform']})"
        found = None if drive_id is NEW else one(
            "SELECT assessment_id FROM assessments WHERE drive_id = :d AND round_no = :n", d=drive_id, n=round_no)
        if found:
            out("assessments", "skip", label, "drive + round_no exist")
        else:
            found = insert("INSERT INTO assessments (drive_id, round_no, type, duration, difficulty_level, platform, "
                           "question_count) VALUES (:d, :n, :t, :du, :dl, :p, :q)", d=drive_id, n=round_no,
                           t=a["assessment_type"], du=a["duration_minutes"], dl=difficulty, p=a["platform"],
                           q=a["question_count"])
            out("assessments", "insert", label)
        ids["assessment"][a["assessment_id"]] = found

    done = set()
    for t in data["assessment_topics"]:
        assessment_id = ids["assessment"][t["assessment_id"]]
        label = TOPIC_MAP.get(t["topic_name"], "unmapped")
        what = f"assessment {t['assessment_id']}: {t['topic_name']!r} -> {label}"
        if label in (None, "unmapped"):
            out("assessment_topics", "skip", what, "fits none of the 8 labels")
            continue
        if (t["assessment_id"], label) in done:
            out("assessment_topics", "skip", what, "same label already added for this assessment")
            continue
        done.add((t["assessment_id"], label))
        exists = assessment_id is not NEW and one(
            "SELECT 1 FROM assessment_topics WHERE assessment_id = :a AND topic = :t", a=assessment_id, t=label)
        if exists:
            out("assessment_topics", "skip", what, "exists")
        else:
            if apply:
                conn.execute(text("INSERT INTO assessment_topics (assessment_id, topic) VALUES (:a, :t)"),
                             {"a": assessment_id, "t": label})
            out("assessment_topics", "insert", what)

    for s in data["students"]:
        first, middle, last = split_name(s["name"])
        branch = branch_code(s["branch"])
        label = f"{first} | {middle or '-'} | {last or '-'}, {branch} {s['graduation_year']}"
        found = one("SELECT student_id FROM students WHERE first_name = :f AND last_name <=> :l AND branch = :b "
                    "AND graduation_year = :y AND public_profile_url <=> :u ORDER BY student_id LIMIT 1",
                    f=first, l=last, b=branch, y=s["graduation_year"], u=s["public_profile_url"])
        if found:
            out("students", "skip", label, "name + branch + year + profile URL exist")
        else:
            found = insert("INSERT INTO students (first_name, middle_name, last_name, branch, graduation_year, "
                           "public_profile_url) VALUES (:f, :m, :l, :b, :y, :u)", f=first, m=middle, l=last, b=branch,
                           y=s["graduation_year"], u=s["public_profile_url"])
            out("students", "insert", label)
        ids["student"][s["student_id"]] = found

    for a in data["applications"]:
        student_id, drive_id = ids["student"][a["student_id"]], ids["drive"][a["drive_id"]]
        final = FINAL_STATUS[a["outcome"].upper()]
        label = f"student {a['student_id']} -> drive {a['drive_id']}: {a['outcome']} -> {final}"
        exists = NEW not in (student_id, drive_id) and one(
            "SELECT 1 FROM applications WHERE student_id = :s AND drive_id = :d", s=student_id, d=drive_id)
        if exists:
            out("applications", "skip", label, "student + drive exist")
        else:
            insert("INSERT INTO applications (student_id, drive_id, application_date, final_status) "
                   "VALUES (:s, :d, :a, :f)", s=student_id, d=drive_id, a=a["application_date"], f=final)
            out("applications", "insert", label)
    return ids


def load_experiences(data, ids, apply, out):
    """Each through the real submit pipeline; the APPROVED ones then through the real moderation code."""
    from backend.nlp.tagger import redact_round_name, tag_experience
    from backend.routes.experiences import ExperienceIn, StatusIn, save_experience, set_status

    def new_source(conn):  # the same row the API makes for a student's own submission
        return conn.execute(text("INSERT INTO sources (source_type, collection_date) VALUES ('student', CURDATE())")).lastrowid

    for e in data["student_experiences"]:
        drive_id, student_id = ids["drive"][e["drive_id"]], ids["student"][e["student_id"]]
        status = e["submission_status"].upper()
        tagged = tag_experience(e["experience_text"])
        label = (f"drive {e['drive_id']}, student {e['student_id']}, {e['round_name']!r}, {e['experience_date']}, "
                 f"{status.lower()}; topics {tagged['topics']}"
                 f"{'' if tagged['cleaned_text'] == e['experience_text'] else '; text changed by redaction'}")
        exists = False
        if NEW not in (drive_id, student_id):
            with get_engine().connect() as conn:
                exists = conn.execute(text(
                    "SELECT 1 FROM student_experiences WHERE drive_id = :d AND student_id = :s "
                    "AND round_name = :r AND experience_date = :t"),
                    {"d": drive_id, "s": student_id, "r": redact_round_name(e["round_name"]), "t": e["experience_date"]}).first()
        if exists:
            out("experiences", "skip", label, "drive + student + round + date exist")
            continue
        out("experiences", "insert", label)
        if not apply:
            continue
        body = ExperienceIn(drive_id=drive_id, round_name=e["round_name"], experience_text=e["experience_text"],
                            experience_date=e["experience_date"], input_mode="text")
        saved = save_experience(body, new_source, student_id=student_id)
        if status == "APPROVED":
            set_status(StatusIn(status="approved"), experience_id=saved["experience_id"],
                       user={"user_id": ADMIN_USER_ID, "role": "admin"})
        print(f"    stored #{saved['experience_id']}{' and approved by user 1' if status == 'APPROVED' else ' (pending)'}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="write; without it nothing is written (dry run)")
    apply = parser.parse_args(argv).apply

    data = parse_inserts(SAMPLE.read_text(encoding="utf-8"))
    counts = {}

    def out(table, action, what, why=""):
        counts.setdefault(table, {"insert": 0, "skip": 0})[action] += 1
        print(f"  {'INSERT' if action == 'insert' else 'skip  '} {table:18} {what}{f'   [{why}]' if why else ''}")

    print(("WRITING" if apply else "DRY RUN (nothing is written)") + f": {SAMPLE.relative_to(ROOT)} -> {TARGET}")
    print(f"  not loaded from her file: app_users ({len(data.get('app_users', []))}), sources "
          f"({len(data.get('sources', []))}), import_batches ({len(data.get('import_batches', []))})")
    with get_engine().connect() as conn:
        check_target(conn)
        conn.rollback()  # ends the read the check started; the load below is its own transaction
        with conn.begin() as trans:
            ids = load_reference(conn, data, apply, out)
            if not apply:
                trans.rollback()  # nothing was written; this only ends the read transaction
    load_experiences(data, ids, apply, out)

    print("\nSummary:")
    for table, c in counts.items():
        print(f"  {table:18} {c['insert']:3} {'inserted' if apply else 'to insert'}, {c['skip']:3} skipped")
    if not apply:
        print("\nNothing was written. Run again with --apply to load.")


if __name__ == "__main__":
    main()
