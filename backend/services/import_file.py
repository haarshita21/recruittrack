"""
Excel import, part 1: the fixed template and reading an uploaded file. No database here.

SHEETS below is the only description of the template. The downloadable file, the header check and the
checks of every cell all come from it, so they can't disagree.
Parents come before children: that is also the order in which rows are inserted.
"""
import re
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from io import BytesIO
from urllib.parse import urlsplit

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from backend.nlp.tagger import TOPIC_KEYWORDS

MAX_FILE = 1024 * 1024           # bytes; the same as services/body_limit.py allows for non-audio requests
MAX_UNPACKED = 20 * 1024 * 1024  # an .xlsx is a zip: a tiny file can unpack to gigabytes ("zip bomb")
MAX_ROWS = 1000                  # data rows per sheet
MAX_SHEET_ROW = 5000             # last row number we look at, blank rows included
MAX_INT = 2**31 - 1              # MySQL INT

TOPICS = list(TOPIC_KEYWORDS)    # the 8 frozen labels
INSTRUCTIONS = "Instructions"


@dataclass(frozen=True)
class Col:
    name: str
    kind: str = "text"           # text | int | decimal | date | choice | url | topics
    required: bool = False
    max: int = 0                 # text/url: longest length; int: largest value
    min: int = 0                 # int: smallest value
    choices: tuple = ()
    default: str | None = None   # used when the cell is empty (the same default as in the MySQL schema)
    key: bool = False            # part of what identifies the row, so never a "different value"
    help: str = ""


COMPANY = Col("company_name", required=True, max=100, key=True, help="a company from the companies sheet or the database")
YEAR = Col("year", "int", required=True, min=2000, max=2100, key=True, help="2000 to 2100")
ROLE = Col("role", required=True, max=100, key=True)
STUDENT_REF = Col("student_ref", required=True, max=30, key=True,
                  help="any label used only inside this file, e.g. S1; links applications to students; not stored")

SHEETS = {
    "companies": [
        Col("name", required=True, max=100, key=True),
        Col("industry", max=100),
        Col("company_website", "url", max=255, help="starts with http:// or https://"),
        Col("description", max=2000),
    ],
    "placement_drives": [
        COMPANY, YEAR, ROLE,
        Col("drive_date", "date", help="YYYY-MM-DD; MySQL derives recruitment_month from it"),
        Col("package_lpa", "decimal", help="0 to 999.99, at most 2 decimals"),
        Col("eligibility_criteria", max=255),
        Col("campus", "choice", choices=("on-campus", "off-campus", "virtual"), default="on-campus"),
        Col("drive_status", "choice", choices=("upcoming", "ongoing", "completed"), default="upcoming"),
    ],
    "students": [
        STUDENT_REF,
        Col("first_name", required=True, max=50, key=True),
        Col("middle_name", max=50, key=True),
        Col("last_name", max=50, key=True),
        Col("branch", required=True, max=10, key=True, help="e.g. ISE (at most 10 characters)"),
        Col("graduation_year", "int", required=True, min=2000, max=2100, key=True, help="2000 to 2100"),
        Col("public_profile_url", "url", max=255, help="starts with http:// or https://"),
    ],
    "assessments": [
        COMPANY, YEAR, ROLE,
        Col("round_no", "int", required=True, min=1, max=MAX_INT, key=True, help="1, 2, 3 ..."),
        Col("type", required=True, max=50, help="e.g. Online Test, Technical Interview, HR Interview"),
        Col("duration", "int", min=1, max=MAX_INT, help="minutes"),
        Col("difficulty_level", "choice", choices=("easy", "medium", "hard")),
        Col("platform", max=50, help="e.g. HackerRank, In-person"),
        Col("question_count", "int", min=0, max=MAX_INT, help="0 or more"),
        Col("topics", "topics", help="separated by ; from: " + ", ".join(TOPICS)),
    ],
    "applications": [
        STUDENT_REF, COMPANY, YEAR, ROLE,
        Col("application_date", "date", required=True, help="YYYY-MM-DD"),
        Col("outcome", max=50, help="last round reached, e.g. HR Interview"),
        Col("final_status", "choice", choices=("selected", "not_selected", "withdrawn", "in_progress"), default="in_progress"),
    ],
}


class BadFile(Exception):
    """The file as a whole can't be used (as opposed to an error in one row)."""


# ---------------------------------------------------------------- template

def template_bytes():
    book = Workbook()
    info = book.active
    info.title = INSTRUCTIONS
    for line in (
        "RecruitTrack data import",
        "Fill the other sheets. Don't rename sheets or columns. This sheet is ignored.",
        "Leave a sheet empty if you have nothing for it. No formulas: paste values.",
        f"At most {MAX_ROWS} rows per sheet and {MAX_FILE // 1024 // 1024} MB.",
        "Rows that are already in the database are skipped, never changed.",
        "If any row has an error, nothing is imported.",
    ):
        info.append([line])
    info.append([])
    info.append(["Sheet", "Column", "Required", "Allowed", "If empty"])
    for cell in info[info.max_row]:
        cell.font = Font(bold=True)
    for sheet, cols in SHEETS.items():
        for col in cols:
            allowed = ", ".join(col.choices) or col.help or f"text, at most {col.max} characters"
            info.append([sheet, col.name, "yes" if col.required else "", allowed, col.default or ""])
    info["A1"].font = Font(bold=True, size=14)
    for letter, width in zip("ABCDE", (22, 24, 10, 90, 14)):
        info.column_dimensions[letter].width = width

    for sheet, cols in SHEETS.items():
        ws = book.create_sheet(sheet)
        ws.freeze_panes = "A2"
        for n, col in enumerate(cols, start=1):
            head = ws.cell(1, n, col.name)
            head.font = Font(bold=True)
            head.fill = PatternFill("solid", fgColor="FFE08A" if col.required else "E4E7EB")  # yellow = required
            column = ws.column_dimensions[head.column_letter]
            column.width = max(14, len(col.name) + 4)
            if col.kind == "date":
                column.number_format = "yyyy-mm-dd"
            if col.choices:  # a drop-down list; only a help, the server checks again
                rule = DataValidation(type="list", formula1='"' + ",".join(col.choices) + '"', allow_blank=True)
                rule.add(f"{head.column_letter}2:{head.column_letter}{MAX_ROWS + 1}")
                ws.add_data_validation(rule)
    out = BytesIO()
    book.save(out)
    return out.getvalue()


# ---------------------------------------------------------------- reading

def read_file(data):
    """-> {sheet: [(row number, {column: cell}), ...]}. Raises BadFile. `data` stays in memory, never on disk."""
    if len(data) > MAX_FILE:
        raise BadFile(f"The file is too large (max {MAX_FILE // 1024 // 1024} MB).")
    if not zipfile.is_zipfile(BytesIO(data)):
        raise BadFile("This is not an .xlsx file (or it is password-protected). Use the template.")
    try:
        with zipfile.ZipFile(BytesIO(data)) as z:
            # zipfile never unpacks more than the size declared here, so this sum can be trusted
            if sum(i.file_size for i in z.infolist()) > MAX_UNPACKED:
                raise BadFile("The file is too large when unpacked.")
        # read_only = one row at a time. data_only=False: formulas are seen as formulas, and refused below.
        # defusedxml is installed, so openpyxl refuses XML tricks such as entity expansion.
        book = load_workbook(BytesIO(data), read_only=True, data_only=False)
        try:
            return _read_book(book)
        finally:
            book.close()
    except BadFile:
        raise
    except Exception as exc:  # openpyxl raises many different types for damaged files
        raise BadFile("The file is damaged or not a normal .xlsx file. Use the template.") from exc


def _read_book(book):
    problems = [f"Sheet '{s}' is missing." for s in SHEETS if s not in book.sheetnames]
    problems += [f"Unknown sheet '{s[:40]}'." for s in book.sheetnames if s not in SHEETS and s != INSTRUCTIONS]
    if problems:
        raise BadFile(" ".join(problems[:10]) + " Use the template.")
    return {sheet: _read_sheet(book[sheet], sheet) for sheet in SHEETS}


def _read_sheet(ws, sheet):
    ws.reset_dimensions()  # the size written in the file can be wrong; read what is really there
    rows, header = [], None
    for number, cells in enumerate(ws.iter_rows(), start=1):
        if number > MAX_SHEET_ROW:
            raise BadFile(f"Sheet '{sheet}' goes below row {MAX_SHEET_ROW}. "
                          "Delete the rows you don't need (also empty, formatted ones).")
        filled = {n: c for n, c in enumerate(cells) if not _empty(c)}
        if header is None:
            header = _header(filled, sheet)  # must be row 1
            continue
        if not filled:
            continue  # blank rows between data rows are fine
        if set(filled) - set(header):
            raise BadFile(f"Sheet '{sheet}', row {number}: there is a value outside the template's columns.")
        rows.append((number, {name: filled.get(n) for n, name in header.items()}))
        if len(rows) > MAX_ROWS:
            raise BadFile(f"Sheet '{sheet}' has more than {MAX_ROWS} rows. Split the file.")
    if header is None:
        raise BadFile(f"Sheet '{sheet}' has no header row.")
    return rows


def _empty(cell):
    return cell.value is None or (isinstance(cell.value, str) and not cell.value.strip())


def _header(filled, sheet):
    names = {n: str(c.value).strip() for n, c in filled.items()}
    wanted = [c.name for c in SHEETS[sheet]]
    found = list(names.values())
    problems = [f"column '{w}' is missing" for w in wanted if w not in found]
    problems += [f"unknown column '{f[:40]}'" for f in found if f not in wanted]
    problems += [f"column '{w}' appears twice" for w in wanted if found.count(w) > 1]
    if problems:
        raise BadFile(f"Sheet '{sheet}': " + "; ".join(problems[:10]) + ".")
    return names


# ---------------------------------------------------------------- one cell

def shown(cell):
    """What the preview shows for a cell, also when it is wrong."""
    if cell is None:
        return ""
    value = cell.value
    if isinstance(value, datetime) and value.time() == time.min:
        value = value.date()
    return str(value).strip()[:200]


def parse(col, cell):
    """The checked Python value of one cell, or None if it is empty. Raises ValueError with a readable reason."""
    if cell is None:
        if col.required:
            raise ValueError("is required")
        return None
    if cell.data_type == "f":
        raise ValueError("contains a formula: paste the value instead")
    if cell.data_type == "e":
        raise ValueError("contains an Excel error")
    if isinstance(cell.value, bool):
        raise ValueError("must not be TRUE/FALSE")
    return PARSERS[col.kind](col, cell.value)


def _text(col, value):
    if not isinstance(value, (str, int, float)):
        raise ValueError("must be text, not a date or time")
    if isinstance(value, float) and value.is_integer():
        value = int(value)  # Excel stores 7 as 7.0
    value = " ".join(str(value).split())  # also turns line breaks and double spaces into one space
    if re.search(r"[\x00-\x1f\x7f-\x9f​-‏‪-‮⁠﻿]", value):
        raise ValueError("contains an invisible or control character")
    if len(value) > col.max:
        raise ValueError(f"is longer than {col.max} characters")
    return value


def _number(value):
    try:
        if isinstance(value, str) and not re.fullmatch(r"-?[0-9]{1,15}(\.[0-9]{1,15})?", value.strip()):
            raise InvalidOperation
        number = Decimal(str(value).strip())
    except InvalidOperation:
        raise ValueError("must be a number") from None
    if not number.is_finite():
        raise ValueError("must be a number")
    return number


def _int(col, value):
    number = _number(value)
    if not col.min <= number <= col.max:
        raise ValueError(f"must be from {col.min} to {col.max}")
    if number != int(number):
        raise ValueError("must be a whole number")
    return int(number)


def _decimal(col, value):
    number = _number(value)
    if not 0 <= number <= Decimal("999.99"):
        raise ValueError("must be from 0 to 999.99")
    if number != round(number, 2):  # MySQL would round without saying so
        raise ValueError("must have at most 2 decimals")
    return round(number, 2)


def _date(col, value):
    if isinstance(value, datetime):
        if value.time() != time.min:
            raise ValueError("must be a date without a time")
        value = value.date()
    elif isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value.strip()):
        try:
            value = date.fromisoformat(value.strip())
        except ValueError:
            raise ValueError("is not a real date") from None
    if not isinstance(value, date):
        raise ValueError("must be a date written YYYY-MM-DD")  # 01/02/2026 could mean two different days
    if not 2000 <= value.year <= 2100:
        raise ValueError("must be a date from 2000 to 2100")
    return value


def _choice(col, value):
    for choice in col.choices:
        if str(value).strip().lower() == choice:
            return choice
    raise ValueError("must be one of: " + ", ".join(col.choices))


def _url(col, value):
    value = _text(col, value)
    try:
        parts = urlsplit(value)
        ok = parts.scheme in ("http", "https") and parts.hostname and " " not in value
    except ValueError:
        ok = False
    if not ok:  # also keeps javascript: links out of the website
        raise ValueError("must be a web address starting with http:// or https://")
    return value


def _topics(col, value):
    labels = {t.lower(): t for t in TOPICS}
    found = []
    for part in str(value).split(";"):
        part = " ".join(part.split())
        if not part:
            continue
        if part.lower() not in labels:
            raise ValueError(f"'{part[:40]}' is not a topic; use ; between topics from: " + ", ".join(TOPICS))
        if labels[part.lower()] in found:
            raise ValueError(f"'{part[:40]}' is listed twice")
        found.append(labels[part.lower()])
    return sorted(found) or None


PARSERS = {"text": _text, "int": _int, "decimal": _decimal, "date": _date, "choice": _choice, "url": _url, "topics": _topics}
