"""
POST /api/structure: AI suggestions for the Submit page. Stores nothing; see backend/services/structure.py.
The form works without it: every failure is a clear message and the student's text stays as it was.
"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from backend.database.mysql import get_engine
from backend.nlp.tagger import MAX_LENGTH
from backend.services import structure
from backend.services.auth_stub import require_role

log = logging.getLogger("recruittrack.structure")

router = APIRouter(prefix="/api/structure", tags=["structure"])


class StructureIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=MAX_LENGTH)


@router.post("")
def suggest_structure(body: StructureIn, user=Depends(require_role("alumni", "admin"))):
    with get_engine().connect() as conn:
        companies = {r.name: r.company_id for r in conn.execute(
            text("SELECT company_id, name FROM companies ORDER BY name LIMIT 200"))}
    try:
        result = structure.suggest(body.text, list(companies))
    except structure.StructureUnavailable as exc:
        log.warning("AI suggestions unavailable: %s", exc)  # the reason only, never the text
        raise HTTPException(status_code=503, detail="AI suggestions are not available right now. You can fill in the form yourself.")
    except structure.StructureInvalid as exc:
        log.warning("AI answer refused: %s", exc)
        raise HTTPException(status_code=502, detail="The AI answer could not be used. Your text is unchanged; you can fill in the form yourself.")

    # An experience belongs to a DRIVE, so offer this company's drives; the student picks the right year and role.
    drives = []
    if result["company"] != structure.UNKNOWN:
        with get_engine().connect() as conn:
            drives = [dict(r) for r in conn.execute(
                text("SELECT drive_id, year, role FROM placement_drives WHERE company_id = :c ORDER BY year DESC, role"),
                {"c": companies[result["company"]]},
            ).mappings()]
    return {**result, "drives": drives}
