"""
Step 9a: first-name redaction (name list) and possible-name flagging for moderators.
"""
import pytest

from backend.nlp import tagger
from backend.nlp.tagger import (
    ALGORITHM_NAMES, FIRST_NAMES_FILE, NOT_NAMES, _first_names_rx, possible_names,
    redact_personal_information as redact, redact_round_name, tag_experience,
)


# --- lone first names are redacted ---------------------------------------------

@pytest.mark.parametrize("sentence, name_count", [
    ("Priya asked about SQL joins.", 1),
    ("I talked to Ananya and Karthik after the round.", 2),
    ("Leah asked about HackerRank.", 1),           # Whisper's mishearing of "Priya" in the voice check
    ("priya asked me, then PRIYA again.", 2),      # any capitalisation
    ("Priya's question was on paging.", 1),        # possessive
])
def test_lone_first_names_are_redacted(sentence, name_count):
    out = redact(sentence)
    assert out.count("[NAME REDACTED]") == name_count
    assert not any(n in out.lower() for n in ("priya", "ananya", "karthik", "leah"))


def test_full_name_is_still_one_redaction():
    # spaCy runs first, so the surname doesn't survive as "[NAME REDACTED] Sharma"
    assert redact("Rahul Sharma took my round.") == "[NAME REDACTED] took my round."


# --- things that must NOT be redacted -----------------------------------------

def test_algorithm_and_domain_terms_are_untouched():
    text = "On HackerRank they asked Dijkstra and Kruskal in SQL. Why RVCE? The Mettl and AMCAT tests."
    assert redact(text) == text


def test_names_inside_other_words_are_untouched():
    # whole words only: "anil" inside "vanilla", "amit" inside "Amity", "ravi" inside "gravity"
    text = "We used vanilla JavaScript at Amity, and gravity was a physics question."
    assert redact(text) == text


def test_ambiguous_words_left_out_of_the_list():
    text = "RAM and virtual memory, deep learning, a dev environment, a harsh panel, the Adam optimizer."
    assert redact(text) == text


def test_name_list_never_contains_allowlisted_words():
    names = {n.strip().lower() for n in FIRST_NAMES_FILE.read_text(encoding="utf-8").splitlines()
             if n.strip() and not n.startswith("#")}
    assert len(names) >= 300
    assert not names & ALGORITHM_NAMES
    assert not _first_names_rx().search("Dijkstra Prim Kruskal RVCE HackerRank Mettl AMCAT")


def test_topics_still_detected_after_name_redaction():
    result = tag_experience("Priya asked me about SQL joins and deadlock.")
    assert "Priya" not in result["cleaned_text"]
    assert {"DBMS", "Operating Systems"} <= set(result["topics"])


# --- possible names for the moderator -----------------------------------------

def test_flags_capitalised_names_that_were_not_redacted():
    text = "[NAME REDACTED] took my round. Zubin asked about SQL joins on HackerRank in August. Then Dijkstra."
    assert possible_names(text) == ["Zubin"]


def test_does_not_flag_known_vocabulary_or_companies():
    text = "Ishwar explained OS scheduling. Technical Interview at Microsoft was tough. Why RVCE? Mettl test."
    assert possible_names(text, known_words=["Microsoft"]) == ["Ishwar"]


def test_flags_unknown_name_at_sentence_start():
    # spaCy tags an unknown capitalised word at the start of a sentence as NOUN, not PROPN
    assert possible_names("Zubin from Sample Systems asked me about SQL joins.", ["Sample", "Systems"]) == ["Zubin"]


@pytest.mark.parametrize("clean", [
    "They asked about SQL joins, normalization and deadlock on HackerRank.",
    "Interviewer asked about joins. Overall it was fine.",
    "Questions were on DSA. Projects were discussed in detail.",
    "Resume was discussed. Coding round on HackerRank, then Technical Interview.",
])
def test_nothing_flagged_in_clean_text(clean):
    assert possible_names(clean) == []


# --- stop words, hyphenated words, names that are also ordinary words ----------

@pytest.mark.parametrize("sentence, expected", [
    ("Front-up took interview for me. He asked about SQL.", ["Front-up"]),  # voice test #959: "front" is a stop word
    ("Will asked me about joins.", ["Will"]),                               # spaCy tags it as a verb (AUX)
    ("The panel had Will in it.", ["Will"]),
    ("The panel had Sunny in it.", ["Sunny"]),
])
def test_stop_words_and_hyphenated_words_are_flagged(sentence, expected):
    assert possible_names(sentence) == expected


@pytest.mark.parametrize("clean", [
    "Then they asked joins. Everyone was nice. Someone asked SQL.",
    "First round was easy. Last round was hard. Most were fine. Two rounds.",
    "Front-end and back-end questions. Front-end was easy. Object-oriented design too.",
    "Self-introduction first. Project-based questions. They will call me.",
])
def test_dropping_the_stop_word_rule_adds_no_noise(clean):
    assert possible_names(clean) == []


# --- round names: no spaCy (it mistook "Queue" and "Telephonic Screening" for people) ---

@pytest.mark.parametrize("round_name", [
    "Queue test", "Technical 1", "HR round", "Group Discussion", "Telephonic Screening", "Online Assessment",
    "Managerial Round", "System Design", "Bar Raiser", "Pre-Placement Talk", "Case Study", "Final HR", "OA 2",
])
def test_ordinary_round_names_are_untouched(round_name):
    assert redact_round_name(round_name) == round_name


@pytest.mark.parametrize("round_name, expected", [
    ("Round with Rahul", "Round with [NAME REDACTED]"),
    ("Interview with Mr. Sharma", "Interview with [NAME REDACTED]"),
    ("HR by Dr Fernandes", "HR by [NAME REDACTED]"),
    ("HR by Dr. Asha Fernandes", "HR by [NAME REDACTED]"),
    ("HR call 98765 43210", "HR call [PHONE REDACTED]"),
    ("Mail hr@example.com", "Mail [EMAIL REDACTED]"),
    ("Round of 1RV23IS001", "Round of [USN REDACTED]"),
])
def test_personal_details_in_round_names_are_still_redacted(round_name, expected):
    assert redact_round_name(round_name) == expected


def test_round_name_redaction_does_not_use_spacy(monkeypatch):
    def fail():
        raise AssertionError("spaCy must not run on round names")

    monkeypatch.setattr(tagger, "_get_nlp", fail)
    assert redact_round_name("Queue test") == "Queue test"


# --- markers are never redacted again, in any pass ------------------------------

MARKERS = ["[NAME REDACTED]", "[PHONE REDACTED]", "[EMAIL REDACTED]", "[USN REDACTED]", "[URL REDACTED]"]


class FakeEnt:
    label_ = "PERSON"

    def __init__(self, text, start, end):
        self.text, self.start_char, self.end_char = text[start:end], start, end


def spacy_says_person(monkeypatch, text, *parts):
    """spaCy's guesses vary, so make it call exactly these parts of the text a person."""
    ents = [FakeEnt(text, text.index(p), text.index(p) + len(p)) for p in parts]
    doc = type("Doc", (), {"ents": ents})()
    monkeypatch.setattr(tagger, "_get_nlp", lambda: lambda t: doc)


@pytest.mark.parametrize("marker", MARKERS)
@pytest.mark.parametrize("inside", [slice(None), slice(1, -1), slice(1, 5), slice(-9, None), slice(0, 4)])
def test_spacy_calling_a_marker_or_part_of_it_a_person_changes_nothing(monkeypatch, marker, inside):
    text = f"Then {marker} asked joins."
    spacy_says_person(monkeypatch, text, marker[inside])
    assert redact(text) == text


@pytest.mark.parametrize("text, person, expected", [
    ("[NAME REDACTED] Fernandes asked.", "[NAME REDACTED] Fernandes", "[NAME REDACTED] [NAME REDACTED] asked."),
    ("Iyer [NAME REDACTED] asked.", "Iyer [NAME", "[NAME REDACTED] [NAME REDACTED] asked."),
    ("Ask [PHONE REDACTED], Iyer now.", "REDACTED], Iyer", "Ask [PHONE REDACTED], [NAME REDACTED] now."),
])
def test_only_the_part_outside_the_marker_is_redacted(monkeypatch, text, person, expected):
    spacy_says_person(monkeypatch, text, person)
    assert redact(text) == expected


@pytest.mark.parametrize("redactor", [redact, redact_round_name])
@pytest.mark.parametrize("marker", MARKERS)
def test_repeated_passes_leave_markers_whole(redactor, marker):
    text = f"{marker} and Priya, Mr. {marker}, mail a@b.com or 98765 43210. {marker} Sharma took {marker}."
    for _ in range(3):
        text = redactor(text)
        assert marker in text
        rest = text
        for m in MARKERS:
            rest = rest.replace(m, "")
        assert "REDACTED" not in rest and "[" not in rest and "]" not in rest, text


# --- programming languages: spaCy took "Java" and others for people -------------

LANGUAGES = ["Java", "Python", "Ruby", "Kotlin", "Swift", "Go", "Rust", "Scala", "Perl"]


@pytest.mark.parametrize("sentence", [
    "Explain @Override in {}.", "{} asked questions were easy.", "I used {} for my project.",
    "They asked me about {} and SQL.", "I know {}, Python and Java.", "We discussed {} Programming.", "I like {}.",
])
@pytest.mark.parametrize("language", LANGUAGES)
def test_languages_are_never_redacted(language, sentence):
    text = sentence.format(language)
    assert redact(text) == text


@pytest.mark.parametrize("text", [
    "Core Java and Advanced Java.", "Java Spring Boot questions.", "He asked Java/Python.",
    "Python Java Kotlin were on my resume.", "java and JAVA.",
])
def test_language_phrases_are_never_redacted(text):
    assert redact(text) == text


@pytest.mark.parametrize("language", [x for x in LANGUAGES if x != "Ruby"])
def test_languages_are_not_flagged(language):
    assert possible_names(f"I used {language} for my project.") == []


def test_ruby_is_flagged_because_it_is_also_a_first_name():
    text = "Ruby asked me about SQL joins."
    assert redact(text) == text
    assert possible_names(text) == ["Ruby"]


@pytest.mark.parametrize("name", ["Ruby Rao", "Swift Rao", "Scala Rao", "Java Rao"])
def test_a_language_word_inside_a_full_name_does_not_protect_it(name):
    out = redact(f"My interviewer was {name}.")
    assert "Rao" not in out and "[NAME REDACTED]" in out


def test_other_allowlisted_words_still_protect_only_themselves():
    # Adam (optimizer) and Ford (Bellman-Ford) are allowlisted one by one; together they are a person
    assert "Ford" not in redact("My interviewer was Adam Ford.")


# --- ordinary English words are not flagged; names that are also words still are -------

@pytest.mark.parametrize("text", [
    "Topic: SQL.", "Making The Largest Island", "Number of Paths with Sum", "They asked Number Of Islands and Longest Common Prefix.",
    "Coin Change and Climbing Stairs were the problems.", "The Candidate needs Strong Communication Skills.",
])
def test_common_words_are_not_flagged(text):
    assert [n for n in possible_names(text) if n != "Strong"] == []


@pytest.mark.parametrize("name", ["Zubin", "Ishwar", "Chinmay", "Bhargavi", "Deep", "Will", "Sunny", "Ruby", "Grace", "Hunter"])
def test_names_are_still_flagged(name):
    assert name in possible_names(f"{name} asked me about the Largest Island.")


def test_the_common_words_are_no_names():
    common = tagger._common_words()
    names = {n.strip().lower() for n in FIRST_NAMES_FILE.read_text(encoding="utf-8").splitlines() if n.strip() and not n.startswith("#")}
    also_names = set("""will sunny ruby grace rose mark joy hope faith deep harsh dawn art grant hunter mason carter taylor cooper angel iris ivy
        violet jade melody summer autumn eve star sky king young brown green black white smith cook baker bill rob jack frank gene
        dale glen miles chase ram dev raj guru om mani jay jai lily daisy amber jasmine pearl april june may august rich drew pat""".split())
    assert len(common) > 400 and not common & names
    assert not common & also_names


@pytest.mark.parametrize("question, expected", [
    ("Making The Largest Island", True), ("Number of Paths with Sum", True), ("Longest Common Prefix", True), ("Two Sum II Problem", True),
    ("Zubin asked paging", False), ("Asked by Zubin: explain joins", False), ("Explain joins", False), ("Coin Change", False),
    ("Zubin Wadia", False), ("explain sql joins and keys", False), ("", False),
])
def test_titles(question, expected):
    assert tagger.is_title(question) is expected


def test_data_structure_words_are_not_redacted():
    """Step E2: spaCy took "Graph" and "Trie" for names in Person 1's sample experiences."""
    for text, kept in [("Focused intensely on Graph algorithms and DP problems.", "Graph algorithms"),
                       ("Questions on Trie-based search autocomplete.", "Trie-based search")]:
        assert kept in tag_experience(text)["cleaned_text"]
        assert possible_names(tag_experience(text)["cleaned_text"]) == []
