"""Copied from the mid-term report (docs/RecruitTrack_MidTerm_Report.docx): MongoDB documents (3.2) and outputs (4.1, 4.2)."""

MONGO_DOCS = [
    {"experience_id": 1, "input_mode": "text",
     "text": "[NAME REDACTED] asked me to explain normalization and the difference between joins, then gave me a linked list coding question.",
     "topics": ["DBMS", "DSA"], "topic_counts": {"DSA": 1, "DBMS": 2}, "question_types": ["Coding", "Conceptual"]},
    {"experience_id": 2, "input_mode": "audio",
     "text": "The online test had two coding questions on arrays and dynamic programming, followed by quantitative aptitude questions.",
     "topics": ["DSA", "Aptitude"], "topic_counts": {"DSA": 3, "Aptitude": 2}, "question_types": ["Coding", "Aptitude"]},
    {"experience_id": 3, "input_mode": "text",
     "text": "Online test on HackerRank: three coding problems on graphs and dynamic programming in 90 minutes.",
     "topics": ["DSA"], "topic_counts": {"DSA": 3}, "question_types": ["Coding"]},
    {"experience_id": 4, "input_mode": "text",
     "text": "They asked about deadlock and paging, then SQL indexing, and one question on my project architecture.",
     "topics": ["DBMS", "Operating Systems", "Projects"],
     "topic_counts": {"DBMS": 2, "Operating Systems": 2, "Projects": 2}, "question_types": ["Project-based"]},
]

# Rows written exactly as the report prints them: "a | b | c"
EXPECTED = {
    "Q1": ["Microsoft | 2025 | Software Engineer | 45.00 | 8 | completed",
           "Microsoft | 2026 | Software Engineer | 48.00 | 8 | completed"],
    "Q2": ["1 | Online Test | 90 | hard | HackerRank | DSA",
           "2 | Technical Interview | 60 | medium | In-person | DBMS, DSA, Projects",
           "3 | HR Interview | 30 | easy | In-person | HR"],
    "Q3": ["DSA | 6", "Aptitude | 2", "DBMS | 2", "HR | 2", "OOP | 1", "Operating Systems | 1", "Projects | 1"],
    "Q4": ["Goldman Sachs | 2026 | CSE | 1 | 1", "Infosys | 2026 | ECE | 1 | 1", "Infosys | 2026 | ISE | 2 | 1",
           "Microsoft | 2025 | CSE | 1 | 1", "Microsoft | 2026 | CSE | 1 | 0", "Microsoft | 2026 | ISE | 2 | 1"],
    "Q5": ["1 | Microsoft | 2026 | Technical Interview | ISE student, 2026 batch | student | verified",
           "3 | Microsoft | 2026 | Online Test | Placement cell / external | placement_cell | verified"],
    "Q6": ["4 | Bosch", "3 | Goldman Sachs", "2 | Infosys"],
    "Q7": ["2 | Infosys | Online Test | student | unverified | 83",
           "4 | Bosch | Technical Interview | external | unverified | 48"],
    "Q8": ["1 | text | DBMS, DSA", "4 | text | DBMS, Operating Systems, Projects"],
    "Q9": ["DSA | 2", "DBMS | 1"],
    "Q10": ["audio | 1", "text | 3"],
}
