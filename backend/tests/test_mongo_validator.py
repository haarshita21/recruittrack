"""
The MongoDB $jsonSchema validator on the `experiences` collection (from the mid-term report).
Direct inserts use experience_id 2_000_000_000+ (never produced by MySQL) and are deleted after.
"""
import uuid

import pytest
from pymongo.errors import WriteError

from conftest import ALUMNI, TEST_DRIVE_ID, needs_databases, query

from backend.database import mongo
from backend.database.mongo import EXPERIENCES_VALIDATOR, get_experiences_collection, get_mongo_db
from backend.nlp.tagger import TOPIC_KEYWORDS
from backend.routes import experiences as experiences_module

pytestmark = needs_databases

TEST_ID = 2_000_000_000
VALID_DOC = {
    "experience_id": TEST_ID,
    "input_mode": "text",
    "text": "They asked about SQL joins.",
    "topics": ["DBMS"],
    "question_types": ["Conceptual"],
}


@pytest.fixture
def col(client):  # `client` starts the app, which runs ensure_indexes()
    c = get_experiences_collection()
    yield c
    c.delete_many({"experience_id": {"$gte": TEST_ID}})


def rejected(col, **changes):
    doc = {**VALID_DOC, **changes}
    doc = {k: v for k, v in doc.items() if v is not None}  # None = leave the field out
    try:
        col.insert_one(doc)
        return False
    except WriteError as e:
        return e.code == 121  # 121 = DocumentValidationFailure


def test_validator_is_installed_on_the_collection(col):
    assert col.options().get("validator") == EXPERIENCES_VALIDATOR


def test_valid_document_is_accepted(col):
    col.insert_one(dict(VALID_DOC))
    assert col.find_one({"experience_id": TEST_ID})["text"] == VALID_DOC["text"]


def test_rule_breaking_documents_are_rejected(col):
    assert rejected(col, topics=["Cooking"])                 # topic not one of the 8 labels
    assert rejected(col, input_mode="video")                 # not text/audio/live
    assert rejected(col, experience_id="12")                 # string, not a number
    assert rejected(col, text=None)                          # required field missing
    assert rejected(col, topics="DBMS")                      # must be an array
    assert col.count_documents({"experience_id": {"$gte": TEST_ID}}) == 0


def test_report_topic_list_matches_the_nlp_labels():
    # if the tagger's labels ever change, the validator would start rejecting real submissions
    labels = EXPERIENCES_VALIDATOR["$jsonSchema"]["properties"]["topics"]["items"]["enum"]
    assert labels == list(TOPIC_KEYWORDS)


def test_ensure_indexes_is_safe_to_rerun(col):
    mongo.ensure_indexes()
    mongo.ensure_indexes()
    assert col.options()["validator"] == EXPERIENCES_VALIDATOR
    assert {"uq_experience_id", "idx_topics"} <= set(col.index_information())


def test_new_collection_is_created_with_the_validator(monkeypatch):
    name = "experiences_test_" + uuid.uuid4().hex[:8]
    monkeypatch.setattr(mongo, "EXPERIENCES", name)
    try:
        mongo.ensure_indexes()  # collection doesn't exist yet -> create_collection branch
        assert get_mongo_db()[name].options()["validator"] == EXPERIENCES_VALIDATOR
    finally:
        get_mongo_db().drop_collection(name)


def test_rejected_document_rolls_back_the_mysql_insert(client, monkeypatch):
    # Simulate a tagger bug that produces a label outside the 8: Mongo refuses the document,
    # and the Step 5 submit flow must roll MySQL back, so nothing is stored anywhere.
    def bad_tagger(text):
        return {"cleaned_text": text, "topics": ["Cooking"], "topic_counts": {"Cooking": 1}, "question_types": []}

    monkeypatch.setattr(experiences_module, "tag_experience", bad_tagger)
    counts = lambda: (query("SELECT COUNT(*) FROM student_experiences")[0][0], query("SELECT COUNT(*) FROM sources")[0][0])
    before = counts()

    r = client.post("/api/experiences", headers=ALUMNI, json={
        "drive_id": TEST_DRIVE_ID, "round_name": "R1", "experience_date": "2025-08-19", "experience_text": "SQL joins"})

    assert r.status_code == 503
    assert counts() == before
    assert get_experiences_collection().count_documents({"topics": "Cooking"}) == 0
