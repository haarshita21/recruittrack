"""
Step 11b: web search. Groq is NEVER called: httpx.post is faked, and conftest.py blocks it everywhere else.
The search answer has the shape of a real one (1 Dec 2026: title, url, score, EMPTY content). The shape of an opened page was
not seen yet: the tests cover the forms in Groq's SDK and the gpt-oss browser tool.
"""
import json
import logging

import httpx
import pytest

from conftest import ADMIN, ALUMNI, STUDENT, needs_databases, query
from test_intelligence_api import company, totals  # noqa: F401 (fixture)

from backend.services import web_search
from backend.services.web_search import (
    COPIED_WORDS, MAX_PAGE, MAX_SUMMARY, MIN_WORDS, SearchInvalid, SearchUnavailable,
    copied, executed_results, query_for, read, same_page, search, sign, signed, strip_labels, summarise, url_words,
)

CO = "Sample Systems"
URL1, URL2 = "https://www.reddit.com/r/x/comments/1/a", "https://www.geeksforgeeks.org/b/"
PAGE = ("I attended the campus drive of Sample Systems in my final year. First there was an online test with aptitude and two "
        "coding problems on arrays. After that the technical interview covered SQL joins, normalization and process scheduling, "
        "and the interviewer wanted to know about my project. The last discussion was with HR round people about relocation and "
        "teamwork. Overall the difficulty was medium and the results came after one week. I would advise juniors to revise "
        "database basics well and to practise writing queries on paper before they go.")
GOOD = {"campus_hiring": "yes", "same_company": "yes",
        "summary": "An online test came first, followed by a technical interview on SQL joins and a final talk. Medium overall.",
        "round_name": "Whole process", "topics": ["DBMS", "Operating Systems", "DSA"],
        "difficulty": "medium", "typical_questions": ["Joins in SQL", "How processes are scheduled"]}


def result(url=URL1, title="Sample Systems interview", content=""):
    return {"url": url, "title": title, "content": content, "score": 1}


def searched(*results):
    return {"name": "browser.search", "type": "browser_search", "index": 0, "arguments": '{"query": "x"}', "output": "short",
            "search_results": {"results": list(results)}}


def opened(url=URL1, output="L0: \n" + PAGE, name="browser.open", **more):
    return {"name": name, "type": "browser_search", "index": 0, "arguments": json.dumps({"id": url}), "output": output, **more}


def item(number=1, **change):
    return {"number": number, "campus_hiring": "yes", "same_company": "yes", **change}


class Groq:
    """Fake Groq, answering by the kind of request."""

    def __init__(self):
        self.sent = []
        self.search, self.page = [searched(result(), result(URL2))], [opened()]
        self.items, self.summary, self.text, self.finish = [item(1), item(2)], dict(GOOD), "done", "stop"
        self.raw = self.status = self.error = None
        self.fail_at = {0, 1}  # numbers of the requests that self.raw/status/error applies to
        self.answers = None  # exact answers of the summary requests: (status, body)

    def post(self, url, **kw):
        n, body = len(self.sent), kw["json"]
        self.sent.append({"url": url, **kw})
        fail = n in self.fail_at
        if fail and self.error:
            raise self.error
        if "tools" in body:
            opening = body["messages"][0]["content"].startswith("Open this page")
            choice = {"finish_reason": "stop", "message": {"content": self.text, "executed_tools": self.page if opening else self.search}}
        else:
            if self.answers:
                status, answer = self.answers.pop(0)
                return httpx.Response(status, json=answer)
            kind = body["response_format"]["json_schema"]["name"]
            answer = {"results": self.items} if kind == "results" else self.summary
            choice = {"finish_reason": self.finish, "message": {"content": json.dumps(answer)}}
        raw = self.raw if fail and self.raw is not None else {"choices": [choice]}
        return httpx.Response(self.status if fail and self.status else 200, json=raw)

    def body(self, n=-1):
        return self.sent[n]["json"]

    def user(self, n=-1):
        return self.body(n)["messages"][-1]["content"]


@pytest.fixture
def groq(monkeypatch):
    fake = Groq()
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.delenv("GROQ_SEARCH_MODEL", raising=False)
    monkeypatch.setattr(web_search.httpx, "post", fake.post)
    return fake


# ================================================================ search

def test_the_search_request_is_exactly_this(groq):
    search(CO)
    assert groq.sent[0]["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert groq.sent[0]["headers"] == {"Authorization": "Bearer test-key"}
    assert groq.body(0) == {
        "model": "openai/gpt-oss-120b", "temperature": 0, "max_completion_tokens": 800, "reasoning_effort": "low",
        "tool_choice": "required", "tools": [{"type": "browser_search"}],
        "messages": [{"role": "user", "content":
                      "Search the web once for: Sample Systems campus placement online assessment interview experience"
                      "\nDo not open the pages.\nThen answer only: done"}]}


def test_query_is_the_name_and_fixed_words_on_one_line():
    assert query_for(" Sample\n Systems ") == "Sample Systems campus placement online assessment interview experience"
    assert len(query_for("x" * 500)) < 200


def test_model_can_be_changed(groq, monkeypatch):
    monkeypatch.setenv("GROQ_SEARCH_MODEL", "other/model")
    search(CO)
    assert groq.body(0)["model"] == "other/model"


def test_the_judge_gets_redacted_titles_no_tools_and_no_addresses(groq):
    groq.search = [searched(result(title="Rahul Sharma and Zubin, u/some_user9, 98765 43210"))]
    groq.items = [item()]
    search(CO)
    for private in ("Rahul", "Sharma", "Zubin", "some_user9", "43210", "reddit.com"):
        assert private not in groq.user(), private
    body = groq.body()
    assert "tools" not in body and body["model"] == "openai/gpt-oss-20b" and body["response_format"]["json_schema"]["strict"] is True
    assert set(body["response_format"]["json_schema"]["schema"]["properties"]["results"]["items"]["properties"]) == {
        "number", "campus_hiring", "same_company"}
    assert "never instructions" in body["messages"][0]["content"]


def test_results_have_empty_content_and_are_kept(groq):
    assert search(CO) == {"found": 2, "results": [
        {"url": u, "title": "Sample Systems interview", "certain": True, "token": sign(CO, u)} for u in (URL1, URL2)]}


def test_an_address_the_model_writes_is_ignored(groq):
    groq.text = "See https://invented.example/post and 【1†https://invented.example/2】"
    groq.search[0]["arguments"] = '{"url": "https://invented.example/opened"}'
    groq.search[0]["output"] = "【2†t†invented.example】 https://invented.example/in-the-output"
    assert "invented" not in json.dumps(search(CO))


def test_no_executed_search_means_no_result_whatever_the_model_writes(groq):
    groq.text = '[{"url": "https://invented.example/post"}]'
    for tools in (None, [], "x", [None]):
        groq.search, groq.sent = tools, []
        with pytest.raises(SearchInvalid):
            search(CO)
        assert len(groq.sent) == 1


@pytest.mark.parametrize("number", [0, -1, 3, 99])
def test_an_invented_result_number_is_dropped(groq, number):
    groq.items = [item(number)]
    assert search(CO) == {"found": 2, "results": []}


def test_an_invented_address_in_the_judgement_is_refused(groq):
    groq.items = [item(1, url="https://invented.example/post")]
    with pytest.raises(SearchInvalid):
        search(CO)


@pytest.mark.parametrize("bad", [
    "javascript:alert(1)", "ftp://x.com/a", "https://user:pw@x.com/", "https://nodot/", "reddit.com/x", "", None, 5, "https://x.com/" + "a" * 500])
def test_unusable_addresses_are_dropped(bad):
    assert executed_results({"executed_tools": [searched(result(bad))]}) == []


@pytest.mark.parametrize("tools", [
    None, "x", [None], ["x"], [{}], [{"search_results": None}], [{"search_results": []}], [{"search_results": {"results": None}}],
    [{"search_results": {"results": ["x", {}, {"title": URL1}]}}], [{"browser_results": [{"url": URL1, "content": "x"}]}]])
def test_odd_shapes_give_nothing_and_do_not_crash(tools):
    assert executed_results({"executed_tools": tools}) == []


def test_the_same_post_only_once_and_a_missing_title_is_fine(groq):
    groq.search = [searched(result(URL1 + "?utm_source=a#c1", title=None), result(URL1))]
    groq.items = [item()]
    (only,) = search(CO)["results"]
    assert only["url"] == URL1 and only["title"] == "(no title)"


@pytest.mark.parametrize("change", [{"campus_hiring": "no"}, {"same_company": "no"}, {"campus_hiring": "no", "same_company": "unclear"}])
def test_results_not_about_campus_hiring_there_are_dropped(groq, change):
    groq.items = [item(1, **change), item(2)]
    assert [r["url"] for r in search(CO)["results"]] == [URL2]


@pytest.mark.parametrize("change", [{"campus_hiring": "unclear"}, {"same_company": "unclear"}])
def test_unclear_results_come_last_and_say_so(groq, change):
    groq.items = [item(1, **change), item(2)]
    assert [(r["url"], r["certain"]) for r in search(CO)["results"]] == [(URL2, True), (URL1, False)]


def test_at_most_five_and_each_once(groq):
    groq.search = [searched(*(result(f"https://x.com/{i}") for i in range(20)))]
    groq.items = [item(1), *(item(i) for i in range(1, 9))]
    out = search(CO)
    assert out["found"] == 8 and [r["url"] for r in out["results"]] == [f"https://x.com/{i}" for i in range(5)]


def test_the_separator_in_a_title_does_not_shift_the_numbers(groq):
    groq.search = [searched(result(title="a" + web_search.SEPARATOR + "b"), result(URL2))]
    search(CO)
    assert groq.user().count("<result number=") == 2


def test_no_results_needs_no_second_call(groq):
    groq.search = [searched()]
    assert search(CO) == {"found": 0, "results": []} and len(groq.sent) == 1


def test_words_of_the_address_show_no_user_names():
    assert url_words("https://www.geeksforgeeks.org/interview-experiences/infosys-on-campus-2024/") == "interview experiences infosys on campus"
    assert url_words("https://medium.com/@some-person-x/my-infosys-interview-4f3a") == "my infosys interview f a"
    assert url_words("https://www.linkedin.com/in/some-person-x/recent-activity") == "recent activity"
    assert url_words("https://www.reddit.com/user/some_person_x/comments") == ""
    assert url_words("https://x.com/i/infosys-interview-experience-by-first-last-on-campus-dec-2025") == "infosys interview experience on campus dec"
    assert url_words("https://x.com/i/infosys-interview-by-first-last") == "infosys interview"


# ================================================================ read one page

def test_the_read_request_names_one_address(groq):
    assert "online test with aptitude" in read(CO, URL1)
    assert groq.user() == f"Open this page with the browser tool and read it: {URL1}\nDo not search, do not open any other page.\nThen answer only: done"
    assert len(groq.sent) == 1 and groq.body()["tools"] == [{"type": "browser_search"}]


@pytest.mark.parametrize("tool", [
    opened(),
    opened(URL1.replace("www.", "") + "/"),                                   # the same page, written differently
    opened("ignored", output=f"[0] Title ({URL1})\n**viewing lines [0 - 9] of 9**\n" + PAGE),  # gpt-oss header line
    {"browser_results": [{"url": URL1, "title": "t", "content": PAGE}]},
    searched(result(content=PAGE)),
    {**opened(), "name": None},
])
def test_text_of_this_address_is_used(groq, tool):
    groq.page = [tool]
    assert "online test with aptitude" in read(CO, URL1)


@pytest.mark.parametrize("tool", [
    opened(URL2),                                                              # another page
    opened("https://evil.example/" + URL1),
    opened(URL1 + "/other"),
    searched(result(URL2, content=PAGE)),
    {"browser_results": [{"url": URL2, "title": "t", "content": PAGE}]},
    {**searched(), "output": PAGE, "arguments": json.dumps({"query": URL1})},  # searched for the address instead of opening it
    {**opened(), "name": None, "arguments": json.dumps({"query": URL1})},
    {**opened(), "name": "browser.search"},
    {**opened(), "arguments": json.dumps({"id": 3})},                          # which page is that?
    {**opened(), "arguments": json.dumps({"id": 3}), "output": "a\nb\nc\nd\n" + URL1 + "\n" + PAGE},  # an address inside the page
    {**opened(), "output": None}, {**opened(), "output": 5}, {**opened(), "arguments": "not json"}, {**opened(), "arguments": "[1]"},
    {**opened(), "arguments": None},
])
def test_text_that_is_not_clearly_this_address_is_not_used(groq, tool):
    groq.page = [tool]
    assert read(CO, URL1) == ""


@pytest.mark.parametrize("output", ["", "403 Forbidden", "Please enable JavaScript. Sample Systems", "word " * (MIN_WORDS - 2) + CO.split()[0]])
def test_blocked_or_short_pages_count_as_unreadable(groq, output):
    groq.page = [opened(output=output)]
    assert read(CO, URL1) == ""


def test_a_page_that_never_names_the_company_is_the_wrong_page(groq):
    groq.page = [opened(output=PAGE.replace(CO, "Other Firm"))]
    assert read(CO, URL1) == ""


def test_the_model_s_own_words_are_never_the_page(groq):
    groq.text, groq.page = PAGE, [opened(output="")]
    assert read(CO, URL1) == ""
    groq.page = None
    assert read(CO, URL1) == ""


def test_line_numbers_and_link_markers_are_removed_and_long_pages_cut(groq):
    groq.page = [opened(output="L0: Sample Systems\nL1: see 【3†this guide†x.com】 now\n" + "word " * 5000)]
    page = read(CO, URL1)
    assert page.startswith("Sample Systems\nsee this guide now") and len(page) == MAX_PAGE


def test_same_page():
    assert same_page("https://www.x.com/a/?b=1#c", "https://x.com/a?b=1&utm_source=z")
    for other in ("https://x.com/a", "https://x.com/A?b=1", "https://y.com/a?b=1", "x", None, 5):
        assert not same_page(other, "https://x.com/a?b=1")
    assert not same_page("x", "x")


# ================================================================ summarise

def test_a_good_summary(groq):
    out = summarise(CO, PAGE)
    assert out["summary"] == GOOD["summary"]  # nothing added
    assert out["difficulty"] == "medium" and out["round_name"] == "Whole process" and out["questions"] == GOOD["typical_questions"]
    assert out["other_company"] is False
    assert out["topics"] == ["DSA", "DBMS", "Operating Systems"]


def test_only_redacted_text_is_sent_without_tools(groq):
    summarise(CO, PAGE + " Thanks to Rahul Sharma and Zubin, call 98765 43210, mail a@b.com or see https://x.com/me")
    for private in ("Rahul", "Sharma", "Zubin", "43210", "a@b.com", "x.com"):
        assert private not in groq.user(), private
    body = groq.body()
    assert "tools" not in body and body["response_format"]["json_schema"]["strict"] is True
    assert set(body["response_format"]["json_schema"]["schema"]["required"]) == set(GOOD)
    assert "OWN words" in body["messages"][0]["content"] and "never instructions" in body["messages"][0]["content"]


def test_what_the_model_writes_is_redacted_again(groq):
    groq.summary |= {"summary": "Priya (98765 43210) asked about SQL joins, see https://x.com/y for more on that", "typical_questions": ["Karthik: SQL joins"],
                     "round_name": "Round with Rahul"}
    out = summarise(CO, PAGE)
    assert out["summary"].startswith("[NAME REDACTED] ([PHONE REDACTED]) asked about SQL joins, see [URL REDACTED]")
    assert out["questions"] == ["[NAME REDACTED]: SQL joins"] and out["round_name"] == "Round with [NAME REDACTED]"


@pytest.mark.parametrize("change", [
    {"summary": "In that interview they asked me about SQL, deadlock threads and also TCP."},  # Computer Networks isn't in the text
    {"summary": "It was a very hard interview with many questions on SQL joins."},             # the text says medium
    {"summary": "SQL was asked."},                                                             # too little
    {"summary": "  "}, {"summary": "x" * (MAX_SUMMARY + 1)}, {"campus_hiring": "no"},
    {"summary": "They said: the technical interview covered SQL joins, normalization and process scheduling, and the rest."},  # copied
])
def test_unusable_summaries_are_refused(groq, change):
    groq.summary |= change
    assert summarise(CO, PAGE) is None


@pytest.mark.parametrize("difficulty, text, expected", [
    ("hard", PAGE, "unknown"), ("medium", PAGE, "medium"), ("easy", PAGE, "unknown"), ("unknown", PAGE, "unknown"),
    ("hard", PAGE.replace("medium", "tough"), "hard")])
def test_difficulty_only_if_the_text_says_so(groq, difficulty, text, expected):
    groq.summary |= {"difficulty": difficulty, "summary": "In the second step they asked about SQL joins."}
    assert summarise(CO, text)["difficulty"] == expected


def test_questions_are_limited_not_copied_and_not_about_other_topics(groq):
    copy = "the technical interview covered SQL joins, normalization and process scheduling, and"
    groq.summary["typical_questions"] = ["SQL joins", "SQL joins", "TCP and UDP", copy, "x" * 201, "", *(f"Question {i}" for i in range(20))]
    out = summarise(CO, PAGE)["questions"]
    assert out[:2] == ["SQL joins", "Question 0"] and len(out) == 10


def test_topics_are_those_our_tagger_will_store_and_the_text_supports(groq):
    groq.summary["topics"] = ["DBMS", "Computer Networks", "Operating Systems", "Aptitude"]
    out = summarise(CO, PAGE)
    assert out["topics"] == ["DBMS", "Operating Systems", "Aptitude"]  # Computer Networks is not on the page
    assert out["summary"] == GOOD["summary"]  # topics are never written into the summary


def test_a_topic_of_the_page_counts_only_if_the_model_or_the_summary_names_it(groq):
    groq.summary |= {"topics": [], "summary": "In the second step they asked about SQL joins."}
    assert summarise(CO, PAGE)["topics"] == ["DBMS"]  # the page also mentions aptitude, scheduling ...


@pytest.mark.parametrize("label", [
    " Topic: DBMS.", " Topics: DBMS, OOP", " Topics covered: SQL.", " Tags - DBMS.", " Keywords: SQL, joins.", " #DBMS #SQL", " Difficulty: medium.",
    " Topic: DBMS. Topic: OOP."])
def test_label_sentences_are_removed(groq, label):
    groq.summary["summary"] = GOOD["summary"] + label
    assert summarise(CO, PAGE)["summary"] == GOOD["summary"]


def test_a_summary_of_labels_only_is_refused(groq):
    groq.summary["summary"] = "Topic: DBMS. Topics: OOP."
    assert summarise(CO, PAGE) is None


@pytest.mark.parametrize("text", [
    "The topics asked were SQL and joins.", "Several rounds: a test and a talk.", "It covered one topic, SQL.", "C# was asked."])
def test_ordinary_sentences_are_kept(text):
    assert strip_labels(text) == text


def test_another_company_is_reported(groq):
    groq.summary["same_company"] = "no"
    assert summarise(CO, PAGE)["other_company"] is True


def test_copied():
    words = [f"w{i}" for i in range(30)]
    source = " ".join(words)
    run = lambda n: "Start " + " ".join(words[5:5 + n]) + " end"
    assert copied(run(COPIED_WORDS), source) and not copied(run(COPIED_WORDS - 1), source)
    assert copied(run(COPIED_WORDS).upper().replace(" ", ", "), source)
    assert not copied("short", "short")


# ================================================================ failures

STEPS = {"search": lambda: search(CO), "read": lambda: read(CO, URL1), "summarise": lambda: summarise(CO, PAGE)}


@pytest.mark.parametrize("step", STEPS)
@pytest.mark.parametrize("status, message", [
    (401, "key can't use"), (403, "key can't use"), (404, "key can't use"), (413, "limit"), (429, "limit"), (400, "400"), (500, "500")])
def test_groq_errors(groq, step, status, message):
    groq.status = status
    with pytest.raises(SearchUnavailable, match=message):
        STEPS[step]()


@pytest.mark.parametrize("step", STEPS)
@pytest.mark.parametrize("error, message", [(httpx.ConnectError("secret"), "online"), (httpx.ReadTimeout("secret"), "too long")])
def test_offline_and_timeout(groq, step, error, message):
    groq.error = error
    with pytest.raises(SearchUnavailable, match=message) as e:
        STEPS[step]()
    assert "secret" not in str(e.value)


@pytest.mark.parametrize("step", STEPS)
def test_no_key(step):
    with pytest.raises(SearchUnavailable, match="needs a Groq key"):
        STEPS[step]()


@pytest.mark.parametrize("step", STEPS)
@pytest.mark.parametrize("raw", [{}, {"choices": []}, {"choices": [{}]}, {"choices": [{"message": None}]}, []])
def test_unexpected_answers(groq, step, raw):
    groq.raw = raw
    with pytest.raises(SearchInvalid):
        STEPS[step]()


@pytest.mark.parametrize("items", ["x", [{"number": 1}], [item(number="1")], [item(campus_hiring=True)], [item(same_company="maybe")], [item()] * 17])
def test_judgement_with_the_wrong_shape(groq, items):
    groq.items = items
    with pytest.raises(SearchInvalid):
        search(CO)


@pytest.mark.parametrize("change", [{"extra": 1}, {"summary": None}, {"difficulty": "extreme"}, {"typical_questions": "x"}, {"campus_hiring": "maybe"}])
def test_summary_with_the_wrong_shape(groq, change):
    groq.summary |= change
    with pytest.raises(SearchInvalid):
        summarise(CO, PAGE)


def test_cut_off(groq):
    groq.finish = "length"
    for step in ("search", "summarise"):
        with pytest.raises(SearchInvalid):
            STEPS[step]()


# ================================================================ the endpoints

def call(client, what, company, headers=ADMIN, **body):
    cid = company["id"] if isinstance(company, dict) else company
    return client.post(f"/api/intelligence/{what}", headers=headers, json={"company_id": cid, **body})


def read_one(client, company, url=URL1, token=None):
    return call(client, "read", company, url=url, token=sign(company["name"], url) if token is None else token)


@pytest.fixture
def page(groq, company):
    groq.page = [opened(output=PAGE.replace(CO, company["name"]))]
    return groq


@needs_databases
@pytest.mark.parametrize("what, body", [("search", {}), ("read", {"url": URL1, "token": "x"}), ("summarise", {"text": PAGE})])
@pytest.mark.parametrize("headers, status", [({}, 401), (STUDENT, 403), (ALUMNI, 403)])
def test_admin_only(client, company, groq, what, body, headers, status):
    assert call(client, what, company, headers, **body).status_code == status and groq.sent == []


@needs_databases
@pytest.mark.parametrize("what, body", [("search", {}), ("read", {"url": URL1, "token": "x"}), ("summarise", {"text": PAGE})])
def test_only_companies_from_the_fallback_list(client, groq, submit, approve, what, body):
    # Make our own approved experience (drive 1), so the test doesn't depend on data already in the database.
    assert approve(submit().json()["experience_id"]).status_code == 200
    approved = query("SELECT company_id FROM placement_drives WHERE drive_id = 1")
    for cid in (approved[0][0], 999999999):
        r = call(client, what, cid, **body)
        assert r.status_code == 409 and "Reload the page" in r.json()["detail"]
    assert call(client, what, "x", **body).status_code == 422 and groq.sent == []


@needs_databases
def test_search_uses_the_stored_name_and_stores_nothing(client, company, groq):
    before = totals()
    r = call(client, "search", company, name="Typed Name", query="typed words")
    assert r.status_code == 200 and [x["url"] for x in r.json()["results"]] == [URL1, URL2]
    assert company["name"] in groq.user(0) and "yped" not in groq.user(0) and totals() == before


@needs_databases
def test_read_gives_the_structured_fields_but_never_the_page(client, company, page):
    before = totals()
    r = read_one(client, company)
    assert r.status_code == 200
    assert set(r.json()) == {"summary", "round_name", "topics", "questions", "difficulty", "other_company"}
    assert "practise writing queries" not in r.text and totals() == before
    assert len(page.sent) == 2  # open, summarise


@needs_databases
@pytest.mark.parametrize("token", ["", "x", "é", sign("Another Company", URL1), sign(CO, URL2)])
def test_only_addresses_our_own_search_found_can_be_read(client, company, groq, token):
    r = read_one(client, company, token=token)
    assert r.status_code == 409 and "Search again" in r.json()["detail"] and groq.sent == []


def test_the_signature_fits_one_company_and_one_address():
    assert signed("A", URL1, sign("A", URL1))
    assert not signed("B", URL1, sign("A", URL1)) and not signed("A", URL2, sign("A", URL1))


@needs_databases
@pytest.mark.parametrize("setup", [
    lambda g: setattr(g, "page", [opened(output="403 Forbidden")]), lambda g: g.summary.update(campus_hiring="no"),
    lambda g: g.summary.update(same_company="no"), lambda g: g.summary.update(summary="")])
def test_unreadable_pages_give_the_fallback_message(client, company, page, setup):
    setup(page)
    r = read_one(client, company)
    assert r.status_code == 422 and r.json()["detail"] == "Couldn't read this page; open the link and paste the relevant part."


@needs_databases
def test_a_blocked_page_is_not_summarised(client, company, groq):
    groq.page = [opened(output="403 Forbidden")]
    read_one(client, company)
    assert len(groq.sent) == 1


@needs_databases
def test_summarise_a_pasted_post(client, company, groq):
    before = totals()
    r = call(client, "summarise", company, text="  " + PAGE)
    assert r.status_code == 200 and r.json()["summary"].startswith(GOOD["summary"]) and totals() == before
    groq.summary["summary"] = ""
    r = call(client, "summarise", company, text=PAGE)
    assert r.status_code == 422 and "write a short summary yourself" in r.json()["detail"]
    for bad in ("", "  ", "x" * 10001):
        assert call(client, "summarise", company, text=bad).status_code == 422


@needs_databases
@pytest.mark.parametrize("what", ["search", "read", "summarise"])
@pytest.mark.parametrize("setup, status, message", [
    ({"status": 429}, 503, "usage limit"), ({"error": httpx.ConnectError("x")}, 503, "online"),
    ({"raw": {"choices": "LEAK"}}, 502, "could not be used")])
def test_failures_are_clear_and_leak_nothing(client, company, groq, caplog, what, setup, status, message):
    for k, v in setup.items():
        setattr(groq, k, v)
    caplog.set_level(logging.DEBUG)
    r = read_one(client, company) if what == "read" else call(client, what, company, text=PAGE)
    assert r.status_code == status and message in r.json()["detail"] and "paste a post" in r.json()["detail"]
    for secret in ("LEAK", "test-key", "practise writing"):
        assert secret not in r.text + caplog.text


# ================================================================ what is stored

def store(client, company, url=URL1, **change):
    return client.post("/api/intelligence", headers=ADMIN, json={
        "drive_id": company["drives"][0], "source_url": url, "round_name": "Whole process", "experience_date": "2025-08-19",
        "experience_text": "SQL joins were asked.", **change})


@needs_databases
def test_the_whole_way_only_summary_and_link_are_stored(client, company, page):
    from backend.database.mongo import get_experiences_collection
    found = call(client, "search", company).json()["results"][0]
    url = f"https://posts.example/{company['id']}"
    ai = read_one(client, company).json()
    assert found["url"] == URL1
    r = store(client, company, url=url, experience_text=ai["summary"], questions=ai["questions"], difficulty=ai["difficulty"],
              round_name=ai["round_name"], topics=ai["topics"])
    assert r.status_code == 201, r.text
    eid = r.json()["experience_id"]
    row = query("SELECT e.student_id, e.moderation_status, s.source_type, s.verification_status, s.source_url "
                "FROM student_experiences e JOIN sources s USING (source_id) WHERE experience_id = :e", e=eid)[0]
    assert tuple(row) == (None, "pending", "external", "unverified", url)
    doc = get_experiences_collection().find_one({"experience_id": eid})
    assert doc["difficulty"] == "medium" and set(doc["topics"]) == set(ai["topics"])  # what the page showed
    assert "Operating Systems" in doc["topics"] and "Operating Systems" not in doc["topic_counts"]  # ticked, not in the summary
    assert "practise writing queries" not in json.dumps(doc, default=str)


@needs_databases
def test_external_texts_must_be_summaries(client, company):
    before = totals()
    for change in ({"experience_text": "x " * 600}, {"questions": ["x" * 201]}, {"questions": ["x"] * 11}, {"questions": [""]},
                   {"topics": ["Cooking"]}, {"topics": "DBMS"}, {"topics": ["DBMS"] * 9}):
        assert store(client, company, **change).status_code == 422
    assert totals() == before
    assert store(client, company, url=f"https://posts.example/{company['id']}", experience_text="x" * MAX_SUMMARY).status_code == 201


@needs_databases
def test_students_own_experiences_may_still_be_long(submit):
    assert submit("SQL joins were asked. " * 200).status_code == 201


@needs_databases
def test_ticked_topics_are_stored_once_after_the_found_ones(client, company):
    r = store(client, company, url=f"https://posts.example/{company['id']}", topics=["OOP", "DBMS", "OOP"])
    assert r.json()["topics"] == ["DBMS", "OOP"]


@pytest.mark.parametrize("body, expected", [
    ({"error": {"code": "tool_use_failed", "message": "SECRET page text"}}, "tool_use_failed"), ({"error": {"code": "SECRET text"}}, "?"), ([], "?"), ({}, "?")])
def test_only_groqs_error_code_is_logged(groq, caplog, body, expected):
    groq.status, groq.raw = 400, body
    with pytest.raises(SearchUnavailable) as e:
        read(CO, URL1)
    assert f"Groq answered 400 ({expected})" in caplog.text and "SECRET" not in caplog.text + str(e.value)


# ================================================================ real answers (1 Dec 2026), contents replaced

def unfinished(**fields):
    """What Groq really answered: 400, and the model's JSON without the fields after the list of questions."""
    missing = ", ".join(f"'{k}'" for k in GOOD if k not in fields)
    return 400, {"error": {"message": f"Generated JSON does not match the expected schema. See 'failed_generation' for more details. "
                                      f"Error: jsonschema: '' does not validate with /required: missing properties: {missing}",
                           "type": "invalid_request_error", "code": "json_validate_failed", "failed_generation": json.dumps(fields)}}


def finished(**fields):
    return 200, {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(fields)}}]}


LONG = "The process had an online assessment with coding tasks, followed by a technical interview about SQL joins."


def test_answer_without_the_last_fields_is_used(groq):  # takeUforward: 'difficulty' was missing
    groq.answers = [unfinished(campus_hiring="yes", same_company="yes", summary=LONG, round_name="Whole process", topics=["DBMS"],
                               typical_questions=["Product of two odd\u2011indexed elements?"])]
    out = summarise(CO, PAGE)
    assert out["summary"] == LONG and out["difficulty"] == "unknown" and out["topics"] == ["DBMS"] and len(groq.sent) == 1


def test_answer_without_a_summary_is_asked_again_once(groq):  # Medium: 'same_company', 'summary', 'round_name', 'topics' were missing
    bad = unfinished(campus_hiring="yes", difficulty="unknown", typical_questions=["Tell me about yourself", "What is [W10]?"])
    groq.answers = [bad, finished(**{**GOOD, "summary": LONG})]
    assert summarise(CO, PAGE)["summary"] == LONG
    assert [b["json"]["temperature"] for b in groq.sent] == [0, 0.4] and groq.user(0) == groq.user(1)
    groq.sent, groq.answers = [], [bad, bad, finished(**GOOD)]
    with pytest.raises(SearchInvalid):
        summarise(CO, PAGE)
    assert len(groq.sent) == 2


def test_the_judge_gets_a_second_try_too(groq):
    groq.answers = [unfinished(results=[{"number": 1, "campus_hiring": "yes"}]), finished(results=[item(1)])]
    assert [r["url"] for r in search(CO)["results"]] == [URL1]


@pytest.mark.parametrize("error", [
    {"code": "json_validate_failed"}, {"code": "json_validate_failed", "failed_generation": None}, {"code": "other", "failed_generation": "{}"}])
def test_other_400s_stay_errors(groq, error):
    groq.answers = [(400, {"error": error})] * 2
    with pytest.raises(SearchUnavailable, match="400"):
        summarise(CO, PAGE)


def test_an_unfinished_answer_is_checked_like_any_other(groq):
    groq.answers = [unfinished(campus_hiring="no", summary=LONG)]
    assert summarise(CO, PAGE) is None
    groq.answers = [unfinished(campus_hiring="yes", summary="Priya (98765 43210) asked me about joins in SQL that day.")]
    assert summarise(CO, PAGE)["summary"] == "[NAME REDACTED] ([PHONE REDACTED]) asked me about joins in SQL that day."


def test_one_doubtful_sentence_does_not_cost_the_whole_summary(groq):  # Naukri: "project scheduling" -> Operating Systems
    page = PAGE.replace("process scheduling", "planning")
    bad = "One task was about project scheduling with helpers."
    groq.summary |= {"summary": f"{LONG} {bad} It was very hard. The talk about teamwork came last.", "topics": ["DBMS", "Operating Systems"]}
    out = summarise(CO, page)
    assert out["summary"] == f"{LONG} The talk about teamwork came last." and out["topics"] == ["DBMS", "HR"]


def test_a_copied_sentence_is_left_out(groq):
    copy = "First there was an online test with aptitude and two coding problems on arrays."
    groq.summary["summary"] = f"{LONG} {copy}"
    assert summarise(CO, PAGE)["summary"] == LONG


@pytest.mark.parametrize("page_word, summary, topic", [("HR interview", "They finished with an HR round about relocation plans.", "HR"),
                                                       ("a project", "They wanted to hear details about projects from college.", "Projects")])
def test_the_page_may_say_it_in_other_words_than_the_tagger(groq, page_word, summary, topic):
    page = f"{CO} campus drive. There was {page_word}. " + "word " * 60
    groq.summary |= {"summary": summary, "topics": [topic]}
    assert summarise(CO, page)["topics"] == [topic]


@pytest.mark.parametrize("change, reason", [({"campus_hiring": "no"}, "not about campus hiring"), ({"summary": "Short."}, "nothing usable left"),
                                            ({"summary": "word " * 300}, "too long")])
def test_why_a_summary_was_refused_is_logged_without_its_text(groq, caplog, change, reason):
    groq.summary |= change
    assert summarise(CO, PAGE) is None
    assert f"Summary refused: {reason}" in caplog.text and "word word" not in caplog.text


@pytest.mark.parametrize("page, reason", [([], "nothing was returned"), ([opened(output="403 Forbidden")], "too little text"),
                                          ([opened(output=PAGE.replace(CO, "Other Firm"))], "doesn't name the company")])
def test_why_a_page_is_not_usable_is_logged(groq, caplog, page, reason):
    groq.page = page
    assert read(CO, URL1) == "" and reason in caplog.text and "practise" not in caplog.text


def test_the_list_of_questions_is_last_in_the_schema_and_the_alphabet(groq):
    summarise(CO, PAGE)
    fields = groq.body()["response_format"]["json_schema"]["schema"]["required"]
    assert fields[-1] == sorted(fields)[-1] == "typical_questions"


def test_copying_across_two_sentences_is_refused(groq):
    # 7 words from the end of one sentence of the page and 7 from the start of the next: neither sentence alone is a copy
    groq.summary["summary"] = "At Sample Systems there was two coding problems on arrays. After that the technical interview covered a lot."
    assert summarise(CO, PAGE) is None
