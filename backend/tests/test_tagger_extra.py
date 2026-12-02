import pytest
from backend.nlp.tagger import tag_experience


def test_no_false_match_inside_other_words():
    r = tag_experience("The cost of the post was high and I had to decode a barcode.")
    assert r["topics"] == [] and r["question_types"] == []


def test_inflected_forms_match():
    r = tag_experience("I solved a dynamic programming problem and explained SQL joins.")
    assert "Conceptual" in r["question_types"]


def test_names_redacted_but_algorithm_names_kept():
    r = tag_experience("My name is Asha Rao. Mr. Sharma asked about Dijkstra.")
    t = r["cleaned_text"]
    assert "Asha" not in t and "Sharma" not in t and "Dijkstra" in t


def test_no_raw_entities_in_result():
    # exact key set: any extra key (e.g. a list of detected names) makes this fail
    result = tag_experience("Asha Rao asked about SQL.")
    assert set(result) == {"cleaned_text", "topics", "topic_counts", "question_types"}


def test_phone_and_usn_redacted():
    t = tag_experience("Call 9876543210, USN 1RV23IS001, about SQL.")["cleaned_text"]
    assert "9876543210" not in t and "1RV23IS001" not in t


def test_phone_with_country_code_and_space_redacted():
    t = tag_experience("Call me on +91 98765 43210 about SQL.")["cleaned_text"]
    assert "98765" not in t and "43210" not in t
    assert "[PHONE REDACTED]" in t


@pytest.mark.parametrize("spoken", [
    "98-765-43210",       # how Whisper wrote it in the Step 9 voice check
    "987 654 3210",
    "98765.43210",
    "9876 543 210",
    "+91-98765-43210",
    "098765 43210",       # leading 0 trunk prefix
])
def test_phone_in_any_grouping_is_redacted(spoken):
    t = tag_experience(f"My number is {spoken}, call me about SQL.")["cleaned_text"]
    assert "[PHONE REDACTED]" in t
    assert not any(ch.isdigit() for ch in t)


def test_other_numbers_are_not_mistaken_for_phones():
    t = tag_experience(
        "Order 1234567890 on 2025-08-19, 3 rounds, CGPA 8.5, 45 LPA, MySQL 8.0.16, about SQL."
    )["cleaned_text"]
    assert "[PHONE REDACTED]" not in t


def test_empty_and_too_long_rejected():
    with pytest.raises(ValueError):
        tag_experience("   ")
    with pytest.raises(ValueError):
        tag_experience("a" * 10001)


def test_exactly_max_length_accepted():
    # boundary: the limit is "at most 10,000", so 10,000 itself must pass
    result = tag_experience("a" * 10000)
    assert len(result["cleaned_text"]) == 10000


@pytest.mark.parametrize("text", ["They asked a DP question on coins.", "I solved it with dp.",
                                  "A dynamic programming problem.", "Dynamic Programming was the last round."])
def test_dp_and_dynamic_programming_tag_dsa(text):
    """Step H: the click-through found that "DP" (short for dynamic programming) was not tagged."""
    assert "DSA" in tag_experience(text)["topics"]


def test_dp_only_as_a_whole_word():
    assert tag_experience("We spoke about UDP and the ADP payroll system.")["topics"] == ["Computer Networks"]
