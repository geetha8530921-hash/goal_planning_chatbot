
import streamlit as st
import sqlite3
import hashlib
import secrets
import json
import plotly.express as px
from datetime import datetime

# =========================================================
# CONFIGURATION
# =========================================================

st.set_page_config(
    page_title="GoalPath AI",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded"
)

DB_NAME = "goalpath.db"


# =========================================================
# DATABASE
# =========================================================

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialize_database():
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            goal TEXT NOT NULL,
            category TEXT,
            duration INTEGER,
            tasks TEXT,
            created_at TEXT,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            role TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    conn.commit()
    conn.close()


initialize_database()


# =========================================================
# AUTHENTICATION
# =========================================================

def hash_password(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt.encode(),
        200000
    ).hex()


def register_user(username, email, password):
    salt = secrets.token_hex(16)
    password_hash = hash_password(password, salt)

    conn = get_db()

    try:
        conn.execute("""
            INSERT INTO users
            (username, email, password_hash, salt, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (
            username.strip(),
            email.strip().lower(),
            password_hash,
            salt,
            datetime.now().isoformat()
        ))

        conn.commit()
        return True, "Account created successfully."

    except sqlite3.IntegrityError:
        return False, "Username or email already exists."

    finally:
        conn.close()


def authenticate_user(login, password):
    conn = get_db()

    user = conn.execute("""
        SELECT id, username, password_hash, salt
        FROM users
        WHERE username = ? OR email = ?
    """, (
        login.strip(),
        login.strip().lower()
    )).fetchone()

    conn.close()

    if not user:
        return None

    entered_hash = hash_password(password, user[3])

    if secrets.compare_digest(entered_hash, user[2]):
        return {
            "id": user[0],
            "username": user[1]
        }

    return None


# =========================================================
# DATA STORAGE
# =========================================================

def save_message(user_id, role, message):
    conn = get_db()

    conn.execute("""
        INSERT INTO conversations
        (user_id, role, message, created_at)
        VALUES (?, ?, ?, ?)
    """, (
        user_id,
        role,
        message,
        datetime.now().isoformat()
    ))

    conn.commit()
    conn.close()


def get_messages(user_id):
    conn = get_db()

    rows = conn.execute("""
        SELECT role, message, created_at
        FROM conversations
        WHERE user_id = ?
        ORDER BY id
    """, (user_id,)).fetchall()

    conn.close()
    return rows


def save_plan(user_id, goal, category, duration, tasks):
    conn = get_db()

    cur = conn.cursor()

    cur.execute("""
        INSERT INTO plans
        (user_id, goal, category, duration, tasks, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        user_id,
        goal,
        category,
        duration,
        json.dumps(tasks),
        datetime.now().isoformat()
    ))

    plan_id = cur.lastrowid

    conn.commit()
    conn.close()

    return plan_id


def get_plans(user_id):
    conn = get_db()

    rows = conn.execute("""
        SELECT id, goal, category, duration, tasks, created_at
        FROM plans
        WHERE user_id = ?
        ORDER BY id DESC
    """, (user_id,)).fetchall()

    conn.close()
    return rows


def get_plan(user_id, plan_id):
    conn = get_db()

    row = conn.execute("""
        SELECT id, goal, category, duration, tasks, created_at
        FROM plans
        WHERE id = ? AND user_id = ?
    """, (plan_id, user_id)).fetchone()

    conn.close()
    return row


def update_plan(user_id, plan_id, tasks):
    conn = get_db()

    conn.execute("""
        UPDATE plans
        SET tasks = ?
        WHERE id = ? AND user_id = ?
    """, (
        json.dumps(tasks),
        plan_id,
        user_id
    ))

    conn.commit()
    conn.close()


# =========================================================
# GOAL CLASSIFICATION
# =========================================================

CATEGORY_KEYWORDS = {
    "Education": [
        "study", "learn", "exam", "course", "python",
        "programming", "degree", "language", "skill",
        "certification", "college", "university",
        "mathematics", "science", "biology", "chemistry",
        "physics", "engineering", "neet", "jee", "vtu",
        "machine learning", "artificial intelligence"
    ],

    "Fitness": [
        "fitness", "weight", "gym", "exercise",
        "muscle", "running", "workout", "health",
        "bodybuilding", "fat loss", "diet", "marathon"
    ],

    "Career": [
        "job", "career", "interview", "resume",
        "placement", "promotion", "employment",
        "portfolio", "freelance", "professional"
    ],

    "Business": [
        "business", "startup", "company", "sales",
        "customers", "revenue", "marketing",
        "entrepreneur", "product", "agency", "client"
    ],

    "Personal Development": [
        "habit", "discipline", "confidence",
        "productivity", "routine", "reading",
        "communication", "public speaking",
        "time management"
    ]
}


TRACK_KEYWORDS = {
    "Python Programming": [
        "python", "learn coding", "learn programming"
    ],

    "Web Development": [
        "web development", "website", "html", "css",
        "javascript", "frontend", "backend"
    ],

    "Artificial Intelligence": [
        "artificial intelligence", "machine learning",
        "deep learning", "ai engineer", "data science"
    ],

    "Competitive Examination": [
        "neet", "jee", "competitive exam",
        "entrance exam", "exam preparation",
        "competitive examination"
    ],

    "Weight Management": [
        "lose weight", "weight loss", "fat loss",
        "lose fat", "reduce weight"
    ],

    "Muscle Building": [
        "build muscle", "muscle gain", "bodybuilding",
        "strength training", "gain muscle"
    ],

    "Business Launch": [
        "start a business", "startup",
        "launch a business", "start an agency",
        "start company"
    ],

    "Business Growth": [
        "grow my business", "increase sales",
        "get customers", "more clients", "revenue"
    ],

    "Job Preparation": [
        "get a job", "find a job", "job preparation",
        "placement", "interview preparation"
    ],

    "Language Learning": [
        "learn english", "learn spanish",
        "learn french", "learn german",
        "learn arabic", "learn japanese",
        "learn a language"
    ]
}


def identify_category(goal):
    text = goal.lower()

    for category, keywords in CATEGORY_KEYWORDS.items():
        if any(word in text for word in keywords):
            return category

    return "General"


def identify_track(goal, category):
    text = goal.lower()

    for track, keywords in TRACK_KEYWORDS.items():
        if any(word in text for word in keywords):
            return track

    if category == "Education":
        return "General Education"

    if category == "Career":
        return "Career Development"

    if category == "Business":
        return "Business Launch"

    return category


# =========================================================
# SUBJECT-SPECIFIC CURRICULUM
#
# Format:
# Stage, Title, Objective, Steps, Deliverable
# =========================================================

CURRICULA = {

    "Python Programming": [

        ("Programming Foundations", "Understand Python",
         "Learn what Python is, where it is used and how programs execute.",
         ["Install Python and configure an editor.",
          "Run your first Python program.",
          "Understand source code and program output."],
         "A working Python installation and a program displaying your name."),

        ("Programming Foundations", "Variables and Data Types",
         "Understand how Python stores and represents information.",
         ["Study integers, floats, strings and booleans.",
          "Create variables for different types of information.",
          "Use type() to inspect values."],
         "A program using at least five different data types."),

        ("Programming Foundations", "Input and Output",
         "Build programs that accept information from users.",
         ["Use input() to collect information.",
          "Convert input into numerical values.",
          "Display results using formatted strings."],
         "An interactive personal information program."),

        ("Programming Foundations", "Operators",
         "Understand arithmetic, comparison and logical operations.",
         ["Practise arithmetic operators.",
          "Use comparison operators.",
          "Combine conditions using and, or and not."],
         "A calculator supporting at least four operations."),

        ("Programming Foundations", "Conditional Statements",
         "Control program execution using decision-making logic.",
         ["Study if, elif and else.",
          "Build a grading system.",
          "Create a positive, negative and zero checker."],
         "A working grade calculator."),

        ("Programming Foundations", "Loops",
         "Repeat operations using for and while loops.",
         ["Study for and while.",
          "Practise range().",
          "Understand break and continue.",
          "Build multiplication tables."],
         "A multiplication table and number guessing program."),

        ("Programming Foundations", "Functions",
         "Organise reusable code into functions.",
         ["Define functions using def.",
          "Understand parameters and return values.",
          "Create reusable calculation functions."],
         "A program containing four reusable functions."),

        ("Core Python", "Lists and Tuples",
         "Organise information using Python collections.",
         ["Create and modify lists.",
          "Practise indexing and slicing.",
          "Understand tuples."],
         "A student marks management program."),

        ("Core Python", "Dictionaries and Sets",
         "Work with key-value data and unique collections.",
         ["Create dictionaries.",
          "Add, update and delete records.",
          "Practise set operations."],
         "A contact management program using dictionaries."),

        ("Core Python", "String Processing",
         "Manipulate and analyse textual information.",
         ["Practise string methods.",
          "Use slicing and formatting.",
          "Count words and characters."],
         "A text analyser."),

        ("Core Python", "File Handling",
         "Save and retrieve information from files.",
         ["Read text files.",
          "Write and append information.",
          "Use with open() safely."],
         "A notes application that stores information in a file."),

        ("Core Python", "Error Handling",
         "Make programs more reliable and handle unexpected inputs.",
         ["Understand common exceptions.",
          "Use try and except.",
          "Validate user input."],
         "An input program that handles incorrect values."),

        ("Core Python", "Modules and Libraries",
         "Understand how existing Python functionality can be reused.",
         ["Import built-in modules.",
          "Explore math and random.",
          "Create a custom module."],
         "A modular program using imported libraries."),

        ("Practical Development", "Object Oriented Programming",
         "Understand classes, objects and reusable structures.",
         ["Create a class.",
          "Define attributes and methods.",
          "Create multiple objects.",
          "Understand constructors."],
         "A student or employee management application."),

        ("Practical Development", "JSON and CSV",
         "Work with structured external data.",
         ["Read JSON data.",
          "Write JSON files.",
          "Understand CSV data.",
          "Convert between Python objects and JSON."],
         "A program that stores records in JSON format."),

        ("Practical Development", "Problem Solving",
         "Develop logical thinking through programming challenges.",
         ["Solve beginner coding problems.",
          "Trace program execution.",
          "Debug incorrect solutions.",
          "Improve inefficient code."],
         "Five independently solved programming problems."),

        ("Practical Development", "Mini Project",
         "Combine Python concepts into a practical application.",
         ["Choose a real problem.",
          "Plan the application functions.",
          "Implement the application.",
          "Test normal and incorrect inputs."],
         "A completed command-line application."),

        ("Final Assessment", "Code Review",
         "Improve code quality and organisation.",
         ["Review variable names.",
          "Remove repeated logic.",
          "Add useful comments.",
          "Test edge cases."],
         "A cleaned and documented project."),

        ("Final Assessment", "Final Python Project",
         "Demonstrate your programming knowledge independently.",
         ["Define a project problem.",
          "Plan application features.",
          "Build the application.",
          "Test and document the result."],
         "A completed Python project with source code and documentation.")
    ],

    "Web Development": [

        ("Web Foundations", "Understand the Web",
         "Understand how websites communicate with servers.",
         ["Study browsers and servers.",
          "Understand HTTP requests and responses.",
          "Explore browser developer tools."],
         "An explanation of how a browser loads a website."),

        ("Web Foundations", "HTML Structure",
         "Create the structure of a webpage.",
         ["Create an HTML document.",
          "Use headings and paragraphs.",
          "Add images and hyperlinks.",
          "Use semantic HTML."],
         "A personal profile webpage."),

        ("Web Foundations", "Forms and Tables",
         "Create structured information and user input forms.",
         ["Create form labels and inputs.",
          "Add buttons and validation attributes.",
          "Create HTML tables."],
         "A registration form and data table."),

        ("Web Foundations", "CSS Foundations",
         "Style webpages using CSS.",
         ["Learn selectors and properties.",
          "Apply typography and colours.",
          "Understand margin and padding.",
          "Use borders and backgrounds."],
         "A professionally styled profile webpage."),

        ("Web Foundations", "Flexbox and Grid",
         "Build structured layouts using modern CSS.",
         ["Practise Flexbox.",
          "Study CSS Grid.",
          "Create navigation and content sections."],
         "A responsive two-column webpage."),

        ("Web Foundations", "Responsive Design",
         "Make websites work across screen sizes.",
         ["Understand media queries.",
          "Use flexible widths.",
          "Test mobile and desktop layouts."],
         "A webpage working on mobile and desktop."),

        ("Interactive Development", "JavaScript Basics",
         "Learn the programming fundamentals used in browsers.",
         ["Declare variables.",
          "Study data types and operators.",
          "Use console.log()."],
         "A JavaScript calculator."),

        ("Interactive Development", "JavaScript Conditions",
         "Control program behaviour using logic.",
         ["Practise if and else.",
          "Use comparison operators.",
          "Build decision-based programs."],
         "An interactive eligibility checker."),

        ("Interactive Development", "JavaScript Functions",
         "Organise reusable browser logic.",
         ["Create functions.",
          "Use parameters and return values.",
          "Handle button clicks."],
         "A webpage with functional interactive buttons."),

        ("Interactive Development", "DOM Manipulation",
         "Change webpage content dynamically.",
         ["Select HTML elements.",
          "Change text and styles.",
          "Create and remove elements."],
         "A dynamic task list application."),

        ("Interactive Development", "Form Validation",
         "Validate information entered by website visitors.",
         ["Read form values.",
          "Check required fields.",
          "Display error messages."],
         "A validated registration form."),

        ("Interactive Development", "Frontend Project",
         "Combine HTML, CSS and JavaScript.",
         ["Organise project files.",
          "Connect stylesheets and scripts.",
          "Implement interactive features.",
          "Test the complete interface."],
         "A complete interactive frontend application."),

        ("Professional Development", "Git and GitHub",
         "Understand version control and project publishing.",
         ["Create a repository.",
          "Commit code changes.",
          "Push the project.",
          "Write a README."],
         "A published GitHub project."),

        ("Professional Development", "Backend Fundamentals",
         "Understand server-side application architecture.",
         ["Study client-server communication.",
          "Understand APIs.",
          "Explore backend routing.",
          "Understand database integration."],
         "A diagram explaining a frontend-to-backend request."),

        ("Professional Development", "Portfolio Website",
         "Build and publish a complete website independently.",
         ["Plan website pages.",
          "Implement navigation and design.",
          "Add responsive behaviour.",
          "Test and publish the website."],
         "A published portfolio website.")
    ],

    "Artificial Intelligence": [

        ("AI Foundations", "Introduction to Artificial Intelligence",
         "Understand AI and its real-world applications.",
         ["Define artificial intelligence.",
          "Compare AI, machine learning and deep learning.",
          "Identify practical AI applications."],
         "A comparison chart explaining AI, ML and deep learning."),

        ("AI Foundations", "Python for AI",
         "Learn Python concepts used in AI development.",
         ["Practise variables and functions.",
          "Work with lists and dictionaries.",
          "Explore numerical data.",
          "Understand the purpose of NumPy."],
         "A Python script that processes a small dataset."),

        ("AI Foundations", "Mathematics for AI",
         "Understand the mathematical foundations of machine learning.",
         ["Review averages and variance.",
          "Understand basic probability.",
          "Study vectors and matrices.",
          "Work through simple numerical examples."],
         "A set of worked statistical and mathematical examples."),

        ("AI Foundations", "Data Preparation",
         "Understand how datasets are prepared for machine learning.",
         ["Identify numerical and categorical features.",
          "Find missing values.",
          "Understand training and testing data.",
          "Explore data cleaning."],
         "A cleaned dataset with a description of its columns."),

        ("Machine Learning", "Supervised Learning",
         "Understand learning from labelled examples.",
         ["Study classification.",
          "Study regression.",
          "Identify features and target labels.",
          "Explore real-world examples."],
         "A comparison of three supervised learning problems."),

        ("Machine Learning", "Regression",
         "Understand how machine learning predicts numerical values.",
         ["Study linear regression.",
          "Understand input features.",
          "Learn prediction errors.",
          "Work through a basic example."],
         "A basic regression experiment."),

        ("Machine Learning", "Classification",
         "Understand how models assign categories to information.",
         ["Study classification problems.",
          "Understand labels and features.",
          "Explore training data.",
          "Review model predictions."],
         "A small classification experiment."),

        ("Machine Learning", "Unsupervised Learning",
         "Explore how algorithms identify patterns in unlabelled data.",
         ["Understand clustering.",
          "Study K-means conceptually.",
          "Explore grouping applications."],
         "A demonstration of grouping similar records."),

        ("Machine Learning", "Model Evaluation",
         "Understand how machine learning performance is measured.",
         ["Study accuracy.",
          "Understand precision and recall.",
          "Explore confusion matrices.",
          "Understand overfitting."],
         "A model evaluation report."),

        ("Applied AI", "Neural Networks",
         "Understand the basic structure of artificial neural networks.",
         ["Study artificial neurons.",
          "Understand network layers.",
          "Explore weights and activation functions.",
          "Understand forward propagation."],
         "A labelled neural network diagram."),

        ("Applied AI", "Natural Language Processing",
         "Understand how computers process human language.",
         ["Study tokenisation.",
          "Understand stop words.",
          "Explore text cleaning.",
          "Understand text classification."],
         "A small text processing program."),

        ("Applied AI", "AI Application Design",
         "Plan a practical AI application.",
         ["Identify a real problem.",
          "Define the application input.",
          "Define the expected output.",
          "Select an appropriate algorithm."],
         "An AI application proposal."),

        ("Applied AI", "Practical AI Project",
         "Build an application demonstrating AI concepts.",
         ["Prepare sample data.",
          "Implement a suitable algorithm.",
          "Test the output.",
          "Document limitations."],
         "A working AI demonstration."),

        ("Final Assessment", "AI Concept Revision",
         "Consolidate your understanding of AI concepts.",
         ["Revise AI terminology.",
          "Compare machine learning methods.",
          "Explain model evaluation.",
          "Review neural network fundamentals."],
         "An AI revision document."),

        ("Final Assessment", "Final AI Project",
         "Demonstrate your knowledge through an independent application.",
         ["Define the problem.",
          "Explain the selected approach.",
          "Demonstrate the application.",
          "Prepare documentation and presentation."],
         "A completed AI project and presentation.")
    ],

    "Competitive Examination": [

        ("Preparation", "Syllabus Analysis",
         "Understand the complete examination syllabus.",
         ["Obtain the official syllabus.",
          "List all subjects.",
          "Divide subjects into individual topics.",
          "Understand the examination pattern and marking scheme."],
         "A complete syllabus checklist."),

        ("Preparation", "Diagnostic Assessment",
         "Measure your current preparation level.",
         ["Attempt a short diagnostic test.",
          "Record correct and incorrect answers.",
          "Identify weak subjects.",
          "Calculate your baseline score."],
         "A baseline score and list of weak subjects."),

        ("Preparation", "Study Schedule",
         "Distribute topics across the available preparation time.",
         ["Rank topics by importance.",
          "Estimate study time.",
          "Allocate daily study sessions.",
          "Reserve revision and practice time."],
         "A topic-wise study timetable."),

        ("Concept Mastery", "Core Topic Study",
         "Study a high-priority topic from the syllabus.",
         ["Read the prescribed material.",
          "Create concise notes.",
          "Identify key concepts.",
          "Explain the topic without looking at the textbook."],
         "Completed topic notes."),

        ("Concept Mastery", "Topic Practice",
         "Strengthen understanding through examination-style questions.",
         ["Solve practice questions.",
          "Check answers.",
          "Record incorrect answers.",
          "Understand why each mistake occurred."],
         "A completed question set and error log."),

        ("Concept Mastery", "Weak Area Improvement",
         "Improve a topic identified as difficult.",
         ["Review the underlying concept.",
          "Study worked examples.",
          "Solve progressively harder questions.",
          "Compare your new results."],
         "An improved practice test result."),

        ("Concept Mastery", "Active Recall",
         "Improve retention through memory-based revision.",
         ["Close your study material.",
          "Write important concepts from memory.",
          "Check omissions.",
          "Repeat difficult concepts."],
         "A corrected recall sheet."),

        ("Practice", "Timed Practice",
         "Improve speed and accuracy.",
         ["Choose a timed question set.",
          "Complete it without interruptions.",
          "Record time per question.",
          "Review accuracy."],
         "A timed practice score and time analysis."),

        ("Practice", "Previous Question Papers",
         "Understand real examination question patterns.",
         ["Attempt a previous question paper.",
          "Classify questions by topic.",
          "Identify recurring concepts.",
          "Record difficult questions."],
         "A completed previous paper with topic analysis."),

        ("Practice", "Error Analysis",
         "Turn incorrect answers into targeted learning.",
         ["Classify mistakes.",
          "Revisit relevant concepts.",
          "Solve similar questions.",
          "Record corrected methods."],
         "A detailed error log."),

        ("Practice", "Mock Examination",
         "Simulate the actual examination environment.",
         ["Follow the time limit.",
          "Avoid notes and external help.",
          "Calculate your score.",
          "Review incorrect answers."],
         "A full mock examination result."),

        ("Final Revision", "Final Revision Cycle",
         "Revise high-priority concepts systematically.",
         ["Review short notes.",
          "Recall important formulas.",
          "Revisit difficult questions.",
          "Test your memory."],
         "A completed revision checklist."),

        ("Final Revision", "Final Mock Test",
         "Evaluate readiness before the examination.",
         ["Attempt a complete mock paper.",
          "Compare results with earlier tests.",
          "Identify final weak areas.",
          "Record your readiness."],
         "A final mock test result."),

        ("Final Revision", "Examination Readiness",
         "Prepare for the examination with a practical final checklist.",
         ["Review the syllabus.",
          "Organise examination materials.",
          "Plan the final revision schedule.",
          "Maintain appropriate rest."],
         "A final examination preparation checklist.")
    ],

    "Weight Management": [

        ("Baseline", "Establish Your Starting Point",
         "Understand your current activity and eating habits.",
         ["Record current weight if appropriate.",
          "Record waist measurements if comfortable.",
          "Review current eating habits.",
          "Record your current activity level."],
         "A baseline progress record."),

        ("Nutrition", "Understand Energy Balance",
         "Learn the fundamentals of sustainable weight management.",
         ["Understand energy intake.",
          "Understand energy expenditure.",
          "Learn why gradual changes are more sustainable.",
          "Avoid extreme dieting practices."],
         "A personal explanation of your intended habit changes."),

        ("Nutrition", "Food Awareness",
         "Understand your current food choices.",
         ["Record meals for a day.",
          "Identify protein sources.",
          "Identify fibre-rich foods.",
          "Notice frequent sugary drinks or snacks."],
         "A food record and two realistic improvements."),

        ("Nutrition", "Build a Balanced Meal Routine",
         "Create a practical eating structure.",
         ["Plan regular meals.",
          "Include a suitable protein source.",
          "Include vegetables or fruit.",
          "Plan satisfying portions."],
         "A practical meal outline."),

        ("Nutrition", "Improve Meal Quality",
         "Improve the nutritional quality of regular meals.",
         ["Include protein-rich foods.",
          "Choose fibre-rich foods.",
          "Review food variety.",
          "Reduce frequent sugary drinks if applicable."],
         "A revised daily meal outline."),

        ("Activity", "Walking and Daily Movement",
         "Build a consistent movement habit.",
         ["Choose a comfortable walking target.",
          "Break up long periods of sitting.",
          "Record daily activity.",
          "Adjust activity gradually."],
         "A daily activity log."),

        ("Activity", "Strength and Fitness",
         "Understand resistance exercise and physical activity.",
         ["Learn basic movement patterns.",
          "Choose appropriate exercises.",
          "Practise safe technique.",
          "Record your exercise session."],
         "A beginner-friendly exercise outline."),

        ("Recovery", "Hydration and Sleep",
         "Improve recovery habits.",
         ["Maintain regular hydration.",
          "Set a consistent sleep schedule.",
          "Identify habits that disrupt sleep.",
          "Review daily recovery."],
         "A hydration and sleep routine."),

        ("Consistency", "Track Your Habits",
         "Evaluate consistency instead of focusing on one day's result.",
         ["Review meal records.",
          "Review activity records.",
          "Identify the biggest obstacle.",
          "Choose one improvement."],
         "A weekly habit review."),

        ("Consistency", "Review Progress",
         "Evaluate trends over time.",
         ["Compare measurements when useful.",
          "Review energy and exercise performance.",
          "Avoid overreacting to daily weight fluctuations.",
          "Record observations."],
         "A progress summary."),

        ("Consistency", "Improve Your Routine",
         "Make a manageable adjustment to your routine.",
         ["Identify the biggest obstacle.",
          "Change one manageable habit.",
          "Observe whether it is sustainable.",
          "Record the result."],
         "One documented routine improvement."),

        ("Sustainability", "Plan for Difficult Days",
         "Prepare strategies for maintaining consistency.",
         ["Identify common disruptions.",
          "Prepare simple meal alternatives.",
          "Plan shorter activity sessions.",
          "Create a backup routine."],
         "A written backup routine."),

        ("Sustainability", "Long-Term Maintenance",
         "Build habits that continue beyond the initial plan.",
         ["Identify effective habits.",
          "Set realistic ongoing targets.",
          "Review your progress.",
          "Create a monthly evaluation routine."],
         "A long-term maintenance plan.")
    ],

    "Muscle Building": [

        ("Training Foundations", "Training Baseline",
         "Understand your current training experience.",
         ["Record training experience.",
          "Identify available equipment.",
          "Review exercise technique.",
          "Identify relevant physical limitations."],
         "A personal training baseline."),

        ("Training Foundations", "Movement Patterns",
         "Learn the major strength training movement patterns.",
         ["Study pushing movements.",
          "Study pulling movements.",
          "Study squatting movements.",
          "Understand hip hinge movements."],
         "A list of exercises for each movement pattern."),

        ("Training Foundations", "Training Structure",
         "Understand sets, repetitions and progressive overload.",
         ["Learn how sets and repetitions work.",
          "Understand rest periods.",
          "Learn to record training loads.",
          "Understand gradual progression."],
         "A training log template."),

        ("Nutrition", "Nutrition Foundations",
         "Understand nutrition principles that support muscle growth.",
         ["Include protein-rich foods.",
          "Plan regular meals.",
          "Understand overall energy intake.",
          "Review food quality."],
         "A practical daily meal outline."),

        ("Training", "Upper Body Training",
         "Practise appropriate upper body exercises.",
         ["Choose suitable pushing movements.",
          "Choose suitable pulling movements.",
          "Record working sets.",
          "Review exercise technique."],
         "A recorded upper body session."),

        ("Training", "Lower Body Training",
         "Practise appropriate lower body exercises.",
         ["Learn squat movement patterns.",
          "Learn hip hinge patterns.",
          "Choose appropriate loads.",
          "Use controlled technique."],
         "A recorded lower body session."),

        ("Training", "Progressive Overload",
         "Understand how training difficulty can increase gradually.",
         ["Review training records.",
          "Identify an appropriate progression.",
          "Maintain good technique.",
          "Record the change."],
         "A documented progression decision."),

        ("Recovery", "Recovery and Rest",
         "Understand the importance of recovery.",
         ["Review sleep quality.",
          "Allow muscles to recover.",
          "Recognise persistent pain.",
          "Adjust training when excessively fatigued."],
         "A recovery routine."),

        ("Consistency", "Training Consistency",
         "Evaluate whether your training schedule is sustainable.",
         ["Review completed sessions.",
          "Identify missed sessions.",
          "Understand reasons for missed sessions.",
          "Adjust the schedule."],
         "A revised weekly training schedule."),

        ("Consistency", "Nutrition Review",
         "Evaluate food quality and consistency.",
         ["Review protein sources.",
          "Check meal consistency.",
          "Identify practical improvements.",
          "Update your meal outline."],
         "An updated nutrition outline."),

        ("Consistency", "Technique Review",
         "Improve movement quality and exercise safety.",
         ["Review exercise technique.",
          "Use lighter loads when necessary.",
          "Record technique improvements.",
          "Identify movements requiring more practice."],
         "A technique checklist."),

        ("Development", "Progress Review",
         "Evaluate training performance over time.",
         ["Compare training logs.",
          "Review strength trends.",
          "Consider recovery.",
          "Set realistic new targets."],
         "A progress summary."),

        ("Development", "Next Training Cycle",
         "Prepare the next stage of training.",
         ["Identify strengths and weak areas.",
          "Adjust exercise selection.",
          "Set measurable performance targets.",
          "Prepare a new training schedule."],
         "An updated training plan.")
    ],

    "Business Launch": [

        ("Market Research", "Define the Problem",
         "Identify the specific problem your proposed business will solve.",
         ["Describe your target customer.",
          "Identify their main problem.",
          "Understand how they currently solve it.",
          "Explain why an alternative may be valuable."],
         "A one-paragraph problem statement."),

        ("Market Research", "Identify Customers",
         "Define a specific target market.",
         ["Identify customer types.",
          "Record their needs.",
          "Understand buying behaviour.",
          "Separate primary and secondary customer groups."],
         "A target customer profile."),

        ("Market Research", "Competitor Research",
         "Study existing alternatives in the market.",
         ["Find at least five competitors.",
          "Compare their offers.",
          "Compare pricing.",
          "Identify gaps in their services."],
         "A competitor comparison table."),

        ("Market Research", "Validate Demand",
         "Find evidence that customers want your solution.",
         ["Speak with potential customers.",
          "Ask about current problems.",
          "Record repeated complaints.",
          "Identify buying interest."],
         "Feedback from at least five potential customers."),

        ("Offer Development", "Define Your Offer",
         "Create a clear product or service proposition.",
         ["Define the main deliverable.",
          "Explain the customer benefit.",
          "Identify what is included.",
          "Define what is excluded."],
         "A written offer description."),

        ("Offer Development", "Pricing Research",
         "Develop a realistic pricing approach.",
         ["Research competitor prices.",
          "Estimate delivery costs.",
          "Calculate basic margins.",
          "Consider customer value."],
         "A proposed price and cost calculation."),

        ("Offer Development", "Build a Minimum Viable Offer",
         "Prepare the simplest version that can be sold and delivered.",
         ["Choose essential features.",
          "Remove unnecessary complexity.",
          "Prepare a demonstration.",
          "Test the delivery process."],
         "A demonstrable first version of your offer."),

        ("Offer Development", "Customer Feedback",
         "Improve your offer using real feedback.",
         ["Show your offer to potential customers.",
          "Record objections.",
          "Identify unclear details.",
          "Revise the offer."],
         "A feedback summary and revised offer."),

        ("Marketing", "Business Positioning",
         "Explain why customers should choose your business.",
         ["Define your target customer.",
          "Identify your differentiator.",
          "Explain the customer benefit.",
          "Write a positioning statement."],
         "A concise positioning statement."),

        ("Marketing", "Marketing Assets",
         "Prepare materials that explain your offer.",
         ["Create a landing page or website.",
          "Write a service description.",
          "Explain the value proposition.",
          "Add a clear enquiry process."],
         "A functional marketing page."),

        ("Marketing", "Lead Generation",
         "Create a repeatable method of finding potential customers.",
         ["Choose an acquisition channel.",
          "Define ideal prospect criteria.",
          "Build an initial prospect list.",
          "Organise contact information."],
         "A list of at least 20 relevant prospects."),

        ("Sales", "Sales Outreach",
         "Begin structured customer conversations.",
         ["Prepare a short outreach message.",
          "Contact relevant prospects.",
          "Record replies.",
          "Track objections and follow-ups."],
         "An outreach tracker with contact outcomes."),

        ("Operations", "Delivery Process",
         "Create a repeatable customer delivery workflow.",
         ["List delivery steps.",
          "Estimate time and costs.",
          "Define quality checks.",
          "Prepare a delivery checklist."],
         "A documented delivery workflow."),

        ("Operations", "Financial Planning",
         "Understand the basic financial requirements.",
         ["List startup expenses.",
          "Estimate recurring costs.",
          "Estimate possible revenue.",
          "Calculate the break-even point."],
         "A simple monthly financial projection."),

        ("Growth", "Business Performance Review",
         "Evaluate business development results.",
         ["Record enquiries.",
          "Track sales.",
          "Review revenue and costs.",
          "Identify improvement opportunities."],
         "A 30-day business improvement plan.")
    ],

    "Business Growth": [

        ("Diagnosis", "Establish Baseline Metrics",
         "Understand the current business position.",
         ["Record monthly revenue.",
          "Record customer numbers.",
          "Calculate average order value where possible.",
          "Identify recurring costs."],
         "A baseline business metrics sheet."),

        ("Diagnosis", "Customer Analysis",
         "Understand who currently buys from the business.",
         ["Identify customer segments.",
          "Review repeat purchases.",
          "Identify the most valuable customer group.",
          "Understand common customer needs."],
         "A customer segment summary."),

        ("Diagnosis", "Offer Review",
         "Evaluate whether the current offer solves an important problem.",
         ["Review deliverables.",
          "Identify customer objections.",
          "Compare alternatives.",
          "Identify improvements."],
         "A list of offer improvements."),

        ("Diagnosis", "Sales Process Review",
         "Identify where potential customers are lost.",
         ["Map the enquiry-to-purchase process.",
          "Review response time.",
          "Review follow-up practices.",
          "Identify conversion bottlenecks."],
         "A documented sales process."),

        ("Acquisition", "Choose an Acquisition Channel",
         "Select a suitable channel for reaching target customers.",
         ["Compare relevant marketing channels.",
          "Estimate cost and effort.",
          "Identify target customers.",
          "Choose one channel to test."],
         "A channel selection and test plan."),

        ("Acquisition", "Improve Marketing Messaging",
         "Communicate the business value more clearly.",
         ["Define the customer problem.",
          "Explain the solution.",
          "Identify the main benefit.",
          "Write a clear call to action."],
         "A revised marketing message."),

        ("Acquisition", "Build a Prospect List",
         "Create a focused list of potential customers.",
         ["Define prospect criteria.",
          "Find relevant prospects.",
          "Record contact information.",
          "Check business relevance."],
         "A list of at least 20 qualified prospects."),

        ("Acquisition", "Run an Outreach Test",
         "Measure whether your message generates interest.",
         ["Contact a small group of prospects.",
          "Record replies.",
          "Track positive responses.",
          "Compare response patterns."],
         "An outreach performance report."),

        ("Conversion", "Improve Enquiry Handling",
         "Make it easier for prospects to become customers.",
         ["Review response time.",
          "Prepare answers to common questions.",
          "Create a clear next step.",
          "Improve the enquiry process."],
         "An improved enquiry handling process."),

        ("Conversion", "Create a Follow-Up System",
         "Build a consistent follow-up process.",
         ["Define follow-up timing.",
          "Prepare useful messages.",
          "Track pending conversations.",
          "Review follow-up results."],
         "A follow-up schedule."),

        ("Retention", "Improve Customer Experience",
         "Improve the experience of existing customers.",
         ["Collect customer feedback.",
          "Identify recurring issues.",
          "Prioritise an improvement.",
          "Implement the change."],
         "A customer experience improvement plan."),

        ("Retention", "Customer Retention Strategy",
         "Encourage satisfied customers to return or refer others.",
         ["Identify repeat purchase opportunities.",
          "Create a feedback process.",
          "Develop a referral approach.",
          "Track returning customers."],
         "A customer retention plan."),

        ("Performance", "Review Conversion Rates",
         "Measure how well enquiries become customers.",
         ["Count enquiries.",
          "Count successful sales.",
          "Calculate conversion rate.",
          "Identify weak points."],
         "A conversion report."),

        ("Performance", "Review Profitability",
         "Understand which activities produce the strongest returns.",
         ["Record revenue and costs.",
          "Compare margins.",
          "Identify unnecessary expenses.",
          "Review profitability."],
         "A basic profitability report."),

        ("Growth", "Create a Growth Plan",
         "Set the next business growth priorities.",
         ["Review measured results.",
          "Select the strongest improvement opportunity.",
          "Set measurable targets.",
          "Prepare a monthly action schedule."],
         "A measurable 30-day growth plan.")
    ],

    "Job Preparation": [

        ("Career Targeting", "Define Target Roles",
         "Identify jobs matching your interests and qualifications.",
         ["Choose target job titles.",
          "Review required qualifications.",
          "Identify preferred industries.",
          "Select realistic target positions."],
         "A list of three target roles."),

        ("Career Targeting", "Job Market Research",
         "Understand employer requirements.",
         ["Review at least ten job descriptions.",
          "Record common technical skills.",
          "Record communication requirements.",
          "Identify frequently requested qualifications."],
         "A skill requirement comparison."),

        ("Career Targeting", "Skills Gap Analysis",
         "Compare your abilities with job requirements.",
         ["List existing skills.",
          "Identify missing skills.",
          "Rank gaps by importance.",
          "Choose the first skill to improve."],
         "A prioritised skill development checklist."),

        ("Professional Profile", "Resume Development",
         "Create a clear and relevant resume.",
         ["Organise education and experience.",
          "Highlight relevant skills.",
          "Include projects.",
          "Use accurate measurable achievements."],
         "A tailored resume draft."),

        ("Professional Profile", "Professional Profile",
         "Improve your professional online presence.",
         ["Update your headline.",
          "Write a concise summary.",
          "Add projects.",
          "Include relevant skills."],
         "An updated professional profile."),

        ("Professional Profile", "Portfolio Development",
         "Demonstrate your practical abilities.",
         ["Choose relevant projects.",
          "Explain the problem.",
          "Describe your solution.",
          "Include evidence of your contribution."],
         "At least one documented portfolio project."),

        ("Interview Preparation", "Technical Preparation",
         "Strengthen role-specific technical knowledge.",
         ["Select common technical topics.",
          "Study key concepts.",
          "Practise technical questions.",
          "Explain solutions in your own words."],
         "A role-specific technical revision sheet."),

        ("Interview Preparation", "Common Interview Questions",
         "Prepare structured answers to common interview questions.",
         ["Prepare your introduction.",
          "Use real examples from your experience.",
          "Explain challenges and results.",
          "Practise behavioural questions."],
         "Written answers to ten common interview questions."),

        ("Interview Preparation", "Mock Interview",
         "Practise responding under interview conditions.",
         ["Answer questions aloud.",
          "Record your responses.",
          "Review clarity.",
          "Identify areas for improvement."],
         "A mock interview review."),

        ("Applications", "Job Applications",
         "Begin a focused job application process.",
         ["Identify suitable openings.",
          "Tailor your resume.",
          "Submit relevant applications.",
          "Track application status."],
         "An application tracker."),

        ("Improvement", "Analyse Feedback",
         "Use employer responses to improve your approach.",
         ["Review interview feedback if available.",
          "Identify recurring gaps.",
          "Prioritise improvements.",
          "Update your preparation."],
         "A documented improvement list."),

        ("Improvement", "Application Review",
         "Evaluate application quality and response rates.",
         ["Count submitted applications.",
          "Record responses.",
          "Identify successful approaches.",
          "Set the next application target."],
         "An application performance summary.")
    ],

    "Language Learning": [

        ("Foundations", "Starting Level Assessment",
         "Identify what you can currently understand and communicate.",
         ["Test basic vocabulary.",
          "Read a short passage.",
          "Attempt a simple introduction.",
          "Record areas of difficulty."],
         "A starting-level assessment."),

        ("Foundations", "Essential Vocabulary",
         "Learn common words used in everyday communication.",
         ["Learn words for people and places.",
          "Study common verbs.",
          "Create flashcards.",
          "Review words without looking."],
         "At least 20 vocabulary items."),

        ("Foundations", "Basic Grammar",
         "Understand basic sentence structure.",
         ["Study word order.",
          "Practise pronouns.",
          "Construct simple statements.",
          "Practise questions."],
         "Ten correctly constructed sentences."),

        ("Foundations", "Pronunciation",
         "Improve recognition and production of common sounds.",
         ["Listen to native pronunciation.",
          "Repeat short phrases.",
          "Record yourself.",
          "Compare your pronunciation."],
         "A recording of practice sentences."),

        ("Communication", "Everyday Conversations",
         "Practise common real-world conversations.",
         ["Practise greetings.",
          "Ask simple questions.",
          "Answer common questions.",
          "Practise introductions."],
         "A short self-introduction and dialogue."),

        ("Communication", "Listening Practice",
         "Improve understanding of spoken language.",
         ["Listen to beginner-level audio.",
          "Identify familiar words.",
          "Write key phrases.",
          "Summarise the main idea."],
         "A listening summary."),

        ("Communication", "Reading Practice",
         "Improve comprehension of written language.",
         ["Read a short passage.",
          "Identify unfamiliar words.",
          "Understand the main idea.",
          "Summarise the passage."],
         "A short written passage summary."),

        ("Communication", "Writing Practice",
         "Build confidence expressing ideas in writing.",
         ["Write simple sentences.",
          "Practise punctuation.",
          "Write a short paragraph.",
          "Review grammatical mistakes."],
         "A paragraph in the target language."),

        ("Fluency", "Expand Vocabulary",
         "Learn vocabulary relevant to your interests.",
         ["Choose a topic.",
          "Learn useful words.",
          "Use each word in a sentence.",
          "Review previous vocabulary."],
         "At least 20 topic-specific words."),

        ("Fluency", "Grammar Practice",
         "Improve accuracy using common grammatical structures.",
         ["Review a grammar topic.",
          "Complete practice exercises.",
          "Correct incorrect sentences.",
          "Write original examples."],
         "A completed grammar exercise set."),

        ("Fluency", "Speaking Practice",
         "Develop longer spoken responses.",
         ["Choose a familiar topic.",
          "Speak for one minute.",
          "Record yourself.",
          "Identify pauses and mistakes."],
         "A one-minute spoken response."),

        ("Assessment", "Conversation Simulation",
         "Practise a realistic everyday conversation.",
         ["Choose a practical scenario.",
          "Prepare useful phrases.",
          "Complete a spoken dialogue.",
          "Review your performance."],
         "A conversation recording or transcript."),

        ("Assessment", "Final Language Review",
         "Measure improvement and identify the next learning level.",
         ["Repeat your initial assessment.",
          "Compare your results.",
          "Identify remaining weaknesses.",
          "Plan your next learning stage."],
         "A language progress report.")
    ],

    "General Education": [

        ("Learning Foundations", "Define Learning Outcomes",
         "Break the subject into specific concepts and skills.",
         ["List the main topics.",
          "Identify what you must understand.",
          "Identify what you must demonstrate."],
         "A topic-wise learning checklist."),

        ("Learning Foundations", "Core Concepts",
         "Study an important concept in your subject.",
         ["Read a reliable textbook or course resource.",
          "Write key definitions.",
          "Explain the concept in your own words."],
         "A set of notes and a self-explanation."),

        ("Learning Foundations", "Worked Examples",
         "Understand how a concept is applied.",
         ["Study solved examples.",
          "Identify each solution step.",
          "Attempt similar examples independently."],
         "Three independently completed examples."),

        ("Learning Foundations", "Active Recall",
         "Test understanding without relying on notes.",
         ["Close your study material.",
          "Write important concepts from memory.",
          "Check omissions.",
          "Correct mistakes."],
         "A corrected recall sheet."),

        ("Knowledge Development", "Next Core Topic",
         "Study the next important topic in the syllabus.",
         ["Read relevant material.",
          "Identify key principles.",
          "Create concise notes.",
          "Review important definitions."],
         "Completed topic notes."),

        ("Knowledge Development", "Practical Exercises",
         "Apply the topic through questions or exercises.",
         ["Solve relevant problems.",
          "Check answers.",
          "Record mistakes.",
          "Repeat difficult questions."],
         "A completed exercise set."),

        ("Knowledge Development", "Connect Concepts",
         "Understand how different topics relate to each other.",
         ["Review earlier concepts.",
          "Identify similarities and differences.",
          "Create a concept map.",
          "Explain the connections."],
         "A subject concept map."),

        ("Application", "Advanced Topic",
         "Study a more challenging concept.",
         ["Review prerequisites.",
          "Study the advanced concept.",
          "Work through examples.",
          "Write a summary."],
         "An advanced topic summary."),

        ("Application", "Problem Solving",
         "Use your knowledge to solve unfamiliar questions.",
         ["Attempt questions without solutions.",
          "Explain your approach.",
          "Check final answers.",
          "Review incorrect methods."],
         "Five completed application questions."),

        ("Application", "Practical Assignment",
         "Complete an activity demonstrating subject knowledge.",
         ["Choose a practical task.",
          "Complete the required steps.",
          "Document the result.",
          "Review the quality of your work."],
         "A completed subject-related assignment."),

        ("Assessment", "Topic Assessment",
         "Measure your understanding of the material covered.",
         ["Attempt a quiz or test.",
          "Calculate your score.",
          "Review incorrect answers.",
          "Identify weak topics."],
         "A test result and improvement list."),

        ("Assessment", "Cumulative Revision",
         "Connect and revise previously studied material.",
         ["Review completed topics.",
          "Use active recall.",
          "Solve mixed questions.",
          "Review difficult concepts."],
         "A completed cumulative revision sheet."),

        ("Assessment", "Final Evaluation",
         "Review progress and identify the next learning objective.",
         ["Compare current ability with initial objectives.",
          "List mastered topics.",
          "Identify remaining gaps.",
          "Set the next learning target."],
         "A final learning progress report.")
    ],

    "Career Development": [

        ("Career Planning", "Define Career Objective",
         "Identify the professional outcome you want to achieve.",
         ["Choose a target role.",
          "Identify required qualifications.",
          "Review relevant industries.",
          "Define success criteria."],
         "A clear career objective."),

        ("Career Planning", "Industry Research",
         "Understand the requirements of your chosen industry.",
         ["Review job descriptions.",
          "Identify common skills.",
          "Research career progression.",
          "Identify relevant certifications."],
         "An industry requirement report."),

        ("Skill Development", "Skill Gap Analysis",
         "Identify the abilities you need to improve.",
         ["List current skills.",
          "Compare role requirements.",
          "Rank missing skills.",
          "Choose a priority."],
         "A prioritised skills checklist."),

        ("Skill Development", "Practical Skill Development",
         "Practise an important professional skill.",
         ["Choose a priority skill.",
          "Find a reliable learning resource.",
          "Complete practical exercises.",
          "Evaluate your progress."],
         "A completed practical skill exercise."),

        ("Professional Profile", "Professional Portfolio",
         "Build evidence of your professional ability.",
         ["Choose relevant work.",
          "Document your contribution.",
          "Explain the results.",
          "Organise your portfolio."],
         "A documented professional portfolio."),

        ("Professional Profile", "Professional Communication",
         "Improve communication in professional situations.",
         ["Practise introductions.",
          "Explain your work clearly.",
          "Practise written communication.",
          "Review your performance."],
         "A professional introduction and communication sample."),

        ("Progress", "Career Progress Review",
         "Evaluate progress against your professional objective.",
         ["Review completed learning.",
          "Assess practical skills.",
          "Identify remaining gaps.",
          "Set the next target."],
         "A career progress report.")
    ],

    "Personal Development": [

        ("Self Assessment", "Define the Behaviour",
         "Turn your goal into an observable behaviour.",
         ["Describe the behaviour.",
          "Identify when it currently occurs.",
          "Define what success looks like.",
          "Choose a way to measure it."],
         "A measurable behaviour definition."),

        ("Self Assessment", "Identify Triggers",
         "Understand what affects your current behaviour.",
         ["Record situations that trigger the behaviour.",
          "Identify environmental distractions.",
          "Notice recurring patterns.",
          "Record obstacles."],
         "A trigger and obstacle list."),

        ("Habit Development", "Set a Small Target",
         "Choose a realistic action that can be repeated.",
         ["Select one small daily action.",
          "Define when it happens.",
          "Choose where it happens.",
          "Track completion."],
         "A simple habit commitment."),

        ("Habit Development", "Design Your Environment",
         "Make the desired behaviour easier to perform.",
         ["Prepare required materials.",
          "Remove one distraction.",
          "Create a reminder.",
          "Prepare a consistent routine."],
         "A prepared environment."),

        ("Habit Development", "Consistency Practice",
         "Practise the selected behaviour consistently.",
         ["Use the same daily trigger.",
          "Complete the planned action.",
          "Record completion.",
          "Note any difficulty."],
         "A daily practice record."),

        ("Improvement", "Obstacle Management",
         "Develop a response to common interruptions.",
         ["Identify common obstacles.",
          "Create an alternative action.",
          "Test the alternative.",
          "Review the result."],
         "A written obstacle response plan."),

        ("Improvement", "Feedback and Reflection",
         "Evaluate your progress and identify improvements.",
         ["Review your habit log.",
          "Ask for useful feedback.",
          "Identify successful conditions.",
          "Make one practical adjustment."],
         "A reflection and improvement report."),

        ("Long-Term Development", "Final Self Evaluation",
         "Assess whether your original objective is being achieved.",
         ["Review your success criteria.",
          "Compare current and starting behaviour.",
          "Record evidence of improvement.",
          "Set the next objective."],
         "A self-evaluation report.")
    ]
}


# =========================================================
# PLANNING ENGINE
# =========================================================

def generate_plan(goal, duration, hours, level):

    category = identify_category(goal)
    track = identify_track(goal, category)

    curriculum = CURRICULA.get(
        track,
        CURRICULA["General Education"]
        if category == "Education"
        else CURRICULA.get(track, CURRICULA["Personal Development"])
        if category == "Personal Development"
        else CURRICULA.get(track, CURRICULA["General Education"])
        if category == "General"
        else CURRICULA.get(track, [])
    )

    if not curriculum:
        curriculum = CURRICULA["General Education"]

    activities = list(curriculum)
    total_activities = len(activities)

    result = []

    for day in range(1, duration + 1):

        # Spread the curriculum across the requested duration.
        activity_index = min(
            ((day - 1) * total_activities) // duration,
            total_activities - 1
        )

        stage, title, objective, steps, deliverable = activities[
            activity_index
        ]

        daily_steps = list(steps)

        if level == "Beginner":
            daily_steps.insert(
                0,
                "Review the basic concepts required for this activity before attempting the practical work."
            )

        elif level == "Advanced":
            daily_steps.append(
                "Complete an additional challenging exercise and evaluate the efficiency of your solution."
            )

        if day % 7 == 0 and day != duration:
            daily_steps.append(
                "Review your previous work, identify weak areas and update your progress record."
            )

        estimated_hours = round(hours * 0.75, 1)

        if level == "Beginner":
            estimated_hours = round(hours * 0.65, 1)

        elif level == "Advanced":
            estimated_hours = round(hours, 1)

        estimated_hours = max(0.5, estimated_hours)

        if duration < total_activities:
            objective += (
                " Prioritise the most important concepts and "
                "complete the essential deliverable within your available time."
            )

        if day == duration:

            stage = "Final Assessment"
            title = "Final Goal Evaluation"

            objective = (
                f"Evaluate your progress towards the goal: {goal}. "
                "Compare your results with your original success criteria, "
                "identify achievements and document remaining gaps."
            )

            daily_steps = [
                "Review all completed activities.",
                "Compare your current position with the original goal.",
                "Record measurable achievements.",
                "Identify incomplete objectives.",
                "Prepare the next steps for continued improvement."
            ]

            deliverable = (
                "A final progress report containing achievements, "
                "remaining gaps and recommended next steps."
            )

        elif day % 7 == 0:

            stage = "Weekly Assessment"
            title = f"Week {day // 7} Progress Review"

        result.append({
            "day": day,
            "stage": stage,
            "title": title,
            "task": objective,
            "steps": daily_steps,
            "deliverable": deliverable,
            "hours": estimated_hours,
            "completed": False
        })

    return track, result


# =========================================================
# SESSION STATE
# =========================================================

if "user" not in st.session_state:
    st.session_state.user = None

if "active_plan" not in st.session_state:
    st.session_state.active_plan = None

if "active_plan_id" not in st.session_state:
    st.session_state.active_plan_id = None

if "active_goal" not in st.session_state:
    st.session_state.active_goal = ""


# =========================================================
# DESIGN
# =========================================================

st.markdown("""
<style>

.stApp {
    background-color: #f4f6fb;
}

[data-testid="stSidebar"] {
    background-color: #101c35;
}

[data-testid="stSidebar"] * {
    color: white !important;
}

h1, h2, h3 {
    color: #152442;
}

.hero {
    background: linear-gradient(120deg, #152b50, #2854a0);
    padding: 30px;
    border-radius: 16px;
    color: white;
    margin-bottom: 25px;
}

.hero h1 {
    color: white;
    font-size: 34px;
}

.hero p {
    color: #dbeafe;
}

div[data-testid="stMetric"] {
    background: white;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
    padding: 17px;
}

.stButton button {
    border-radius: 9px;
    font-weight: 600;
}

</style>
""", unsafe_allow_html=True)


# =========================================================
# AUTHENTICATION SCREEN
# =========================================================

def authentication_screen():

    st.markdown("""
    <div class="hero">
        <h1>GoalPath AI</h1>
        <p>Intelligent Goal Planning and Progress Management System</p>
    </div>
    """, unsafe_allow_html=True)

    left, right = st.columns([1.1, 1])

    with left:

        st.markdown("## Turn your ambitions into action.")

        st.write(
            "Create structured plans, organise milestones, "
            "monitor progress and maintain your personal "
            "goal history in one place."
        )

        st.markdown("""
        - Personalised action plans
        - Structured milestones
        - Daily practical activities
        - Measurable outcomes
        - Progress monitoring
        - Saved conversations
        - Individual accounts
        """)

    with right:

        tab1, tab2 = st.tabs(["Login", "Create Account"])

        with tab1:

            st.subheader("Welcome back")

            login = st.text_input(
                "Username or email",
                key="login_username"
            )

            password = st.text_input(
                "Password",
                type="password",
                key="login_password"
            )

            if st.button("Login", use_container_width=True):

                user = authenticate_user(login, password)

                if user:
                    st.session_state.user = user
                    st.rerun()

                else:
                    st.error("Incorrect username/email or password.")

        with tab2:

            st.subheader("Create your account")

            username = st.text_input(
                "Choose username",
                key="register_username"
            )

            email = st.text_input(
                "Email address",
                key="register_email"
            )

            new_password = st.text_input(
                "Create password",
                type="password",
                key="register_password"
            )

            confirm_password = st.text_input(
                "Confirm password",
                type="password",
                key="confirm_password"
            )

            if st.button("Register", use_container_width=True):

                if not username or not email or not new_password:
                    st.error("Please complete all fields.")

                elif len(new_password) < 8:
                    st.error("Password must contain at least 8 characters.")

                elif "@" not in email or "." not in email:
                    st.error("Enter a valid email address.")

                elif new_password != confirm_password:
                    st.error("Passwords do not match.")

                else:

                    success, message = register_user(
                        username,
                        email,
                        new_password
                    )

                    if success:
                        st.success(message)
                    else:
                        st.error(message)


# =========================================================
# PLAN DISPLAY
# =========================================================

def display_plan(tasks, plan_id, user_id):

    if not tasks:
        return

    st.divider()
    st.subheader("Your Daily Action Plan")

    total = len(tasks)

    completed = sum(
        1 for task in tasks if task["completed"]
    )

    progress = completed / total if total else 0

    st.progress(progress)

    st.caption(
        f"{completed} of {total} daily activities completed"
    )

    for task in tasks:

        with st.expander(
            f"Day {task['day']} | {task['title']}",
            expanded=(task["day"] == 1)
        ):

            st.markdown(f"**Stage:** {task['stage']}")

            st.markdown("### Today's Objective")
            st.write(task["task"])

            st.markdown("### Instructions")

            for index, step in enumerate(task["steps"], 1):
                st.write(f"{index}. {step}")

            st.markdown("### Expected Outcome")
            st.success(task["deliverable"])

            st.caption(
                f"Estimated working time: {task['hours']} hours"
            )

            task["completed"] = st.checkbox(
                "Mark this activity as completed",
                value=task["completed"],
                key=f"active_{plan_id}_{task['day']}"
            )

    if st.button(
        "Save Progress",
        key=f"save_active_{plan_id}",
        use_container_width=True
    ):

        update_plan(user_id, plan_id, tasks)

        st.success("Your progress has been saved.")
        st.rerun()


# =========================================================
# MAIN APPLICATION
# =========================================================

if st.session_state.user is None:

    authentication_screen()

else:

    user = st.session_state.user
    user_id = user["id"]

    with st.sidebar:

        st.markdown("# GoalPath AI")
        st.caption("Intelligent Planning Workspace")

        st.divider()

        st.write(f"Signed in as **{user['username']}**")

        page = st.radio(
            "Workspace",
            [
                "Dashboard",
                "Goal Planner",
                "My Plans",
                "Chat History",
                "Account"
            ]
        )

        st.divider()

        if st.button("Logout", use_container_width=True):

            st.session_state.user = None
            st.session_state.active_plan = None
            st.session_state.active_plan_id = None
            st.session_state.active_goal = ""

            st.rerun()


    # =====================================================
    # DASHBOARD
    # =====================================================

    if page == "Dashboard":

        st.markdown("""
        <div class="hero">
            <h1>Welcome to GoalPath</h1>
            <p>Your personal goal management and planning workspace.</p>
        </div>
        """, unsafe_allow_html=True)

        plans = get_plans(user_id)

        total_goals = len(plans)
        total_tasks = 0
        completed_tasks = 0

        for plan in plans:

            tasks = json.loads(plan[4])

            total_tasks += len(tasks)

            completed_tasks += sum(
                1 for task in tasks if task["completed"]
            )

        remaining = total_tasks - completed_tasks

        c1, c2, c3, c4 = st.columns(4)

        c1.metric("Total Plans", total_goals)
        c2.metric("Total Tasks", total_tasks)
        c3.metric("Completed", completed_tasks)
        c4.metric("Pending", remaining)

        st.divider()

        col1, col2 = st.columns([1.5, 1])

        with col1:

            st.subheader("Task Progress")

            if total_tasks:

                fig = px.pie(
                    names=["Completed", "Pending"],
                    values=[completed_tasks, remaining],
                    hole=0.65,
                    title="Overall Task Distribution"
                )

                fig.update_layout(
                    paper_bgcolor="white",
                    plot_bgcolor="white"
                )

                st.plotly_chart(
                    fig,
                    use_container_width=True
                )

            else:
                st.info("Create your first goal to see analytics.")

        with col2:

            st.subheader("Recent Goals")

            if plans:

                for plan in plans[:5]:

                    st.markdown(f"**{plan[1]}**")

                    st.caption(
                        f"{plan[2]} · {plan[5][:10]}"
                    )

                    st.divider()

            else:
                st.write("No goals created yet.")


    # =====================================================
    # GOAL PLANNER
    # =====================================================

    elif page == "Goal Planner":

        st.title("Intelligent Goal Planner")

        st.write(
            "Describe your objective and configure your planning requirements."
        )

        with st.form("goal_form"):

            goal = st.text_area(
                "Describe your goal",
                placeholder=(
                    "Example: I want to learn Python programming "
                    "and build projects in 30 days."
                )
            )

            col1, col2, col3 = st.columns(3)

            with col1:

                duration = st.number_input(
                    "Duration in days",
                    min_value=1,
                    max_value=365,
                    value=30
                )

            with col2:

                hours = st.number_input(
                    "Daily available hours",
                    min_value=1,
                    max_value=12,
                    value=2
                )

            with col3:

                level = st.selectbox(
                    "Experience level",
                    [
                        "Beginner",
                        "Intermediate",
                        "Advanced"
                    ]
                )

            submitted = st.form_submit_button(
                "Generate My Goal Plan",
                use_container_width=True
            )

        if submitted:

            if not goal.strip():

                st.error("Please enter your goal.")

            else:

                category, tasks = generate_plan(
                    goal.strip(),
                    int(duration),
                    float(hours),
                    level
                )

                plan_id = save_plan(
                    user_id,
                    goal.strip(),
                    category,
                    int(duration),
                    tasks
                )

                st.session_state.active_plan = tasks
                st.session_state.active_plan_id = plan_id
                st.session_state.active_goal = goal.strip()

                save_message(
                    user_id,
                    "user",
                    f"Create a plan for: {goal}"
                )

                save_message(
                    user_id,
                    "assistant",
                    (
                        f"Generated a {duration}-day "
                        f"{category} plan for: {goal}"
                    )
                )

                st.success("Your goal plan has been saved.")

                st.rerun()

        if st.session_state.active_plan:

            st.markdown(
                f"### Goal: {st.session_state.active_goal}"
            )

            display_plan(
                st.session_state.active_plan,
                st.session_state.active_plan_id,
                user_id
            )


    # =====================================================
    # MY PLANS
    # =====================================================

    elif page == "My Plans":

        st.title("My Saved Plans")

        plans = get_plans(user_id)

        if not plans:
            st.info("You have not created any plans yet.")

        for plan in plans:

            (
                plan_id,
                goal,
                category,
                duration,
                tasks_json,
                created
            ) = plan

            tasks = json.loads(tasks_json)

            completed = sum(
                1 for task in tasks if task["completed"]
            )

            with st.expander(
                f"{goal} · {completed}/{len(tasks)} completed"
            ):

                st.write(f"**Category:** {category}")
                st.write(f"**Duration:** {duration} days")

                st.caption(f"Created: {created[:10]}")

                for index, task in enumerate(tasks):

                    tasks[index]["completed"] = st.checkbox(
                        f"Day {task['day']}: {task['title']}",
                        value=task["completed"],
                        key=f"saved_{plan_id}_{index}"
                    )

                col1, col2 = st.columns(2)

                with col1:

                    if st.button(
                        "Save Progress",
                        key=f"save_{plan_id}",
                        use_container_width=True
                    ):

                        update_plan(
                            user_id,
                            plan_id,
                            tasks
                        )

                        st.success("Progress saved.")
                        st.rerun()

                with col2:

                    if st.button(
                        "Open Plan",
                        key=f"open_{plan_id}",
                        use_container_width=True
                    ):

                        st.session_state.active_plan = tasks
                        st.session_state.active_plan_id = plan_id
                        st.session_state.active_goal = goal

                        st.info(
                            "Plan loaded. Open Goal Planner to view it."
                        )


    # =====================================================
    # CHAT HISTORY
    # =====================================================

    elif page == "Chat History":

        st.title("Conversation History")

        messages = get_messages(user_id)

        if not messages:

            st.info("Your conversations will appear here.")

        else:

            for role, message, timestamp in messages:

                with st.chat_message(
                    "user" if role == "user" else "assistant"
                ):

                    st.write(message)

                    st.caption(
                        timestamp[:16].replace("T", " ")
                    )


    # =====================================================
    # ACCOUNT
    # =====================================================

    elif page == "Account":

        st.title("Account Settings")

        st.markdown("### Profile Information")

        st.write(f"**Username:** {user['username']}")

        conn = get_db()

        account = conn.execute("""
            SELECT email, created_at
            FROM users
            WHERE id = ?
        """, (user_id,)).fetchone()

        conn.close()

        if account:

            st.write(f"**Email:** {account[0]}")

            st.write(
                f"**Account created:** {account[1][:10]}"
            )

        st.divider()

        st.markdown("### Application Information")

        st.write("GoalPath AI")
        st.write(
            "Goal-Based Planning and Progress Management System"
        )
        st.write("Subject: Artificial Intelligence")
        st.write("Subject Code: BCS515B")
        st.write("Academic Year: 2026–2027")


# =========================================================
# FOOTER
# =========================================================

st.divider()

st.caption(
    "GOALPATH AI · INTELLIGENT GOAL PLANNING SYSTEM · BCS515B"
)
