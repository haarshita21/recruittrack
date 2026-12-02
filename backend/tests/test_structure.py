"""
Step 9c: AI suggestions. Groq is NEVER called: httpx.post is faked, and conftest.py blocks it everywhere else.
"""
import json
import logging

import httpx
import pytest

from conftest import ADMIN, ALUMNI, STUDENT, needs_databases, query

from backend.database.mongo import get_experiences_collection
from backend.services import structure
from backend.services.structure import StructureInvalid, StructureUnavailable, suggest

COMPANIES = ["Example Tech", "Sample Systems"]
GOOD = {"cleaned_text": "They asked about SQL joins.", "company": "Example Tech", "round_name": "Technical 1",
        "questions": ["Explain SQL joins"], "difficulty": "medium"}


def as_sent(reply):
    """In Groq's answer the field is called typical_questions (last in the alphabet); our API calls it questions."""
    return {("typical_questions" if k == "questions" else k): v for k, v in reply.items()}


class Groq:
    """Fake Groq: records what was sent, answers with `reply`."""

    def __init__(self):
        self.sent, self.reply, self.status, self.finish, self.error, self.raw = [], dict(GOOD), 200, "stop", None, None
        self.answers = None  # exact answers: (status, body)

    def post(self, url, **kw):
        self.sent.append({"url": url, **kw})
        if self.error:
            raise self.error
        if self.answers:
            status, answer = self.answers.pop(0)
            return httpx.Response(status, json=answer)
        content = self.reply if isinstance(self.reply, str) else json.dumps(as_sent(self.reply))
        body = {"choices": [{"finish_reason": self.finish, "message": {"content": content}}]} if self.raw is None else self.raw
        return httpx.Response(self.status, json=body)

    @property
    def user_message(self):
        return self.sent[-1]["json"]["messages"][1]["content"]


@pytest.fixture
def groq(monkeypatch):
    fake = Groq()
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.delenv("GROQ_LLM_MODEL", raising=False)
    monkeypatch.setattr(structure.httpx, "post", fake.post)
    return fake


# --- privacy: what leaves the laptop -------------------------------------------

def test_only_redacted_text_is_sent(groq):
    suggest("Rahul Sharma and Priya asked SQL. Mail a@b.com, call 98765 43210, USN 1RV23IS001, see https://x.com/me", COMPANIES)
    everything = json.dumps(groq.sent[0]["json"])
    for private in ("Rahul", "Sharma", "Priya", "a@b.com", "98765", "43210", "1RV23IS001", "x.com"):
        assert private not in everything, private


def test_unlisted_names_are_hidden_behind_placeholders_and_put_back(groq):
    groq.reply["cleaned_text"] = "[W1] asked about SQL joins, then [W1] asked paging."
    groq.reply["questions"] = ["[W1]: explain joins"]
    out = suggest("Zubin asked about SQL joins. Then zubin asked paging.", COMPANIES)
    assert "zubin" not in json.dumps(groq.sent[0]["json"]).lower()
    assert "[W1]" in groq.user_message
    assert out["cleaned_text"] == "Zubin asked about SQL joins, then Zubin asked paging."  # the moderator still sees it flagged
    assert out["questions"] == ["Zubin: explain joins"]


def test_company_names_are_not_hidden_and_made_up_placeholders_are_removed(groq):
    groq.reply["cleaned_text"] = "At Example Tech [W7] they asked SQL."
    out = suggest("At Example Tech they asked about SQL joins.", COMPANIES)
    assert "Example Tech" in groq.user_message
    assert "[W" not in out["cleaned_text"]


def test_students_own_bracket_text_is_not_mistaken_for_a_placeholder(groq):
    groq.reply["cleaned_text"] = "[W1] and [WW1] asked SQL."
    out = suggest("[W1] was on the board. Zubin asked SQL.", COMPANIES)
    assert "Zubin" not in groq.user_message and "[WW1]" in groq.user_message
    assert out["cleaned_text"].startswith("[W1] and")


def test_what_the_model_writes_is_redacted_again(groq):
    groq.reply = {**GOOD, "cleaned_text": "Priya (98765 43210) asked SQL.", "questions": ["Asked by Karthik: joins"],
                  "round_name": "Round with Rahul"}
    out = suggest("They asked me about SQL joins for some time.", COMPANIES)
    assert out["cleaned_text"] == "[NAME REDACTED] ([PHONE REDACTED]) asked SQL."
    assert out["questions"] == ["Asked by [NAME REDACTED]: joins"]
    assert out["round_name"] == "Round with [NAME REDACTED]"


def test_request_format(groq):
    suggest("They asked SQL joins.", COMPANIES)
    sent = groq.sent[0]
    assert sent["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert sent["headers"] == {"Authorization": "Bearer test-key"}
    body = sent["json"]
    assert body["model"] == "openai/gpt-oss-20b"
    js = body["response_format"]["json_schema"]
    assert js["strict"] is True and js["schema"]["additionalProperties"] is False
    assert js["schema"]["properties"]["company"]["enum"] == ["Example Tech", "Sample Systems", "unknown"]
    assert set(js["schema"]["required"]) == set(js["schema"]["properties"])


def test_model_can_be_changed(groq, monkeypatch):
    monkeypatch.setenv("GROQ_LLM_MODEL", "other/model")
    suggest("They asked SQL joins.", COMPANIES)
    body = groq.sent[0]["json"]
    assert body["model"] == "other/model" and body["response_format"]["json_schema"]["strict"] is False
    assert "reasoning_effort" not in body  # only gpt-oss models accept it


# --- strict validation of the answer -------------------------------------------

def test_good_answer(groq):
    assert suggest("They asked SQL joins.", COMPANIES) == GOOD


@pytest.mark.parametrize("given, expected", [
    ("example tech", "Example Tech"), ("Evil Corp", "unknown"), ("unknown", "unknown"), ("", "unknown"),
])
def test_company_must_be_one_of_ours(groq, given, expected):
    groq.reply["company"] = given
    assert suggest("They asked SQL joins.", COMPANIES)["company"] == expected


@pytest.mark.parametrize("change", [
    {"extra": 1}, {"difficulty": "impossible"}, {"difficulty": None}, {"questions": "SQL"}, {"questions": [1]},
    {"questions": ["q"] * 21}, {"questions": ["q" * 301]}, {"cleaned_text": ""}, {"cleaned_text": "   "},
    {"cleaned_text": 5}, {"cleaned_text": "x" * 10001}, {"cleaned_text": "word " * 200}, {"round_name": "r" * 101},
    {"company": None},
])
def test_wrong_shape_is_refused(groq, change):
    groq.reply = {**GOOD, **change}
    with pytest.raises(StructureInvalid):
        suggest("They asked SQL joins.", COMPANIES)


# --- real answers (1 Dec 2026, web search), contents replaced: the model stopped before the last fields ---

def unfinished(**fields):
    missing = ", ".join(f"'{k}'" for k in as_sent(GOOD) if k not in fields)
    return 400, {"error": {"message": f"Generated JSON does not match the expected schema. See 'failed_generation' for more details. "
                                      f"Error: jsonschema: '' does not validate with /required: missing properties: {missing}",
                           "type": "invalid_request_error", "code": "json_validate_failed", "failed_generation": json.dumps(fields)}}


def finished(**fields):
    return 200, {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(fields)}}]}


DEFAULTS = {"company": "unknown", "round_name": "", "questions": [], "difficulty": "unknown"}


@pytest.mark.parametrize("missing", list(DEFAULTS))
def test_an_answer_without_one_field_is_used(groq, missing):
    groq.answers = [unfinished(**as_sent({k: v for k, v in GOOD.items() if k != missing}))]
    assert suggest("They asked SQL joins.", COMPANIES) == {**GOOD, missing: DEFAULTS[missing]}
    assert len(groq.sent) == 1


def test_an_answer_with_only_the_text_is_used(groq):
    groq.answers = [unfinished(cleaned_text=GOOD["cleaned_text"])]
    assert suggest("They asked SQL joins.", COMPANIES) == {"cleaned_text": GOOD["cleaned_text"], **DEFAULTS}


def test_an_answer_without_the_text_is_asked_again_once(groq):
    bad = unfinished(company="unknown", difficulty="unknown", typical_questions=["Joins", "What is [W10]?"])
    groq.answers = [bad, finished(**as_sent(GOOD))]
    assert suggest("Zubin asked SQL joins.", COMPANIES) == GOOD
    assert [x["json"]["temperature"] for x in groq.sent] == [0, 0.4]
    assert groq.sent[0]["json"]["messages"] == groq.sent[1]["json"]["messages"]
    assert "Zubin" not in json.dumps(groq.sent[1]["json"])  # the second try sends the hidden text too
    groq.sent, groq.answers = [], [bad, bad, finished(**as_sent(GOOD))]
    with pytest.raises(StructureInvalid):
        suggest("They asked SQL joins.", COMPANIES)
    assert len(groq.sent) == 2


def test_an_unfinished_answer_is_checked_and_redacted_like_any_other(groq):
    groq.answers = [unfinished(cleaned_text="Priya (98765 43210) asked SQL.", company="Evil Corp", typical_questions=["Karthik: joins"])]
    out = suggest("They asked me about SQL joins for some time.", COMPANIES)
    assert out["cleaned_text"] == "[NAME REDACTED] ([PHONE REDACTED]) asked SQL."
    assert out["company"] == "unknown" and out["questions"] == ["[NAME REDACTED]: joins"]
    groq.answers = [unfinished(cleaned_text="x", extra=1)] * 2
    with pytest.raises(StructureInvalid):
        suggest("They asked SQL joins.", COMPANIES)


@pytest.mark.parametrize("error", [
    {"code": "json_validate_failed"}, {"code": "json_validate_failed", "failed_generation": None}, {"code": "other", "failed_generation": "{}"}, "x"])
def test_other_400s_stay_unavailable(groq, error):
    groq.answers = [(400, {"error": error})]
    with pytest.raises(StructureUnavailable):
        suggest("They asked SQL joins.", COMPANIES)


def test_a_limit_is_not_tried_again(groq):
    groq.status = 429
    with pytest.raises(StructureUnavailable):
        suggest("They asked SQL joins.", COMPANIES)
    assert len(groq.sent) == 1


def test_the_list_of_questions_is_last_in_the_schema_and_the_alphabet(groq):
    suggest("They asked SQL joins.", COMPANIES)
    fields = groq.sent[0]["json"]["response_format"]["json_schema"]["schema"]["required"]
    assert fields[-1] == sorted(fields)[-1] == "typical_questions"


@pytest.mark.parametrize("raw", ["", "not json", "[]", "null", '"text"', "```json\n{}\n```"])
def test_not_the_json_we_want(groq, raw):
    groq.reply = raw
    with pytest.raises(StructureInvalid):
        suggest("They asked SQL joins.", COMPANIES)


@pytest.mark.parametrize("raw", [{}, {"choices": []}, {"choices": [{}]}, [], {"choices": None}])
def test_unexpected_envelope(groq, raw):
    groq.raw = raw
    with pytest.raises(StructureInvalid):
        suggest("They asked SQL joins.", COMPANIES)


def test_cut_off_answer_is_refused(groq):
    groq.finish = "length"
    with pytest.raises(StructureInvalid):
        suggest("They asked SQL joins.", COMPANIES)


def test_blank_and_repeated_questions_are_dropped(groq):
    groq.reply["questions"] = ["Joins", " ", "Joins", "Paging"]
    assert suggest("They asked SQL joins and paging.", COMPANIES)["questions"] == ["Joins", "Paging"]


# --- Groq not available --------------------------------------------------------

@pytest.mark.parametrize("key", [None, ""])
def test_without_a_key_nothing_is_sent(groq, monkeypatch, key):
    monkeypatch.delenv("GROQ_API_KEY") if key is None else monkeypatch.setenv("GROQ_API_KEY", key)
    with pytest.raises(StructureUnavailable):
        suggest("They asked SQL joins.", COMPANIES)
    assert groq.sent == []


@pytest.mark.parametrize("status", [400, 401, 404, 413, 429, 500, 503])
def test_groq_errors(groq, status):
    groq.status = status
    with pytest.raises(StructureUnavailable):
        suggest("They asked SQL joins.", COMPANIES)


@pytest.mark.parametrize("error", [httpx.ConnectError("x"), httpx.ReadTimeout("x")])
def test_groq_unreachable(groq, error):
    groq.error = error
    with pytest.raises(StructureUnavailable):
        suggest("They asked SQL joins.", COMPANIES)


# --- the endpoint --------------------------------------------------------------

def post(client, text="They asked SQL joins.", headers=ALUMNI):
    return client.post("/api/structure", headers=headers, json={"text": text})


@needs_databases
def test_endpoint_returns_suggestions_with_the_companys_drives_and_stores_nothing(client, groq):
    name = query("SELECT c.name FROM companies c JOIN placement_drives d ON d.company_id = c.company_id WHERE d.drive_id = 1")[0][0]
    groq.reply["company"] = name
    counts = lambda: (query("SELECT COUNT(*) FROM student_experiences")[0][0], get_experiences_collection().count_documents({}))
    before = counts()
    r = post(client)
    assert r.status_code == 200
    assert r.json()["company"] == name
    assert 1 in [d["drive_id"] for d in r.json()["drives"]]
    assert set(r.json()["drives"][0]) == {"drive_id", "year", "role"}
    assert counts() == before


@needs_databases
def test_unknown_company_has_no_drives(client, groq):
    groq.reply["company"] = "unknown"
    assert post(client).json()["drives"] == []


@needs_databases
def test_endpoint_roles_and_validation(client, groq):
    assert post(client, headers={}).status_code == 401
    assert post(client, headers=STUDENT).status_code == 403
    assert post(client, headers=ADMIN).status_code == 200
    n = len(groq.sent)
    assert post(client, text="   ").status_code == 422
    assert post(client, text="x" * 10001).status_code == 422
    assert len(groq.sent) == n


@needs_databases
@pytest.mark.parametrize("setup, status, words", [
    (lambda g: setattr(g, "status", 429), 503, "not available"),
    (lambda g: setattr(g, "reply", '{"secret": "SECRET-ANSWER"}'), 502, "could not be used"),
])
def test_failures_are_clear_and_leak_nothing(client, groq, caplog, setup, status, words):
    setup(groq)
    with caplog.at_level(logging.DEBUG):
        r = post(client, text="PRIVATE-TEXT about SQL joins.")
    assert r.status_code == status and words in r.json()["detail"]
    assert "SECRET-ANSWER" not in r.text + caplog.text and "PRIVATE-TEXT" not in caplog.text
    assert "test-key" not in r.text + caplog.text


@needs_databases
def test_submitting_works_without_groq(client, submit, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert post(client).status_code == 503
    assert submit().status_code == 201


# --- submitting the reviewed suggestions ---------------------------------------

BODY = {"drive_id": 1, "round_name": "Technical 1", "experience_date": "2025-08-19", "experience_text": "They asked SQL joins."}


@needs_databases
def test_questions_and_difficulty_are_redacted_stored_and_shown(client, created, approve):
    r = client.post("/api/experiences", headers=ALUMNI, json={
        **BODY, "questions": ["Priya asked: explain joins", "Zubin asked paging"], "difficulty": "hard"})
    assert r.status_code == 201
    eid = r.json()["experience_id"]
    created.append(eid)
    doc = get_experiences_collection().find_one({"experience_id": eid})
    assert doc["questions"] == ["[NAME REDACTED] asked: explain joins", "Zubin asked paging"]
    assert doc["difficulty"] == "hard"
    item = next(i for i in client.get("/api/experiences/pending?limit=100", headers=ADMIN).json()["items"] if i["experience_id"] == eid)
    assert item["questions"] == doc["questions"] and "Zubin" in item["possible_names"]  # the moderator is warned
    approve(eid)
    item = next(i for i in client.get("/api/experiences").json()["items"] if i["experience_id"] == eid)
    assert (item["questions"], item["difficulty"]) == (doc["questions"], "hard")


@needs_databases
def test_both_are_optional_and_old_documents_still_work(client, created, approve):
    eid = client.post("/api/experiences", headers=ALUMNI, json=BODY).json()["experience_id"]
    created.append(eid)
    get_experiences_collection().update_one({"experience_id": eid}, {"$unset": {"questions": 1, "difficulty": 1}})
    approve(eid)
    item = next(i for i in client.get("/api/experiences").json()["items"] if i["experience_id"] == eid)
    assert (item["questions"], item["difficulty"]) == ([], None)


@needs_databases
@pytest.mark.parametrize("bad", [
    {"difficulty": "unknown"}, {"questions": ["q"] * 21}, {"questions": ["q" * 301]}, {"questions": ["  "]}, {"questions": "q"},
])
def test_bad_questions_or_difficulty_are_422(client, bad):
    assert client.post("/api/experiences", headers=ALUMNI, json={**BODY, **bad}).status_code == 422


# --- markers survive every step -------------------------------------------------

@pytest.mark.parametrize("word", ["Name", "Email", "Phone", "Url", "Usn", "Redacted"])
def test_hiding_a_word_never_touches_a_marker(monkeypatch, word):
    monkeypatch.setattr(structure, "possible_names", lambda text, known_words: [word])
    text = f"{word} rules. [NAME REDACTED] [EMAIL REDACTED] [PHONE REDACTED] [URL REDACTED] [USN REDACTED]"
    masked, words, prefix = structure.mask(text, COMPANIES)
    assert masked == "[W1] rules." + text[len(word) + 7:]
    assert structure.unmask(masked, words, prefix) == text


def test_markers_come_back_unbroken_after_the_second_redaction(groq):
    groq.reply["cleaned_text"] = "[NAME REDACTED] and [W1] asked SQL. [PHONE REDACTED] [EMAIL REDACTED]"
    out = suggest("Rahul Sharma and Zubin asked SQL joins. Name normalization too. 98765 43210 a@b.com", COMPANIES)
    rest = out["cleaned_text"]
    for m in ("[NAME REDACTED]", "[PHONE REDACTED]", "[EMAIL REDACTED]"):
        assert m in rest
        rest = rest.replace(m, "")
    assert "REDACTED" not in rest and "[" not in rest
    assert "[[" not in groq.user_message


def test_the_model_is_told_to_drop_contact_details(groq):
    suggest("They asked SQL joins.", COMPANIES)
    system = groq.sent[0]["json"]["messages"][0]["content"]
    assert "contact" in system and "Call me on" in system


@needs_databases
def test_the_endpoint_with_an_unfinished_answer(client, groq, caplog):
    groq.answers = [unfinished(cleaned_text="They asked about SQL joins.", company="Example Tech")]
    r = post(client)
    assert r.status_code == 200 and r.json()["company"] == "Example Tech" and r.json()["drives"]
    groq.answers = [unfinished(round_name="SECRET-ANSWER")] * 2
    r = post(client)
    assert r.status_code == 502 and "SECRET-ANSWER" not in r.text + caplog.text
