from backend.nlp.tagger import tag_experience

def test_detects_dsa_and_dbms():
    result = tag_experience(
        "I solved a dynamic programming problem and explained SQL joins."
    )
    assert "DSA" in result["topics"]
    assert "DBMS" in result["topics"]


def test_redacts_email():
    result = tag_experience(
        "The interviewer asked about operating systems. "
        "Contact me at student@example.com"
    )
    assert "student@example.com" not in result["cleaned_text"]
    assert "[EMAIL REDACTED]" in result["cleaned_text"]


def test_detects_project_based_questions():
    result = tag_experience(
        "They asked me to explain my project architecture and tech stack."
    )
    assert "Projects" in result["topics"]
    assert "Project-based" in result["question_types"]


def test_rejects_empty_input():
    try:
        tag_experience("")
    except ValueError:
        return

    assert False, "Expected ValueError for empty input"
