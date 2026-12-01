"""Generate two clean demonstration Excel (.xlsx) files for RecruitTrack."""
from pathlib import Path
import openpyxl
from openpyxl.styles import Font, PatternFill

OUT_DIR = Path(__file__).resolve().parent.parent / "sample_imports"


def _style_header(ws):
    fill = PatternFill(start_color="6254DC", end_color="6254DC", fill_type="solid")
    font = Font(color="FFFFFF", bold=True)
    for cell in ws[1]:
        cell.fill = fill
        cell.font = font
    for col in ws.columns:
        max_len = max(len(str(c.value or "")) for c in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 48)


def create_demo_batch_1():
    wb = openpyxl.Workbook()

    ws_comp = wb.active
    ws_comp.title = "companies"
    ws_comp.append(["name", "industry", "company_website", "description"])
    ws_comp.append(["Google", "Technology & Internet", "https://careers.google.com", "Global leader in search, AI, and cloud engineering."])
    ws_comp.append(["Microsoft", "Software & Cloud", "https://careers.microsoft.com", "Enterprise cloud, developer tools, and AI platform."])
    ws_comp.append(["Amazon", "E-commerce & Cloud Services", "https://amazon.jobs", "Global AWS cloud architecture and retail engineering."])
    ws_comp.append(["Cisco Systems", "Networking & Cybersecurity", "https://jobs.cisco.com", "Enterprise networking hardware and security systems."])
    ws_comp.append(["Goldman Sachs", "Investment Banking & FinTech", "https://www.goldmansachs.com/careers", "Global financial engineering and quant platforms."])
    _style_header(ws_comp)

    ws_drv = wb.create_sheet("placement_drives")
    ws_drv.append(["company_name", "year", "role", "eligibility_criteria", "campus", "package", "drive_status"])
    ws_drv.append(["Google", 2026, "Software Engineer - University Graduate", "CGPA >= 8.5, CSE/ISE/ECE", "RVCE", 42.0, "COMPLETED"])
    ws_drv.append(["Microsoft", 2026, "Software Development Engineer (SDE-1)", "CGPA >= 8.0, Circuit branches", "RVCE", 44.5, "COMPLETED"])
    ws_drv.append(["Amazon", 2026, "Software Development Engineer", "CGPA >= 7.5, All engineering branches", "RVCE", 38.0, "ONGOING"])
    ws_drv.append(["Cisco Systems", 2025, "Network Software Engineer", "CGPA >= 7.8, CSE/ISE/ECE", "RVCE", 22.0, "COMPLETED"])
    ws_drv.append(["Goldman Sachs", 2025, "Analyst - Engineering Division", "CGPA >= 8.2, Strong DSA & Math", "RVCE", 34.0, "COMPLETED"])
    _style_header(ws_drv)

    ws_oa = wb.create_sheet("assessments")
    ws_oa.append(["company_name", "year", "role", "assessment_type", "duration_minutes", "question_count", "difficulty_level", "platform", "topics"])
    ws_oa.append(["Google", 2026, "Software Engineer - University Graduate", "Online Coding Assessment", 90, 2, "HARD", "Google Internal Platform", "Dynamic Programming, Binary Trees & Graphs, Sliding Window"])
    ws_oa.append(["Microsoft", 2026, "Software Development Engineer (SDE-1)", "Online Coding & Aptitude Test", 90, 3, "MEDIUM", "Mettl", "Arrays & Hash Maps, Breadth First Search, Object-Oriented Design"])
    ws_oa.append(["Amazon", 2026, "Software Development Engineer", "Online Assessment (OA1 + OA2)", 105, 3, "HARD", "HackerRank", "Trie Data Structure, Dynamic Programming, Dijkstra Shortest Path"])
    ws_oa.append(["Cisco Systems", 2025, "Network Software Engineer", "Technical MCQ & Coding", 75, 25, "MEDIUM", "HackerEarth", "Computer Networks Protocols, Bit Manipulation, Sorting & Searching"])
    ws_oa.append(["Goldman Sachs", 2025, "Analyst - Engineering Division", "Math, CS & Coding", 120, 22, "HARD", "HackerRank", "Probability & Combinatorics, Database Management & SQL, Graph Algorithms"])
    _style_header(ws_oa)

    ws_stu = wb.create_sheet("students")
    ws_stu.append(["name", "branch", "graduation_year", "public_profile_url"])
    ws_stu.append(["Sneha Rao", "Information Science and Engineering", 2026, "https://linkedin.com/in/sneha-rvce"])
    ws_stu.append(["Pooja Hegde", "Electronics and Communication Engineering", 2026, "https://linkedin.com/in/pooja-rvce"])
    ws_stu.append(["Karthik N", "Artificial Intelligence and Machine Learning", 2026, "https://linkedin.com/in/karthik-rvce"])
    ws_stu.append(["Rohan Deshmukh", "Information Science and Engineering", 2026, "https://linkedin.com/in/rohan-rvce"])
    ws_stu.append(["Meera Nair", "Electronics and Communication Engineering", 2025, "https://linkedin.com/in/meera-rvce"])
    _style_header(ws_stu)

    ws_app = wb.create_sheet("applications")
    ws_app.append(["student_name", "branch", "graduation_year", "company_name", "year", "role", "application_date", "outcome"])
    ws_app.append(["Sneha Rao", "Information Science and Engineering", 2026, "Microsoft", 2026, "Software Development Engineer (SDE-1)", "2026-08-12", "SELECTED"])
    ws_app.append(["Pooja Hegde", "Electronics and Communication Engineering", 2026, "Google", 2026, "Software Engineer - University Graduate", "2026-08-10", "SELECTED"])
    ws_app.append(["Karthik N", "Artificial Intelligence and Machine Learning", 2026, "Amazon", 2026, "Software Development Engineer", "2026-09-02", "IN_PROGRESS"])
    ws_app.append(["Rohan Deshmukh", "Information Science and Engineering", 2026, "Google", 2026, "Software Engineer - University Graduate", "2026-08-10", "REJECTED"])
    ws_app.append(["Meera Nair", "Electronics and Communication Engineering", 2025, "Cisco Systems", 2025, "Network Software Engineer", "2025-08-15", "SELECTED"])
    _style_header(ws_app)

    ws_exp = wb.create_sheet("student_experiences")
    ws_exp.append(["company_name", "year", "role", "student_name", "branch", "graduation_year", "round_name", "experience_text", "experience_date", "submission_status", "source_type", "verification_status"])
    ws_exp.append(["Google", 2026, "Software Engineer - University Graduate", "Pooja Hegde", "Electronics and Communication Engineering", 2026, "Technical Round 1 & 2", "Deep focus on graph traversals and DP state transitions. Interviewers appreciated clean modular code and edge-case analysis.", "2026-08-16", "APPROVED", "STUDENT", "VERIFIED"])
    ws_exp.append(["Microsoft", 2026, "Software Development Engineer (SDE-1)", "Sneha Rao", "Information Science and Engineering", 2026, "System Design & DSA", "Asked to design autocomplete with Trie and discuss concurrency primitives in detail.", "2026-08-18", "APPROVED", "STUDENT", "VERIFIED"])
    ws_exp.append(["Cisco Systems", 2025, "Network Software Engineer", "Meera Nair", "Electronics and Communication Engineering", 2025, "Networking & Coding Round", "Covered TCP 3-way handshake, subnetting, and sliding window alongside medium array problems.", "2025-08-22", "APPROVED", "INSTITUTIONAL", "VERIFIED"])
    _style_header(ws_exp)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    wb.save(OUT_DIR / "RecruitTrack_Demo_Batch1_MultiSheet.xlsx")


def create_demo_batch_2():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Placement_Report"
    ws.append([
        "Company", "Industry", "Website", "Year", "Role", "Package (LPA)",
        "Eligibility", "Campus", "Status", "Assessment Type", "Duration",
        "Questions", "Difficulty", "Platform", "Topics",
        "Student Name", "Branch", "Grad Year", "Outcome", "Round", "Experience", "Experience Date"
    ])
    ws.append([
        "Atlassian", "Enterprise Software", "https://www.atlassian.com/company/careers", 2026,
        "Associate Software Engineer", 52.0, "CGPA >= 8.5, Strong Problem Solving", "RVCE", "COMPLETED",
        "Coding Challenge", 90, 3, "HARD", "HackerRank", "Stack & Monotonic Queue, Disjoint Set Union, String Hashing",
        "Siddharth Joshi", "Computer Science and Engineering", 2026, "SELECTED",
        "Values & Coding Interview", "Atlassian values round emphasized teamwork and ownership; coding round tested topological sort.", "2026-09-01"
    ])
    ws.append([
        "Adobe", "Digital Media & Creative Software", "https://www.adobe.com/careers", 2026,
        "Software Engineer", 36.0, "CGPA >= 8.3, Web & Algorithms", "RVCE", "UPCOMING",
        "Cognitive & Programming Challenge", 90, 2, "HARD", "HackerRank", "Heaps & Priority Queues, Segment Trees, Dynamic Programming",
        "Divya Murthy", "Information Science and Engineering", 2026, "IN_PROGRESS",
        "OA Preparation Insights", "Practice medium-hard DP and priority queue problems before the test.", "2026-09-12"
    ])
    ws.append([
        "Intel Corporation", "Semiconductors & Embedded Systems", "https://jobs.intel.com", 2025,
        "Embedded Systems Engineer", 19.5, "CGPA >= 7.5, ECE/EEE/CSE", "RVCE", "COMPLETED",
        "C/Embedded & System Programming", 60, 30, "MEDIUM", "Mettl", "Pointer Arithmetic, Microcontrollers & Architecture, Operating Systems",
        "Vikram Rao", "Electronics and Communication Engineering", 2025, "SELECTED",
        "Core Embedded Round", "Detailed questions on volatile keyword, memory-mapped I/O, and interrupts.", "2025-08-30"
    ])
    ws.append([
        "Oracle", "Enterprise Cloud & Database", "https://www.oracle.com/careers", 2024,
        "Applications Developer", 18.0, "CGPA >= 7.0, DBMS & Java", "RVCE", "COMPLETED",
        "SQL & Java Coding Assessment", 75, 15, "EASY", "HackerEarth", "SQL Joins & Aggregations, Normalization, Java OOP",
        "Neha Bhat", "Information Science and Engineering", 2024, "SELECTED",
        "Database Architecture Round", "Asked ACID properties, B-Tree indexing, and complex SQL joins.", "2024-09-25"
    ])
    # Intentional duplicate of Google to demonstrate duplicate skipping
    ws.append([
        "Google", "Technology & Internet", "https://careers.google.com", 2026,
        "Software Engineer - University Graduate", 42.0, "CGPA >= 8.5, CSE/ISE/ECE", "RVCE", "COMPLETED",
        "Online Coding Assessment", 90, 2, "HARD", "Google Internal Platform", "Dynamic Programming",
        "Pooja Hegde", "Electronics and Communication Engineering", 2026, "SELECTED",
        "Technical Round 1 & 2", "Deep focus on graph traversals and DP state transitions. Interviewers appreciated clean modular code and edge-case analysis.", "2026-08-16"
    ])
    _style_header(ws)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    wb.save(OUT_DIR / "RecruitTrack_Demo_Batch2_Combined.xlsx")


if __name__ == "__main__":
    create_demo_batch_1()
    create_demo_batch_2()
    print(f"Created demonstration Excel files in {OUT_DIR}")
