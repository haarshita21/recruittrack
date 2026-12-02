"""
Company brief (Step I): for any logged-in user, one AI summary of what public websites say about a company's campus hiring.

  build(company)   web_search.search() -> read and summarise up to MAX_PAGES of the results (web_search.read / summarise,
                   with all their checks) -> ONE combined summary (a last Groq request that sees only our own, already
                   redacted summaries) + the questions of all pages without repeats + their topics + every result as a link.

Shown only: nothing here becomes an experience. To save a post for the Verification Queue, the admin still uses the
Recruitment Intelligence page (one page, summarised, reviewed, submitted).

Two things are kept in MongoDB, both deleted automatically by a TTL index:
  company_briefs  the finished brief per company, for CACHE_HOURS: a repeat search (by anyone) doesn't call Groq.
  brief_usage     one counter per user and day (India date): at most DAILY_LIMIT NEW searches per user per day.
A brief holds no personal data: its texts are redacted, and links that contain a user name are not kept (shareable_link).
"""
import logging
import re
import threading
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote, urlsplit

from pydantic import BaseModel, ConfigDict, Field
from pymongo import ASCENDING, ReturnDocument
from pymongo.errors import DuplicateKeyError

from backend.database.mongo import get_mongo_db
from backend.nlp.tagger import possible_names, redact_personal_information, topics_in
from backend.services import web_search
from backend.services.structure import mask, unmask
from backend.services.web_search import (
    DATA, MAX_QUESTION, MIN_SUMMARY_WORDS, TEXT, TOPICS, SearchInvalid, SearchUnavailable,
    _answer, _levels, _strict, copied, strip_labels,
)

log = logging.getLogger("recruittrack.company_brief")

LABEL = "AI summary of public websites — unverified"
CACHE_HOURS = 24
DAILY_LIMIT = 5
MAX_READS = 4  # pages tried at most (each try = 2 Groq requests)
MAX_PAGES = 3  # pages summarised at most: Groq's free tokens-per-minute limit
MAX_BRIEF_SUMMARY = 1500
MAX_BRIEF_QUESTIONS = 15
INDIA = timezone(timedelta(hours=5, minutes=30))

BRIEFS, USAGE = "company_briefs", "brief_usage"


class LimitReached(Exception):
    pass


# ---------------------------------------------------------------- MongoDB: cache and daily limit

def ensure_brief_indexes(db=None):
    """Called by database/mongo.ensure_indexes() at start. TTL: MongoDB deletes old documents itself (checked every minute)."""
    db = db if db is not None else get_mongo_db()
    db[BRIEFS].create_index([("company_id", ASCENDING)], unique=True, name="uq_company_id")
    db[BRIEFS].create_index([("searched_at", ASCENDING)], expireAfterSeconds=CACHE_HOURS * 3600, name="ttl_searched_at")
    # unique (user_id, day): what makes the limit safe when two searches of one user arrive at the same moment (take_search)
    db[USAGE].create_index([("user_id", ASCENDING), ("day", ASCENDING)], unique=True, name="uq_user_day")
    db[USAGE].create_index([("created_at", ASCENDING)], expireAfterSeconds=2 * 24 * 3600, name="ttl_created_at")


def now_utc():
    return datetime.now(timezone.utc)


def india_day(now):
    return now.astimezone(INDIA).date().isoformat()


def cached(company_id, now):
    """The stored brief if it is younger than CACHE_HOURS (the TTL monitor may not have deleted an older one yet)."""
    doc = get_mongo_db()[BRIEFS].find_one(
        {"company_id": company_id, "searched_at": {"$gt": now - timedelta(hours=CACHE_HOURS)}}, {"_id": 0})
    if doc and doc["searched_at"].tzinfo is None:
        doc["searched_at"] = doc["searched_at"].replace(tzinfo=timezone.utc)  # PyMongo returns UTC without a time zone
    return doc


def cached_ids(company_ids, now):
    found = get_mongo_db()[BRIEFS].find(
        {"company_id": {"$in": list(company_ids)}, "searched_at": {"$gt": now - timedelta(hours=CACHE_HOURS)}},
        {"company_id": 1})
    return {d["company_id"] for d in found}


def store(company_id, brief, now):
    now = now.replace(microsecond=now.microsecond // 1000 * 1000)  # MongoDB keeps milliseconds: same time on every answer
    doc = {"company_id": company_id, "searched_at": now, **brief}
    get_mongo_db()[BRIEFS].replace_one({"company_id": company_id}, doc, upsert=True)
    doc.pop("_id", None)
    return doc


def searches_left(user_id, now):
    doc = get_mongo_db()[USAGE].find_one({"user_id": user_id, "day": india_day(now)})
    return max(0, DAILY_LIMIT - (doc["count"] if doc else 0))


def take_search(user_id, now):
    """
    Counts one new search, in ONE atomic MongoDB operation: add 1 only if the count is still below the limit. At the limit
    the filter finds nothing, so the upsert tries to insert a second document for the same user and day, which the unique
    index refuses. A read-then-write would let two simultaneous searches both see "4" and both go through.
    Returns how many are left.
    """
    try:
        doc = get_mongo_db()[USAGE].find_one_and_update(
            {"user_id": user_id, "day": india_day(now), "count": {"$lt": DAILY_LIMIT}},
            {"$inc": {"count": 1}, "$setOnInsert": {"created_at": now}},
            upsert=True, return_document=ReturnDocument.AFTER)
    except DuplicateKeyError:
        raise LimitReached from None
    return DAILY_LIMIT - doc["count"]


def give_back(user_id, now):
    """Groq couldn't be used at all (no key, offline, its limit): the search doesn't count."""
    get_mongo_db()[USAGE].update_one({"user_id": user_id, "day": india_day(now), "count": {"$gt": 0}}, {"$inc": {"count": -1}})


# Two users asking for the same company at once: the second waits and then gets the cache, instead of a second search.
_locks, _locks_guard = {}, threading.Lock()


def company_lock(company_id):
    with _locks_guard:
        return _locks.setdefault(company_id, threading.Lock())


def get_brief(company_id, company, user_id):
    """-> (brief, searches_left). Cache first; a new search only if there is none, and only within the daily limit."""
    now = now_utc()
    found = cached(company_id, now)
    if found:
        return {**found, "sources": public_sources(found["sources"], company), "cached": True}, searches_left(user_id, now)
    with company_lock(company_id):
        found = cached(company_id, now_utc())
        if found:
            return {**found, "sources": public_sources(found["sources"], company), "cached": True}, searches_left(user_id, now)
        left = take_search(user_id, now)
        try:
            brief = build(company)
        except SearchUnavailable:
            give_back(user_id, now)
            raise
        return {**store(company_id, brief, now_utc()), "cached": False}, left


# ---------------------------------------------------------------- links

# A path segment after one of these is an account: reddit.com/u/<name>, linkedin.com/in/<name>, medium.com/@<name>
ACCOUNT = {"u", "user", "users", "in", "profile", "profiles", "author", "authors", "people", "member", "members"}


def shareable_link(url):
    """
    The address if it is safe to show to every student, else None (then only the website's name is shown).
    Same rule as the admin page: an address can identify the author. Not shown: a path with an account in it, or words
    in the address that our redaction takes for a person's name ("linkedin.com/posts/priya-sharma_...").
    """
    if site(url) == "linkedin.com" or site(url).endswith(".linkedin.com"):
        return None  # LinkedIn posts and profiles always belong to a named person
    parts = [unquote(p) for p in urlsplit(url).path.split("/") if p]
    if any(p.startswith(("@", "~")) for p in parts) or any(p.lower() in ACCOUNT for p in parts[:-1]):
        return None
    words = " ".join(re.findall(r"[A-Za-z]+", unquote(urlsplit(url).path + " " + urlsplit(url).query)))
    if words and redact_personal_information(words) != words:
        return None
    return url


NAME = "[NAME REDACTED]"


def safe_title(title, company):
    """
    A title is shown to every student, with no moderator in between: redaction, and then also every word that only LOOKS
    like a name (possible_names, the moderation queue's flags) is replaced. Over-redacting a title is the safe side: found
    2 Dec 2026, "We are thrilled to welcome our new interns to Aptos! | Surabhi Saha" got through the redaction alone.
    """
    title = redact_personal_information(title)
    for word in possible_names(title, known_words=company.split()):
        title = re.sub(rf"(?<![\w-]){re.escape(word)}(?![\w-])", NAME, title)
    title = re.sub(rf"{re.escape(NAME)}(?:\s+{re.escape(NAME)})+", NAME, title)  # "[NAME REDACTED] [NAME REDACTED]" -> one
    return " ".join(title.split()) or "(no title)"


def public_sources(sources, company):
    """Applied to every brief before it is shown, also to one cached before this rule existed."""
    return [{**s, "title": safe_title(s["title"], company), "url": shareable_link(s["url"]) if s.get("url") else None}
            for s in sources]


def site(url):
    return (urlsplit(url).hostname or "").removeprefix("www.")


# ---------------------------------------------------------------- the brief

class Combined(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    summary: str = Field(max_length=4000)


COMBINE = f"""{DATA}
Each <summary> describes one website's account of the campus hiring of the company named in the user message.
Write ONE summary of the selection process from them: 60 to 150 words, in your own words, whole sentences only, no
headings or lists. Use only what the summaries say; never add anything. Where they disagree, say that the accounts differ.
No names of people, no contact details, no links."""


def combine(company, summaries, pages):
    """One summary from several. Sentences with a topic or difficulty that none of the summaries has, or copied from a page, are dropped."""
    masked, words, prefix = mask("\n=====\n".join(summaries), [company])
    numbered = "\n".join(f'<summary number="{i}">\n{s}\n</summary>' for i, s in enumerate(masked.split("\n=====\n"), 1))
    reply = _answer(_strict(COMBINE, f"Company: {company}\n{numbered}", "brief", {"summary": TEXT}), 45, Combined)
    joined = " ".join(summaries)
    text_ = strip_labels(" ".join(redact_personal_information(unmask(reply.summary, words, prefix)).split()))
    kept = " ".join(s for s in re.split(r"(?<=[.!?])\s+", text_)
                    if topics_in(s) <= topics_in(joined) and _levels(s) <= _levels(joined)
                    and not any(copied(s, p) for p in pages))
    if len(kept.split()) < MIN_SUMMARY_WORDS or len(kept) > MAX_BRIEF_SUMMARY:
        raise SearchInvalid("combined summary not usable")
    return kept


STOP = set("a an the of in on to how what which is are was were you your do does did explain why about with for and or "
           "between difference tell me us".split())


def merge_questions(lists):
    """All questions without repeats: the same words (ignoring case, punctuation and small words) count as one question."""
    kept, keys = [], []
    for q in (q for questions in lists for q in questions):
        key = {w for w in re.findall(r"[a-z0-9+#]+", q.lower()) if w not in STOP}
        if not key or len(q) > MAX_QUESTION:
            continue
        if any(len(key & k) / len(key | k) >= 0.75 for k in keys):
            continue
        kept.append(q)
        keys.append(key)
    return kept[:MAX_BRIEF_QUESTIONS]


def build(company):
    """
    -> {"company_name", "label", "summary", "questions", "topics", "sources": [{"site", "title", "url" | None, "used"}],
        "pages_read"}. "summary" is "" if no page could be used. Raises SearchUnavailable only if not one page was summarised.
    """
    found = web_search.search(company)
    sources, parts, tries = [], [], 0
    for r in found["results"]:
        source = {"site": site(r["url"]), "title": safe_title(r["title"], company), "url": shareable_link(r["url"]), "used": False}
        sources.append(source)
        if len(parts) >= MAX_PAGES or tries >= MAX_READS:
            continue
        tries += 1
        try:
            page = web_search.read(company, r["url"])
            summary = web_search.summarise(company, page) if page else None
        except SearchInvalid as exc:
            log.warning("Brief: one page skipped: %s", exc)
            continue
        except SearchUnavailable:
            if not parts:
                raise
            tries = MAX_READS  # e.g. Groq's per-minute limit: use what we have
            continue
        if summary and not summary["other_company"]:
            parts.append((summary, page))
            source["used"] = True

    summaries = [s["summary"] for s, _ in parts]
    if len(parts) > 1:
        try:
            text_ = combine(company, summaries, [p for _, p in parts])
        except (SearchInvalid, SearchUnavailable) as exc:
            log.warning("Brief: combining failed (%s); the longest page summary is shown", exc)
            text_ = max(summaries, key=len)
    else:
        text_ = summaries[0] if summaries else ""
    topics = {t for s, _ in parts for t in s["topics"]}
    return {
        "company_name": company,
        "label": LABEL,
        "summary": text_,
        "questions": merge_questions(s["questions"] for s, _ in parts),
        "topics": [t for t in TOPICS if t in topics],
        "sources": sources,
        "pages_read": len(parts),
    }
