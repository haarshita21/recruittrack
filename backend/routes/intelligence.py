"""
Recruitment Intelligence (admin only, except the company brief): for companies nobody at RVCE has written about yet, an admin adds one
public post. Automatic: search, read and summarise with Groq (services/web_search.py); the admin compares and submits.
Fallback: the admin pastes the post. Either way only a SUMMARY and the link are stored, never the post (copyright).
Our server never opens the URL.

GET  /api/intelligence/companies   companies from sp_fallback_companies, with their drives
POST /api/intelligence/search      web search for one of these companies; stores nothing
POST /api/intelligence/read        read one search result and summarise it; stores nothing
POST /api/intelligence/summarise   summarise a pasted post; stores nothing
POST /api/intelligence             store one external post as a PENDING experience
GET  /api/intelligence/brief/companies  (Step I, every role) all companies, which have a brief ready, searches left today
POST /api/intelligence/brief            (Step I, every role) the company brief: cached 24 h, else a new search (5 per user per
                                        day); shown only, never stored as an experience (services/company_brief.py)

Same pipeline as a student's text: redaction, optional AI suggestions (reviewed by the admin before submitting), redaction
again, two-database save, Verification Queue. Differences: the source (type external, with the URL, unverified),
student_id is NULL, and shorter limits.
"""
import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import text

from backend.database.mysql import get_engine
from backend.nlp.tagger import MAX_LENGTH, redact_round_name
from backend.routes.experiences import ExperienceIn, Topic, save_experience
from backend.services import company_brief, web_search
from backend.services.auth import require_role
from backend.services.web_search import MAX_QUESTION, MAX_QUESTIONS, MAX_SUMMARY, MAX_URL

log = logging.getLogger("recruittrack.intelligence")

router = APIRouter(prefix="/api/intelligence", tags=["intelligence"])


class ExternalIn(ExperienceIn):
    source_url: str = Field(min_length=1, max_length=MAX_URL)
    topics: list[Topic] = Field(default=[], max_length=8)  # ticked by the admin; the AI only suggests them
    input_mode: Literal["text"] = "text"
    # a summary in other words, never the whole post
    experience_text: str = Field(min_length=1, max_length=MAX_SUMMARY)
    questions: list[Annotated[str, Field(min_length=1, max_length=MAX_QUESTION)]] = Field(default=[], max_length=MAX_QUESTIONS)

    @field_validator("source_url")
    @classmethod
    def check_url(cls, value):
        return web_search.tidy_url(value)


class SearchIn(BaseModel):
    company_id: int = Field(gt=0)  # an id, not a text: nothing typed in a browser reaches the search


class ReadIn(SearchIn):
    url: str = Field(max_length=MAX_URL)
    token: str = Field(max_length=100)


class SummariseIn(SearchIn):
    model_config = ConfigDict(str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=MAX_LENGTH)


def fallback_companies(conn):
    return {r.company_id: r.company for r in conn.execute(text("CALL sp_fallback_companies()")).all()}


@router.get("/companies")
def companies(user=Depends(require_role("admin"))):
    with get_engine().connect() as conn:
        found = fallback_companies(conn)
        drives = conn.execute(text(
            "SELECT drive_id, company_id, year, role FROM placement_drives ORDER BY year DESC, role")).mappings().all()
    items = [{"company_id": cid, "company_name": name,
              "drives": [{k: d[k] for k in ("drive_id", "year", "role")} for d in drives if d["company_id"] == cid]}
             for cid, name in found.items()]
    return {"count": len(items), "items": items}


def ask(company_id, work):
    """work(company name), with Groq's problems turned into messages. No database connection is held meanwhile."""
    with get_engine().connect() as conn:
        company = fallback_companies(conn).get(company_id)
    if company is None:
        raise HTTPException(409, "This company is not in the list any more. Reload the page.")
    manual = " You can still paste a post, or write the summary yourself."
    try:
        return work(company)
    except web_search.SearchUnavailable as exc:
        log.warning("Web search unavailable: %s", exc)
        raise HTTPException(503, f"{exc}{manual}")
    except web_search.SearchInvalid as exc:
        log.warning("Web search answer refused: %s", exc)  # the reason only, never the answer
        raise HTTPException(502, "The AI's answer could not be used." + manual)


@router.post("/search")
def search_web(body: SearchIn, user=Depends(require_role("admin"))):
    return ask(body.company_id, web_search.search)


@router.post("/read")
def read_result(body: ReadIn, user=Depends(require_role("admin"))):
    def work(company):
        if not web_search.signed(company, body.url, body.token):
            raise HTTPException(409, "This is not one of the current search results. Search again.")
        page = web_search.read(company, body.url)
        result = web_search.summarise(company, page) if page else None
        if result is None or result["other_company"]:
            raise HTTPException(422, "Couldn't read this page; open the link and paste the relevant part.")
        return result

    return ask(body.company_id, work)


@router.post("/summarise")
def summarise_paste(body: SummariseIn, user=Depends(require_role("admin"))):
    def work(company):
        result = web_search.summarise(company, body.text)
        if result is None:
            raise HTTPException(422, "The AI gave no usable summary of this text. Please write a short summary yourself.")
        return result

    return ask(body.company_id, work)


# ---------------------------------------------------------------- company brief (Step I): every logged-in role, shown only

READERS = ("admin", "student", "alumni")  # an alumnus still awaiting approval gets 403 from get_current_user


@router.get("/brief/companies")
def brief_companies(user=Depends(require_role(*READERS))):
    """Every company, for the dropdown (a company is picked, never typed), and which ones have a brief ready."""
    with get_engine().connect() as conn:
        rows = conn.execute(text("SELECT company_id, name FROM companies ORDER BY name")).all()
    now = company_brief.now_utc()
    ready = company_brief.cached_ids([r.company_id for r in rows], now)
    return {"items": [{"company_id": r.company_id, "company_name": r.name, "ready": r.company_id in ready} for r in rows],
            "searches_left": company_brief.searches_left(user["user_id"], now), "daily_limit": company_brief.DAILY_LIMIT}


@router.post("/brief")
def company_brief_for(body: SearchIn, user=Depends(require_role(*READERS))):
    """The cached brief, or a new search (counts towards the user's daily limit). Stores no experience."""
    with get_engine().connect() as conn:
        company = conn.execute(text("SELECT name FROM companies WHERE company_id = :c"), {"c": body.company_id}).scalar()
    if company is None:
        raise HTTPException(404, "Unknown company. Reload the page.")
    try:
        brief, left = company_brief.get_brief(body.company_id, company, user["user_id"])
    except company_brief.LimitReached:
        raise HTTPException(429, f"You have used your {company_brief.DAILY_LIMIT} new searches for today. Companies marked "
                                 "\"ready\" still open without a search; new searches are possible again tomorrow.")
    except web_search.SearchUnavailable as exc:
        log.warning("Brief: web search unavailable: %s", exc)
        raise HTTPException(503, f"{exc} This search was not counted.")
    except web_search.SearchInvalid as exc:
        log.warning("Brief: answer refused: %s", exc)
        raise HTTPException(502, "The AI's answer could not be used. Please try again later.")
    return {**brief, "searched_at": brief["searched_at"].isoformat(), "searches_left": left,
            "daily_limit": company_brief.DAILY_LIMIT}


@router.post("", status_code=201)
def add_external(body: ExternalIn, user=Depends(require_role("admin"))):
    round_name = redact_round_name(body.round_name)
    source = {}

    def external_source(conn):
        # Checked here, inside the transaction: the list in the admin's browser can be old.
        company = conn.execute(text("SELECT company_id FROM placement_drives WHERE drive_id = :d"), {"d": body.drive_id}).scalar()
        if company not in fallback_companies(conn):
            raise HTTPException(409, "This company already has approved experiences. Reload the page.")
        source["id"], source["verification"] = find_or_add_source(conn, body, round_name)
        return source["id"]

    saved = save_experience(body, external_source, topics=dict.fromkeys(body.topics))  # no user_id: student_id stays NULL
    return {**saved, "source_url": body.source_url, "source_verification": source["verification"]}


def find_or_add_source(conn, body, round_name):
    """
    -> (source_id, verification_status). One post can describe several rounds: Source 1:N Student_Experience in the ER diagram. So the same URL keeps ONE
    source row and one credibility. utf8mb4_bin = exact comparison: in URLs, upper and lower case can differ.
    """
    source = conn.execute(
        text("SELECT source_id, verification_status FROM sources "
             "WHERE source_type = 'external' AND source_url COLLATE utf8mb4_bin = :url ORDER BY source_id LIMIT 1"),
        {"url": body.source_url},
    ).first()
    if source is None:
        new_id = conn.execute(
            text("INSERT INTO sources (source_type, source_url, collection_date, verification_status) "
                 "VALUES ('external', :url, CURDATE(), 'unverified')"),
            {"url": body.source_url},
        ).lastrowid
        return new_id, "unverified"
    if source.verification_status == "rejected":
        raise HTTPException(409, "This source was marked as not trusted. Its posts can't be added.")
    same = conn.execute(
        text("SELECT experience_id FROM student_experiences WHERE source_id = :s AND drive_id = :d "
             "AND round_name = :r AND moderation_status <> 'rejected' LIMIT 1"),
        {"s": source.source_id, "d": body.drive_id, "r": round_name},
    ).scalar()
    if same:
        raise HTTPException(409, f"This post was already added for this drive and round (#{same}).")
    return source.source_id, source.verification_status
