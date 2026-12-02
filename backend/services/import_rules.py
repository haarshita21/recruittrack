"""
Excel import, part 2: check the rows against each other and the database, then insert them.

Every row gets one status:
  new        will be inserted
  duplicate  already in the database (or repeated in the file with the same values): skipped, never changed
  error      has at least one message; one error anywhere means nothing is imported

`target` is what a child row points to: ("db", id) = exists already, ("new", row number) = comes with this file.
"""
import unicodedata
from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from backend.services.import_file import SHEETS, parse, shown


def norm(value):
    """Compare names the way MySQL's UNIQUE does (utf8mb4_0900_ai_ci): ignoring case and accents."""
    decomposed = unicodedata.normalize("NFKD", " ".join((value or "").split()))
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


@dataclass
class Row:
    sheet: str
    number: int
    values: dict = field(default_factory=dict)  # checked values; a wrong or empty cell is None
    shown: dict = field(default_factory=dict)
    errors: list = field(default_factory=list)  # {"column", "message"}
    notes: list = field(default_factory=list)
    duplicate: bool = False
    target: tuple | None = None
    company: tuple | None = None  # the targets of this row's own parents
    drive: tuple | None = None
    student: tuple | None = None

    @property
    def status(self):
        return "error" if self.errors else "duplicate" if self.duplicate else "new"

    def error(self, column, message):
        self.errors.append({"column": column, "message": message})

    def wrong(self, *columns):
        return any(e["column"] in columns for e in self.errors)

    def public(self):
        return {"row": self.number, "status": self.status, "values": self.shown, "errors": self.errors, "notes": self.notes}


# ---------------------------------------------------------------- what is in the database now

def load_existing(conn):
    def rows(sql):
        return [dict(r) for r in conn.execute(text(sql)).mappings()]

    db = {"companies": {}, "placement_drives": {}, "students": {}, "assessments": {}, "applications": {}}
    for r in rows("SELECT company_id AS id, name, industry, company_website, description FROM companies"):
        db["companies"][norm(r["name"])] = r
    for r in rows("SELECT drive_id AS id, company_id, year, role, drive_date, package_lpa, eligibility_criteria, "
                  "campus, drive_status FROM placement_drives"):
        db["placement_drives"][("db", r["company_id"]), r["year"], norm(r["role"])] = r
    for r in rows("SELECT student_id AS id, first_name, middle_name, last_name, branch, graduation_year, "
                  "public_profile_url FROM students ORDER BY student_id"):
        db["students"].setdefault(_student_key(r), []).append(r)
    topics = {}
    for r in rows("SELECT assessment_id, topic FROM assessment_topics"):
        topics.setdefault(r["assessment_id"], []).append(r["topic"])
    for r in rows("SELECT assessment_id AS id, drive_id, round_no, type, duration, difficulty_level, platform, "
                  "question_count FROM assessments"):
        db["assessments"][("db", r["drive_id"]), r["round_no"]] = {**r, "topics": sorted(topics.get(r["id"], [])) or None}
    for r in rows("SELECT application_id AS id, student_id, drive_id, application_date, outcome, final_status "
                  "FROM applications"):
        db["applications"][("db", r["student_id"]), ("db", r["drive_id"])] = r
    return db


def _student_key(v):
    return (norm(v["first_name"]), norm(v["middle_name"]), norm(v["last_name"]), norm(v["branch"]), v["graduation_year"])


# ---------------------------------------------------------------- checking

def check(raw, db):
    """raw = read_file(...), db = load_existing(...) -> {sheet: [Row, ...]}. Reads nothing else and writes nothing."""
    sheets = {name: [_cells(name, number, cells) for number, cells in raw[name]] for name in SHEETS}
    seen = {name: {} for name in SHEETS}  # key -> first row with that key

    for row in sheets["companies"]:
        if not row.wrong("name"):
            key = norm(row.values["name"])
            _place(row, key, db["companies"].get(key), seen["companies"])

    for row in sheets["placement_drives"]:
        row.company = _company(row, seen, db)
        if row.company and not row.wrong("year", "role"):
            key = (row.company, row.values["year"], norm(row.values["role"]))
            _place(row, key, db["placement_drives"].get(key), seen["placement_drives"])

    _students(sheets["students"], seen["students"], db["students"])

    for row in sheets["assessments"]:
        row.drive = _drive(row, seen, db)
        if row.drive and not row.wrong("round_no"):
            key = (row.drive, row.values["round_no"])
            _place(row, key, db["assessments"].get(key), seen["assessments"])

    for row in sheets["applications"]:
        row.student = _student(row, seen["students"])
        row.drive = _drive(row, seen, db)
        if row.student and row.drive:
            key = (row.student, row.drive)
            _place(row, key, db["applications"].get(key), seen["applications"])
    return sheets


def _cells(sheet, number, cells):
    """Required fields, formats, lengths and allowed values of one row."""
    row = Row(sheet, number)
    for col in SHEETS[sheet]:
        cell = cells[col.name]
        row.shown[col.name] = shown(cell) or (f"({col.default})" if col.default else "")
        row.values[col.name] = None
        try:
            row.values[col.name] = parse(col, cell)
        except ValueError as exc:
            row.error(col.name, f"{col.name} {exc}.")
    return row


def _different(sheet, values, other):
    """Columns with another value. Key columns are equal by definition; an empty cell claims nothing."""
    return [c.name for c in SHEETS[sheet]
            if not c.key and values[c.name] is not None and values[c.name] != other[c.name]]


def _place(row, key, existing, seen):
    """Unique rules: is a row with this key already in the file or in the database?"""
    first = seen.get(key)
    if first is None:
        seen[key] = row
        if existing:
            _already_stored(row, existing)
        else:
            row.target = ("new", row.number)
    elif not row.errors:
        if first.errors or _different(row.sheet, row.values, first.values) or _different(row.sheet, first.values, row.values):
            row.error(None, f"Repeats row {first.number}, but with different values. Keep only one.")
        else:
            row.duplicate, row.target = True, first.target
            row.notes.append(f"Same as row {first.number}.")


def _already_stored(row, existing):
    row.duplicate, row.target = True, ("db", existing["id"])
    row.notes.append(f"Already in the database (id {existing['id']}).")
    different = _different(row.sheet, row.values, existing)
    if different:
        row.notes.append("The stored value is kept for: " + ", ".join(different) + ".")


def _students(rows, refs, existing):
    """
    The schema gives students no unique key (no USN), so a student is recognised by name + branch + graduation year.
    Two different people can share all of that; a different public_profile_url tells them apart.
    When it isn't clear who is meant, the row is an error instead of a guess.
    """
    by_person, claimed = {}, {}
    for row in rows:
        v = row.values
        if not row.wrong("student_ref"):
            ref = norm(v["student_ref"])
            first = refs.get(ref)
            if first:
                if not row.errors and not first.errors and _student_key(v) == _student_key(first.values) \
                        and norm(v["public_profile_url"]) == norm(first.values["public_profile_url"]):
                    row.duplicate, row.target = True, first.target
                    row.notes.append(f"Same as row {first.number}.")
                else:
                    row.error("student_ref", f"student_ref is already used in row {first.number}.")
                continue
            refs[ref] = row
        if row.errors:
            continue
        key = _student_key(v)
        same = [r for r in by_person.get(key, []) if _could_be_same(v, r.values)]
        by_person.setdefault(key, []).append(row)
        matches = [r for r in existing.get(key, []) if _could_be_same(v, r)]
        if same:
            row.error(None, f"Same name, branch and year as row {same[0].number}. One person: use one row and one "
                            "student_ref. Two people: give each a different public_profile_url.")
        elif len(matches) > 1:
            row.error(None, "Several students in the database match this row. Add the public_profile_url to say who is meant.")
        elif matches and matches[0]["id"] in claimed:
            row.error(None, f"Matches the same stored student as row {claimed[matches[0]['id']]}.")
        elif matches:
            claimed[matches[0]["id"]] = row.number
            _already_stored(row, matches[0])
        else:
            row.target = ("new", row.number)


def _could_be_same(a, b):
    one, two = norm(a["public_profile_url"]), norm(b["public_profile_url"])
    return not (one and two and one != two)


# References: a child may point to a row of this file or of the database.

def _parent(row, column, parent):
    if parent.errors and not (parent.target and parent.target[0] == "db"):
        row.error(column, f"{parent.sheet} row {parent.number}, which this row needs, has errors.")
        return None
    return parent.target


def _company(row, seen, db):
    name = row.values["company_name"]
    if name is None:
        return None
    key = norm(name)
    if key in seen["companies"]:
        return _parent(row, "company_name", seen["companies"][key])
    if key in db["companies"]:
        return ("db", db["companies"][key]["id"])
    row.error("company_name", "This company is not in the companies sheet or in the database.")
    return None


def _drive(row, seen, db):
    company = _company(row, seen, db)
    if not company or row.wrong("year", "role"):
        return None
    key = (company, row.values["year"], norm(row.values["role"]))
    if key in seen["placement_drives"]:
        return _parent(row, "role", seen["placement_drives"][key])
    if key in db["placement_drives"]:
        return ("db", db["placement_drives"][key]["id"])
    row.error("role", "This drive (company + year + role) is not in the placement_drives sheet or in the database.")
    return None


def _student(row, refs):
    ref = row.values["student_ref"]
    if ref is None:
        return None
    if norm(ref) not in refs:
        row.error("student_ref", "This student_ref is not in the students sheet. List the student there "
                                 "(students already in the database are recognised).")
        return None
    return _parent(row, "student_ref", refs[norm(ref)])


def summary(sheets):
    return {name: {s: sum(r.status == s for r in rows) for s in ("new", "duplicate", "error")}
            for name, rows in sheets.items()}


# ---------------------------------------------------------------- inserting

class InsertFailed(Exception):
    def __init__(self, row):
        self.row = row  # None = the import_batches row


INSERTS = {
    "companies": """
        INSERT INTO companies (name, industry, company_website, description)
        VALUES (:name, :industry, :company_website, :description)""",
    "placement_drives": """
        INSERT INTO placement_drives (company_id, year, drive_date, role, package_lpa, eligibility_criteria,
                                      campus, drive_status)
        VALUES (:company_id, :year, :drive_date, :role, :package_lpa, :eligibility_criteria, :campus, :drive_status)""",
    "students": """
        INSERT INTO students (first_name, middle_name, last_name, branch, graduation_year, public_profile_url)
        VALUES (:first_name, :middle_name, :last_name, :branch, :graduation_year, :public_profile_url)""",
    "assessments": """
        INSERT INTO assessments (drive_id, round_no, type, duration, difficulty_level, platform, question_count)
        VALUES (:drive_id, :round_no, :type, :duration, :difficulty_level, :platform, :question_count)""",
    "applications": """
        INSERT INTO applications (student_id, drive_id, application_date, outcome, final_status)
        VALUES (:student_id, :drive_id, :application_date, :outcome, :final_status)""",
}
TOPIC_INSERT = "INSERT INTO assessment_topics (assessment_id, topic) VALUES (:assessment_id, :topic)"
BATCH_INSERT = """
    INSERT INTO import_batches (imported_by, file_name, file_sha256, companies_added, drives_added, students_added,
                                assessments_added, topics_added, applications_added, duplicates_skipped)
    VALUES (:imported_by, :file_name, :file_sha256, :companies, :placement_drives, :students,
            :assessments, :assessment_topics, :applications, :duplicates)"""


def insert_all(conn, sheets, imported_by, file_name, file_sha256):
    """Runs inside the caller's transaction and never commits. Any exception makes the caller roll everything back."""
    new_ids = {}  # (sheet, row number) -> the id MySQL gave it

    def real(sheet, target):
        if target is None:
            return None
        kind, number = target
        return number if kind == "db" else new_ids[sheet, number]

    added = dict.fromkeys([*SHEETS, "assessment_topics"], 0)
    for sheet in SHEETS:  # parents before children
        for row in sheets[sheet]:
            if row.status != "new":
                continue
            values = {c.name: c.default if row.values[c.name] is None else row.values[c.name] for c in SHEETS[sheet]}
            values["company_id"] = real("companies", row.company)
            values["drive_id"] = real("placement_drives", row.drive)
            values["student_id"] = real("students", row.student)
            topics = values.pop("topics", None) or []
            try:
                # values only fill the :placeholders of that sheet's fixed SQL text; names it doesn't use are ignored
                new_id = conn.execute(text(INSERTS[sheet]), values).lastrowid
                new_ids[sheet, row.number] = new_id
                for topic in topics:
                    conn.execute(text(TOPIC_INSERT), {"assessment_id": new_id, "topic": topic})
            except DBAPIError as exc:
                raise InsertFailed(row) from exc
            added[sheet] += 1
            added["assessment_topics"] += len(topics)

    duplicates = sum(r.status == "duplicate" for rows in sheets.values() for r in rows)
    try:
        batch = conn.execute(text(BATCH_INSERT), {
            **added, "duplicates": duplicates,
            "imported_by": imported_by, "file_name": file_name, "file_sha256": file_sha256,
        }).lastrowid
    except DBAPIError as exc:
        raise InsertFailed(None) from exc
    return {"batch_id": batch, "added": added, "duplicates_skipped": duplicates}
