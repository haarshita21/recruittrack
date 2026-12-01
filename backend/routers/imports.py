
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from fastapi.responses import FileResponse
from database.connection import get_connection
from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    UploadFile
)

from fastapi_auth import require_admin
from excel_importer import import_excel_file

router = APIRouter(
    prefix="/api/admin",
    tags=["Excel Import"]
)


@router.post("/upload-excel")
def admin_upload_excel(
    file: UploadFile = File(...),
    admin: dict = Depends(require_admin)
):
    filename = file.filename or ""

    if not filename:
        raise HTTPException(
            status_code=400,
            detail="Please select an Excel file."
        )

    if not filename.lower().endswith((".xlsx", ".xlsm")):
        raise HTTPException(
            status_code=400,
            detail="Only .xlsx and .xlsm files are supported."
        )

    try:
        # Preserve the old Flask upload limit.
        file.file.seek(0, 2)
        size = file.file.tell()
        file.file.seek(0)

        if size > 16 * 1024 * 1024:
            raise HTTPException(
                status_code=413,
                detail="Excel file must be 16 MB or smaller."
            )

        if size == 0:
            raise HTTPException(
                status_code=400,
                detail="Excel file is empty."
            )

        # Reuse your existing MySQL Excel importer.
        summary = import_excel_file(
            file.file,
            filename,
            admin["user_id"]
        )

        return summary

    except HTTPException:
        raise

    except Exception as exc:
        print("Excel import failed:", exc)
        raise HTTPException(
            status_code=400,
            detail=f"Excel import failed: {exc}"
        )

    finally:
        file.file.close()


# Folder containing sample Excel workbooks
SAMPLE_IMPORTS_DIR = (
    Path(__file__).resolve().parents[2] / "sample_imports"
)


def serialize_row(row):
    result = {}

    for key, value in row.items():
        if isinstance(value, Decimal):
            result[key] = float(value)
        elif isinstance(value, (date, datetime)):
            result[key] = value.isoformat()
        else:
            result[key] = value

    return result


# 1. Excel import history
@router.get("/import-batches")
def admin_import_batches(
    admin: dict = Depends(require_admin)
):
    conn = None
    cur = None

    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)

        cur.execute("""
            SELECT
                ib.batch_id,
                ib.file_name,
                ib.uploaded_by,
                ib.upload_time,
                ib.rows_processed,
                ib.rows_inserted,
                ib.rows_skipped,
                ib.rows_rejected,
                u.email AS uploaded_by_email
            FROM import_batches ib
            JOIN app_users u
                ON ib.uploaded_by = u.user_id
            ORDER BY ib.batch_id DESC
        """)

        return [
            serialize_row(row)
            for row in cur.fetchall()
        ]

    except Exception as exc:
        print("Import history error:", exc)
        raise HTTPException(
            status_code=500,
            detail="Unable to fetch import batch history."
        )

    finally:
        if cur is not None:
            cur.close()

        if conn is not None and conn.is_connected():
            conn.close()


# 2. List available sample Excel files
@router.get("/sample-files")
def list_sample_files(
    admin: dict = Depends(require_admin)
):
    if not SAMPLE_IMPORTS_DIR.exists():
        return []

    return [
        file.name
        for file in sorted(
            SAMPLE_IMPORTS_DIR.glob("*.xlsx")
        )
        if file.is_file()
    ]


# 3. Download a sample Excel file
@router.get("/sample-files/{filename}")
def download_sample_file(
    filename: str,
    admin: dict = Depends(require_admin)
):
    # Prevent accessing files outside sample_imports
    if filename != Path(filename).name:
        raise HTTPException(
            status_code=404,
            detail="Sample Excel file not found."
        )

    target = SAMPLE_IMPORTS_DIR / filename

    if (
        not target.is_file()
        or target.suffix.lower() != ".xlsx"
    ):
        raise HTTPException(
            status_code=404,
            detail="Sample Excel file not found."
        )

    return FileResponse(
        path=str(target),
        filename=filename,
        media_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        )
    )

