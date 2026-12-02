"""
Excel import (admin only).

GET  /api/imports/template           the empty .xlsx
POST /api/imports/preview            check a file; writes NOTHING (MySQL itself refuses writes, see below)
POST /api/imports/confirm?token=...  send the same file again; everything is inserted in ONE transaction

The file is the RAW request body, like a recording in transcribe.py: a multipart form could put a file with
student names into a temporary file on disk. The server keeps nothing between preview and confirm: confirm
checks the file again from the start, so it never trusts what the browser says is valid. The token is a
fingerprint of the file AND of the preview's result; if either has changed since, confirm is refused.
"""
import hashlib
import json

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Response
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from backend.database.mysql import get_engine
from backend.services import import_rules as rules
from backend.services.auth_stub import require_role
from backend.services.import_file import MAX_FILE, SHEETS, BadFile, read_file, template_bytes

router = APIRouter(prefix="/api/imports", tags=["imports"])

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
NO_SUCH_TABLE = 1146
CONNECTION_LOST = {2002, 2003, 2006, 2013}


def mysql_error(exc):
    """MySQL's error number, e.g. 1062 = UNIQUE, 1452 = foreign key, 3819 = CHECK."""
    return exc.orig.args[0] if exc.orig.args else None


def xlsx_body(data: bytes = Body(..., media_type=XLSX), content_type: str = Header(...)):
    if content_type.split(";")[0].strip().lower() != XLSX:
        raise HTTPException(415, "Send an .xlsx file.")
    if len(data) > MAX_FILE:
        raise HTTPException(413, f"The file is too large (max {MAX_FILE // 1024 // 1024} MB).")
    return data


def parsed(data):
    try:
        return read_file(data)
    except BadFile as exc:
        raise HTTPException(400, str(exc))


def make_result(data, sheets):
    counts = rules.summary(sheets)
    errors = sum(c["error"] for c in counts.values())
    new = sum(c["new"] for c in counts.values())
    result = {
        "summary": counts,
        "can_confirm": errors == 0 and new > 0,
        "sheets": {name: {"columns": [c.name for c in SHEETS[name]], "rows": [r.public() for r in rows]}
                   for name, rows in sheets.items()},
    }
    fingerprint = hashlib.sha256(data + json.dumps(result, sort_keys=True).encode())
    return {**result, "token": fingerprint.hexdigest()}, errors, new


@router.get("/template")
def template(user=Depends(require_role("admin"))):
    return Response(template_bytes(), media_type=XLSX,
                    headers={"Content-Disposition": 'attachment; filename="recruittrack_import.xlsx"'})


@router.post("/preview")
def preview(user=Depends(require_role("admin")), data: bytes = Depends(xlsx_body)):
    raw = parsed(data)
    with get_engine().connect() as conn:
        # "Write nothing" is enforced by MySQL: in a READ ONLY transaction every write fails with error 1792
        conn.execute(text("START TRANSACTION READ ONLY"))
        sheets = rules.check(raw, rules.load_existing(conn))
        conn.rollback()
    return make_result(data, sheets)[0]


@router.post("/confirm", status_code=201)
def confirm(
    user=Depends(require_role("admin")),
    data: bytes = Depends(xlsx_body),
    token: str = Query(max_length=64),
    filename: str = Query(default="", max_length=255),
):
    raw = parsed(data)
    file_name = "".join(c for c in filename if c.isprintable()).strip() or "import.xlsx"
    with get_engine().connect() as conn:
        # One import at a time: students have no UNIQUE key, so two imports at once could both add the same student.
        # GET_LOCK belongs to the connection, not to the transaction, so it is released by hand below.
        lock = conn.execute(text("SELECT CONCAT('import:', DATABASE())")).scalar()
        got = conn.execute(text("SELECT GET_LOCK(:name, 5)"), {"name": lock}).scalar()
        conn.rollback()  # the transaction below must start after the lock, so it sees the other import's rows
        if got != 1:
            raise HTTPException(409, "Another import is running. Try again in a moment.")
        try:
            with conn.begin():  # COMMIT at the end of this block; ROLLBACK if anything inside raises
                return import_everything(conn, raw, data, token, file_name, user["user_id"])
        except rules.InsertFailed as exc:
            raise explain(exc) from exc
        finally:
            release(conn, lock)


def import_everything(conn, raw, data, token, file_name, user_id):
    # the debug login can claim any user id
    if conn.execute(text("SELECT 1 FROM app_users WHERE user_id = :id"), {"id": user_id}).first() is None:
        raise HTTPException(401, "Unknown user.")
    sheets = rules.check(raw, rules.load_existing(conn))
    result, errors, new = make_result(data, sheets)
    if token != result["token"]:
        raise HTTPException(409, "The file or the database changed since the preview. Preview the file again.")
    if errors:
        raise HTTPException(422, f"Rows with errors: {errors}. Nothing was imported.")
    if not new:
        raise HTTPException(422, "There is nothing new to import.")
    return rules.insert_all(conn, sheets, user_id, file_name, hashlib.sha256(data).hexdigest())


def explain(failed):
    cause = failed.__cause__
    number = mysql_error(cause)
    if number in CONNECTION_LOST:
        return cause  # app.py answers 503
    if failed.row is None and number == NO_SUCH_TABLE:
        return HTTPException(503, "The import_batches table is missing: load sql/person2_tables.sql. Nothing was imported.")
    where = f"{failed.row.sheet} row {failed.row.number}" if failed.row else "the import summary"
    return HTTPException(409, f"MySQL refused {where} (error {number}). Everything was rolled back: nothing was imported.")


def release(conn, lock):
    try:
        conn.execute(text("SELECT RELEASE_LOCK(:name)"), {"name": lock})
        conn.rollback()
    except DBAPIError:
        conn.invalidate()  # close this connection: MySQL frees its locks with it
