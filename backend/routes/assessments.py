"""
Assessment patterns (OA / interview rounds) from placement history. Public and read-only:
this is aggregate drive information, with no personal data.

GET /api/assessments/patterns?company_id=&year=      each drive's rounds, in round_no order, with topics
GET /api/assessments/topic-counts?company_id=&year=  per topic: assessments (MySQL) vs approved experiences (MongoDB)
GET /api/assessments/platforms?company_id=&year=     how often each platform is used
GET /api/assessments/difficulty?company_id=&year=    count, average duration and question count per difficulty

All four take the same optional filters; leaving one out means "all".
Every query is a fixed string; a filter that is NULL switches itself off via (:x IS NULL OR col = :x).
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import text

from backend.database.mongo import get_experiences_collection
from backend.database.mysql import get_engine
from backend.nlp.tagger import TOPIC_KEYWORDS

router = APIRouter(prefix="/api/assessments", tags=["assessments"])

TOPICS = list(TOPIC_KEYWORDS)  # the 8 frozen labels, in their fixed order
DIFFICULTIES = ["easy", "medium", "hard"]

PATTERNS_SQL = """
    SELECT * FROM v_assessment_details
    WHERE (:company_id IS NULL OR company_id = :company_id) AND (:year IS NULL OR year = :year)
    ORDER BY company_name, year DESC, drive_id, round_no
"""

# Counted on the real 1NF table assessment_topics, not on the view's comma-separated string.
ASSESSMENT_TOPICS_SQL = """
    SELECT t.topic, COUNT(*) AS n
    FROM assessment_topics t
    JOIN assessments a      ON a.assessment_id = t.assessment_id
    JOIN placement_drives d ON d.drive_id = a.drive_id
    WHERE (:company_id IS NULL OR d.company_id = :company_id) AND (:year IS NULL OR d.year = :year)
    GROUP BY t.topic
"""

# Approval lives in MySQL, so MySQL decides which experiences count.
APPROVED_IDS_SQL = """
    SELECT e.experience_id, src.source_type
    FROM student_experiences e
    JOIN placement_drives d ON d.drive_id = e.drive_id
    JOIN sources src        ON src.source_id = e.source_id
    WHERE e.moderation_status = 'approved'
      AND (:company_id IS NULL OR d.company_id = :company_id) AND (:year IS NULL OR d.year = :year)
"""

PLATFORMS_SQL = """
    SELECT platform, COUNT(*) AS assessment_count, COUNT(DISTINCT drive_id) AS drive_count
    FROM v_assessment_details
    WHERE (:company_id IS NULL OR company_id = :company_id) AND (:year IS NULL OR year = :year)
    GROUP BY platform
    ORDER BY assessment_count DESC, platform
"""

# AVG ignores NULLs: each average is over the assessments where that value was recorded.
DIFFICULTY_SQL = """
    SELECT difficulty_level, COUNT(*) AS assessment_count,
           AVG(duration) AS avg_duration, AVG(question_count) AS avg_question_count
    FROM v_assessment_details
    WHERE (:company_id IS NULL OR company_id = :company_id) AND (:year IS NULL OR year = :year)
    GROUP BY difficulty_level
"""


def filters(
    company_id: int | None = Query(default=None, gt=0),
    year: int | None = Query(default=None, ge=2000, le=2100),
):
    """Shared query parameters for all four endpoints (a FastAPI dependency)."""
    return {"company_id": company_id, "year": year}


def fetch(sql, params):
    with get_engine().connect() as conn:
        return conn.execute(text(sql), params).mappings().all()


def one_decimal(value):
    return None if value is None else round(float(value), 1)


@router.get("/patterns")
def patterns(params: dict = Depends(filters)):
    # Rounds come back in round_no order (1, 2, 3 ...), unique per drive, not in entry order.
    drives = {}
    for r in fetch(PATTERNS_SQL, params):
        drive = drives.setdefault(r["drive_id"], {
            "drive_id": r["drive_id"],
            "company_id": r["company_id"],
            "company_name": r["company_name"],
            "year": r["year"],
            "role": r["role"],
            "assessments": [],
        })
        drive["assessments"].append({
            "assessment_id": r["assessment_id"],
            "round_no": r["round_no"],
            "type": r["type"],
            "duration": r["duration"],
            "difficulty_level": r["difficulty_level"],
            "platform": r["platform"],
            "question_count": r["question_count"],
            "topics": r["topics"].split(",") if r["topics"] else [],
        })
    return {"filters": params, "count": len(drives), "drives": list(drives.values())}


@router.get("/topic-counts")
def topic_counts(params: dict = Depends(filters)):
    in_assessments = {r["topic"]: r["n"] for r in fetch(ASSESSMENT_TOPICS_SQL, params)}

    approved = fetch(APPROVED_IDS_SQL, params)
    approved_ids = [r["experience_id"] for r in approved]
    in_experiences = {}
    if approved_ids:
        # MongoDB aggregation pipeline: keep those experiences, make one document per
        # (experience, topic) with $unwind, then count per topic with $group.
        pipeline = [
            {"$match": {"experience_id": {"$in": approved_ids}}},
            {"$unwind": "$topics"},
            {"$group": {"_id": "$topics", "n": {"$sum": 1}}},
        ]
        in_experiences = {d["_id"]: d["n"] for d in get_experiences_collection().aggregate(pipeline)}

    return {
        "filters": params,
        "approved_experiences": len(approved_ids),
        "external_experiences": sum(r["source_type"] == "external" for r in approved),  # included above; the page says so
        "topics": [
            {
                "topic": t,
                "assessment_count": in_assessments.get(t, 0),
                "experience_count": in_experiences.get(t, 0),
            }
            for t in TOPICS
        ],
    }


@router.get("/platforms")
def platforms(params: dict = Depends(filters)):
    # platform NULL = not recorded; kept so the totals add up
    return {"filters": params, "platforms": [dict(r) for r in fetch(PLATFORMS_SQL, params)]}


@router.get("/difficulty")
def difficulty(params: dict = Depends(filters)):
    found = {r["difficulty_level"]: r for r in fetch(DIFFICULTY_SQL, params)}
    levels = []
    for level in DIFFICULTIES + [None]:  # None = difficulty not recorded
        r = found.get(level)
        levels.append({
            "difficulty_level": level,
            "assessment_count": r["assessment_count"] if r else 0,
            "avg_duration": one_decimal(r["avg_duration"]) if r else None,
            "avg_question_count": one_decimal(r["avg_question_count"]) if r else None,
        })
    return {"filters": params, "levels": levels}
