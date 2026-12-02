"""
Step I: company brief for every role. Groq is NEVER called: build() is replaced by a counting fake in the API tests, and
httpx.post by the fake Groq of test_web_search.py in the build() tests (conftest.py blocks the real one anyway).
"""
import json
import random
from datetime import timedelta

import httpx
import pytest

from conftest import ADMIN, ALUMNI, STUDENT, needs_databases
from test_intelligence_api import company, totals  # noqa: F401 (fixture)
from test_web_search import CO, GOOD, PAGE, URL1, URL2, Groq, opened, result, searched

from backend.database.mongo import get_mongo_db
from backend.services import company_brief, web_search
from backend.services.company_brief import (
    BRIEFS, DAILY_LIMIT, LABEL, USAGE, build, india_day, merge_questions, now_utc, shareable_link,
)

FAKE = {"company_name": "x", "label": LABEL, "summary": "An online test, then two interviews.", "questions": ["Explain SQL joins"],
        "topics": ["DBMS"], "sources": [{"site": "example.org", "title": "Post", "url": "https://example.org/p", "used": True}],
        "pages_read": 1}


def as_user(role="student"):
    """A user id of its own, so the daily counter of a real user is never touched."""
    return {"X-Debug-Role": role, "X-Debug-User": str(random.randint(900_000, 999_999))}


@pytest.fixture
def built(monkeypatch):
    """Replaces build(): counts the new searches; no Groq."""
    calls = []

    def fake(company):
        calls.append(company)
        return {**FAKE, "company_name": company}

    monkeypatch.setattr(company_brief, "build", fake)
    return calls


@pytest.fixture
def clean(company):
    users = []
    yield users
    db = get_mongo_db()
    db[BRIEFS].delete_many({"company_id": company["id"]})
    db[USAGE].delete_many({"user_id": {"$in": [int(u["X-Debug-User"]) for u in users]}})


def brief(client, company, headers):
    return client.post("/api/intelligence/brief", headers=headers, json={"company_id": company["id"]})


def used(headers):
    doc = get_mongo_db()[USAGE].find_one({"user_id": int(headers["X-Debug-User"]), "day": india_day(now_utc())})
    return doc["count"] if doc else 0


# --- roles ---------------------------------------------------------------------

@needs_databases
@pytest.mark.parametrize("role", ["student", "alumni", "admin"])
def test_every_role_gets_the_brief(client, company, built, clean, role):
    user = as_user(role)
    clean.append(user)
    listed = client.get("/api/intelligence/brief/companies", headers=user).json()
    assert company["id"] in {i["company_id"] for i in listed["items"]}
    assert (listed["searches_left"], listed["daily_limit"]) == (DAILY_LIMIT, DAILY_LIMIT)
    r = brief(client, company, user)
    assert r.status_code == 200
    assert r.json()["company_name"] == company["name"] and built == [company["name"]]


@needs_databases
@pytest.mark.parametrize("headers, status", [({}, 401), ({"X-Debug-Role": "guest", "X-Debug-User": "5"}, 403)])
def test_not_logged_in_or_unknown_role(client, company, built, headers, status):
    assert client.get("/api/intelligence/brief/companies", headers=headers).status_code == status
    assert brief(client, company, headers).status_code == status
    assert built == []


@needs_databases
@pytest.mark.parametrize("headers", [STUDENT, ALUMNI])
def test_admin_flow_stays_admin_only(client, company, headers):
    """Requirement 4: students and alumni get the brief, NOT the admin's search/read/store endpoints."""
    for path in ("/api/intelligence/search", "/api/intelligence/read", "/api/intelligence/summarise"):
        assert client.post(path, headers=headers, json={"company_id": company["id"], "url": URL1, "token": "x", "text": "x"}
                           ).status_code == 403
    assert client.get("/api/intelligence/companies", headers=headers).status_code == 403


@needs_databases
def test_company_from_the_list_only(client, built):
    assert client.post("/api/intelligence/brief", headers=STUDENT, json={"company_id": 2_000_000_000}).status_code == 404
    for body in ({"company_id": "Infosys"}, {"query": "Infosys"}, {"company_id": 0}):
        assert client.post("/api/intelligence/brief", headers=STUDENT, json=body).status_code == 422
    assert built == []


# --- label, nothing stored as an experience ------------------------------------

@needs_databases
def test_labelled_unverified_and_never_an_experience(client, company, built, clean):
    user = as_user()
    clean.append(user)
    before = totals()
    body = brief(client, company, user).json()
    assert body["label"] == LABEL == "AI summary of public websites — unverified"
    assert totals() == before  # no source, no student_experiences row, no experiences document


# --- cache ---------------------------------------------------------------------

@needs_databases
def test_repeat_searches_use_the_cache(client, company, built, clean):
    first, second = as_user(), as_user("alumni")
    clean += [first, second]
    a = brief(client, company, first).json()
    assert (a["cached"], a["searches_left"], used(first)) == (False, DAILY_LIMIT - 1, 1)
    b = brief(client, company, first).json()
    c = brief(client, company, second).json()  # cached for everybody, not per user
    assert built == [company["name"]]  # Groq would have been asked once
    assert (b["cached"], b["searches_left"], used(first)) == (True, DAILY_LIMIT - 1, 1)
    assert (c["cached"], c["searches_left"], used(second)) == (True, DAILY_LIMIT, 0)
    assert a["searched_at"] == b["searched_at"] and a["summary"] == c["summary"]
    ready = {i["company_id"]: i["ready"] for i in client.get("/api/intelligence/brief/companies", headers=first).json()["items"]}
    assert ready[company["id"]] is True


@needs_databases
def test_cache_expires_after_24_hours(client, company, built, clean):
    user = as_user()
    clean.append(user)
    get_mongo_db()[BRIEFS].insert_one({"company_id": company["id"], "searched_at": now_utc() - timedelta(hours=24, minutes=1),
                                       **FAKE, "summary": "old"})
    body = brief(client, company, user).json()
    assert built == [company["name"]] and body["cached"] is False and body["summary"] != "old"
    assert get_mongo_db()[BRIEFS].count_documents({"company_id": company["id"]}) == 1  # replaced, not added


@needs_databases
def test_ttl_indexes(client):  # client: the app's start runs ensure_indexes()
    indexes = {**get_mongo_db()[BRIEFS].index_information(), **get_mongo_db()[USAGE].index_information()}
    assert indexes["ttl_searched_at"]["expireAfterSeconds"] == 24 * 3600
    assert indexes["uq_user_day"]["unique"] is True


# --- daily limit ---------------------------------------------------------------

@needs_databases
def test_five_new_searches_per_day(client, company, built, clean):
    user = as_user()
    clean.append(user)
    for n in range(DAILY_LIMIT):
        get_mongo_db()[BRIEFS].delete_many({"company_id": company["id"]})  # a new search every time
        r = brief(client, company, user)
        assert (r.status_code, r.json()["searches_left"]) == (200, DAILY_LIMIT - n - 1)
    get_mongo_db()[BRIEFS].delete_many({"company_id": company["id"]})
    r = brief(client, company, user)
    assert r.status_code == 429
    assert "used your 5 new searches for today" in r.json()["detail"] and "tomorrow" in r.json()["detail"]
    assert len(built) == DAILY_LIMIT and used(user) == DAILY_LIMIT
    assert client.get("/api/intelligence/brief/companies", headers=user).json()["searches_left"] == 0


@needs_databases
def test_at_the_limit_a_cached_brief_still_opens(client, company, built, clean):
    user, other = as_user(), as_user()
    clean += [user, other]
    brief(client, company, other)
    get_mongo_db()[USAGE].insert_one({"user_id": int(user["X-Debug-User"]), "day": india_day(now_utc()), "count": DAILY_LIMIT,
                                      "created_at": now_utc()})
    r = brief(client, company, user)
    assert (r.status_code, r.json()["cached"], r.json()["searches_left"]) == (200, True, 0)


@needs_databases
def test_yesterday_does_not_count(client, company, built, clean):
    user = as_user()
    clean.append(user)
    yesterday = india_day(now_utc() - timedelta(days=1))
    get_mongo_db()[USAGE].insert_one({"user_id": int(user["X-Debug-User"]), "day": yesterday, "count": DAILY_LIMIT,
                                      "created_at": now_utc()})
    assert brief(client, company, user).status_code == 200


@needs_databases
def test_groq_unavailable_is_not_counted(client, company, clean, monkeypatch):
    user = as_user()
    clean.append(user)

    def down(company_name):
        raise web_search.SearchUnavailable("Web search needs a Groq key.")

    monkeypatch.setattr(company_brief, "build", down)
    r = brief(client, company, user)
    assert r.status_code == 503 and "not counted" in r.json()["detail"]
    assert used(user) == 0 and get_mongo_db()[BRIEFS].count_documents({"company_id": company["id"]}) == 0


@needs_databases
def test_the_limit_holds_for_simultaneous_requests():
    """The counter is one atomic MongoDB update: at the limit, it refuses instead of counting a 6th."""
    uid = random.randint(900_000, 999_999)
    try:
        now = now_utc()
        lefts = [company_brief.take_search(uid, now) for _ in range(DAILY_LIMIT)]
        assert lefts == [4, 3, 2, 1, 0]
        with pytest.raises(company_brief.LimitReached):
            company_brief.take_search(uid, now)
        assert get_mongo_db()[USAGE].count_documents({"user_id": uid}) == 1
    finally:
        get_mongo_db()[USAGE].delete_many({"user_id": uid})


# --- build(): one brief from several pages, with the fake Groq ------------------

COMBINED = "Both accounts describe an online test followed by a technical interview about SQL joins. The difficulty was medium."


class BriefGroq(Groq):
    def __init__(self):
        super().__init__()
        self.page = [opened(URL1), opened(URL2)]
        self.combined = {"summary": COMBINED}

    def post(self, url, **kw):
        fmt = kw["json"].get("response_format")
        if fmt and fmt["json_schema"]["name"] == "brief":
            self.sent.append({"url": url, **kw})
            choice = {"finish_reason": "stop", "message": {"content": json.dumps(self.combined)}}
            return httpx.Response(200, json={"choices": [choice]})
        return super().post(url, **kw)


@pytest.fixture
def groq(monkeypatch):
    fake = BriefGroq()
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr(httpx, "post", fake.post)
    return fake


def test_one_brief_from_all_results(groq):
    b = build(CO)
    assert (b["label"], b["summary"], b["pages_read"]) == (LABEL, COMBINED, 2)
    assert b["questions"] == GOOD["typical_questions"]  # both pages gave them: listed once
    assert "DBMS" in b["topics"] and set(b["topics"]) <= set(company_brief.TOPICS)
    assert [(s["site"], s["used"]) for s in b["sources"]] == [("reddit.com", True), ("geeksforgeeks.org", True)]
    assert [s["url"] for s in b["sources"]] == [URL1, URL2]
    assert "url" not in json.dumps(groq.body(-1)["response_format"])  # the combining step can't return a link


def test_combined_sentences_are_checked(groq):
    groq.combined = {"summary": COMBINED + " They also asked about TCP handshakes in networking."}
    assert build(CO)["summary"] == COMBINED  # a topic none of the pages had is dropped


def test_unusable_combination_falls_back_to_one_page(groq):
    groq.combined = {"summary": "Short."}
    assert build(CO)["summary"] == GOOD["summary"]


def test_nothing_usable(groq):
    groq.search = [searched()]
    b = build(CO)
    assert (b["summary"], b["questions"], b["topics"], b["sources"], b["label"]) == ("", [], [], [], LABEL)


def test_nothing_personal_reaches_groq(groq):
    private = ("Priya Raman", "9876543210", "priya.r@mail.com")
    page = PAGE + f" Thanks to {private[0]} ({private[1]}, {private[2]}) for the tips."
    groq.page = [opened(URL1, output="L0: \n" + page), opened(URL2, output="L0: \n" + page)]
    build(CO)
    for n in range(len(groq.sent)):
        if "response_format" in groq.body(n):  # every request that carries page or summary text
            for word in private:
                assert word not in json.dumps(groq.body(n)), word
    assert web_search.query_for(CO) in groq.user(0)  # the search itself: only the company name and fixed words
    assert not any(word in groq.user(0) for word in private)


def test_groq_down_before_any_page(groq):
    groq.status, groq.fail_at = 429, {0}
    with pytest.raises(web_search.SearchUnavailable):
        build(CO)


# --- links and questions -------------------------------------------------------

@pytest.mark.parametrize("url, shown", [
    ("https://www.reddit.com/r/developersIndia/comments/1/infosys_interview/", True),
    ("https://www.geeksforgeeks.org/infosys-interview-experience-set-3/", True),
    ("https://www.reddit.com/user/somebody/comments/1/a", False),
    ("https://www.linkedin.com/in/somebody", False),
    ("https://medium.com/@somebody/my-interview", False),
    ("https://www.linkedin.com/posts/priya-sharma_infosys-interview", False),
])
def test_links_that_name_a_person_are_not_shown(url, shown):
    assert (shareable_link(url) == url) is shown


def test_merge_questions():
    assert merge_questions([["Explain SQL joins.", "What is a deadlock?"],
                            ["explain sql joins", "What is deadlock", "Reverse a linked list"]]) == [
        "Explain SQL joins.", "What is a deadlock?", "Reverse a linked list"]


# --- names in titles, LinkedIn (found in the real check, 2 Dec 2026) ------------

LINKEDIN_TITLE = "We are thrilled to welcome our new interns to Aptos! | Surabhi Saha"


def test_names_in_a_title_are_redacted():
    title = company_brief.safe_title(LINKEDIN_TITLE, "Aptos")
    assert "Surabhi" not in title and "Saha" not in title
    assert title == "We are thrilled to welcome our new interns to Aptos! | [NAME REDACTED]"
    assert company_brief.safe_title("Infosys interview experience", "Infosys") == "Infosys interview experience"


@pytest.mark.parametrize("url", ["https://www.linkedin.com/posts/aptos-labs_interns-activity-1234",
                                 "https://in.linkedin.com/in/x", "https://linkedin.com/feed/update/urn:li:activity:1"])
def test_linkedin_links_are_never_shown(url):
    assert shareable_link(url) is None


def test_build_redacts_titles_and_hides_linkedin(groq):
    groq.search = [searched(result(URL1), result("https://www.linkedin.com/posts/aptos-labs_interns-1", LINKEDIN_TITLE))]
    groq.items = [{"number": 1, "campus_hiring": "yes", "same_company": "yes"},
                  {"number": 2, "campus_hiring": "yes", "same_company": "yes"}]
    linkedin = build(CO)["sources"][1]
    assert linkedin["url"] is None and linkedin["site"] == "linkedin.com"
    assert "Surabhi" not in linkedin["title"] and "Saha" not in linkedin["title"]


@needs_databases
def test_a_brief_cached_before_the_rule_is_cleaned_too(client, company, built, clean):
    user = as_user()
    clean.append(user)
    old = {**FAKE, "sources": [{"site": "linkedin.com", "title": LINKEDIN_TITLE, "used": False,
                                "url": "https://www.linkedin.com/posts/aptos-labs_interns-1"}]}
    get_mongo_db()[BRIEFS].insert_one({"company_id": company["id"], "searched_at": now_utc(), **old})
    body = brief(client, company, user).json()
    assert built == [] and body["cached"] is True
    assert body["sources"][0]["url"] is None and "Surabhi" not in json.dumps(body)
