"""
Student interview experiences.

Data is split across two databases:
  MySQL   student_experiences + sources: structured facts, moderation_status (source of truth)
  MongoDB experiences: cleaned (redacted) text + NLP tags, linked by experience_id

POST   /api/experiences                       alumni/admin submit -> pending
GET    /api/experiences?company_id=&drive_id=&topic=   public, approved only
GET    /api/experiences/companies             public: companies with approved experiences
GET    /api/experiences/pending               admin moderation queue, oldest first
PATCH  /api/experiences/{id}/status           admin approves or rejects a pending one
GET    /api/experiences/{id}/history          admin: audit trail written by the MySQL trigger
"""
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import bindparam, text
from sqlalchemy.exc import IntegrityError

from backend.database.mongo import get_experiences_collection
from backend.database.mysql import get_engine
from backend.nlp.tagger import MAX_LENGTH, is_title, possible_names, redact_personal_information, redact_round_name, tag_experience
from backend.services.auth import require_role

log = logging.getLogger("recruittrack.experiences")

router = APIRouter(prefix="/api/experiences", tags=["experiences"])

Topic = Literal[
    "DSA", "DBMS", "OOP", "Operating Systems",
    "Computer Networks", "Projects", "Aptitude", "HR",
]


INDIA = timezone(timedelta(hours=5, minutes=30))  # fixed offset: India has no daylight saving


def today_in_india(now=None):
    """Today's date in India. Render's clock is UTC, where it is still "yesterday" until 05:30 IST."""
    return (now or datetime.now(timezone.utc)).astimezone(INDIA).date()


class ExperienceIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    drive_id: int = Field(gt=0)
    round_name: str = Field(min_length=1, max_length=100)
    experience_text: str = Field(min_length=1, max_length=MAX_LENGTH)
    experience_date: date  # required: NOT NULL in the report schema
    input_mode: Literal["text", "audio", "live"] = "text"
    # optional; usually pre-filled by the AI suggestions (Step 9c) and reviewed by the student
    questions: list[Annotated[str, Field(min_length=1, max_length=300)]] = Field(default=[], max_length=20)
    difficulty: Literal["easy", "medium", "hard"] | None = None

    @field_validator("experience_date")
    @classmethod
    def not_in_the_future(cls, value):
        if value > today_in_india():
            raise ValueError("experience_date cannot be in the future")
        return value


class StatusIn(BaseModel):
    status: Literal["approved", "rejected"]


# ---------------------------------------------------------------- POST (submit)

@router.post("", status_code=201)
def create_experience(body: ExperienceIn, user=Depends(require_role("alumni", "admin"))):
    def new_source(conn):
        return conn.execute(
            text("INSERT INTO sources (source_type, collection_date) VALUES (:source_type, CURDATE())"),
            {"source_type": "placement_cell" if user["role"] == "admin" else "student"},
        ).lastrowid

    return save_experience(body, new_source, user_id=user["user_id"])


def save_experience(body, get_source, user_id=None, topics=(), student_id=None):
    """
    The two-database submit, also used by routes/intelligence.py and scripts/load_sample_data.py. get_source(conn)
    -> source_id runs inside the transaction, after the drive check. user_id None = not written by one of our
    students (student_id stays NULL). topics: chosen by a person, stored in addition to the ones the tagger finds.
    student_id: only for loading recorded experiences whose author has no login (sample data); the student's row
    gives the anonymous label ("CSE student, 2026 batch"). The API never passes it: there it comes from the login.
    """
    # Step 1: validate (Pydantic already did the shape) and run NLP before touching any DB.
    try:
        tagged = tag_experience(body.experience_text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    all_topics = [*tagged["topics"], *(t for t in topics if t not in tagged["topics"])]
    round_name = redact_round_name(body.round_name)  # it is shown publicly too
    if len(round_name) > 100:  # VARCHAR(100): "[NAME REDACTED]" can be longer than the name it replaces
        raise HTTPException(status_code=422, detail="round_name is too long after redaction (max 100 characters).")

    questions = [redact_personal_information(q) for q in body.questions]

    mongo = get_experiences_collection()
    mongo_written = False
    experience_id = None

    with get_engine().connect() as conn:
        trans = conn.begin()
        try:
            # Step 2: MySQL inserts inside an open (uncommitted) transaction.
            drive_exists = conn.execute(
                text("SELECT 1 FROM placement_drives WHERE drive_id = :drive_id"),
                {"drive_id": body.drive_id},
            ).first()
            if drive_exists is None:
                raise HTTPException(status_code=400, detail=f"drive_id {body.drive_id} does not exist.")

            if student_id is None:
                student_id = conn.execute(
                    text("SELECT student_id FROM app_users WHERE user_id = :user_id"),
                    {"user_id": user_id},
                ).scalar()  # no user -> no row -> None

            source_id = get_source(conn)

            experience_id = conn.execute(
                text(
                    "INSERT INTO student_experiences "
                    "(drive_id, student_id, source_id, round_name, experience_date) "
                    "VALUES (:drive_id, :student_id, :source_id, :round_name, :experience_date)"
                ),
                {
                    "drive_id": body.drive_id,
                    "student_id": student_id,
                    "source_id": source_id,
                    "round_name": round_name,
                    "experience_date": body.experience_date,
                },
            ).lastrowid

            # Step 3: Mongo document, using the id MySQL just generated. Only cleaned text.
            mongo.insert_one({
                "experience_id": experience_id,
                "input_mode": body.input_mode,
                "text": tagged["cleaned_text"],
                "topics": all_topics,
                "topic_counts": tagged["topic_counts"],
                "question_types": tagged["question_types"],
                "questions": questions,
                "difficulty": body.difficulty,
                "created_at": datetime.now(timezone.utc),
            })
            mongo_written = True

            # Step 4: commit MySQL. Only now do the rows become visible to other connections.
            trans.commit()

        except HTTPException:
            trans.rollback()
            raise
        except Exception:
            # Step 3 or 4 failed: undo both sides so neither database keeps half a submission.
            log.exception("Submit failed for experience_id=%s, rolling back", experience_id)
            try:
                trans.rollback()
            except Exception:
                log.exception("MySQL rollback failed")
            if mongo_written:
                try:
                    mongo.delete_one({"experience_id": experience_id})
                except Exception:
                    # The orphan is harmless: GET reads MySQL first, and no MySQL row points to it.
                    log.exception("Could not delete orphan Mongo document %s", experience_id)
            raise HTTPException(status_code=503, detail="Could not save the experience. Nothing was stored.")

    return {
        "experience_id": experience_id,
        "moderation_status": "pending",
        "round_name": round_name,
        "text": tagged["cleaned_text"],
        "topics": all_topics,
        "question_types": tagged["question_types"],
        "questions": questions,
        "difficulty": body.difficulty,
    }


# ---------------------------------------------------------------- GET (public list)

# Shared by the public list and the admin queue; each adds its own WHERE.
BASE_SQL = """
    SELECT e.experience_id, e.drive_id, e.round_name, e.experience_date, e.created_at,
           c.name AS company_name, d.year, d.role,
           s.branch, s.graduation_year,
           src.source_id, src.source_type, src.source_url, src.verification_status AS source_verification
    FROM student_experiences e
    JOIN placement_drives d ON d.drive_id = e.drive_id
    JOIN companies c        ON c.company_id = d.company_id
    JOIN sources src        ON src.source_id = e.source_id
    LEFT JOIN students s    ON s.student_id = e.student_id
"""
LIST_SQL = BASE_SQL + " WHERE e.moderation_status = 'approved'"
QUEUE_SQL = (
    BASE_SQL
    + " WHERE e.moderation_status = 'pending'"
    + " ORDER BY e.created_at ASC, e.experience_id ASC LIMIT :limit"
)


def contributor_label(row):
    """Anonymous public label. Never a name."""
    if row.branch and row.graduation_year:
        return f"{row.branch} student, {row.graduation_year} batch"
    return {
        "placement_cell": "Placement cell",
        "external": "External source",
    }.get(row.source_type, "Anonymous student")


@router.get("")
def list_experiences(
    company_id: int | None = Query(default=None, gt=0),
    drive_id: int | None = Query(default=None, gt=0),
    topic: Topic | None = None,
    limit: int = Query(default=50, ge=1, le=100),
):
    mongo = get_experiences_collection()
    params = {"limit": limit}
    sql = LIST_SQL

    # Only fixed SQL fragments are added here; every value goes in as a bound parameter.
    if company_id is not None:
        sql += " AND d.company_id = :company_id"  # a company has many drives
        params["company_id"] = company_id
    if drive_id is not None:
        sql += " AND e.drive_id = :drive_id"
        params["drive_id"] = drive_id
    if topic is not None:
        # topics live in Mongo, so ask Mongo which experiences match, then filter in MySQL
        ids = mongo.distinct("experience_id", {"topics": topic})
        if not ids:
            return {"count": 0, "items": []}
        sql += " AND e.experience_id IN :ids"
        params["ids"] = ids
    sql += " ORDER BY e.created_at DESC, e.experience_id DESC LIMIT :limit"

    stmt = text(sql)
    if topic is not None:
        stmt = stmt.bindparams(bindparam("ids", expanding=True))

    with get_engine().connect() as conn:
        rows = conn.execute(stmt, params).all()

    items = build_items(rows, mongo)
    return {"count": len(items), "items": items}


@router.get("/companies")
def companies_with_experiences():
    """For the filter dropdown. Under /api/experiences so it can't clash with Person 1's /api/companies."""
    with get_engine().connect() as conn:
        rows = conn.execute(text(
            "SELECT c.company_id, c.name AS company_name, COUNT(*) AS approved_count "
            "FROM student_experiences e "
            "JOIN placement_drives d ON d.drive_id = e.drive_id "
            "JOIN companies c        ON c.company_id = d.company_id "
            "WHERE e.moderation_status = 'approved' "
            "GROUP BY c.company_id, c.name ORDER BY c.name"
        )).mappings().all()
    return {"count": len(rows), "items": [dict(r) for r in rows]}


def build_items(rows, mongo):
    """Join MySQL rows with their Mongo documents (one Mongo query for all rows)."""
    docs = {
        d["experience_id"]: d
        for d in mongo.find({"experience_id": {"$in": [r.experience_id for r in rows]}}, {"_id": 0})
    }
    items = []
    for r in rows:
        doc = docs.get(r.experience_id)
        if doc is None:
            log.warning("Experience %s has no Mongo document", r.experience_id)
            continue
        items.append({
            "experience_id": r.experience_id,
            "drive_id": r.drive_id,
            "company_name": r.company_name,
            "year": r.year,
            "role": r.role,
            "round_name": r.round_name,
            "experience_date": r.experience_date,
            "contributor": contributor_label(r),
            "source_type": r.source_type,  # the website marks external posts; the URL is for admins only (see the queue)
            "source_verification": r.source_verification,
            "input_mode": doc["input_mode"],
            "text": doc["text"],
            "topics": doc["topics"],
            "question_types": doc["question_types"],
            "questions": doc.get("questions", []),  # documents from before Step 9c don't have these two
            "difficulty": doc.get("difficulty"),
            "created_at": r.created_at,
        })
    return items


# ---------------------------------------------------------------- GET (admin queue)

@router.get("/pending")
def moderation_queue(
    limit: int = Query(default=50, ge=1, le=100),
    user=Depends(require_role("admin")),
):
    """
    Pending experiences, oldest first (first in, first out), with the source to judge them by.
    possible_names: capitalised words that look like names but weren't redacted. The admin checks
    them before approving (automatic redaction + human review). Company names are not flagged.
    """
    with get_engine().connect() as conn:
        rows = conn.execute(text(QUEUE_SQL), {"limit": limit}).all()
        company_words = [w for (name,) in conn.execute(text("SELECT name FROM companies")) for w in name.split()]
    items = build_items(rows, get_experiences_collection())
    sources = {r.experience_id: (r.source_id, r.source_url) for r in rows}
    for item in items:
        item["source_id"], item["source_url"] = sources[item["experience_id"]]
        checked = [item["text"], *(q for q in item["questions"] if not is_title(q))]
        item["possible_names"] = possible_names("\n".join(checked), known_words=company_words)
    return {"count": len(items), "items": items}


# ---------------------------------------------------------------- PATCH (moderate)

@router.patch("/{experience_id}/status")
def set_status(
    body: StatusIn,
    experience_id: int = Path(gt=0),
    user=Depends(require_role("admin")),
):
    # The approval transaction. engine.begin() opens it and commits at the end of the block
    # (or rolls back if anything raises). Inside it:
    #   1. the UPDATE changes the status and records who/when
    #   2. the trigger trg_experience_moderation_log inserts the audit row
    # Both are in the same transaction, so there is never a status change without its log row.
    try:
        with get_engine().begin() as conn:
            # "AND moderation_status = 'pending'" makes check-and-update one atomic step:
            # two admins clicking at once cannot both succeed.
            result = conn.execute(
                text(
                    "UPDATE student_experiences "
                    "SET moderation_status = :status, moderated_by = :user_id, "
                    "    moderated_at = CURRENT_TIMESTAMP "
                    "WHERE experience_id = :experience_id AND moderation_status = 'pending'"
                ),
                {"status": body.status, "user_id": user["user_id"], "experience_id": experience_id},
            )
            if result.rowcount == 0:
                current = conn.execute(
                    text("SELECT moderation_status FROM student_experiences WHERE experience_id = :experience_id"),
                    {"experience_id": experience_id},
                ).scalar()
                if current is None:
                    raise HTTPException(status_code=404, detail="Experience not found.")
                raise HTTPException(status_code=409, detail=f"Experience is already {current}.")
    except IntegrityError:
        # moderated_by has a foreign key to app_users; the debug login can claim any user id
        raise HTTPException(status_code=401, detail="Unknown user.")

    return {"experience_id": experience_id, "moderation_status": body.status}


# ---------------------------------------------------------------- GET (audit history)

@router.get("/{experience_id}/history")
def moderation_history(
    experience_id: int = Path(gt=0),
    user=Depends(require_role("admin")),
):
    with get_engine().connect() as conn:
        current = conn.execute(
            text("SELECT moderation_status FROM student_experiences WHERE experience_id = :experience_id"),
            {"experience_id": experience_id},
        ).scalar()
        if current is None:
            raise HTTPException(status_code=404, detail="Experience not found.")
        rows = conn.execute(
            text(
                "SELECT old_status, new_status, changed_by, changed_at FROM moderation_log "
                "WHERE experience_id = :experience_id ORDER BY changed_at, log_id"
            ),
            {"experience_id": experience_id},
        ).mappings().all()
    return {"experience_id": experience_id, "moderation_status": current, "history": [dict(r) for r in rows]}
