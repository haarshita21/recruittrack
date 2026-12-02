from pymongo import ASCENDING, MongoClient
from backend.config import MONGO_URI, MONGO_DB

_client = None

EXPERIENCES = "experiences"

# Validator from the mid-term report (section 2.2). MongoDB checks every insert/update against it
# and rejects a document that breaks it, the NoSQL counterpart of MySQL's NOT NULL / CHECK / ENUM.
# The topic list must stay equal to the NLP tagger's labels (a test checks this).
EXPERIENCES_VALIDATOR = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["experience_id", "input_mode", "text", "topics"],
        "properties": {
            "experience_id": {"bsonType": "number"},
            "input_mode": {"enum": ["text", "audio", "live"]},
            "text": {"bsonType": "string"},
            "topics": {
                "bsonType": "array",
                "items": {"enum": ["DSA", "DBMS", "OOP", "Operating Systems",
                                   "Computer Networks", "Projects", "Aptitude", "HR"]},
            },
            "question_types": {"bsonType": "array"},
        },
    }
}


def get_mongo_client():
    global _client

    if _client is None:
        _client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=2000)

    return _client


def get_mongo_db():
    return get_mongo_client()[MONGO_DB]


def get_experiences_collection():
    """Cleaned experience text + NLP tags, one document per MySQL experience_id."""
    return get_mongo_db()[EXPERIENCES]


def ensure_indexes():
    """
    Install the validator and the indexes. Safe to call on every start.
    - collection exists: collMod replaces its validator (old documents are not re-checked,
      only future inserts/updates)
    - collection missing: create it with the validator from the start
    """
    db = get_mongo_db()
    if EXPERIENCES in db.list_collection_names():
        db.command("collMod", EXPERIENCES, validator=EXPERIENCES_VALIDATOR)
    else:
        db.create_collection(EXPERIENCES, validator=EXPERIENCES_VALIDATOR)

    col = db[EXPERIENCES]
    # unique: one Mongo document per MySQL row, so the two databases can't drift into duplicates
    col.create_index([("experience_id", ASCENDING)], unique=True, name="uq_experience_id")
    # the public list filters by topic
    col.create_index([("topics", ASCENDING)], name="idx_topics")

    # Step I: company-brief cache and daily search counter (TTL indexes). Imported here: that module imports this one.
    from backend.services.company_brief import ensure_brief_indexes
    ensure_brief_indexes(db)
