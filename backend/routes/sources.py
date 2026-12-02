"""
Sources: where information came from, and how far we trust that origin.

Source credibility (sources.verification_status) is deliberately SEPARATE from
claim review (student_experiences.moderation_status):
  - a verified source can still send a post that gets rejected (off-topic, abusive)
  - an unverified source can still send a post that gets approved (it reads as genuine)
The public list shows both, so a reader can weigh a post by its source.

GET    /api/sources?verification_status=&source_type=   admin: sources with experience counts
PATCH  /api/sources/{id}/verification                    admin: change a source's credibility
"""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel
from sqlalchemy import text

from backend.database.mysql import get_engine
from backend.services.auth_stub import require_role

router = APIRouter(prefix="/api/sources", tags=["sources"])

VerificationStatus = Literal["unverified", "corroborated", "verified", "rejected"]
SourceType = Literal["placement_cell", "student", "external"]


class VerificationIn(BaseModel):
    verification_status: VerificationStatus


# LEFT JOIN keeps sources that have no experiences (count 0).
# SUM(condition) counts the rows where the condition is true (MySQL treats true as 1).
SOURCES_SQL = """
    SELECT src.source_id, src.source_type, src.source_url, src.collection_date,
           src.verification_status,
           COUNT(e.experience_id)                              AS experience_count,
           COALESCE(SUM(e.moderation_status = 'approved'), 0)  AS approved_count
    FROM sources src
    LEFT JOIN student_experiences e ON e.source_id = src.source_id
    WHERE (:verification_status IS NULL OR src.verification_status = :verification_status)
      AND (:source_type IS NULL OR src.source_type = :source_type)
    GROUP BY src.source_id
    ORDER BY src.collection_date DESC, src.source_id DESC
    LIMIT :limit
"""


@router.get("")
def list_sources(
    verification_status: VerificationStatus | None = None,
    source_type: SourceType | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    user=Depends(require_role("admin")),
):
    with get_engine().connect() as conn:
        rows = conn.execute(
            text(SOURCES_SQL),
            {"verification_status": verification_status, "source_type": source_type, "limit": limit},
        ).mappings().all()
    items = [{**r, "approved_count": int(r["approved_count"])} for r in rows]
    return {"count": len(items), "items": items}


@router.patch("/{source_id}/verification")
def set_verification(
    body: VerificationIn,
    source_id: int = Path(gt=0),
    user=Depends(require_role("admin")),
):
    # Any change is allowed (credibility can be re-assessed later), unlike moderation,
    # which is a one-time decision on a pending post.
    with get_engine().begin() as conn:
        result = conn.execute(
            text("UPDATE sources SET verification_status = :status WHERE source_id = :source_id"),
            {"status": body.verification_status, "source_id": source_id},
        )
        if result.rowcount == 0:
            exists = conn.execute(
                text("SELECT 1 FROM sources WHERE source_id = :source_id"), {"source_id": source_id}
            ).first()
            if exists is None:
                raise HTTPException(status_code=404, detail="Source not found.")
    return {"source_id": source_id, "verification_status": body.verification_status}
