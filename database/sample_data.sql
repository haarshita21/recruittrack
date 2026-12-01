-- RecruitTrack Illustrative Sample Data for RVCE Campus Placement
-- Matches the 10-table schema

USE recruittrack;

-- 1. Companies
INSERT INTO companies (company_id, name, industry, company_website, description) VALUES
(1, 'Google', 'Technology & Internet', 'https://careers.google.com', 'Multinational technology company specializing in search, cloud computing, and AI systems.'),
(2, 'Microsoft', 'Software & Cloud', 'https://careers.microsoft.com', 'Global developer of software products, Azure cloud infrastructure, and enterprise hardware.'),
(3, 'Amazon', 'E-commerce & Cloud Services', 'https://amazon.jobs', 'Global technology company known for AWS cloud architecture, digital streaming, and e-commerce.'),
(4, 'Cisco Systems', 'Networking & Cybersecurity', 'https://jobs.cisco.com', 'Worldwide leader in computer networking hardware, IoT telecommunications, and cybersecurity solutions.'),
(5, 'Goldman Sachs', 'Investment Banking & FinTech', 'https://www.goldmansachs.com/careers', 'Global financial institution developing high-frequency trading platforms and financial software.'),
(6, 'Atlassian', 'Enterprise Software', 'https://www.atlassian.com/company/careers', 'Developer of world-class team collaboration tools including Jira, Confluence, and Bitbucket.'),
(7, 'Morgan Stanley', 'Financial Services & Analytics', 'https://www.morganstanley.com/careers', 'Global financial services firm leveraging distributed data processing and cloud computing.'),
(8, 'Adobe', 'Digital Media & Creative Software', 'https://www.adobe.com/careers', 'Leader in digital media, document solutions, and creative software including Photoshop and Premiere.'),
(9, 'Intel Corporation', 'Semiconductors & Embedded Systems', 'https://jobs.intel.com', 'Pioneer in microprocessor design, silicon photonics, and embedded computing architectures.'),
(10, 'Oracle', 'Enterprise Cloud & Database', 'https://www.oracle.com/careers', 'Major provider of enterprise database technology, ERP applications, and cloud engineered systems.');

-- 2. Students
INSERT INTO students (student_id, name, branch, graduation_year, public_profile_url) VALUES
(1, 'Aditya Sharma', 'Computer Science and Engineering', 2026, 'https://linkedin.com/in/aditya-rvce'),
(2, 'Sneha Rao', 'Information Science and Engineering', 2026, 'https://linkedin.com/in/sneha-rvce'),
(3, 'Rahul Verma', 'Computer Science and Engineering', 2025, 'https://linkedin.com/in/rahul-rvce'),
(4, 'Pooja Hegde', 'Electronics and Communication Engineering', 2026, 'https://linkedin.com/in/pooja-rvce'),
(5, 'Karthik N', 'Artificial Intelligence and Machine Learning', 2026, 'https://linkedin.com/in/karthik-rvce'),
(6, 'Ananya Kulkarni', 'Computer Science and Engineering', 2025, 'https://linkedin.com/in/ananya-rvce'),
(7, 'Rohan Deshmukh', 'Information Science and Engineering', 2026, 'https://linkedin.com/in/rohan-rvce'),
(8, 'Meera Nair', 'Electronics and Communication Engineering', 2025, 'https://linkedin.com/in/meera-rvce'),
(9, 'Siddharth Joshi', 'Computer Science and Engineering', 2026, 'https://linkedin.com/in/siddharth-rvce'),
(10, 'Divya Murthy', 'Information Science and Engineering', 2026, 'https://linkedin.com/in/divya-rvce');

-- 3. App Users
INSERT INTO app_users (user_id, student_id, email, password_hash, role, student_type, account_status) VALUES
(1, NULL, 'admin@recruittrack.rvce.edu.in', '$2b$12$e8p4F9q/K5b94O2qSj38Xe.samplehashforadminplaceholder', 'ADMIN', 'CURRENT', 'ACTIVE'),
(2, 1, 'aditya.cs22@rvce.edu.in', '$2b$12$studenthashplaceholder111111111111111111111111111111111111', 'STUDENT', 'CURRENT', 'ACTIVE'),
(3, 3, 'rahul.cs21@rvce.edu.in', '$2b$12$studenthashplaceholder222222222222222222222222222222222222', 'STUDENT', 'ALUMNI', 'ACTIVE');

-- 4. Placement Drives
INSERT INTO placement_drives (drive_id, company_id, year, role, eligibility_criteria, campus, package, drive_status) VALUES
(1, 1, 2026, 'Software Engineer - University Graduate', 'CGPA >= 8.5, No standing backlogs, B.E CSE/ISE/ECE', 'RVCE', 42.00, 'COMPLETED'),
(2, 2, 2026, 'Software Development Engineer (SDE-1)', 'CGPA >= 8.0, Circuit branches only', 'RVCE', 44.50, 'COMPLETED'),
(3, 3, 2026, 'Software Development Engineer', 'CGPA >= 7.5, All engineering branches eligible', 'RVCE', 38.00, 'ONGOING'),
(4, 4, 2026, 'Network Software Engineer', 'CGPA >= 7.8, CSE, ISE, ECE branches', 'RVCE', 22.00, 'COMPLETED'),
(5, 5, 2026, 'Analyst - Engineering Division', 'CGPA >= 8.2, Strong data structures and math', 'RVCE', 34.00, 'COMPLETED'),
(6, 6, 2026, 'Associate Software Engineer', 'CGPA >= 8.5, Excellent problem solving ability', 'RVCE', 52.00, 'COMPLETED'),
(7, 7, 2025, 'Technology Analyst', 'CGPA >= 8.0, CSE and ISE branches', 'RVCE', 28.50, 'COMPLETED'),
(8, 8, 2026, 'Software Engineer', 'CGPA >= 8.3, Web technologies & Algorithms', 'RVCE', 36.00, 'UPCOMING'),
(9, 9, 2026, 'Embedded Systems Engineer', 'CGPA >= 7.5, ECE, EEE, and CSE branches', 'RVCE', 19.50, 'UPCOMING'),
(10, 10, 2025, 'Applications Developer', 'CGPA >= 7.0, Database systems proficiency', 'RVCE', 18.00, 'COMPLETED');

-- 5. Assessments
INSERT INTO assessments (assessment_id, drive_id, assessment_type, duration_minutes, question_count, difficulty_level, platform) VALUES
(1, 1, 'Online Coding Assessment', 90, 2, 'HARD', 'Google Internal Platform'),
(2, 2, 'Online Coding & Aptitude Test', 90, 3, 'MEDIUM', 'Mettl'),
(3, 3, 'Online Assessment (OA1 + OA2)', 105, 3, 'HARD', 'HackerRank'),
(4, 4, 'Technical MCQ & Coding', 75, 25, 'MEDIUM', 'HackerEarth'),
(5, 5, 'Math, CS Fundamentals & Coding', 120, 22, 'HARD', 'HackerRank'),
(6, 6, 'Coding Challenge', 90, 3, 'HARD', 'HackerRank'),
(7, 7, 'Technical & Quantitative Assessment', 90, 20, 'MEDIUM', 'Amcat'),
(8, 8, 'Cognitive & Programming Challenge', 90, 2, 'HARD', 'HackerRank'),
(9, 9, 'C/Embedded & System Programming', 60, 30, 'MEDIUM', 'Mettl'),
(10, 10, 'SQL & Java Coding Assessment', 75, 15, 'EASY', 'HackerEarth');

-- 6. Assessment Topics (25 topics distributed across assessments)
INSERT INTO assessment_topics (assessment_id, topic_name) VALUES
(1, 'Binary Trees & Graphs'),
(1, 'Dynamic Programming'),
(1, 'Sliding Window & Two Pointers'),
(2, 'Arrays & Hash Maps'),
(2, 'Breadth First Search'),
(2, 'Object-Oriented Design'),
(3, 'Trie Data Structure'),
(3, 'Dynamic Programming on Grids'),
(3, 'Graph Traversal (Dijkstra)'),
(4, 'Computer Networks Protocols'),
(4, 'Bit Manipulation'),
(4, 'Array Sorting & Searching'),
(5, 'Probability & Combinatorics'),
(5, 'Database Management & SQL'),
(5, 'Shortest Path Algorithms'),
(6, 'Stack & Monotonic Queue'),
(6, 'Disjoint Set Union (DSU)'),
(6, 'String Hashing'),
(7, 'Operating Systems Virtual Memory'),
(7, 'Quantitative Aptitude'),
(8, 'Heaps & Priority Queues'),
(8, 'Segment Trees'),
(9, 'Pointer Arithmetic & Memory Management'),
(9, 'Microcontrollers & Architecture'),
(10, 'SQL Joins & Aggregations');

-- 7. Applications
INSERT INTO applications (application_id, student_id, drive_id, application_date, outcome) VALUES
(1, 1, 1, '2026-08-10', 'SELECTED'),
(2, 2, 2, '2026-08-12', 'SELECTED'),
(3, 3, 7, '2025-09-01', 'SELECTED'),
(4, 4, 4, '2026-08-15', 'SELECTED'),
(5, 5, 5, '2026-08-20', 'SELECTED'),
(6, 6, 6, '2026-08-25', 'SELECTED'),
(7, 7, 3, '2026-09-02', 'IN_PROGRESS'),
(8, 8, 4, '2026-08-15', 'REJECTED'),
(9, 9, 1, '2026-08-10', 'REJECTED'),
(10, 10, 10, '2025-09-10', 'SELECTED');

-- 8. Sources
INSERT INTO sources (source_id, source_url, source_type, collection_date, verification_status) VALUES
(1, 'https://placements.rvce.edu.in/reports/2026', 'INSTITUTIONAL', '2026-09-01', 'VERIFIED'),
(2, 'https://careers.google.com/jobs/results', 'OFFICIAL', '2026-08-11', 'VERIFIED'),
(3, 'https://careers.microsoft.com/students', 'OFFICIAL', '2026-08-13', 'VERIFIED'),
(4, 'https://student-review-forum.rvce.internal', 'STUDENT', '2026-09-05', 'VERIFIED'),
(5, 'https://placements.rvce.edu.in/cisco-drive', 'INSTITUTIONAL', '2026-08-18', 'VERIFIED'),
(6, 'https://amazon.jobs/university', 'OFFICIAL', '2026-09-03', 'PENDING'),
(7, 'https://student-experience-portal.rvce.internal/gs', 'STUDENT', '2026-08-24', 'VERIFIED'),
(8, 'https://student-experience-portal.rvce.internal/atlassian', 'STUDENT', '2026-08-29', 'VERIFIED'),
(9, 'https://placements.rvce.edu.in/reports/2025-archive', 'INSTITUTIONAL', '2025-10-15', 'VERIFIED'),
(10, 'https://student-prep-community.rvce.internal', 'STUDENT', '2026-09-10', 'PENDING');

-- 9. Student Experiences
INSERT INTO student_experiences (experience_id, drive_id, student_id, source_id, round_name, experience_text, experience_date, submission_status) VALUES
(1, 1, 1, 4, 'Technical Round 1 & 2', 'Focused intensely on Graph algorithms and LC Hard Dynamic Programming problems. Interviewers looked for modular clean code and discussion of time-space trade-offs.', '2026-08-16', 'APPROVED'),
(2, 2, 2, 4, 'System Design & DSA', 'Questions on Trie-based search autocomplete and distributed caching. Prepare concurrency and OOP concepts thoroughly.', '2026-08-18', 'APPROVED'),
(3, 3, 7, 6, 'Coding Assessment & Debugging', 'HackerRank test had 2 coding problems and a debugging module. String manipulation and tree traversal were tested.', '2026-09-04', 'PENDING'),
(4, 4, 4, 5, 'Network Systems & Coding Round', 'Questions covered TCP handshake, subnetting, and sliding window protocol alongside a medium LeetCode array problem.', '2026-08-22', 'APPROVED'),
(5, 5, 5, 7, 'Math & CS Foundation Round', 'Strong focus on discrete mathematics, probability distributions, and SQL indexing strategies.', '2026-08-27', 'APPROVED'),
(6, 6, 6, 8, 'Values & Deep Coding Interview', 'Atlassian values interview was thorough. Coding question was on topological sorting and event scheduling simulation.', '2026-09-01', 'APPROVED'),
(7, 7, 3, 9, 'Financial Analytics & Java', 'Questions focused on Java multithreading, garbage collection mechanisms, and complex multi-table SQL queries.', '2025-09-20', 'APPROVED'),
(8, 8, 9, 10, 'OA Preparation Tip', 'Review medium to hard DP questions and image/canvas manipulation logic before the test.', '2026-09-12', 'PENDING'),
(9, 9, 8, 4, 'Microcontroller & C Programming', 'Pointer arithmetic, volatile keyword, and memory-mapped I/O were asked in detail during technical round 1.', '2026-08-30', 'APPROVED'),
(10, 10, 10, 9, 'Database Architecture Round', 'Detailed questions on ACID properties, normalization vs denormalization, and B-Tree indexing in MySQL.', '2025-09-25', 'APPROVED');

-- 10. Import Batches
INSERT INTO import_batches (batch_id, file_name, uploaded_by, rows_processed, rows_inserted, rows_skipped, rows_rejected) VALUES
(1, 'rvce_placements_2025_2026_initial.xlsx', 1, 100, 95, 5, 0);

