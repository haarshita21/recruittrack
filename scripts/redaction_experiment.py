"""
How much does each redaction layer catch? Prints the table used in docs/FINAL_REPORT_SECTIONS.md.

    python scripts/redaction_experiment.py

All sentences are invented. They were written once, before the first run, and NOT changed afterwards: changing them
(or the name list) to get a better number would make the result worthless. Reads no database, calls no AI service.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.nlp import tagger

# (sentence, the words that must not survive)
NAMED = [
    ("Rahul Sharma took my technical round.", ["Rahul", "Sharma"]),
    ("My interviewer was Sneha Kulkarni from the cloud team.", ["Sneha", "Kulkarni"]),
    ("Then Arjun Reddy asked me about deadlock.", ["Arjun", "Reddy"]),
    ("The HR round was with Mary Thomas.", ["Mary", "Thomas"]),
    ("Mohammed Irfan asked about SQL joins.", ["Mohammed", "Irfan"]),
    ("I spoke to Lakshmi Narayanan for ten minutes.", ["Lakshmi", "Narayanan"]),
    ("Mr. Deshpande asked me to write a linked list.", ["Deshpande"]),
    ("Dr. Fernandes was on the panel.", ["Fernandes"]),
    ("Priya asked about normalization.", ["Priya"]),
    ("Karthik was very friendly.", ["Karthik"]),
    ("My senior Aditya referred me.", ["Aditya"]),
    ("I think Divya and Rohan were the interviewers.", ["Divya", "Rohan"]),
    ("Pooja told me to revise paging.", ["Pooja"]),
    ("the interviewer suresh asked about tcp and udp", ["suresh"]),
    ("i was interviewed by nikhil and meera", ["nikhil", "meera"]),
    ("Zubin asked me about dynamic programming.", ["Zubin"]),
    ("Tenzin from the platform team took the round.", ["Tenzin"]),
    ("Bhargavi asked three questions on joins.", ["Bhargavi"]),
    ("My panel had Ishwar and Chinmay.", ["Ishwar", "Chinmay"]),
    ("Lalremruata took the second technical round.", ["Lalremruata"]),
    ("Thank you Parvathamma for the guidance.", ["Parvathamma"]),
    ("Venkatasubramanian asked about virtual memory.", ["Venkatasubramanian"]),
    ("my interviewer was zoya from payments", ["zoya"]),
    ("chiranjeevi asked me about binary trees", ["chiranjeevi"]),
    ("Deep asked me about threads.", ["Deep"]),
    ("Will asked about the OSI model.", ["Will"]),
    ("June was the recruiter.", ["June"]),
    ("Ask Kavya Hegde if you need notes.", ["Kavya", "Hegde"]),
    ("The manager, Siddharth Menon, discussed my project.", ["Siddharth", "Menon"]),
    ("It was Gurpreet who asked about heaps.", ["Gurpreet"]),
]

# nothing here is personal: every redaction is a mistake
CLEAN = [
    "They asked about SQL joins and normalization.",
    "The online test was on HackerRank with three coding questions.",
    "I explained Dijkstra and Kruskal in the technical round.",
    "Why do you want to join after studying at RVCE?",
    "I used Python and Java for my project.",
    "Explain the difference between TCP and UDP.",
    "The Mettl test had 40 aptitude questions.",
    "The HR round was about strengths and weaknesses.",
    "They asked me to reverse a linked list in C++.",
    "I was asked about paging, deadlock and scheduling.",
    "Explain Huffman coding and the Knuth Morris Pratt algorithm.",
    "We discussed my internship project in React and Node.",
    "I deployed the project with Docker and Kubernetes on AWS.",
    "Explain Spring Boot and Hibernate.",
    "They asked about TensorFlow and the Adam optimizer.",
    "The group discussion was about electric vehicles in India.",
    "Explain Boyce Codd Normal Form with an example.",
    "I had to write a query with GROUP BY and HAVING.",
    "The test was in August and the result came in September.",
    "I was asked about MongoDB and Redis.",
    "Explain the Banker's algorithm.",
    "They asked about Amdahl's law and Moore's law.",
    "The panel asked about Git and Jenkins.",
    "I solved the Tower of Hanoi problem.",
    "The assessment was on AMCAT with a Group Discussion after it.",
    "Explain Bayes theorem and probability.",
    "I was asked about Kotlin for Android.",
    "They gave me the Fibonacci problem and dynamic programming.",
    "The interviewer asked about Agile and Scrum.",
    "I talked about Linux and Ubuntu.",
]

CONTACTS = [
    ("Call me on 98765 43210.", "43210"), ("My number is +91-9876543210.", "3210"), ("98-765-43210 is my number.", "43210"),
    ("Mail sample.person@example.com for notes.", "@"), ("My mail is a.b+c@rvce.example.in today.", "@"),
    ("See https://example.com/notes for notes.", "example.com"), ("See www.example.org for notes.", "example.org"),
    ("See linkedin.com/in/sample-person for notes.", "sample-person"), ("My USN is 1RV21IS999.", "1RV21"),
    ("usn 1rv22cs998 here", "1rv22"),
    ("Ping me, nine eight seven six five four three two one zero.", "nine eight"),
    ("Mail sample dot person at example dot com.", "sample dot"),
]


def spacy_only(text):
    text = tagger._redact_contact_details(text)
    spans = [(e.start_char, e.end_char) for e in tagger._analyse(text).ents
             if e.label_ == "PERSON" and not tagger._is_course_content(e.text)]
    for start, end in reversed(spans):
        text = tagger._redact_span(text, start, end)
    return text


def list_only(text):
    text = tagger._redact_contact_details(text)
    return tagger.outside_markers(text, lambda t: tagger._first_names_rx().sub("[NAME REDACTED]", t))


LAYERS = {"patterns only": tagger._redact_contact_details, "patterns + spaCy": spacy_only,
          "patterns + name list": list_only, "all three (what we use)": tagger.redact_personal_information}


def main():
    words = [(s, w) for s, ws in NAMED for w in ws]
    print(f"{len(words)} name words in {len(NAMED)} sentences; {len(CLEAN)} sentences without personal data\n")
    print(f"{'layer':<26}{'name words removed':<22}{'clean sentences damaged'}")
    for layer, redact in LAYERS.items():
        removed = sum(w not in redact(s) for s, w in words)
        damaged = [s for s in CLEAN if redact(s) != s]
        print(f"{layer:<26}{f'{removed}/{len(words)} = {removed / len(words):.0%}':<22}{len(damaged)}/{len(CLEAN)}")

    left = [(s, w) for s, w in words if w in tagger.redact_personal_information(s)]
    flagged = [w for s, w in left if any(w in f for f in tagger.possible_names(tagger.redact_personal_information(s)))]
    print(f"\nNot removed: {len(left)}; of these, flagged for the moderator: {len(flagged)} {flagged}")
    print("Neither removed nor flagged:", [w for _, w in left if w not in flagged])
    print("Clean sentences damaged:", [tagger.redact_personal_information(s) for s in CLEAN
                                       if tagger.redact_personal_information(s) != s])
    flags = [s for s in CLEAN if tagger.possible_names(tagger.redact_personal_information(s))]
    print(f"Clean sentences with a needless flag: {len(flags)}/{len(CLEAN)}")
    missed = [s for s, part in CONTACTS if part in tagger.redact_personal_information(s)]
    print(f"Contact details removed: {len(CONTACTS) - len(missed)}/{len(CONTACTS)}; missed: {missed}")


if __name__ == "__main__":
    main()
