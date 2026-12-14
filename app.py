import streamlit as st
import sqlite3
import hashlib
import secrets
import json
import re
import plotly.express as px
from datetime import datetime

# =========================================================
# GOALPATH AI
# Rule-based, goal-specific planning system. No paid API.
# Existing goalpath.db database is retained.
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
        "sha256", password.encode(), salt.encode(), 200000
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
        WHERE lower(username) = ? OR lower(email) = ?
    """, (
        login.strip().lower(),
        login.strip().lower()
    )).fetchone()
    conn.close()

    if not user:
        return None

    entered_hash = hash_password(password, user[3])
    if secrets.compare_digest(entered_hash, user[2]):
        return {"id": user[0], "username": user[1]}
    return None


# =========================================================
# DATA STORAGE
# =========================================================

def save_message(user_id, role, message):
    conn = get_db()
    conn.execute("""
        INSERT INTO conversations (user_id, role, message, created_at)
        VALUES (?, ?, ?, ?)
    """, (user_id, role, message, datetime.now().isoformat()))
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
        user_id, goal, category, duration,
        json.dumps(tasks), datetime.now().isoformat()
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


def update_plan(user_id, plan_id, tasks):
    conn = get_db()
    conn.execute("""
        UPDATE plans SET tasks = ?
        WHERE id = ? AND user_id = ?
    """, (json.dumps(tasks), plan_id, user_id))
    conn.commit()
    conn.close()


# =========================================================
# GOAL MATCHING
# Specific tracks are checked before broad categories.
# This prevents a weight-loss goal being classified as
# education, career, business, or an unrelated track.
# =========================================================

def identify_track(goal):
    text = re.sub(r"\s+", " ", goal.lower()).strip()

    # Weight management has priority over broad keyword matches.
    weight_patterns = [
        r"\blose\b.{0,25}\b(weight|kg|kilo|pounds|lbs)\b",
        r"\b(weight|fat)\s*loss\b",
        r"\blose\s+fat\b",
        r"\breduce\s+(my\s+)?weight\b",
        r"\bget\s+lean(er)?\b",
        r"\bcut\s+(body\s+)?fat\b",
        r"\bweight\s+management\b",
        r"\b\d+(?:\.\d+)?\s*(kg|kilos|pounds|lbs)\b.{0,25}\b(lose|loss|reduce)\b"
    ]
    if any(re.search(pattern, text) for pattern in weight_patterns):
        return "Weight Management"

    if any(term in text for term in [
        "build muscle", "muscle gain", "gain muscle",
        "bodybuilding", "strength training"
    ]):
        return "Muscle Building"

    if any(term in text for term in [
        "python", "learn coding", "learn programming"
    ]):
        return "Python Programming"

    if any(term in text for term in [
        "web development", "website development", "html",
        "css", "javascript", "frontend", "backend"
    ]):
        return "Web Development"

    if any(term in text for term in [
        "artificial intelligence", "machine learning",
        "deep learning", "ai engineer", "data science"
    ]):
        return "Artificial Intelligence"

    if any(term in text for term in [
        "neet", "jee", "competitive exam", "entrance exam",
        "exam preparation", "prepare for exam", "vtu exam"
    ]):
        return "Competitive Examination"

    if any(term in text for term in [
        "learn english", "learn spanish", "learn french",
        "learn german", "learn arabic", "learn japanese",
        "learn a language"
    ]):
        return "Language Learning"

    if any(term in text for term in [
        "start a business", "launch a business", "start an agency",
        "start company", "business idea", "startup"
    ]):
        return "Business Launch"

    if any(term in text for term in [
        "grow my business", "increase sales", "get customers",
        "more clients", "increase revenue", "business growth"
    ]):
        return "Business Growth"

    if any(term in text for term in [
        "get a job", "find a job", "job preparation",
        "placement", "interview preparation", "get hired"
    ]):
        return "Job Preparation"

    if any(term in text for term in [
        "career", "promotion", "professional development"
    ]):
        return "Career Development"

    if any(term in text for term in [
        "habit", "discipline", "confidence", "productivity",
        "routine", "time management", "public speaking"
    ]):
        return "Personal Development"

    if any(term in text for term in [
        "study", "learn", "exam", "course", "college",
        "university", "mathematics", "biology", "chemistry",
        "physics", "engineering", "certification"
    ]):
        return "General Education"

    return "General Goal"


# =========================================================
# DAILY PLAN BUILDERS
# Every activity has a distinct title and a concrete output.
# =========================================================

def make_task(day, stage, title, objective, steps, deliverable,
              hours, success, resources=None):
    return {
        "day": day,
        "stage": stage,
        "title": title,
        "task": objective,
        "steps": steps,
        "deliverable": deliverable,
        "success": success,
        "resources": resources or [],
        "hours": round(max(0.25, hours), 1),
        "completed": False
    }


WEIGHT_LOSS_DAYS = [
    ("Baseline", "Record your starting point",
     "Create a reliable starting record before changing your routine.",
     ["If weighing is appropriate for you, weigh once under consistent conditions, such as in the morning.",
      "Measure your waist only if comfortable and useful to you.",
      "Write down your usual meals, drinks, walking and exercise from yesterday.",
      "Note any injuries, medical conditions or dietary restrictions that affect activity."],
     "A starting record containing current habits and any measurements you choose to track.",
     "A baseline record is completed without guessing or changing past measurements.",
     ["Notebook or phone notes", "Bathroom scale (optional)", "Measuring tape (optional)"]),

    ("Nutrition", "Track one normal day of eating",
     "Understand your current eating pattern before deciding what to change.",
     ["Write down everything you eat and drink today, including snacks and beverages.",
      "Record approximate portions rather than pretending measurements are exact.",
      "Mark meals that leave you hungry soon afterwards.",
      "Notice frequent high-calorie drinks, takeaway meals or unplanned snacks without judging yourself."],
     "A one-day food and drink log.",
     "All meals, snacks and drinks are recorded."),

    ("Nutrition", "Build a balanced main meal",
     "Practise building a satisfying meal with protein, vegetables and an appropriate portion of carbohydrates.",
     ["Choose one meal you regularly eat.",
      "Add a protein source such as eggs, chicken, fish, dal, beans, paneer or curd.",
      "Include vegetables or fruit.",
      "Choose a portion of rice, roti, potatoes or another carbohydrate that suits your appetite and activity."],
     "One balanced meal that you can repeat during the week.",
     "The meal includes a protein source and a fruit or vegetable."),

    ("Nutrition", "Replace one high-calorie drink",
     "Reduce calories from drinks if sugary drinks are part of your current routine.",
     ["Review tea, coffee, juice, soft drinks and other beverages you usually consume.",
      "Choose one sugary drink to reduce, replace or make less frequent.",
      "Use water or an unsweetened alternative when suitable.",
      "Record what replacement was easiest to maintain."],
     "One realistic beverage change.",
     "A specific drink change is chosen and followed today."),

    ("Activity", "Set a realistic walking baseline",
     "Establish a walking routine that matches your current fitness.",
     ["Choose a comfortable route and pace.",
      "Walk for a duration you can manage without pain or unusual breathlessness.",
      "Record the time or steps if you use a tracker.",
      "Do not increase the target sharply just to accelerate weight loss."],
     "A recorded comfortable walking session.",
     "A walk is completed at a manageable pace, or a suitable alternative is recorded."),

    ("Nutrition", "Plan tomorrow's meals",
     "Reduce last-minute food decisions by preparing a simple meal outline.",
     ["Choose breakfast, lunch and dinner for tomorrow.",
      "Include a protein source in each main meal where practical.",
      "Plan fruit or vegetables for at least two meals.",
      "List the ingredients you need and identify what is already available."],
     "A one-day meal outline and a short shopping list.",
     "Three main meals are planned with practical ingredients."),

    ("Review", "Review your first six days",
     "Identify which changes are realistic and which need adjustment.",
     ["Review your food and activity notes from the previous days.",
      "Identify one eating habit that improved.",
      "Identify one barrier that made consistency difficult.",
      "Choose one adjustment for the next week; do not compensate with extreme restriction."],
     "A weekly review with one habit to continue and one adjustment.",
     "The review is based on recorded behaviour, not a single scale reading."),

    ("Nutrition", "Improve protein at breakfast",
     "Make breakfast more filling by including a suitable protein source.",
     ["Choose an affordable protein food you enjoy.",
      "Build it into your usual breakfast rather than adding an unnecessary extra meal.",
      "Include fruit, vegetables or a high-fibre food if practical.",
      "Record whether the meal keeps you satisfied."],
     "A repeatable breakfast option.",
     "Breakfast includes a practical protein source."),

    ("Nutrition", "Control unplanned snacking",
     "Make snacking more intentional without banning foods.",
     ["Notice when unplanned snacking usually happens.",
      "Check whether the trigger is hunger, boredom, stress or convenience.",
      "Prepare a suitable snack if you are hungry.",
      "Keep portions deliberate and avoid eating directly from a large packet."],
     "A personal snack strategy.",
     "One common snacking trigger has a practical response."),

    ("Activity", "Add movement breaks",
     "Reduce long uninterrupted periods of sitting.",
     ["Identify the longest sitting period in your day.",
      "Take a short standing or walking break when practical.",
      "Repeat breaks at a few natural points in your schedule.",
      "Record whether the breaks fit your routine."],
     "A simple movement-break schedule.",
     "At least two movement breaks are completed if your circumstances allow."),

    ("Nutrition", "Prepare a high-fibre meal",
     "Include foods that support fullness and a varied diet.",
     ["Choose vegetables, fruit, beans, lentils or whole grains.",
      "Add one of these foods to a meal you already eat.",
      "Increase fibre gradually and drink adequate fluids.",
      "Note which option is affordable and easy to repeat."],
     "One high-fibre meal or meal adjustment.",
     "A fibre-rich food is included in a regular meal."),

    ("Activity", "Practise a beginner strength session",
     "Introduce basic resistance movements if they are appropriate for your fitness and health.",
     ["Warm up with easy movement.",
      "Choose a few comfortable movements such as chair squats, wall push-ups or a light resistance exercise.",
      "Use controlled technique and stop if you feel pain, dizziness or unusual symptoms.",
      "Record the movements and how they felt."],
     "A short, safely adjusted strength-session record.",
     "The session is completed with controlled movements, or postponed for a suitable reason."),

    ("Nutrition", "Review portion awareness",
     "Learn what your usual portions look like without using extreme restriction.",
     ["Serve a normal meal onto a plate rather than eating from the cooking pot or packet.",
      "Include protein and vegetables where available.",
      "Eat at a comfortable pace and notice fullness.",
      "Record one portion adjustment that felt sustainable."],
     "A meal record with one practical portion observation.",
     "One portion habit is evaluated and documented."),

    ("Recovery", "Set a consistent sleep routine",
     "Support daily energy and consistency through a more regular sleep schedule.",
     ["Choose a realistic time to begin winding down.",
      "Reduce avoidable screen or work interruptions before bed.",
      "Keep wake-up time reasonably consistent where possible.",
      "Record sleep duration and how rested you feel."],
     "A simple evening and wake-up routine.",
     "A realistic sleep routine is selected and attempted."),

    ("Activity", "Review walking consistency",
     "Check whether your walking target is appropriate and repeatable.",
     ["Review the walking sessions you recorded.",
      "Compare duration and effort, not just step totals.",
      "If sessions felt comfortable, make only a small increase.",
      "If you felt pain or excessive fatigue, reduce the target and recover."],
     "An adjusted walking target for the coming days.",
     "The next walking target is based on your actual baseline."),

    ("Nutrition", "Create a practical grocery list",
     "Make your food plan easier to follow with accessible ingredients.",
     ["List protein foods you can afford and enjoy.",
      "Add vegetables, fruit and fibre-rich staples.",
      "Include ingredients for two simple meals.",
      "Avoid buying foods you know will go unused."],
     "A realistic grocery list for several days.",
     "The list contains ingredients for balanced, repeatable meals."),

    ("Consistency", "Identify your biggest obstacle",
     "Solve the main practical reason your routine is difficult to maintain.",
     ["Review missed meals, unplanned snacks or missed activity sessions.",
      "Choose the most common obstacle.",
      "Write a specific if-then response, such as: if work runs late, I will take a shorter walk.",
      "Test the response today."],
     "A written obstacle-and-response plan.",
     "One obstacle has a specific response that can be acted on."),

    ("Nutrition", "Build a repeatable lunch",
     "Create a lunch that is filling, balanced and practical.",
     ["Choose a familiar lunch you can prepare regularly.",
      "Include protein such as dal, eggs, chicken, fish, beans or curd.",
      "Add vegetables and a suitable rice, roti or other staple portion.",
      "Estimate preparation time and note any ingredients to keep ready."],
     "A repeatable lunch option with ingredients.",
     "The lunch contains protein and at least one fruit or vegetable serving."),

    ("Activity", "Choose an enjoyable cardio option",
     "Find an activity you can repeat rather than relying on intense sessions.",
     ["Choose walking, cycling, swimming or another suitable activity.",
      "Start at a comfortable intensity.",
      "Record duration and perceived effort.",
      "Choose when you could repeat the activity this week."],
     "A preferred cardio activity and a realistic repeat schedule.",
     "An activity is selected based on comfort, access and preference."),

    ("Nutrition", "Plan for eating outside",
     "Make a flexible plan for restaurant, canteen or takeaway meals.",
     ["Check the menu before ordering if possible.",
      "Choose a meal with a protein source.",
      "Add vegetables or a side salad when available.",
      "Choose a satisfying portion and avoid treating one meal as a failure."],
     "A simple eating-out decision guide.",
     "A practical option is identified for one likely eating-out situation."),

    ("Recovery", "Take a recovery-focused day",
     "Allow recovery while keeping a manageable routine.",
     ["Skip hard training if you are sore or unusually tired.",
      "Choose gentle movement only if it feels comfortable.",
      "Keep regular meals and hydration.",
      "Review sleep and energy."],
     "A recovery note describing energy, soreness and sleep.",
     "Recovery is prioritised instead of forcing an intense workout."),

    ("Consistency", "Compare habits with your baseline",
     "Evaluate changes in behaviour since the first day.",
     ["Compare current meal patterns with your starting food log.",
      "Review walking and strength-session consistency.",
      "If you track weight, compare measurements taken under similar conditions and focus on trends.",
      "Choose one habit to maintain and one to improve."],
     "A progress comparison based on habits and optional measurements.",
     "At least two behaviour changes are reviewed using evidence."),

    ("Nutrition", "Prepare two simple meals in advance",
     "Reduce reliance on rushed food choices by preparing basic ingredients.",
     ["Choose two meals you already know how to prepare.",
      "Prepare suitable ingredients such as cooked dal, washed vegetables or a protein source.",
      "Store food safely and follow normal food-safety practices.",
      "Use the prepared ingredients in meals over the next day or two."],
     "Two meal options supported by prepared ingredients.",
     "Ingredients for two meals are ready and safely stored."),

    ("Activity", "Review exercise effort",
     "Make sure activity is challenging enough to be useful but not excessive.",
     ["Review your walking and strength records.",
      "Rate effort from easy to hard.",
      "Keep most activity at a pace where you can still speak in short sentences.",
      "Reduce intensity if you experience pain, dizziness or unusual breathlessness."],
     "An exercise-effort review and adjusted activity target.",
     "Your activity level is adjusted using actual effort and recovery."),

    ("Nutrition", "Make a balanced dinner plan",
     "Create a dinner structure that fits your appetite and routine.",
     ["Choose a protein source available at home.",
      "Add vegetables or another fibre-rich food.",
      "Choose a suitable portion of your usual staple food.",
      "Plan preparation so dinner does not depend on last-minute decisions."],
     "A balanced dinner option that can be repeated.",
     "Dinner is planned with protein, produce and a suitable staple."),

    ("Consistency", "Build a plan for busy days",
     "Keep your routine workable when time is limited.",
     ["Choose a quick balanced meal using available foods.",
      "Create a shorter walking or movement option.",
      "Decide which habit matters most on a busy day.",
      "Write down how you will resume the routine after disruption."],
     "A minimum-effort routine for busy days.",
     "A realistic backup exists for meals and activity."),

    ("Review", "Review the final week's routine",
     "Identify which habits you can maintain beyond this plan.",
     ["Review food, activity, sleep and recovery notes.",
      "Identify the two most consistent habits.",
      "Identify one habit that still needs work.",
      "Set a realistic target for the next week."],
     "A final weekly review and next-week habit target.",
     "The next-week target is specific and manageable."),

    ("Sustainability", "Create your maintenance routine",
     "Turn the most useful changes into a routine you can continue.",
     ["Choose repeatable breakfasts, lunches and dinners.",
      "Set a realistic weekly activity schedule.",
      "Include recovery days and flexibility for social meals.",
      "Decide how often you will review progress."],
     "A sustainable weekly food, activity and review routine.",
     "The routine is realistic for your normal schedule."),

    ("Final Assessment", "Evaluate your 30-day progress",
     "Review progress honestly without treating a particular scale number as guaranteed.",
     ["Compare your starting and current records under similar conditions if you track weight.",
      "Review consistency in meals, movement, strength activity and sleep.",
      "Record what worked, what did not and any barriers.",
      "Set the next realistic goal; seek qualified health advice if weight change is medically important or difficult."],
     "A 30-day progress report and a practical next-month plan.",
     "The report includes evidence, lessons learned and a next step.",
     ["Your records", "Calendar or habit tracker"])
]


def build_weight_plan(duration, hours, level):
    """Create a weight-loss plan only from weight-loss activities."""
    tasks = []
    total = len(WEIGHT_LOSS_DAYS)

    # For shorter plans, select milestones across the full programme.
    # For longer plans, use every activity and then add unique practice days.
    for day in range(1, duration + 1):
        if duration <= total:
            index = round((day - 1) * (total - 1) / max(1, duration - 1))
            item = WEIGHT_LOSS_DAYS[index]
            stage, title, objective, steps, output, success, resources = item
        elif day <= total:
            stage, title, objective, steps, output, success, resources = WEIGHT_LOSS_DAYS[day - 1]
        else:
            # Beyond the core sequence, repeat the user's own habit review
            # with a different focus, not unrelated curriculum topics.
            focus_options = [
                ("meal consistency", "Compare your planned meals with what you actually ate. Identify one meal that needs to be easier to prepare."),
                ("walking consistency", "Review your walking record. Keep the current level if it is manageable; increase only gradually if recovery is good."),
                ("protein and produce", "Review whether your regular meals include a suitable protein source and fruit or vegetables. Plan one improvement."),
                ("sleep and recovery", "Review sleep, fatigue and soreness. Adjust activity if recovery is poor."),
                ("snacking triggers", "Review when unplanned snacks occur and prepare a practical response for the most common trigger."),
                ("weekly activity", "Review your activity sessions and schedule the next week with manageable movement and recovery.")
            ]
            focus, detail = focus_options[(day - total - 1) % len(focus_options)]
            stage = "Consistency"
            title = f"Strengthen {focus} habits"
            objective = detail
            steps = [
                f"Review your notes related to {focus}.",
                "Identify one specific pattern that is helping or blocking consistency.",
                "Choose one small adjustment that fits your daily schedule.",
                "Record the result and decide whether to keep the adjustment."
            ]
            output = f"A recorded {focus} review and one practical adjustment."
            success = "The adjustment is specific, realistic and recorded."
            resources = ["Your food and activity log"]

        # Scale time to the user's available time without inventing a calorie target.
        estimated = min(float(hours), max(0.25, float(hours) * 0.7))
        if level == "Beginner":
            estimated = min(estimated, max(0.25, float(hours) * 0.6))
        elif level == "Advanced":
            estimated = min(float(hours), max(0.25, float(hours) * 0.8))

        tasks.append(make_task(
            day, stage, title, objective, steps, output, estimated,
            success, resources
        ))

    return tasks


# Other tracks use goal-relevant milestones. Each day is assigned a distinct
# action heading, and the user's actual goal is carried into the instructions.
TRACKS = {
    "Python Programming": [
        ("Set up the coding environment", "Create a working Python setup and run a first script.", ["Check the Python version.", "Create a project folder and a main.py file.", "Run a script that prints a message."], "A working Python script."),
        ("Practise variables and data types", "Store and inspect different kinds of information.", ["Create string, integer, float and Boolean variables.", "Print each variable.", "Use type() to inspect the values."], "A script using four data types."),
        ("Build an input-based program", "Accept user input and display a useful result.", ["Use input() to collect information.", "Convert numeric input using int() or float().", "Display the result with an f-string."], "An interactive program."),
        ("Use conditions to make decisions", "Make a program respond differently to different inputs.", ["Practise if, elif and else.", "Use comparison operators.", "Build a simple eligibility or grading checker."], "A working decision program."),
        ("Practise loops", "Repeat actions without copying the same code.", ["Use for and while loops.", "Practise range().", "Build a multiplication table."], "A loop-based program."),
        ("Write reusable functions", "Divide a program into smaller reusable operations.", ["Define functions with def.", "Use parameters and return values.", "Call each function with test inputs."], "A program containing reusable functions."),
        ("Work with lists", "Store and process multiple values.", ["Create a list.", "Add, remove and update elements.", "Loop through the list."], "A small list-management program."),
        ("Use dictionaries", "Represent records using key-value pairs.", ["Create a dictionary.", "Read and update values.", "Store multiple records."], "A contact or student record program."),
        ("Practise strings", "Clean and analyse text entered by a user.", ["Use lower(), strip() and split().", "Count words and characters.", "Format the output clearly."], "A basic text analyser."),
        ("Read and write files", "Make program data persist between runs.", ["Open a text file safely with with open().", "Write data to the file.", "Read the saved data back."], "A file-based notes program."),
        ("Handle invalid input", "Prevent common input errors from crashing a program.", ["Use try and except.", "Validate values before processing.", "Test valid and invalid inputs."], "A program with input error handling."),
        ("Build a Python mini-project", "Combine the concepts studied into one useful program.", ["Choose a small problem.", "Plan at least three functions.", "Build the program.", "Test it with different inputs."], "A working mini-project."),
        ("Test and improve your project", "Find errors and make the project easier to use.", ["Test normal and edge cases.", "Fix errors.", "Remove repeated code.", "Write a short README."], "A tested and documented project.")
    ],
    "Competitive Examination": [
        ("Break down the official syllabus", "Turn the examination syllabus into a topic checklist.", ["Get the official syllabus.", "List each subject and topic.", "Mark topics as strong, medium or weak."], "A complete syllabus checklist."),
        ("Take a diagnostic test", "Measure your current preparation level before studying.", ["Attempt a short mixed test.", "Record your score.", "Classify mistakes by topic."], "A baseline score and error list."),
        ("Prioritise high-value topics", "Choose what to study first based on syllabus importance and your gaps.", ["Review topic weightage if officially available.", "Compare it with your weak areas.", "Select the first topics for focused study."], "A prioritised topic list."),
        ("Study one core topic deeply", "Build understanding instead of only memorising notes.", ["Read the prescribed material.", "Write concise notes.", "Explain the concept without looking."], "A topic summary."),
        ("Solve topic-based questions", "Apply the topic through examination-style practice.", ["Solve a set of questions.", "Check each answer.", "Write down why mistakes happened."], "A completed question set and error log."),
        ("Use active recall", "Retrieve important information from memory.", ["Close your notes.", "Write key facts or formulas from memory.", "Check gaps and correct them."], "A corrected recall sheet."),
        ("Revise an earlier topic", "Strengthen retention through spaced revision.", ["Choose a topic studied earlier.", "Recall its key ideas.", "Solve a few questions without notes."], "A revision record."),
        ("Practise timed questions", "Improve accuracy while working within a time limit.", ["Set a realistic timer.", "Attempt a question set.", "Record time and accuracy."], "A timed practice result."),
        ("Study a weak topic", "Address a weakness revealed by your practice results.", ["Choose the weakest topic in your error log.", "Review its concept.", "Solve easier questions before harder ones."], "A weak-topic improvement record."),
        ("Attempt a previous paper section", "Understand the style and wording used in actual papers.", ["Choose a section from a previous paper.", "Attempt it without notes.", "Review every incorrect answer."], "A completed past-paper section."),
        ("Take a mixed-topic test", "Check whether you can switch between different topics.", ["Prepare questions from several completed topics.", "Attempt them under timed conditions.", "Analyse errors by topic."], "A mixed-topic test result."),
        ("Review your exam strategy", "Improve time allocation and question selection.", ["Review questions that took too long.", "Identify avoidable mistakes.", "Set a time strategy for the next test."], "A written test-taking strategy."),
        ("Complete a mock examination", "Evaluate preparation under exam-like conditions.", ["Attempt a full mock if available.", "Follow the time limit.", "Calculate your score and analyse errors."], "A mock score and improvement list.")
    ],
    "Business Launch": [
        ("Define the customer problem", "Specify the problem your proposed business will solve.", ["Describe the target customer.", "Write the problem in one sentence.", "Explain how customers solve it today."], "A clear problem statement."),
        ("Choose a target customer", "Narrow the market to a group you can realistically reach.", ["List possible customer groups.", "Choose one initial segment.", "Describe its needs and buying context."], "A target customer profile."),
        ("Research existing alternatives", "Understand competitors and substitutes.", ["Find at least five alternatives.", "Compare their offer and pricing.", "Record gaps or complaints."], "A competitor comparison."),
        ("Speak to potential customers", "Test whether the problem matters to real people.", ["Contact potential customers.", "Ask about their current process.", "Ask what they have already tried.", "Record exact feedback."], "A customer interview summary."),
        ("Design a clear offer", "Describe what the customer receives and why it matters.", ["Define the deliverable.", "State the customer benefit.", "List inclusions and exclusions."], "A written offer."),
        ("Estimate pricing and costs", "Check whether the offer can be delivered sustainably.", ["Estimate delivery time and direct costs.", "Research comparable prices.", "Calculate a basic margin."], "A price and cost worksheet."),
        ("Build a simple demonstration", "Create the smallest useful version of the product or service.", ["Select essential features.", "Build a sample or demo.", "Test the delivery process."], "A demonstrable first version."),
        ("Collect offer feedback", "Find unclear parts before investing in a full launch.", ["Show the offer to potential customers.", "Record questions and objections.", "Revise confusing details."], "A revised offer and feedback notes."),
        ("Write your positioning", "Explain who the business helps and what outcome it supports.", ["Name the target customer.", "Describe the problem.", "Explain your approach and differentiator."], "A positioning statement."),
        ("Prepare a sales page", "Give prospects a clear place to understand and enquire.", ["Write a headline.", "Explain the offer.", "Add proof only if genuine.", "Add a clear enquiry step."], "A draft landing page."),
        ("Build a prospect list", "Identify real people or businesses who fit your target customer profile.", ["Define qualification criteria.", "Find relevant prospects.", "Record business name and contact route."], "A qualified prospect list."),
        ("Test customer outreach", "Measure whether your message starts relevant conversations.", ["Write a short personalised message.", "Contact a small relevant group.", "Track replies and objections."], "An outreach tracker."),
        ("Document delivery operations", "Prepare a repeatable way to fulfil the offer.", ["List delivery steps.", "Estimate time per step.", "Create a quality checklist."], "A delivery workflow.")
    ],
    "Job Preparation": [
        ("Choose target job titles", "Define the roles you will apply for.", ["List suitable job titles.", "Check qualification requirements.", "Choose a realistic initial target."], "A target-role list."),
        ("Analyse job descriptions", "Identify what employers repeatedly request.", ["Review at least ten relevant listings.", "Record common skills.", "Separate required and preferred criteria."], "A job requirement matrix."),
        ("Identify your skill gaps", "Compare your current abilities with the target roles.", ["List your existing skills.", "Compare them with job requirements.", "Choose the most important gap."], "A prioritised skills checklist."),
        ("Create a tailored resume", "Present relevant experience accurately and clearly.", ["Organise education and experience.", "Add relevant projects.", "Use specific evidence for achievements."], "A tailored resume draft."),
        ("Improve your professional profile", "Make your online profile consistent with your target role.", ["Update your headline.", "Write a concise summary.", "Add relevant skills and projects."], "An updated professional profile."),
        ("Build project evidence", "Demonstrate skills with practical work.", ["Choose a relevant project.", "Document the problem and your contribution.", "Add screenshots or a demonstration where appropriate."], "A documented portfolio item."),
        ("Prepare your introduction", "Explain your background and target role clearly.", ["Draft a 30 to 60 second introduction.", "Mention relevant skills and evidence.", "Practise aloud and refine it."], "A prepared interview introduction."),
        ("Practise role-specific questions", "Improve answers to likely technical or role-related questions.", ["Choose common role-specific questions.", "Write concise answers.", "Practise explaining your reasoning."], "A question-and-answer practice sheet."),
        ("Practise behavioural interviews", "Prepare evidence-based answers about work and study experiences.", ["Choose examples of challenges and teamwork.", "Explain the situation and your actions.", "Describe the outcome honestly."], "At least five behavioural answers."),
        ("Find suitable openings", "Build a focused list of real job opportunities.", ["Search suitable company career pages.", "Check role and location requirements.", "Record deadlines and links."], "A job application shortlist."),
        ("Submit tailored applications", "Apply to roles that genuinely match your profile.", ["Select suitable openings.", "Tailor your resume where necessary.", "Submit applications and record dates."], "An application tracker with submitted applications."),
        ("Run a mock interview", "Practise under realistic interview conditions.", ["Answer questions aloud.", "Record yourself if comfortable.", "Review clarity and identify improvements."], "A mock interview review."),
        ("Review application results", "Use responses and gaps to improve your next application cycle.", ["Count applications and responses.", "Review any feedback.", "Identify one resume or interview improvement."], "An application progress report.")
    ],
    "General Goal": [
        ("Define the exact outcome", "Turn your goal into a clear result that can be checked.", ["Rewrite the goal as one specific outcome.", "Identify what evidence would show success.", "Record your starting position."], "A measurable goal statement."),
        ("Identify the requirements", "List the knowledge, resources and actions needed for the goal.", ["List what you already have.", "Identify missing skills or resources.", "Separate essential requirements from optional ones."], "A requirements checklist."),
        ("Break the goal into milestones", "Divide the outcome into smaller stages.", ["Identify the first milestone.", "Identify the middle milestone.", "Define the final milestone."], "A milestone map."),
        ("Complete the first practical action", "Make visible progress on the first milestone.", ["Choose the smallest useful action.", "Complete it today.", "Record the result and any obstacle."], "Evidence of the first completed action."),
        ("Build a repeatable routine", "Create a schedule that supports the goal.", ["Choose a regular time.", "Set a realistic session length.", "Prepare what you need before starting."], "A weekly routine."),
        ("Measure your progress", "Use evidence rather than relying on memory.", ["Choose one or two progress measures.", "Record the current result.", "Compare it with your starting point."], "A progress record."),
        ("Address the main obstacle", "Solve one issue that is slowing progress.", ["Identify the biggest obstacle.", "Write two possible solutions.", "Test the most practical option."], "An obstacle and solution record."),
        ("Apply what you have learned", "Use your developing ability in a real task related to the goal.", ["Choose a practical task.", "Complete it using your current knowledge.", "Record what worked and what needs improvement."], "A practical output related to your goal."),
        ("Review and refine the approach", "Adjust your plan based on actual results.", ["Review completed work.", "Identify a weak point.", "Change one part of the approach."], "A revised action plan."),
        ("Complete a milestone assessment", "Check whether the planned milestone has been achieved.", ["Compare the result with the milestone.", "Record evidence.", "List remaining work."], "A milestone assessment."),
        ("Consolidate your progress", "Organise the work completed so far.", ["Collect completed outputs.", "Review important lessons.", "Identify unfinished actions."], "An organised progress summary."),
        ("Evaluate the goal", "Assess results and decide the next practical step.", ["Compare current results with the original goal.", "Record achievements and remaining gaps.", "Set a realistic next milestone."], "A final progress report.")
    ]
}


def build_track_plan(track, goal, duration, hours, level):
    curriculum = TRACKS.get(track, TRACKS["General Goal"])
    tasks = []
    total = len(curriculum)

    for day in range(1, duration + 1):
        if duration <= total:
            index = round((day - 1) * (total - 1) / max(1, duration - 1))
            title, objective, steps, output = curriculum[index]
            stage = f"Milestone {day}"
        elif day <= total:
            title, objective, steps, output = curriculum[day - 1]
            stage = f"Core milestone {day}"
        else:
            index = (day - total - 1) % total
            base_title, objective, steps, output = curriculum[index]
            title = f"Apply and improve {base_title.lower()}"
            stage = f"Practice and improvement {day - total}"
            objective = f"Apply the work from '{base_title}' to your goal: {goal}. {objective}"
            steps = list(steps) + [
                "Use a new example or situation rather than copying the previous day's work.",
                "Record what improved and what still needs practice."
            ]
            output = f"An improved version of: {output}"

        if level == "Beginner":
            steps = ["Review the basic idea before starting."] + list(steps)
        elif level == "Advanced":
            steps = list(steps) + ["Complete a more challenging variation and explain why your approach works."]

        estimated = min(float(hours), max(0.25, float(hours) * (0.6 if level == "Beginner" else 0.8 if level == "Advanced" else 0.7)))
        success = f"Complete the listed actions and produce: {output}"
        tasks.append(make_task(
            day, stage, title,
            f"{objective} Keep the work focused on this goal: {goal}.",
            steps, output, estimated, success
        ))

    return tasks


def generate_plan(goal, duration, hours, level):
    track = identify_track(goal)

    if track == "Weight Management":
        tasks = build_weight_plan(duration, hours, level)
    else:
        tasks = build_track_plan(track, goal, duration, hours, level)

    return track, tasks


# =========================================================
# SESSION STATE
# =========================================================

for key, default in {
    "user": None,
    "active_plan": None,
    "active_plan_id": None,
    "active_goal": ""
}.items():
    if key not in st.session_state:
        st.session_state[key] = default


# =========================================================
# DESIGN
# =========================================================

st.markdown("""
<style>
.stApp { background-color: #f4f6fb; }
[data-testid="stSidebar"] { background-color: #101c35; }
[data-testid="stSidebar"] * { color: white !important; }
h1, h2, h3 { color: #152442; }
.hero {
    background: linear-gradient(120deg, #152b50, #2854a0);
    padding: 30px;
    border-radius: 16px;
    color: white;
    margin-bottom: 25px;
}
.hero h1 { color: white; font-size: 34px; }
.hero p { color: #dbeafe; }
div[data-testid="stMetric"] {
    background: white;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
    padding: 17px;
}
.stButton button { border-radius: 9px; font-weight: 600; }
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
            "Create structured plans, organise milestones, monitor progress "
            "and maintain your personal goal history in one place."
        )
        st.markdown("""
        - Goal-specific daily action plans
        - Structured milestones
        - Practical daily activities
        - Measurable outcomes
        - Progress monitoring
        - Saved conversations and plans
        - Individual accounts
        """)

    with right:
        tab1, tab2 = st.tabs(["Login", "Create Account"])
        with tab1:
            st.subheader("Welcome back")
            login = st.text_input("Username or email", key="login_username")
            password = st.text_input("Password", type="password", key="login_password")
            if st.button("Login", use_container_width=True):
                user = authenticate_user(login, password)
                if user:
                    st.session_state.user = user
                    st.rerun()
                else:
                    st.error("Incorrect username/email or password.")

        with tab2:
            st.subheader("Create your account")
            username = st.text_input("Choose username", key="register_username")
            email = st.text_input("Email address", key="register_email")
            new_password = st.text_input("Create password", type="password", key="register_password")
            confirm_password = st.text_input("Confirm password", type="password", key="confirm_password")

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
                    success, message = register_user(username, email, new_password)
                    if success:
                        st.success(message)
                    else:
                        st.error(message)


# =========================================================
# PLAN DISPLAY
# =========================================================

def display_plan(tasks, plan_id, user_id):
    if not tasks:
        st.info("This plan has no daily activities.")
        return

    st.divider()
    st.subheader("Your Daily Action Plan")

    total = len(tasks)
    completed = sum(1 for task in tasks if task.get("completed", False))
    st.progress(completed / total)
    st.caption(f"{completed} of {total} daily activities completed")

    for task in tasks:
        day = task.get("day", "?")
        title = task.get("title", "Daily activity")

        with st.expander(f"Day {day} | {title}", expanded=(day == 1)):
            st.markdown(f"**Stage:** {task.get('stage', 'Action')}")
            st.markdown("### Today's Objective")
            st.write(task.get("task", ""))

            st.markdown("### Instructions")
            for index, step in enumerate(task.get("steps", []), 1):
                st.write(f"{index}. {step}")

            st.markdown("### Expected Outcome")
            st.success(task.get("deliverable", "Complete today's activity."))

            if task.get("success"):
                st.markdown("**How to measure completion:**")
                st.write(task["success"])

            if task.get("resources"):
                st.markdown("**Suggested resources:**")
                st.write(", ".join(task["resources"]))

            st.caption(f"Estimated time: {task.get('hours', 1)} hours")
            task["completed"] = st.checkbox(
                "Mark this activity as completed",
                value=task.get("completed", False),
                key=f"active_{plan_id}_{day}"
            )

    if st.button("Save Progress", key=f"save_active_{plan_id}", use_container_width=True):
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
            ["Dashboard", "Goal Planner", "My Plans", "Chat History", "Account"]
        )

        st.divider()
        if st.button("Logout", use_container_width=True):
            st.session_state.user = None
            st.session_state.active_plan = None
            st.session_state.active_plan_id = None
            st.session_state.active_goal = ""
            st.rerun()

    # DASHBOARD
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
            tasks = json.loads(plan[4] or "[]")
            total_tasks += len(tasks)
            completed_tasks += sum(1 for task in tasks if task.get("completed", False))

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
                fig.update_layout(paper_bgcolor="white", plot_bgcolor="white")
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.info("Create your first goal to see analytics.")

        with col2:
            st.subheader("Recent Goals")
            if plans:
                for plan in plans[:5]:
                    st.markdown(f"**{plan[1]}**")
                    st.caption(f"{plan[2]} · {plan[5][:10]}")
                    st.divider()
            else:
                st.write("No goals created yet.")

    # GOAL PLANNER
    elif page == "Goal Planner":
        st.title("Intelligent Goal Planner")
        st.write("Describe one clear goal. GoalPath selects a matching planning track and creates daily actions.")

        with st.form("goal_form"):
            goal = st.text_area(
                "Describe your goal",
                placeholder="Example: I want to lose 5 kg in 30 days."
            )
            col1, col2, col3 = st.columns(3)

            with col1:
                duration = st.number_input("Duration in days", min_value=1, max_value=365, value=30)
            with col2:
                hours = st.number_input("Daily available hours", min_value=1, max_value=12, value=2)
            with col3:
                level = st.selectbox("Experience level", ["Beginner", "Intermediate", "Advanced"])

            submitted = st.form_submit_button("Generate My Goal Plan", use_container_width=True)

        if submitted:
            if not goal.strip():
                st.error("Please enter your goal.")
            else:
                track, tasks = generate_plan(goal.strip(), int(duration), float(hours), level)
                plan_id = save_plan(user_id, goal.strip(), track, int(duration), tasks)

                st.session_state.active_plan = tasks
                st.session_state.active_plan_id = plan_id
                st.session_state.active_goal = goal.strip()

                save_message(user_id, "user", f"Create a plan for: {goal}")
                save_message(
                    user_id, "assistant",
                    f"Generated a {duration}-day {track} plan for: {goal}"
                )
                st.success(f"Your {track.lower()} plan has been saved.")
                st.rerun()

        if st.session_state.active_plan:
            st.markdown(f"### Goal: {st.session_state.active_goal}")

            if identify_track(st.session_state.active_goal) == "Weight Management":
                st.info(
                    "Weight change varies between people. A 5 kg reduction in 30 days "
                    "is an aggressive target and is not guaranteed. This plan focuses "
                    "on sustainable eating habits, suitable activity and progress tracking. "
                    "Avoid crash diets or excessive exercise."
                )

            display_plan(
                st.session_state.active_plan,
                st.session_state.active_plan_id,
                user_id
            )

    # MY PLANS
    elif page == "My Plans":
        st.title("My Saved Plans")
        plans = get_plans(user_id)

        if not plans:
            st.info("You have not created any plans yet.")

        for plan in plans:
            plan_id, goal, category, duration, tasks_json, created = plan
            tasks = json.loads(tasks_json or "[]")
            completed = sum(1 for task in tasks if task.get("completed", False))

            with st.expander(f"{goal} · {completed}/{len(tasks)} completed"):
                st.write(f"**Category:** {category}")
                st.write(f"**Duration:** {duration} days")
                st.caption(f"Created: {created[:10]}")

                for index, task in enumerate(tasks):
                    task["completed"] = st.checkbox(
                        f"Day {task.get('day', index + 1)}: {task.get('title', 'Activity')}",
                        value=task.get("completed", False),
                        key=f"saved_{plan_id}_{index}"
                    )

                col1, col2 = st.columns(2)
                with col1:
                    if st.button("Save Progress", key=f"save_{plan_id}", use_container_width=True):
                        update_plan(user_id, plan_id, tasks)
                        st.success("Progress saved.")
                        st.rerun()

                with col2:
                    if st.button("Open Plan", key=f"open_{plan_id}", use_container_width=True):
                        st.session_state.active_plan = tasks
                        st.session_state.active_plan_id = plan_id
                        st.session_state.active_goal = goal
                        st.info("Plan loaded. Open Goal Planner to view it.")

    # CHAT HISTORY
    elif page == "Chat History":
        st.title("Conversation History")
        messages = get_messages(user_id)

        if not messages:
            st.info("Your conversations will appear here.")
        else:
            for role, message, timestamp in messages:
                with st.chat_message("user" if role == "user" else "assistant"):
                    st.write(message)
                    st.caption(timestamp[:16].replace("T", " "))

    # ACCOUNT
    elif page == "Account":
        st.title("Account Settings")
        st.markdown("### Profile Information")
        st.write(f"**Username:** {user['username']}")

        conn = get_db()
        account = conn.execute(
            "SELECT email, created_at FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        conn.close()

        if account:
            st.write(f"**Email:** {account[0]}")
            st.write(f"**Account created:** {account[1][:10]}")

        st.divider()
        st.markdown("### Application Information")
        st.write("GoalPath AI")
        st.write("Goal-Based Planning and Progress Management System")
        st.write("Subject: Artificial Intelligence")
        st.write("Subject Code: BCS515B")
        st.write("Academic Year: 2026–2027")
        st.caption("The planner uses a local rule-based planning engine. It does not call an external AI model.")


# =========================================================
# FOOTER
# =========================================================

st.divider()
st.caption("GOALPATH AI · INTELLIGENT GOAL PLANNING SYSTEM · BCS515B")
