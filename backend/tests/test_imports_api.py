"""
Excel import. Uses the real local MySQL. Every imported row carries a random tag and is deleted afterwards,
and each test also proves what was (not) written by counting all rows before and after.
"""
import io
import threading
import time
import uuid
import zipfile
from datetime import date, datetime

import pytest
from openpyxl import load_workbook
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from backend.database.mysql import get_engine
from backend.routes import imports
from backend.services import import_file, import_rules
from backend.services.body_limit import MAX_OTHER
from backend.tests.conftest import ADMIN, ALUMNI, STUDENT, needs_databases, query

pytestmark = needs_databases

TABLES = ("companies", "placement_drives", "students", "assessments", "assessment_topics", "applications", "import_batches")
HEAD = {**ADMIN, "Content-Type": imports.XLSX}


@pytest.fixture
def tag():
    """A unique company/last name; everything that carries it is deleted after the test."""
    t = "zz" + uuid.uuid4().hex[:10]
    yield t
    like = {"t": t + "%"}
    drives = ("SELECT drive_id FROM placement_drives d JOIN companies c ON c.company_id = d.company_id WHERE c.name LIKE :t")
    with get_engine().begin() as c:
        for sql in (
            f"DELETE FROM applications WHERE drive_id IN (SELECT * FROM ({drives}) x)",
            f"DELETE FROM assessments WHERE drive_id IN (SELECT * FROM ({drives}) x)",
            "DELETE d FROM placement_drives d JOIN companies c ON c.company_id = d.company_id WHERE c.name LIKE :t",
            "DELETE FROM companies WHERE name LIKE :t",
            "DELETE FROM students WHERE last_name LIKE :t",
            "DELETE FROM import_batches WHERE file_name LIKE :t",
        ):
            c.execute(text(sql), like)


def counts():
    return {t: query(f"SELECT COUNT(*) FROM {t}")[0][0] for t in TABLES}


def valid(t):
    """One company, two drives, two students, two assessments, two applications."""
    return {
        "companies": [dict(name=t, industry="Software", company_website="https://example.com", description="Made up")],
        "placement_drives": [
            dict(company_name=t, year=2026, role="SDE", drive_date=date(2025, 8, 18), package_lpa=12.5,
                 eligibility_criteria="CGPA >= 7", campus="virtual", drive_status="completed"),
            dict(company_name=t, year=2026, role="Analyst"),
        ],
        "students": [
            dict(student_ref="S1", first_name="Asha", last_name=t, branch="ISE", graduation_year=2026),
            dict(student_ref="S2", first_name="Ravi", middle_name="K", last_name=t, branch="CSE", graduation_year=2026),
        ],
        "assessments": [
            dict(company_name=t, year=2026, role="SDE", round_no=1, type="Online Test", duration=90,
                 difficulty_level="hard", platform="HackerRank", question_count=3, topics="DSA; dbms"),
            dict(company_name=t, year=2026, role="SDE", round_no=2, type="HR Interview"),
        ],
        "applications": [
            dict(student_ref="S1", company_name=t, year=2026, role="SDE", application_date="2025-08-10",
                 outcome="HR Interview", final_status="selected"),
            dict(student_ref="S2", company_name=t, year=2026, role="Analyst", application_date=date(2025, 8, 11)),
        ],
    }


def xlsx(sheets, change=None):
    """Fills the REAL template, so the tests also prove that the template can be imported."""
    book = load_workbook(io.BytesIO(import_file.template_bytes()))
    for name, rows in sheets.items():
        head = [c.value for c in book[name][1]]
        for n, row in enumerate(rows, start=2):
            assert set(row) <= set(head)
            for key, value in row.items():
                book[name].cell(n, head.index(key) + 1, value)
    if change:
        change(book)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def preview(client, data, headers=HEAD):
    return client.post("/api/imports/preview", content=data, headers=headers)


def confirm(client, data, token, name, headers=HEAD):
    return client.post("/api/imports/confirm", content=data, headers=headers, params={"token": token, "filename": name})


def messages(result):
    return [(sheet, row["row"], e["column"], e["message"])
            for sheet, s in result["sheets"].items() for row in s["rows"] for e in row["errors"]]


def statuses(result):
    return {sheet: [r["status"] for r in s["rows"]] for sheet, s in result["sheets"].items()}


# ---------------------------------------------------------------- template and permissions

def test_template_has_the_five_sheets_and_the_enums_of_the_report_schema(client):
    r = client.get("/api/imports/template", headers=ADMIN)
    assert r.status_code == 200 and r.headers["content-type"] == imports.XLSX
    book = load_workbook(io.BytesIO(r.content))
    assert book.sheetnames == ["Instructions", "companies", "placement_drives", "students", "assessments", "applications"]
    assert [c.value for c in book["applications"][1]] == [
        "student_ref", "company_name", "year", "role", "application_date", "outcome", "final_status"]
    assert all(v == [] for v in import_file.read_file(r.content).values())


@pytest.mark.parametrize("table, refs", [
    ("companies", set()), ("placement_drives", {"company_name"}), ("students", {"student_ref"}),
    ("assessments", {"company_name", "year", "role", "topics"}),
    ("applications", {"student_ref", "company_name", "year", "role"}),
])
def test_template_columns_equal_the_mysql_columns(table, refs):
    rows = query("""SELECT COLUMN_NAME, IS_NULLABLE, COLUMN_TYPE, EXTRA, COLUMN_DEFAULT, CHARACTER_MAXIMUM_LENGTH
                    FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t""", t=table)
    mysql = {r[0]: r for r in rows if not r[0].endswith("_id") and "GENERATED" not in r[3]}
    ours = {c.name: c for c in import_file.SHEETS[table] if c.name not in refs}
    assert set(ours) == set(mysql)
    for name, col in ours.items():
        _, nullable, type_, _, default, length = mysql[name]
        assert col.required == (nullable == "NO" and default is None), name
        assert (col.default or None) == default, name
        if col.choices:
            assert type_ == "enum(" + ",".join(f"'{c}'" for c in col.choices) + ")"
        elif col.kind in ("text", "url") and length:
            assert col.max <= length, name


@pytest.mark.parametrize("headers, expected", [({}, 401), (STUDENT, 403), (ALUMNI, 403)])
def test_only_admins(client, tag, headers, expected):
    before, data = counts(), xlsx(valid(tag))
    assert client.get("/api/imports/template", headers=headers).status_code == expected
    h = {**headers, "Content-Type": imports.XLSX}
    assert preview(client, data, h).status_code == expected
    token = preview(client, data).json()["token"]
    assert confirm(client, data, token, tag, h).status_code == expected
    assert counts() == before


def test_unknown_admin_id_is_refused(client, tag):
    before, data = counts(), xlsx(valid(tag))
    token = preview(client, data).json()["token"]
    assert confirm(client, data, token, tag, {**HEAD, "X-Debug-User": "999999"}).status_code == 401
    assert counts() == before


# ---------------------------------------------------------------- valid file

def test_preview_writes_nothing(client, tag):
    before = counts()
    r = preview(client, xlsx(valid(tag)))
    assert r.status_code == 200
    result = r.json()
    assert result["can_confirm"] is True and messages(result) == []
    assert {s: c["new"] for s, c in result["summary"].items()} == {
        "companies": 1, "placement_drives": 2, "students": 2, "assessments": 2, "applications": 2}
    assert result["sheets"]["placement_drives"]["rows"][1]["values"]["campus"] == "(on-campus)"  # the default is visible
    assert counts() == before


def test_mysql_itself_refuses_writes_during_preview(client, tag, monkeypatch):
    before = counts()

    def bad(conn):
        conn.execute(text("INSERT INTO companies (name) VALUES (:n)"), {"n": tag})

    monkeypatch.setattr(import_rules, "load_existing", bad)
    with pytest.raises(DBAPIError) as e:
        preview(client, xlsx(valid(tag)))
    assert e.value.orig.args[0] == 1792  # cannot execute statement in a READ ONLY transaction
    assert counts() == before
    # and the pooled connection is usable for writing again
    with get_engine().connect() as c:
        c.execute(text("INSERT INTO companies (name) VALUES (:n)"), {"n": tag})
        c.rollback()


def test_confirm_imports_everything_and_records_a_batch(client, tag):
    before, data = counts(), xlsx(valid(tag))
    token = preview(client, data).json()["token"]
    r = confirm(client, data, token, tag + ".xlsx")
    assert r.status_code == 201
    added = {"companies": 1, "placement_drives": 2, "students": 2, "assessments": 2, "assessment_topics": 2, "applications": 2}
    assert r.json()["added"] == added and r.json()["duplicates_skipped"] == 0
    assert counts() == {t: before[t] + added.get(t, 1) for t in TABLES}

    drives = query("""SELECT role, drive_date, recruitment_month, package_lpa, campus, drive_status FROM placement_drives d
                      JOIN companies c ON c.company_id = d.company_id WHERE c.name = :t ORDER BY role""", t=tag)
    assert [tuple(map(str, d)) for d in drives] == [
        ("Analyst", "None", "None", "None", "on-campus", "upcoming"),
        ("SDE", "2025-08-18", "8", "12.50", "virtual", "completed")]
    apps = query("""SELECT s.first_name, d.role, a.application_date, a.outcome, a.final_status FROM applications a
                    JOIN students s ON s.student_id = a.student_id JOIN placement_drives d ON d.drive_id = a.drive_id
                    WHERE s.last_name = :t ORDER BY 1""", t=tag)
    assert [tuple(map(str, a)) for a in apps] == [
        ("Asha", "SDE", "2025-08-10", "HR Interview", "selected"),
        ("Ravi", "Analyst", "2025-08-11", "None", "in_progress")]
    rounds = query("SELECT round_no, type, topics FROM v_assessment_details WHERE company_name = :t ORDER BY 1", t=tag)
    assert rounds[0][:2] == (1, "Online Test") and "DSA" in rounds[0][2] and "DBMS" in rounds[0][2]
    batch = query("SELECT imported_by, students_added, topics_added, duplicates_skipped, CHAR_LENGTH(file_sha256) "
                  "FROM import_batches WHERE batch_id = :b", b=r.json()["batch_id"])
    assert tuple(batch[0]) == (1, 2, 2, 0, 64)


def test_importing_the_same_file_again_adds_nothing(client, tag):
    data = xlsx(valid(tag))
    assert confirm(client, data, preview(client, data).json()["token"], tag).status_code == 201
    before = counts()
    again = preview(client, data).json()
    assert all(s == "duplicate" for rows in statuses(again).values() for s in rows)
    assert again["can_confirm"] is False and messages(again) == []
    r = confirm(client, data, again["token"], tag)
    assert r.status_code == 422 and "nothing new" in r.json()["detail"]
    assert counts() == before


def test_new_children_of_stored_parents_and_values_are_never_changed(client, tag):
    first = xlsx(valid(tag))
    confirm(client, first, preview(client, first).json()["token"], tag)
    # other case and accent, as MySQL compares names; another industry; a new round, a new application
    v = {
        "companies": [dict(name=tag.upper(), industry="Banking")],
        "students": [dict(student_ref="x9", first_name="ASHA", last_name=tag, branch="ise", graduation_year=2026)],
        "assessments": [dict(company_name=tag, year=2026, role="sde", round_no=3, type="Group Discussion")],
        "applications": [dict(student_ref="X9", company_name=tag, year=2026, role="Anályst", application_date="2025-08-12")],
    }
    data = xlsx(v)
    result = preview(client, data).json()
    assert messages(result) == []
    assert statuses(result) == {"companies": ["duplicate"], "placement_drives": [], "students": ["duplicate"],
                                "assessments": ["new"], "applications": ["new"]}
    assert "The stored value is kept for: industry." in result["sheets"]["companies"]["rows"][0]["notes"]
    r = confirm(client, data, result["token"], tag)
    assert r.status_code == 201 and r.json()["duplicates_skipped"] == 2
    assert query("SELECT industry FROM companies WHERE name = :t", t=tag)[0][0] == "Software"
    assert query("SELECT COUNT(*) FROM students WHERE last_name = :t", t=tag)[0][0] == 2


# ---------------------------------------------------------------- errors in rows

def one_error(sheet, row, **cells):
    return pytest.param(sheet, row, cells, id=f"{sheet}-{'-'.join(cells)}-{str(list(cells.values())[0])[:20]}")


@pytest.mark.parametrize("sheet, index, cells", [
    # required
    one_error("companies", 0, name=None), one_error("placement_drives", 0, year=None),
    one_error("students", 0, first_name=None), one_error("students", 0, branch="   "),
    one_error("assessments", 0, type=None), one_error("applications", 0, application_date=None),
    # formats and limits
    one_error("placement_drives", 0, year="twenty"), one_error("placement_drives", 0, year=1999),
    one_error("placement_drives", 0, year=2026.5), one_error("placement_drives", 0, year=True),
    one_error("placement_drives", 0, package_lpa=-1), one_error("placement_drives", 0, package_lpa=1000),
    one_error("placement_drives", 0, package_lpa=6.555), one_error("placement_drives", 0, package_lpa="nan"),
    one_error("placement_drives", 0, package_lpa="12 LPA"),
    one_error("placement_drives", 0, drive_date="18/08/2025"), one_error("placement_drives", 0, drive_date="2025-02-30"),
    one_error("placement_drives", 0, drive_date=45000), one_error("placement_drives", 0, drive_date=datetime(2025, 8, 1, 9, 30)),
    one_error("companies", 0, industry="x" * 101), one_error("companies", 0, industry=date(2025, 1, 1)),
    one_error("companies", 0, industry="a​b"),
    one_error("companies", 0, company_website="javascript:alert(1)"), one_error("companies", 0, company_website="example.com"),
    one_error("students", 0, branch="Information Science"), one_error("students", 0, graduation_year=26),
    one_error("assessments", 0, round_no=0), one_error("assessments", 0, duration=0),
    one_error("assessments", 0, question_count=-1), one_error("assessments", 0, duration=2**31),
    # enums
    one_error("placement_drives", 0, campus="at home"), one_error("placement_drives", 0, drive_status="done"),
    one_error("assessments", 0, difficulty_level="very hard"), one_error("assessments", 0, topics="DSA; Cooking"),
    one_error("assessments", 0, topics="DSA; dsa"), one_error("applications", 0, final_status="not selected"),
    # formulas and Excel errors
    one_error("companies", 0, industry="=1+1"), one_error("companies", 0, industry="#N/A"),
    # references
    one_error("placement_drives", 1, company_name="No Such Company zz"),
    one_error("assessments", 0, role="No such role"), one_error("applications", 0, role="No such role"),
    one_error("applications", 0, student_ref="S99"),
])
def test_every_kind_of_error_is_reported_on_its_row_and_column(client, tag, sheet, index, cells):
    before, v = counts(), valid(tag)
    v[sheet][index].update(cells)
    data = xlsx(v)
    r = preview(client, data)
    assert r.status_code == 200, r.text
    result = r.json()
    column = list(cells)[0]
    assert (sheet, index + 2, column) in [m[:3] for m in messages(result)]
    assert result["can_confirm"] is False
    # confirm refuses the whole file, although most rows are fine
    assert confirm(client, data, result["token"], tag).status_code == 422
    assert counts() == before


def test_all_errors_of_all_rows_are_reported_at_once(client, tag):
    v = valid(tag)
    v["placement_drives"][0].update(year="x", campus="y", package_lpa="z")
    v["students"][1].update(branch=None)
    found = [m[:3] for m in messages(preview(client, xlsx(v)).json())]
    assert {("placement_drives", 2, c) for c in ("year", "campus", "package_lpa")} <= set(found)
    assert ("students", 3, "branch") in found


def test_children_of_a_wrong_parent_say_which_row_is_wrong(client, tag):
    v = valid(tag)
    v["companies"][0]["company_website"] = "nonsense"
    found = messages(preview(client, xlsx(v)).json())
    assert any(s == "placement_drives" and "companies row 2" in m for s, _, _, m in found)
    v = valid(tag)
    v["placement_drives"][0]["campus"] = "nonsense"
    v["students"][1]["branch"] = None
    found = messages(preview(client, xlsx(v)).json())
    assert any(s == "assessments" and "placement_drives row 2" in m for s, _, _, m in found)
    assert any(s == "applications" and "students row 3" in m for s, _, _, m in found)


@pytest.mark.parametrize("sheet, column, other", [
    ("companies", "industry", "Banking"), ("placement_drives", "package_lpa", 99),
    ("assessments", "type", "Quiz"), ("applications", "final_status", "withdrawn")])
def test_repeats_inside_the_file(client, tag, sheet, column, other):
    v = valid(tag)
    v[sheet].append(dict(v[sheet][0]))
    result = preview(client, xlsx(v)).json()
    assert messages(result) == [] and statuses(result)[sheet][-1] == "duplicate"  # identical: skipped
    v[sheet][-1][column] = other
    found = messages(preview(client, xlsx(v)).json())
    assert len(found) == 1 and "Repeats row 2" in found[0][3]  # which one is right? the admin must decide


def test_identical_repeats_are_inserted_once(client, tag):
    v = valid(tag)
    for sheet in v:
        v[sheet].append(dict(v[sheet][0]))
    data = xlsx(v)
    r = confirm(client, data, preview(client, data).json()["token"], tag)
    assert r.status_code == 201 and r.json()["duplicates_skipped"] == 5
    assert query("SELECT COUNT(*) FROM students WHERE last_name = :t", t=tag)[0][0] == 2


def test_empty_cells_do_not_count_as_different_from_the_database(client, tag):
    data = xlsx(valid(tag))
    confirm(client, data, preview(client, data).json()["token"], tag)
    r = preview(client, xlsx({"companies": [dict(name=tag)]})).json()
    assert r["sheets"]["companies"]["rows"][0]["notes"][0].startswith("Already in the database")
    assert len(r["sheets"]["companies"]["rows"][0]["notes"]) == 1


# ---------------------------------------------------------------- students have no unique key

def person(ref, t, **extra):
    return dict(student_ref=ref, first_name="Asha", last_name=t, branch="ISE", graduation_year=2026, **extra)


def test_one_student_ref_for_two_people_is_an_error(client, tag):
    found = messages(preview(client, xlsx({"students": [person("S1", tag), {**person("s1", tag), "first_name": "Ravi"}]})).json())
    assert [(m[1], m[2]) for m in found] == [(3, "student_ref")]


def test_namesakes_need_different_profile_urls(client, tag):
    found = messages(preview(client, xlsx({"students": [person("S1", tag), person("S2", tag)]})).json())
    assert len(found) == 1 and "public_profile_url" in found[0][3]
    two = [person("S1", tag, public_profile_url="https://x.com/a"), person("S2", tag, public_profile_url="https://x.com/b")]
    assert statuses(preview(client, xlsx({"students": two})).json())["students"] == ["new", "new"]


def test_ambiguous_matches_in_the_database_are_errors_not_guesses(client, tag):
    two = [person("S1", tag, public_profile_url="https://x.com/a"), person("S2", tag, public_profile_url="https://x.com/b")]
    data = xlsx({"students": two})
    assert confirm(client, data, preview(client, data).json()["token"], tag).status_code == 201
    found = messages(preview(client, xlsx({"students": [person("S1", tag)]})).json())
    assert "Several students" in found[0][3]
    again = preview(client, xlsx({"students": two})).json()
    assert statuses(again)["students"] == ["duplicate", "duplicate"]


def test_two_rows_can_not_claim_the_same_stored_student(client, tag):
    data = xlsx({"students": [person("S1", tag)]})
    confirm(client, data, preview(client, data).json()["token"], tag)
    two = [person("S1", tag, public_profile_url="https://x.com/a"), person("S2", tag, public_profile_url="https://x.com/b")]
    found = messages(preview(client, xlsx({"students": two})).json())
    assert len(found) == 1 and "same stored student as row 2" in found[0][3]


# ---------------------------------------------------------------- the file as a whole

def rename_sheet(book):
    book["students"].title = "pupils"


def rename_column(book):
    book["students"]["B1"] = "name"


def repeat_column(book):
    book["students"]["H1"] = "branch"


def stray_value(book):
    book["students"]["Z5"] = "hello"


def no_header(book):
    book["students"].delete_rows(1)


def far_below(book):
    book["students"]["A90000"] = "S1"


@pytest.mark.parametrize("change, expected", [
    (rename_sheet, "'students' is missing"), (rename_column, "column 'first_name' is missing"),
    (repeat_column, "'branch' appears twice"), (stray_value, "row 5"), (no_header, "header"),
    (far_below, "goes below row 5000"),
])
def test_a_changed_template_is_refused(client, tag, change, expected):
    r = preview(client, xlsx({}, change))
    assert r.status_code == 400 and expected in r.json()["detail"]


def test_too_many_rows(client, tag):
    rows = [dict(name=f"{tag}{n}") for n in range(import_file.MAX_ROWS + 1)]
    assert "more than 1000 rows" in preview(client, xlsx({"companies": rows})).json()["detail"]
    result = preview(client, xlsx({"companies": rows[:-1]})).json()
    assert result["summary"]["companies"]["new"] == 1000


def zip_bomb():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/worksheets/sheet1.xml", b"\0" * (import_file.MAX_UNPACKED + 1))
    return out.getvalue()


def entity_bomb():
    """The real template, with a "billion laughs" DTD put into one sheet."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(import_file.template_bytes())) as old, zipfile.ZipFile(out, "w") as new:
        for name in old.namelist():
            data = old.read(name)
            if name == "xl/worksheets/sheet2.xml":
                data = b'<!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;">]>' + data.split(b"?>", 1)[-1]
            new.writestr(name, data)
    return out.getvalue()


def plain_zip():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("hello.txt", "hi")
    return out.getvalue()


@pytest.mark.parametrize("data, expected", [
    (b"name,industry\nInfosys,IT", "not an .xlsx"), (b"\xd0\xcf\x11\xe0" + b"0" * 600, "not an .xlsx"),
    (import_file.template_bytes()[:3000], "not an .xlsx"), (plain_zip(), "damaged"),
    (zip_bomb(), "too large when unpacked"), (entity_bomb(), "damaged"),
], ids=["csv", "xls or password", "cut off", "other zip", "zip bomb", "entity bomb"])
def test_not_a_usable_xlsx(client, data, expected):
    r = preview(client, data)
    assert r.status_code == 400 and expected in r.json()["detail"]


def test_size_and_type_limits(client):
    assert import_file.MAX_FILE <= MAX_OTHER  # otherwise the middleware would answer first with another limit
    assert preview(client, b"x" * (import_file.MAX_FILE + 1)).status_code == 413
    assert preview(client, b"PK", {**ADMIN, "Content-Type": "text/csv"}).status_code == 415


def test_an_empty_template_imports_nothing(client):
    before, data = counts(), import_file.template_bytes()
    result = preview(client, data).json()
    assert result["can_confirm"] is False
    assert confirm(client, data, result["token"], "x").status_code == 422
    assert counts() == before


# ---------------------------------------------------------------- confirm: token, rollback, one at a time

def test_confirm_needs_the_token_of_exactly_this_file(client, tag):
    before, data = counts(), xlsx(valid(tag))
    token = preview(client, data).json()["token"]
    other = valid(tag)
    other["placement_drives"][0]["package_lpa"] = 99
    assert confirm(client, xlsx(other), token, tag).status_code == 409
    assert confirm(client, data, "", tag).status_code == 409
    assert client.post("/api/imports/confirm", content=data, headers=HEAD).status_code == 422
    assert counts() == before


def test_confirm_is_refused_when_the_database_changed_since_the_preview(client, tag):
    data = xlsx(valid(tag))
    token = preview(client, data).json()["token"]
    with get_engine().begin() as c:
        c.execute(text("INSERT INTO companies (name) VALUES (:t)"), {"t": tag})
    before = counts()
    r = confirm(client, data, token, tag)
    assert r.status_code == 409 and "Preview the file again" in r.json()["detail"]
    assert counts() == before


def test_rollback_when_mysql_refuses_a_later_row(client, tag, monkeypatch):
    """The UNIQUE rule of applications fails on the LAST row, after 11 real INSERTs in the same transaction."""
    data = xlsx(valid(tag))
    assert confirm(client, data, preview(client, data).json()["token"], tag).status_code == 201
    v = valid(tag)
    v["companies"].append(dict(name=tag + "b"))
    v["placement_drives"].append(dict(company_name=tag + "b", year=2026, role="New"))
    v["students"].append(dict(student_ref="S3", first_name="New", last_name=tag, branch="ISE", graduation_year=2026))
    v["assessments"].append(dict(company_name=tag + "b", year=2026, role="New", round_no=1, type="Quiz", topics="HR"))
    data = xlsx(v)

    real = import_rules.load_existing

    def blind(conn):  # as if the application had been added by someone else after our check
        db = real(conn)
        db["applications"] = {}
        return db

    monkeypatch.setattr(import_rules, "load_existing", blind)
    token = preview(client, data).json()["token"]
    before = counts()
    r = confirm(client, data, token, tag)
    assert r.status_code == 409
    assert r.json()["detail"] == "MySQL refused applications row 2 (error 1062). Everything was rolled back: nothing was imported."
    assert counts() == before
    assert query("SELECT COUNT(*) FROM companies WHERE name = :t", t=tag + "b")[0][0] == 0


def test_rollback_on_a_check_constraint(client, tag, monkeypatch):
    monkeypatch.setitem(import_file.PARSERS, "topics", lambda col, value: ["Cooking"])  # our own check is switched off
    before, data = counts(), xlsx(valid(tag))
    r = confirm(client, data, preview(client, data).json()["token"], tag)
    assert r.status_code == 409 and "assessments row 2 (error 3819)" in r.json()["detail"]
    assert counts() == before


def test_rollback_when_only_the_summary_fails(client, tag, monkeypatch):
    monkeypatch.setattr(import_rules, "BATCH_INSERT", "INSERT INTO no_such_table (x) VALUES (:imported_by)")
    before, data = counts(), xlsx(valid(tag))
    r = confirm(client, data, preview(client, data).json()["token"], tag)
    assert r.status_code == 503 and "import_batches" in r.json()["detail"]
    assert counts() == before


def test_rollback_on_an_unexpected_bug(client, tag, monkeypatch):
    real = import_rules.insert_all

    def crash(*args):
        real(*args)
        raise RuntimeError("bug")

    monkeypatch.setattr(import_rules, "insert_all", crash)
    before, data = counts(), xlsx(valid(tag))
    token = preview(client, data).json()["token"]
    with pytest.raises(RuntimeError):
        confirm(client, data, token, tag)
    assert counts() == before
    monkeypatch.undo()
    monkeypatch.setenv("DEBUG_AUTH", "1")
    assert confirm(client, data, token, tag).status_code == 201  # the lock was released


def test_two_confirms_at_once_import_only_once(client, tag, monkeypatch):
    """Without the lock all of them would see 'no such student' and insert the same person again."""
    real = import_rules.insert_all

    def slow(*args):  # a pause between checking and inserting, so the requests really overlap
        time.sleep(0.5)
        return real(*args)

    monkeypatch.setattr(import_rules, "insert_all", slow)
    data = xlsx({"students": [person("S1", tag)]})
    token = preview(client, data).json()["token"]
    codes = []
    threads = [threading.Thread(target=lambda: codes.append(confirm(client, data, token, tag).status_code)) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(codes) == [201, 409, 409, 409]
    assert query("SELECT COUNT(*) FROM students WHERE last_name = :t", t=tag)[0][0] == 1


def test_a_second_import_waits_and_then_gives_up(client, tag):
    data = xlsx(valid(tag))
    token = preview(client, data).json()["token"]
    with get_engine().connect() as other:
        name = other.execute(text("SELECT CONCAT('import:', DATABASE())")).scalar()
        assert other.execute(text("SELECT GET_LOCK(:n, 0)"), {"n": name}).scalar() == 1
        r = confirm(client, data, token, tag)
        other.execute(text("SELECT RELEASE_LOCK(:n)"), {"n": name})
    assert r.status_code == 409 and "Another import" in r.json()["detail"]


def test_sql_in_a_cell_is_only_text(client, tag):
    name = tag + "'); DROP TABLE applications; --"
    data = xlsx({"companies": [dict(name=name, industry=":name")]})
    assert confirm(client, data, preview(client, data).json()["token"], tag).status_code == 201
    assert query("SELECT industry FROM companies WHERE name = :n", n=name)[0][0] == ":name"
    assert counts()["applications"] >= 0


def test_the_file_name_is_cleaned(client, tag):
    data = xlsx({"companies": [dict(name=tag)]})
    r = confirm(client, data, preview(client, data).json()["token"], tag + "\r\n\x00<b>.xlsx")
    assert r.status_code == 201
    assert query("SELECT file_name FROM import_batches WHERE batch_id = :b", b=r.json()["batch_id"])[0][0] == tag + "<b>.xlsx"


@pytest.mark.parametrize("name", ["Infosys", "INFOSYS", "Ínfosys", "infosys", " Info  sys", "Straße", "Strasse", "Café", "CAFÉ", "Cafe", "ﬁn", "fin"])
def test_names_are_compared_like_mysql_does(name):
    for other in ("infosys", "strasse", "cafe", "fin", "info sys"):
        mysql = query("SELECT :a = :b COLLATE utf8mb4_0900_ai_ci", a=" ".join(name.split()), b=other)[0][0]
        assert (import_rules.norm(name) == import_rules.norm(other)) == bool(mysql), (name, other)
