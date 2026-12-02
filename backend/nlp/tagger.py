import re
import threading
from functools import lru_cache
from pathlib import Path

MAX_LENGTH = 10000
FIRST_NAMES_FILE = Path(__file__).parent / "data" / "first_names.txt"
COMMON_WORDS_FILE = Path(__file__).parent / "data" / "common_words.txt"

TOPIC_KEYWORDS = {
    "DSA": [
        "dsa",
        "data structures",
        "algorithms",
        "array",
        "arrays",
        "binary tree",
        "linked list",
        "graph",
        "graphs",
        "dynamic programming",
        "dp",  # short for dynamic programming (Step H); whole word only, so not inside "udp" or "adp"
        "recursion",
        "sorting",
        "searching",
        "binary search",
        "leetcode",
        "hashmap",
        "heap",
    ],
    "DBMS": [
        "dbms",
        "database",
        "sql",
        "normalization",
        "indexing",
        "transactions",
        "joins",
        "acid properties",
        "acid",
    ],
    "OOP": [
        "oop",
        "oops",
        "object oriented",
        "object-oriented",
        "inheritance",
        "polymorphism",
        "encapsulation",
        "abstraction",
    ],
    "Operating Systems": [
        "operating system",
        "operating systems",
        "os",
        "thread",
        "threads",
        "deadlock",
        "scheduling",
        "paging",
        "virtual memory",
    ],
    "Computer Networks": [
        "computer networks",
        "networking",
        "tcp",
        "udp",
        "osi model",
        "http",
        "dns",
        "ip address",
    ],
    "Projects": [
        "my project",
        "your project",
        "projects",
        "internship",
        "architecture",
        "tech stack",
        "deployment",
    ],
    "Aptitude": [
        "aptitude",
        "probability",
        "permutation",
        "combination",
        "logical reasoning",
        "quantitative",
    ],
    "HR": [
        "hr round",
        "strengths",
        "weaknesses",
        "teamwork",
        "conflict",
        "leadership",
        "career goals",
    ],
}

QUESTION_TYPE_KEYWORDS = {
    "Coding": [
        "code",
        "coding",
        "write a program",
        "write a function",
        "implement",
        "solve this problem",
        "leetcode",
    ],
    "Conceptual": ["explain", "define", "what is", "difference between", "how does"],
    "Project-based": [
        "my project",
        "your project",
        "projects",
        "architecture",
        "tech stack",
        "deployment",
    ],
    "Behavioural": [
        "teamwork",
        "conflict",
        "leadership",
        "strengths",
        "weaknesses",
        "tell me about yourself",
    ],
    "Aptitude": [
        "probability",
        "logical reasoning",
        "permutation",
        "combination",
        "quantitative aptitude",
    ],
}

# names that are course content, not private information
ALGORITHM_NAMES = {
    "dijkstra",
    "kruskal",
    "prim",
    "floyd",
    "warshall",
    "bellman",
    "ford",
    "knuth",
    "morris",
    "pratt",
    "kadane",
    "huffman",
    "turing",
    "codd",
    "adam",  # the Adam optimizer (ML); spaCy tags it PERSON. Trade-off: a person named Adam isn't redacted
    # data structures spaCy tagged PERSON in Person 1's sample data (step E2): "Focused on Graph algorithms",
    # "Trie-based search". Not person names in India; never redacted.
    "graph",
    "trie",
}

# Placement vocabulary. spaCy sometimes labels these as people ("Why did you choose RVCE?" -> PERSON),
# so they are never redacted. Also the extra vocabulary in the Whisper prompt (services/stt.py).
DOMAIN_TERMS = ["RVCE", "HackerRank", "Mettl", "AMCAT", "OA", "HR round"]

# Programming languages: spaCy often takes them for people ("They asked me about Python and SQL" -> PERSON).
# Trade-off: a person called Ruby isn't redacted, so "Ruby" is always flagged to the moderator (_ALWAYS_FLAG).
LANGUAGES = {"java", "python", "ruby", "kotlin", "swift", "go", "rust", "scala", "perl"}

# words that may stand next to a language in what spaCy takes for one name: "Core Java", "Java Spring Boot"
_LANGUAGE_COMPANIONS = {"core", "advanced", "programming", "spring", "boot"}

# never redacted as a name
NOT_NAMES = ALGORITHM_NAMES | LANGUAGES | {t.lower() for t in DOMAIN_TERMS}


def _is_course_content(entity):
    """True for what spaCy calls a PERSON but isn't: an allowlisted word, or only languages and their companions.
    Any other word ("Ruby Rao", "Adam Ford") makes it a name again."""
    entity = entity.strip().lower()
    words = set(re.findall(r"\w+", entity))
    return entity in NOT_NAMES or bool(words & LANGUAGES and words <= LANGUAGES | _LANGUAGE_COMPANIONS)

# capitalised words that are not names, for possible_names(): months, days, interview words
_MONTHS_DAYS = {
    "january", "february", "march", "april", "may", "june", "july", "august", "september",
    "october", "november", "december", "monday", "tuesday", "wednesday", "thursday", "friday",
    "saturday", "sunday",
}
_INTERVIEW_WORDS = {
    "interview", "interviewer", "interviewers", "round", "rounds", "test", "online", "technical",
    "coding", "panel", "manager", "assessment", "placement", "company", "campus", "drive",
    "question", "questions", "answer", "answers", "candidate", "candidates", "offer", "result", "resume", "hr",
    "front-end", "back-end", "frontend", "backend", "self-introduction",
}

# names that are also ordinary words and that spaCy does not tag as nouns ("Will asked" -> AUX):
# always flagged when written with a capital first letter
_ALWAYS_FLAG = {"will", "sunny", "ruby"}

def _compile(table):
    # \b = word boundary: "os" no longer matches inside "cost" or "post".
    # The optional suffix lets "explain" also match "explained" and "join" match "joins".
    return {
        name: [
            re.compile(r"\b" + re.escape(k) + r"(?:s|es|ed|ing)?\b", re.IGNORECASE)
            for k in kws
        ]
        for name, kws in table.items()
    }


_TOPIC_RX = _compile(TOPIC_KEYWORDS)
_QTYPE_RX = _compile(QUESTION_TYPE_KEYWORDS)


@lru_cache(maxsize=1)
def _get_nlp():
    """Load spaCy only when first needed, so a missing model cannot stop the app starting."""
    import spacy

    return spacy.load("en_core_web_sm")


_nlp_lock = threading.Lock()


def _analyse(text):
    """Run spaCy on ONE text at a time. Ten long texts at once needed over 500 MB, which crashes a
    512 MB server. The lock also stops two first requests from loading the model twice."""
    with _nlp_lock:
        return _get_nlp()(text)


# What redaction itself writes. Text can be redacted several times (AI answer, then submit), and a marker
# must never be changed again: no "[[NAME REDACTED] REDACTED]".
MARKER_RX = re.compile(r"\[(?:NAME|PHONE|EMAIL|USN|URL) REDACTED\]")


def outside_markers(text, change):
    """Apply change() only to the parts of the text between markers."""
    out, pos = [], 0
    for m in MARKER_RX.finditer(text):
        out += [change(text[pos:m.start()]), m.group()]
        pos = m.end()
    return "".join(out) + change(text[pos:])


def _redact_span(text, start, end):
    """Replace text[start:end] by a marker, but keep any marker it overlaps, whole."""
    inner = [m for m in MARKER_RX.finditer(text) if m.start() < end and start < m.end()]
    pieces, pos = [], start
    for m in inner:
        pieces.append((pos, m.start()))
        pos = m.end()
    pieces.append((pos, end))
    for a, b in reversed(pieces):  # right to left keeps earlier offsets valid
        if a >= b:
            continue
        piece = text[a:b]
        core = piece.strip(" ,.;:-")  # between a marker and a name: keep the space or comma
        if core:
            a += piece.index(core)
            text = text[:a] + "[NAME REDACTED]" + text[a + len(core):]
    return text


def _redact_contact_details(text):
    return outside_markers(text, _redact_contact_patterns)


def _redact_contact_patterns(text):
    """Emails, URLs, phone numbers and USNs: exact patterns, no guessing."""
    text = re.sub(
        r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", "[EMAIL REDACTED]", text
    )
    text = re.sub(r"https?://\S+|www\.\S+", "[URL REDACTED]", text, flags=re.IGNORECASE)
    # pasted web text: links without https:// ("linkedin.com/in/someone") and Reddit users ("u/someone")
    text = re.sub(r"(?<![\w@.-])(?:[\w-]+\.)+(?:com|in|org|me)/\S+", "[URL REDACTED]", text, flags=re.IGNORECASE)
    text = re.sub(r"(?<![\w/])/?u/[A-Za-z0-9_-]{3,20}(?![\w-])", "[NAME REDACTED]", text)
    # Indian mobile: optional +91 or 0 prefix, then 10 digits starting 6-9, with at most ONE
    # space, hyphen or dot between any two digits. Speech-to-text groups numbers unpredictably
    # ("98-765-43210", "987 654 3210", "98765.43210"), so no fixed grouping is assumed.
    text = re.sub(
        r"(?<!\d)(?:(?:\+91|0)[\s.-]?)?[6-9](?:[\s.-]?\d){9}(?!\d)", "[PHONE REDACTED]", text
    )
    text = re.sub(
        r"\b1RV\d{2}[A-Z]{2}\d{3}\b", "[USN REDACTED]", text, flags=re.IGNORECASE
    )

    return text


# A title plus the one or two capitalised words after it: "Mr. Sharma", "Dr Asha Fernandes"
_TITLED_NAME_RX = re.compile(r"\b(?:Mr|Mrs|Ms|Dr|Prof)\b\.?\s+[A-Z]\w*(?:\s+[A-Z]\w*)?")


def redact_round_name(round_name):
    """
    Round names are short labels, not sentences, and spaCy guesses badly on them: it took "Queue test"
    and "Telephonic Screening" for people. So: exact patterns, titles and the first-name list only.
    Known limit: a lone surname or unlisted name ("Round with Fernandes") is kept; the moderator checks it.
    """
    text = _redact_contact_details(round_name)
    text = outside_markers(text, lambda t: _TITLED_NAME_RX.sub("[NAME REDACTED]", t))
    return outside_markers(text, lambda t: _first_names_rx().sub("[NAME REDACTED]", t))


def redact_personal_information(text):
    text = _redact_contact_details(text)

    # names, step 1: spaCy PERSON entities (catches full names such as "Rahul Sharma" as one piece),
    # except algorithm names (Dijkstra) and domain terms (RVCE, Mettl) it sometimes mislabels
    doc = _analyse(text)
    spans = [
        (e.start_char, e.end_char)
        for e in doc.ents
        if e.label_ == "PERSON" and not _is_course_content(e.text)
    ]
    for start, end in reversed(spans):  # right to left keeps earlier offsets valid
        text = _redact_span(text, start, end)

    # names, step 2: lone first names spaCy missed ("Priya asked me"), from the name list.
    # Runs AFTER spaCy, so "Rahul Sharma" is already one [NAME REDACTED], not "[NAME REDACTED] Sharma".
    return outside_markers(text, lambda t: _first_names_rx().sub("[NAME REDACTED]", t))


@lru_cache(maxsize=1)
def _first_names_rx():
    """One regex for all listed first names: whole words only (\\b), any capitalisation."""
    lines = FIRST_NAMES_FILE.read_text(encoding="utf-8").splitlines()
    names = {n.strip().lower() for n in lines if n.strip() and not n.lstrip().startswith("#")}
    names -= NOT_NAMES  # the allowlist always wins
    # longest first, so a longer name is tried before a shorter one it starts with
    alternatives = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    return re.compile(r"\b(?:" + alternatives + r")\b", re.IGNORECASE)


@lru_cache(maxsize=1)
def _common_words():
    lines = COMMON_WORDS_FILE.read_text(encoding="utf-8").splitlines()
    return {w for line in lines if not line.startswith("#") for w in line.lower().split()} - _ALWAYS_FLAG


def _is_common(word):
    word = word.lower()
    return any(w in _common_words() for w in (word, word.removesuffix("s"), word.removesuffix("es")))


def is_title(question):
    """True for a problem title such as "Number of Paths with Sum": three or more words, all longer ones capitalised.
    In titles every word is capitalised, so capitals say nothing about names. "Zubin asked paging" is not a title."""
    words = re.findall(r"[^\W\d_]+", question)
    return len(words) >= 3 and all(w[0].isupper() for w in words if len(w) > 4) and sum(w[0].isupper() for w in words) >= 2


def possible_names(text, known_words=()):
    """
    Capitalised words in already-redacted text that LOOK like names but weren't redacted
    (e.g. a first name missing from the list). Shown to the moderator to check before approving;
    nothing is changed automatically. A word counts if it is capitalised, spaCy tags it as a noun
    (PROPN, or NOUN: an unknown name at the START of a sentence is tagged NOUN, e.g. "Zubin asked"),
    and it is not known vocabulary or an ordinary English word (data/common_words.txt). spaCy's stop-word list is NOT used: Whisper wrote a misheard name
    as "Front-up", and "front" is a stop word. Hyphenated words are reported whole. Over-flagging is the safe side: an extra flag costs the admin a
    glance, a missed name leaks. known_words: extra words to ignore (e.g. company names).
    spaCy's small model often labels Indian names as ORG, so the entity label is not used here.
    """
    vocabulary = {w for kws in TOPIC_KEYWORDS.values() for k in kws for w in k.split()}
    skip = NOT_NAMES | vocabulary | _MONTHS_DAYS | _INTERVIEW_WORDS | {w.lower() for w in known_words}
    doc = _analyse(text)
    found = []
    for token in doc:
        if not (token.is_alpha and token.text.istitle()):
            continue
        if token.pos_ not in ("PROPN", "NOUN") and token.lower_ not in _ALWAYS_FLAG:
            continue
        word = _with_hyphens(doc, token.i)
        if word in found or (token.lower_ not in _ALWAYS_FLAG and (token.lower_ in skip or word.lower() in skip or _is_common(word))):
            continue
        found.append(word)
    return found


def _with_hyphens(doc, i):
    """spaCy splits "Front-up" into Front / - / up; give back the whole hyphenated word."""
    word = doc[i].text
    while i + 2 < len(doc) and doc[i + 1].text == "-" and not doc[i].whitespace_ and not doc[i + 1].whitespace_:
        word += "-" + doc[i + 2].text
        i += 2
    return word


def _matches(rx_table, text):
    return {
        name: sum(len(rx.findall(text)) for rx in rx_list)
        for name, rx_list in rx_table.items()
    }


def topics_in(text):
    """The topic labels a text mentions (no redaction, stores nothing)."""
    return {t for t, n in _matches(_TOPIC_RX, text).items() if n}


def tag_experience(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Experience text must not be empty.")
    if len(text) > MAX_LENGTH:
        raise ValueError(f"Experience text must be at most {MAX_LENGTH} characters.")

    cleaned_text = redact_personal_information(text)

    topic_counts = {t: n for t, n in _matches(_TOPIC_RX, cleaned_text).items() if n}
    topics = sorted(topic_counts, key=topic_counts.get, reverse=True)
    question_types = [q for q, n in _matches(_QTYPE_RX, cleaned_text).items() if n]

    # no raw entity list returned: it would hand names back to the client
    return {
        "cleaned_text": cleaned_text,
        "topics": topics,
        "topic_counts": topic_counts,
        "question_types": question_types,
    }
