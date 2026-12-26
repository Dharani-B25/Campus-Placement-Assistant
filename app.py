import os
import secrets
import sqlite3
import json
import urllib.request
from datetime import date, datetime
from functools import wraps

from flask import (
    Flask, g, render_template, request, redirect, url_for, session,
    flash, abort, jsonify
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
DB = os.environ.get("PLACEMENT_DB", os.path.join(app.root_path, "placement.db"))
UPLOAD_FOLDER = os.path.join(app.root_path, "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
STATUSES = ["Applied", "Shortlisted", "Interview", "Selected", "Rejected"]
ALLOWED_RESUMES = {"pdf", "doc", "docx", "txt"}


def db():
    if "db" not in g:
        if os.environ.get("MYSQL_HOST"):
            from mysql_compat import connect
            g.db = connect()
        else:
            g.db = sqlite3.connect(DB)
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys=ON")
    return g.db


@app.teardown_appcontext
def close_db(_):
    if "db" in g:
        g.db.close()


def init_db():
    c = sqlite3.connect(DB)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        cgpa REAL DEFAULT 0,
        arrears INTEGER DEFAULT 0,
        admin INTEGER DEFAULT 0,
        student_id TEXT UNIQUE,
        phone TEXT,
        department TEXT,
        graduation_year INTEGER,
        skills TEXT DEFAULT '',
        resume_path TEXT,
        communication_score REAL,
        aptitude_score REAL
    );
    CREATE TABLE IF NOT EXISTS companies(
        id INTEGER PRIMARY KEY,
        company_id TEXT UNIQUE,
        name TEXT NOT NULL,
        location TEXT,
        industry TEXT,
        website TEXT,
        description TEXT
    );
    CREATE TABLE IF NOT EXISTS jobs(
        id INTEGER PRIMARY KEY,
        company TEXT,
        role TEXT,
        package TEXT,
        min_cgpa REAL DEFAULT 0,
        max_arrears INTEGER DEFAULT 99,
        last_date TEXT,
        company_id INTEGER,
        eligible_departments TEXT,
        required_skills TEXT,
        graduation_year INTEGER,
        description TEXT,
        FOREIGN KEY(company_id) REFERENCES companies(id)
    );
    CREATE TABLE IF NOT EXISTS applications(
        id INTEGER PRIMARY KEY,
        user_id INTEGER,
        job_id INTEGER,
        status TEXT DEFAULT 'Applied',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(user_id, job_id),
        FOREIGN KEY(user_id) REFERENCES users(id),
        FOREIGN KEY(job_id) REFERENCES jobs(id)
    );
    CREATE TABLE IF NOT EXISTS interview_schedule(
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        job_id INTEGER,
        interview_date TEXT,
        interview_time TEXT,
        interview_type TEXT,
        status TEXT DEFAULT 'Scheduled',
        reminder_sent INTEGER DEFAULT 0,
        FOREIGN KEY(user_id) REFERENCES users(id),
        FOREIGN KEY(job_id) REFERENCES jobs(id)
    );
    CREATE TABLE IF NOT EXISTS chat_history(
        id INTEGER PRIMARY KEY,
        user_id INTEGER,
        role TEXT,
        message TEXT,
        language TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );
    CREATE TABLE IF NOT EXISTS mock_interview(
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        question TEXT,
        answer TEXT,
        feedback TEXT,
        score REAL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );
    CREATE TABLE IF NOT EXISTS aptitude_questions(
        id INTEGER PRIMARY KEY,
        category TEXT,
        question TEXT,
        options TEXT,
        answer TEXT,
        explanation TEXT
    );
    CREATE TABLE IF NOT EXISTS student_skills(
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        skill TEXT,
        level TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );
    CREATE TABLE IF NOT EXISTS skill_assessments(
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        assessment_type TEXT,
        score REAL,
        evidence TEXT,
        assessed_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );
    CREATE TABLE IF NOT EXISTS readiness_scores(
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        overall_score REAL,
        academic_score REAL,
        technical_score REAL,
        aptitude_score REAL,
        communication_score REAL,
        resume_score REAL,
        interview_score REAL,
        assessed_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );
    CREATE TABLE IF NOT EXISTS learning_roadmaps(
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        week_number INTEGER,
        title TEXT,
        tasks TEXT,
        target_job_id INTEGER,
        FOREIGN KEY(user_id) REFERENCES users(id),
        FOREIGN KEY(target_job_id) REFERENCES jobs(id)
    );
    CREATE TABLE IF NOT EXISTS student_progress(
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        roadmap_id INTEGER,
        task TEXT,
        completed INTEGER DEFAULT 0,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(user_id) REFERENCES users(id),
        FOREIGN KEY(roadmap_id) REFERENCES learning_roadmaps(id)
    );
    CREATE TABLE IF NOT EXISTS eligibility_criteria(
        id INTEGER PRIMARY KEY,
        job_id INTEGER UNIQUE,
        min_cgpa REAL,
        max_backlogs INTEGER,
        eligible_departments TEXT,
        required_skills TEXT,
        graduation_year INTEGER,
        FOREIGN KEY(job_id) REFERENCES jobs(id)
    );
    CREATE TABLE IF NOT EXISTS students(
        id INTEGER PRIMARY KEY,
        user_id INTEGER UNIQUE,
        student_id TEXT UNIQUE,
        name TEXT,
        email TEXT,
        phone TEXT,
        department TEXT,
        cgpa REAL,
        backlogs INTEGER,
        graduation_year INTEGER,
        skills TEXT,
        resume_path TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );
    """)

    cols = {r[1] for r in c.execute("PRAGMA table_info(users)")}
    for name, definition in {
        "student_id": "TEXT", "phone": "TEXT", "department": "TEXT",
        "graduation_year": "INTEGER", "skills": "TEXT DEFAULT ''",
        "resume_path": "TEXT", "communication_score": "REAL",
        "aptitude_score": "REAL"
    }.items():
        if name not in cols:
            c.execute(f"ALTER TABLE users ADD COLUMN {name} {definition}")

    job_cols = {r[1] for r in c.execute("PRAGMA table_info(jobs)")}
    for name, definition in {
        "company_id": "INTEGER", "eligible_departments": "TEXT",
        "required_skills": "TEXT", "graduation_year": "INTEGER",
        "description": "TEXT"
    }.items():
        if name not in job_cols:
            c.execute(f"ALTER TABLE jobs ADD COLUMN {name} {definition}")

    app_cols = {r[1] for r in c.execute("PRAGMA table_info(applications)")}
    if "created_at" not in app_cols:
        c.execute("ALTER TABLE applications ADD COLUMN created_at TEXT")

    if not c.execute("SELECT 1 FROM users WHERE admin=1").fetchone():
        pw = os.environ.get("ADMIN_PASSWORD") or secrets.token_urlsafe(8)
        c.execute(
            "INSERT INTO users(name,email,password,admin,student_id,department) "
            "VALUES('Placement Officer','admin@campus.local',?,1,'ADMIN','Administration')",
            (generate_password_hash(pw),)
        )
        print(f"\n  Admin login: admin@campus.local / {pw}\n")

    if c.execute("SELECT COUNT(*) FROM aptitude_questions").fetchone()[0] == 0:
        c.executemany(
            "INSERT INTO aptitude_questions(category,question,options,answer,explanation) VALUES(?,?,?,?,?)",
            [
                ("Quantitative", "What is 15% of 240?", '["36","34","30","40"]', "36", "240 x 15/100 = 36"),
                ("Logical Reasoning", "What comes next: 2, 4, 8, 16, ?", '["24","30","32","18"]', "32", "Each term doubles."),
                ("Verbal Ability", "Choose the synonym of 'Rapid'.", '["Slow","Quick","Quiet","Old"]', "Quick", "Rapid means quick."),
            ]
        )

    c.execute("""
        INSERT OR IGNORE INTO students(user_id,student_id,name,email,phone,department,cgpa,backlogs,graduation_year,skills,resume_path)
        SELECT id,student_id,name,email,phone,department,cgpa,arrears,graduation_year,skills,resume_path
        FROM users WHERE admin=0
    """)
    c.commit()
    c.close()


def me():
    return db().execute("SELECT * FROM users WHERE id=?", (session.get("uid"),)).fetchone()


def login_required(admin=False):
    def deco(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            u = me()
            if not u:
                return redirect(url_for("login"))
            if bool(u["admin"]) != admin:
                return redirect(url_for("home"))
            return f(u, *args, **kwargs)
        return wrapper
    return deco

def signed_in(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        u=me()
        if not u: abort(401)
        return f(u,*args,**kwargs)
    return wrapper


@app.context_processor
def inject():
    session.setdefault("csrf", secrets.token_hex(16))
    return {"user": me(), "csrf": session["csrf"]}


@app.before_request
def check_csrf():
    if request.method == "POST":
        if request.path.startswith("/api/"):
            supplied = request.headers.get("X-CSRF-Token")
            if not supplied or not secrets.compare_digest(supplied, session.get("csrf") or ""):
                abort(400)
            return
        if request.content_type and "multipart/form-data" in request.content_type:
            supplied = request.form.get("csrf")
        else:
            supplied = request.form.get("csrf")
        if not supplied or not secrets.compare_digest(supplied, session.get("csrf") or ""):
            abort(400)


def profile_values(form):
    try:
        cgpa = float(form["cgpa"])
        arrears = int(form["arrears"])
    except (KeyError, ValueError):
        return None
    if 0 <= cgpa <= 10 and arrears >= 0:
        return cgpa, arrears
    return None


def effective_job(j):
    job=dict(j)
    criteria=db().execute("SELECT * FROM eligibility_criteria WHERE job_id=?",(job["id"],)).fetchone()
    if criteria:
        for source,target in (("min_cgpa","min_cgpa"),("max_backlogs","max_arrears"),
                              ("eligible_departments","eligible_departments"),("required_skills","required_skills"),
                              ("graduation_year","graduation_year")):
            if criteria[source] is not None: job[target]=criteria[source]
    return job

def eligible(u, j):
    j=effective_job(j)
    academic_ok = u["cgpa"] is not None and u["arrears"] is not None and u["cgpa"] >= (j["min_cgpa"] or 0) and u["arrears"] <= (j["max_arrears"] if j["max_arrears"] is not None else 99)
    dept_value = j["eligible_departments"] if "eligible_departments" in j.keys() else None
    dept_ok = not dept_value or dept_value.strip().lower() in ("all", "*") or (
        u["department"] and u["department"].lower() in [x.strip().lower() for x in dept_value.split(",")]
    )
    job_year = j["graduation_year"] if "graduation_year" in j.keys() else None
    year_ok = not job_year or u["graduation_year"] == job_year
    return bool(academic_ok and dept_ok and year_ok)


def missing_skills(u, j):
    j=effective_job(j)
    if not j["required_skills"]:
        return []
    current = {x.strip().lower() for x in (u["skills"] or "").split(",") if x.strip()}
    return [x.strip() for x in j["required_skills"].split(",") if x.strip().lower() not in current]


@app.route("/")
def home():
    u = me()
    if not u:
        return redirect(url_for("login"))
    return redirect(url_for("admin" if u["admin"] else "dashboard"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        p = profile_values(f)
        if not p or len(f["password"]) < 6 or not f["name"].strip():
            flash("Enter a valid name, CGPA (0-10), arrears and password.")
        else:
            try:
                cur = db().execute(
                    "INSERT INTO users(name,email,password,cgpa,arrears,student_id,phone,department,graduation_year,skills) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (
                        f["name"].strip(), f["email"].strip().lower(),
                        generate_password_hash(f["password"]), *p,
                        f.get("student_id", "").strip() or None,
                        f.get("phone", "").strip(),
                        f.get("department", "").strip(),
                        int(f["graduation_year"]) if f.get("graduation_year") else None,
                        f.get("skills", "").strip()
                    )
                )
                db().commit()
                uid = cur.lastrowid
                db().execute(
                    "INSERT INTO students(user_id,student_id,name,email,phone,department,cgpa,backlogs,graduation_year,skills) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (uid, f.get("student_id", "").strip() or f"STU{uid:04d}",
                     f["name"].strip(), f["email"].strip().lower(), f.get("phone", "").strip(),
                     f.get("department", "").strip(), p[0], p[1],
                     int(f["graduation_year"]) if f.get("graduation_year") else None,
                     f.get("skills", "").strip())
                )
                db().commit()
                session["uid"] = uid
                return redirect(url_for("dashboard"))
            except (sqlite3.IntegrityError, ValueError):
                flash("This email or student ID is already registered.")
    return render_template("auth.html", register=True)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = db().execute(
            "SELECT * FROM users WHERE email=?",
            (request.form["email"].strip().lower(),)
        ).fetchone()
        if u and check_password_hash(u["password"], request.form["password"]):
            session.clear()
            session["uid"] = u["id"]
            return redirect(url_for("home"))
        flash("Email or password is wrong.")
    return render_template("auth.html", register=False)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required()
def dashboard(u):
    jobs = db().execute(
        "SELECT * FROM jobs WHERE last_date>=date('now','localtime') "
        "ORDER BY last_date"
    ).fetchall()
    apps = db().execute(
        "SELECT a.status,a.job_id,j.company,j.role "
        "FROM applications a JOIN jobs j ON j.id=a.job_id "
        "WHERE user_id=? ORDER BY a.id DESC", (u["id"],)
    ).fetchall()
    interviews = db().execute(
        "SELECT i.*,j.company,j.role FROM interview_schedule i "
        "LEFT JOIN jobs j ON j.id=i.job_id "
        "WHERE i.user_id=? AND i.status!='Completed' "
        "ORDER BY i.interview_date,i.interview_time", (u["id"],)
    ).fetchall()
    readiness = db().execute(
        "SELECT * FROM readiness_scores WHERE user_id=? ORDER BY assessed_at DESC LIMIT 1",
        (u["id"],)
    ).fetchone()
    return render_template(
        "dashboard.html", jobs=jobs, apps=apps,
        applied={a["job_id"] for a in apps}, eligible=eligible,
        missing_skills=missing_skills, count=sum(eligible(u, j) for j in jobs),
        interviews=interviews, readiness=readiness, steps=STATUSES[:4]
    )


@app.post("/profile")
@login_required()
def profile(u):
    p = profile_values(request.form)
    if not p:
        flash("CGPA must be 0 to 10 and arrears 0 or more.")
        return redirect(url_for("dashboard"))
    try:
        graduation = int(request.form.get("graduation_year")) if request.form.get("graduation_year") else None
    except ValueError:
        graduation = u["graduation_year"]
    db().execute(
        "UPDATE users SET cgpa=?,arrears=?,phone=?,department=?,graduation_year=?,skills=?,"
        "communication_score=?,aptitude_score=? WHERE id=?",
        (p[0], p[1], request.form.get("phone", "").strip(),
         request.form.get("department", "").strip(), graduation,
         request.form.get("skills", "").strip(),
         request.form.get("communication_score") or None,
         request.form.get("aptitude_score") or None, u["id"])
    )
    db().execute(
        "UPDATE students SET cgpa=?,backlogs=?,phone=?,department=?,graduation_year=?,skills=? "
        "WHERE user_id=?",
        (p[0], p[1], request.form.get("phone", "").strip(),
         request.form.get("department", "").strip(), graduation,
         request.form.get("skills", "").strip(), u["id"])
    )
    db().commit()
    flash("Profile saved.")
    return redirect(url_for("dashboard"))


@app.post("/apply/<int:job_id>")
@login_required()
def apply(u, job_id):
    j = db().execute(
        "SELECT * FROM jobs WHERE id=? AND last_date>=date('now','localtime')",
        (job_id,)
    ).fetchone()
    if j and eligible(u, j):
        db().execute(
            "INSERT OR IGNORE INTO applications(user_id,job_id) VALUES(?,?)",
            (u["id"], job_id)
        )
        db().commit()
        from enhancements import sync_notifications
        sync_notifications(u)
        flash(f"Applied to {j['company']}.")
    else:
        flash("You are not eligible, or this drive is closed.")
    return redirect(url_for("dashboard"))


@app.route("/resume/upload", methods=["POST"])
@login_required()
def upload_resume(u):
    file = request.files.get("resume")
    if not file or not file.filename:
        flash("Choose a resume file.")
        return redirect(url_for("dashboard"))
    ext = file.filename.rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED_RESUMES:
        flash("Resume must be PDF, DOC, DOCX or TXT.")
        return redirect(url_for("dashboard"))
    filename = secure_filename(f"{u['id']}_{secrets.token_hex(8)}_{file.filename}")
    path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    file.save(path)
    db().execute("UPDATE users SET resume_path=? WHERE id=?", (filename, u["id"]))
    db().execute("UPDATE students SET resume_path=? WHERE user_id=?", (filename, u["id"]))
    db().commit()
    flash("Resume uploaded.")
    return redirect(url_for("dashboard"))


# --- Admin dashboard and management ---
@app.route("/admin")
@login_required(admin=True)
def admin(u):
    apps = db().execute(
        "SELECT a.id,a.status,s.name,s.cgpa,j.company,j.role "
        "FROM applications a JOIN users s ON s.id=a.user_id "
        "JOIN jobs j ON j.id=a.job_id ORDER BY a.id DESC"
    ).fetchall()
    students = db().execute(
        "SELECT * FROM users WHERE admin=0 ORDER BY name"
    ).fetchall()
    companies = db().execute("SELECT * FROM companies ORDER BY name").fetchall()
    jobs = db().execute("SELECT * FROM jobs ORDER BY last_date").fetchall()
    interviews = db().execute(
        "SELECT i.*,u.name,j.company,j.role FROM interview_schedule i "
        "JOIN users u ON u.id=i.user_id LEFT JOIN jobs j ON j.id=i.job_id "
        "ORDER BY i.interview_date,i.interview_time"
    ).fetchall()
    stats = {
        k: db().execute(q).fetchone()[0] for k, q in {
            "Students": "SELECT COUNT(*) FROM users WHERE admin=0",
            "Companies": "SELECT COUNT(*) FROM companies",
            "Drives": "SELECT COUNT(*) FROM jobs",
            "Applications": "SELECT COUNT(*) FROM applications",
            "Selected": "SELECT COUNT(*) FROM applications WHERE status='Selected'"
        }.items()
    }
    return render_template(
        "admin.html", apps=apps, stats=stats, statuses=STATUSES,
        students=students, companies=companies, jobs=jobs, interviews=interviews
    )


@app.post("/admin/student")
@login_required(admin=True)
def add_student(u):
    f = request.form
    p = profile_values(f)
    if not p or not f["name"].strip() or len(f["password"]) < 6:
        flash("Name, valid CGPA/arrears and a 6-character password are required.")
        return redirect(url_for("admin"))
    try:
        cur = db().execute(
            "INSERT INTO users(name,email,password,cgpa,arrears,student_id,phone,department,graduation_year,skills) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (f["name"].strip(), f["email"].strip().lower(), generate_password_hash(f["password"]),
             p[0], p[1], f["student_id"].strip() or None, f.get("phone", "").strip(),
             f.get("department", "").strip(),
             int(f["graduation_year"]) if f.get("graduation_year") else None,
             f.get("skills", "").strip())
        )
        db().execute(
            "INSERT INTO students(user_id,student_id,name,email,phone,department,cgpa,backlogs,graduation_year,skills) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (cur.lastrowid, f["student_id"].strip() or f"STU{cur.lastrowid:04d}",
             f["name"].strip(), f["email"].strip().lower(), f.get("phone", "").strip(),
             f.get("department", "").strip(), p[0], p[1],
             int(f["graduation_year"]) if f.get("graduation_year") else None,
             f.get("skills", "").strip())
        )
        db().commit()
        flash("Student added.")
    except (sqlite3.IntegrityError, ValueError):
        flash("Email or student ID already exists.")
    return redirect(url_for("admin"))


@app.post("/admin/student/delete/<int:student_id>")
@login_required(admin=True)
def delete_student(u, student_id):
    flash("Student records are retained to protect placement history.")
    return redirect(url_for("admin"))


@app.post("/admin/company")
@login_required(admin=True)
def add_company(u):
    f = request.form
    if not f["name"].strip():
        flash("Company name is required.")
    else:
        db().execute(
            "INSERT INTO companies(company_id,name,location,industry,website,description) "
            "VALUES(?,?,?,?,?,?)",
            (f.get("company_id", "").strip() or None, f["name"].strip(),
             f.get("location", "").strip(), f.get("industry", "").strip(),
             f.get("website", "").strip(), f.get("description", "").strip())
        )
        db().commit()
        flash("Company added.")
    return redirect(url_for("admin"))


@app.post("/admin/company/delete/<int:company_id>")
@login_required(admin=True)
def delete_company(u, company_id):
    flash("Company records are retained to protect placement history.")
    return redirect(url_for("admin"))


@app.post("/admin/job")
@login_required(admin=True)
def add_job(u):
    f = request.form
    company = db().execute("SELECT id FROM companies WHERE name=?", (f["company"].strip(),)).fetchone()
    if not company:
        flash("Choose a registered company.")
        return redirect(url_for("admin"))
    cur = db().execute(
        "INSERT INTO jobs(company,role,package,min_cgpa,max_arrears,last_date,"
        "eligible_departments,required_skills,graduation_year,description,company_id) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (f["company"].strip(), f["role"].strip(), f["package"].strip(),
         float(f["min_cgpa"]), int(f["max_arrears"]), f["last_date"],
         f.get("eligible_departments", "").strip(), f.get("required_skills", "").strip(),
         int(f["graduation_year"]) if f.get("graduation_year") else None,
         f.get("description", "").strip(), company["id"])
    )
    db().execute(
        "INSERT OR REPLACE INTO eligibility_criteria(job_id,min_cgpa,max_backlogs,"
        "eligible_departments,required_skills,graduation_year) VALUES(?,?,?,?,?,?)",
        (cur.lastrowid, float(f["min_cgpa"]), int(f["max_arrears"]),
         f.get("eligible_departments", "").strip(), f.get("required_skills", "").strip(),
         int(f["graduation_year"]) if f.get("graduation_year") else None)
    )
    db().commit()
    flash("Drive/job role added.")
    return redirect(url_for("admin"))


@app.post("/admin/status/<int:app_id>")
@login_required(admin=True)
def set_status(u, app_id):
    if request.form["status"] in STATUSES:
        db().execute(
            "UPDATE applications SET status=? WHERE id=?",
            (request.form["status"], app_id)
        )
        db().commit()
        target=db().execute("SELECT u.* FROM users u JOIN applications a ON a.user_id=u.id WHERE a.id=?",(app_id,)).fetchone()
        if target:
            from enhancements import sync_notifications
            sync_notifications(target)
        flash("Status updated.")
    return redirect(url_for("admin"))


@app.post("/admin/interview")
@login_required(admin=True)
def add_interview(u):
    f = request.form
    db().execute(
        "INSERT INTO interview_schedule(user_id,job_id,interview_date,interview_time,"
        "interview_type,status) VALUES(?,?,?,?,?,?)",
        (int(f["user_id"]), int(f["job_id"]) if f.get("job_id") else None,
         f["interview_date"], f["interview_time"], f["interview_type"],
         f.get("status", "Scheduled"))
    )
    db().commit()
    target=db().execute("SELECT * FROM users WHERE id=? AND admin=0",(int(f["user_id"]),)).fetchone()
    if target:
        from enhancements import sync_notifications
        sync_notifications(target)
    flash("Interview scheduled.")
    return redirect(url_for("admin"))


# --- AI assistant, preparation and readiness ---
def detect_language(text):
    tamil_marks = "அஆஇஈஉஊஎஏஐஒஓஔகஙசஜஞடணதநபமயரலவழளறன"
    return "ta" if any(ch in text for ch in tamil_marks) else "en"


def general_answer(query, lang):
    q = query.lower()
    answers_en = [
        ("campus placement", "Campus placement is a college-managed recruitment process where companies interview eligible students for jobs."),
        ("tcs", "TCS recruitment commonly includes an online test, interview stages and an offer. Exact rounds and criteria must come from the registered company/job record."),
        ("python interview", "Review Python basics, collections, functions, OOP, exceptions, comprehensions and practical coding problems."),
        ("aptitude", "Aptitude preparation covers quantitative, logical reasoning and verbal ability. Practice timed questions and review explanations."),
        ("communication", "Improve communication by reading daily, practicing mock questions aloud, recording yourself and seeking feedback."),
        ("mock interview", "Use the mock interview module to answer generated questions, then review the feedback and improve weak areas."),
        ("resume", "Keep the resume one page for an entry-level role, use measurable achievements, tailor skills to the job, and verify every claim."),
        ("salary", "Compare the total annual package, fixed pay, variable pay, location allowance and bonding terms before deciding."),
        ("group discussion", "For group discussions, introduce an organized view, support it with facts, include teammates and conclude respectfully."),
        ("hr interview", "Prepare structured answers for Tell me about yourself, strengths, weaknesses, goals and why the company should hire you."),
    ]
    for key, answer in answers_en:
        if key in q:
            if lang == "ta":
                return answer + " இதைத் தமிழில் மேலும் தெளிவாகப் பயிற்சி செய்யலாம்."
            return answer
    if lang == "ta":
        return "இந்த கேள்வியைப் பதிலளிக்க பொது placement வழிகாட்டலாகத் தேர்ந்தெடுக்கப்பட்டு இருக்கிறீர்கள். மாணவர் பெயர் அல்லது student ID கொடுத்தால் அவரின் database தகவலைப் பார்க்க முடியும்."
    return "For verified student-specific information, include or log in with a registered student account. This general guidance can help with placement preparation, eligibility concepts and interview practice."


def llm_answer(prompt):
    api_key = os.environ.get("LLM_API_KEY")
    endpoint = os.environ.get("LLM_API_URL")
    model = os.environ.get("LLM_MODEL")
    if not api_key or not endpoint:
        return None
    payload = json.dumps({"model": model or "gpt-4o-mini", "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(endpoint, data=payload, headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.loads(r.read().decode())
        if "choices" in data:
            return data["choices"][0]["message"]["content"]
        if "output_text" in data:
            return data["output_text"]
    except Exception:
        return None
    return None


@app.route("/api/chat", methods=["POST"])
@signed_in
def chat(u):
    data = request.get_json(silent=True) or {}
    query = data.get("message") or ""
    if not isinstance(query, str) or len(query)>500: return jsonify(error="Invalid message."), 400
    query = query.strip()
    lang = data.get("language")
    if lang not in ("en", "ta"):
        lang = detect_language(query)
    if not query:
        return jsonify({"error": "Message is required"}), 400

    if u["admin"]:
        from enhancements import officer_query
        response=officer_query()
        data=response.get_json()
        db().execute("INSERT INTO chat_history(user_id,role,message,language) VALUES(?,?,?,?)",
                     (u["id"],"user",query,lang))
        db().execute("INSERT INTO chat_history(user_id,role,message,language) VALUES(?,?,?,?)",
                     (u["id"],"assistant",data.get("answer",""),lang))
        db().commit()
        return jsonify({**data,"language":lang})

    q = query.lower()
    answer = None
    if any(k in q for k in ("eligible", "eligibility", "minimum cgpa", "not eligible", "நான் eligible", "தகுதி")):
        jobs = db().execute(
            "SELECT * FROM jobs WHERE last_date>=date('now','localtime')"
        ).fetchall()
        eligible_jobs = [j for j in jobs if eligible(u, j)]
        names = ", ".join(j["company"] + " - " + j["role"] for j in eligible_jobs)
        answer = (
            f"நீங்கள் தகுதியான job roles: {names or 'இல்லை'}. இது பதிவு செய்யப்பட்ட student மற்றும் job தரவை அடிப்படையாக கொண்டது."
            if lang == "ta" else
            f"You are academically eligible for: {names or 'No registered open job roles'}. This result uses the saved student and job criteria."
        )
    elif any(k in q for k in ("next interview", "interview", "interview eppo", "எப்போது")):
        i = db().execute(
            "SELECT i.*,j.company,j.role FROM interview_schedule i "
            "LEFT JOIN jobs j ON j.id=i.job_id "
            "WHERE i.user_id=? AND i.status!='Completed' "
            "AND date(i.interview_date)>=date('now','localtime') "
            "ORDER BY i.interview_date,i.interview_time LIMIT 1",
            (u["id"],)
        ).fetchone()
        if i:
            answer = (
                f"அடுத்த interview {i['interview_date']} அன்று {i['interview_time']}, {i['company'] or 'கம்பெனி'} - {i['role'] or i['interview_type']}."
                if lang == "ta" else
                f"Your next interview is on {i['interview_date']} at {i['interview_time']} for {i['company'] or 'the company'} - {i['role'] or i['interview_type']}."
            )
        else:
            answer = "பதிவு செய்யப்பட்ட வரவிருக்கும் interview இல்லை." if lang == "ta" else "You have no upcoming interview in the registered schedule."
    elif any(k in q for k in ("application status", "applications", "application")):
        rows = db().execute(
            "SELECT a.status,j.company,j.role FROM applications a "
            "JOIN jobs j ON j.id=a.job_id WHERE a.user_id=? ORDER BY a.id DESC",
            (u["id"],)
        ).fetchall()
        if rows:
            text = "; ".join(f"{r['company']} {r['role']}: {r['status']}" for r in rows)
            answer = f"உங்கள் application status: {text}" if lang == "ta" else f"Your application status: {text}"
        else:
            answer = "பதிவு செய்யப்பட்ட applications இல்லை." if lang == "ta" else "You have no registered applications."
    elif any(k in q for k in ("why am i not eligible", "why not eligible", "eligibility for", "தகுதி இல்லை")):
        for j in db().execute("SELECT * FROM jobs").fetchall():
            if j["company"].lower() in q or j["role"].lower() in q:
                reasons = []
                if u["cgpa"] < (j["min_cgpa"] or 0):
                    reasons.append(f"CGPA is below {j['min_cgpa']}")
                if u["arrears"] > (j["max_arrears"] if j["max_arrears"] is not None else 99):
                    reasons.append(f"backlogs exceed {j['max_arrears']}")
                missing = missing_skills(u, j)
                if missing:
                    reasons.append("missing skills: " + ", ".join(missing))
                if not reasons:
                    reasons.append("no academic or listed-skill mismatch found")
                answer = ("காரணங்கள்: " if lang == "ta" else "Reasons: ") + "; ".join(reasons)
                break
        if not answer:
            answer = "கம்பெனி அல்லது job name குறிப்பிடுங்கள்." if lang == "ta" else "Name the company or job role to compare it with your registered profile."
    else:
        answer = llm_answer(
            "You are a campus placement assistant for a college student. "
            f"The student profile is CGPA {u['cgpa']}, arrears {u['arrears']}, department {u['department'] or 'not set'}, "
            f"skills {u['skills'] or 'not set'}, and graduation year {u['graduation_year'] or 'not set'}. "
            f"Answer accurately in {'Tamil' if lang == 'ta' else 'English'} and keep it practical. "
            f"For company-specific eligibility, refer to the registered criteria rather than assuming policy. Question: {query}"
        ) or general_answer(query, lang)

    db().execute(
        "INSERT INTO chat_history(user_id,role,message,language) VALUES(?,?,?,?)",
        (u["id"], "user", query, lang)
    )
    db().execute(
        "INSERT INTO chat_history(user_id,role,message,language) VALUES(?,?,?,?)",
        (u["id"], "assistant", answer, lang)
    )
    db().commit()
    return jsonify({"answer": answer, "language": lang})


@app.route("/api/chat/history")
@signed_in
def chat_history(u):
    rows = db().execute(
        "SELECT role,message,language,created_at FROM chat_history "
        "WHERE user_id=? ORDER BY id DESC LIMIT 50", (u["id"],)
    ).fetchall()
    return jsonify([dict(r) for r in reversed(rows)])


@app.route("/preparation")
@login_required()
def preparation(u):
    questions = db().execute("SELECT * FROM aptitude_questions ORDER BY category").fetchall()
    questions = [
        dict(q, options=json.loads(q["options"] or "[]"))
        for q in questions
    ]
    return render_template("preparation.html", questions=questions)


@app.route("/api/mock/start", methods=["POST"])
@login_required()
def mock_start(u):
    data = request.get_json(silent=True) or {}
    topic = (data.get("topic") or "Python").strip()
    questions = {
        "Python": "Explain Python decorators and give one practical use.",
        "SQL": "How would you find duplicate records in a SQL table?",
        "HR": "Tell me about yourself.",
        "DSA": "Explain the difference between a stack and a queue.",
    }
    question = questions.get(topic, questions["Python"])
    return jsonify({"question": question})


@app.route("/api/mock/evaluate", methods=["POST"])
@login_required()
def mock_evaluate(u):
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()
    answer = (data.get("answer") or "").strip()
    if not answer:
        return jsonify({"error": "Answer is required"}), 400
    words = len(answer.split())
    score = min(100, 40 + words * 2)
    feedback = (
        "Good start. Add a concrete example and clearly explain trade-offs."
        if score < 80 else
        "Strong response. Include a concise example and summarize your key point."
    )
    db().execute(
        "INSERT INTO mock_interview(user_id,question,answer,feedback,score) "
        "VALUES(?,?,?,?,?)",
        (u["id"], question, answer, feedback, score)
    )
    db().commit()
    return jsonify({"score": score, "feedback": feedback})


def readiness_level(score):
    if score is None:
        return "Insufficient data"
    if score >= 80:
        return "Placement Ready"
    if score >= 60:
        return "Moderately Ready"
    if score >= 40:
        return "Beginner"
    return "Needs Improvement"


@app.route("/readiness")
@login_required()
def readiness(u):
    scores = db().execute(
        "SELECT * FROM readiness_scores WHERE user_id=? ORDER BY assessed_at DESC",
        (u["id"],)
    ).fetchall()
    scores = [dict(row) for row in scores]
    roadmaps = db().execute(
        "SELECT * FROM learning_roadmaps WHERE user_id=? ORDER BY week_number",
        (u["id"],)
    ).fetchall()
    progress = db().execute(
        "SELECT * FROM student_progress WHERE user_id=? ORDER BY updated_at DESC",
        (u["id"],)
    ).fetchall()
    jobs = db().execute("SELECT * FROM jobs").fetchall()
    return render_template(
        "readiness.html", scores=scores, roadmaps=roadmaps,
        progress=progress, jobs=jobs, eligible=eligible,
        missing_skills=missing_skills, readiness_level=readiness_level
    )


@app.post("/api/readiness/assess")
@login_required()
def assess_readiness(u):
    data = request.get_json(silent=True) or {}
    academic_available = u["cgpa"] is not None
    cgpa_score = min(100, (u["cgpa"] or 0) * 10)
    if u["arrears"]:
        cgpa_score = max(0, cgpa_score - u["arrears"] * 10)

    skills = [x.strip() for x in (u["skills"] or "").split(",") if x.strip()]
    technical_available = bool(skills)
    technical_score = min(100, len(skills) * 20) if technical_available else None

    aptitude_available = u["aptitude_score"] is not None
    aptitude_score = float(u["aptitude_score"]) if aptitude_available else None
    communication_available = u["communication_score"] is not None
    communication_score = float(u["communication_score"]) if communication_available else None

    resume_row = db().execute("SELECT result FROM resume_analyses WHERE user_id=? ORDER BY id DESC LIMIT 1",(u["id"],)).fetchone()
    resume_score = json.loads(resume_row["result"])["score"] if resume_row else None
    interview_row = db().execute(
        "SELECT AVG(score) FROM mock_interview WHERE user_id=?", (u["id"],)
    ).fetchone()
    interview_score = round(interview_row[0], 1) if interview_row and interview_row[0] is not None else None
    interview_available = interview_score is not None

    available = [
        (cgpa_score if academic_available else None),
        technical_score, aptitude_score, communication_score,
        resume_score, interview_score
    ]
    available = [x for x in available if x is not None]
    if not available:
        overall = None
    else:
        overall = round(sum(available) / len(available), 1)

    cur = db().execute(
        "INSERT INTO readiness_scores(user_id,overall_score,academic_score,"
        "technical_score,aptitude_score,communication_score,resume_score,interview_score) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (u["id"], overall, cgpa_score if academic_available else None,
         technical_score, aptitude_score, communication_score,
         resume_score, interview_score)
    )
    score_id = cur.lastrowid

    # Keep prior roadmap progress when reassessing.
    has_general_plan = db().execute(
        "SELECT 1 FROM learning_roadmaps WHERE user_id=? AND target_job_id IS NULL", (u["id"],)
    ).fetchone()
    if not has_general_plan:
        weeks = [
            ("Week 1", "Strengthen core fundamentals", "Python fundamentals,SQL basics,Aptitude practice"),
            ("Week 2", "Build technical foundations", "Data Structures,Logical reasoning,Communication practice"),
            ("Week 3", "Prepare for interviews", "Technical questions,HR answers,Resume improvement"),
            ("Week 4", "Final placement simulation", "AI mock interviews,Company preparation,Readiness reassessment"),
        ]
        for index, (title, _label, tasks) in enumerate(weeks, 1):
            road = db().execute(
                "INSERT INTO learning_roadmaps(user_id,week_number,title,tasks,target_job_id) "
                "VALUES(?,?,?,?,NULL)",
                (u["id"], index, title, tasks)
            )
            for task in tasks.split(","):
                db().execute(
                    "INSERT INTO student_progress(user_id,roadmap_id,task,completed) "
                    "VALUES(?,?,?,0)",
                    (u["id"], road.lastrowid, task)
                )
    db().commit()
    return jsonify({
        "score": overall,
        "level": readiness_level(overall),
        "components": {
            "academic": cgpa_score if academic_available else None,
            "technical": technical_score,
            "aptitude": aptitude_score,
            "communication": communication_score,
            "resume": resume_score,
            "mock_interview": interview_score
        }
    })


@app.post("/api/progress/<int:progress_id>")
@login_required()
def update_progress(u, progress_id):
    data = request.get_json(silent=True) or {}
    completed = 1 if data.get("completed") else 0
    db().execute(
        "UPDATE student_progress SET completed=?,updated_at=CURRENT_TIMESTAMP "
        "WHERE id=? AND user_id=?",
        (completed, progress_id, u["id"])
    )
    db().commit()
    return jsonify({"success": True})


@app.post("/api/chat/tamil-voice")
@signed_in
def chat_tamil_voice(u):
    from flask import Response
    data=request.get_json(silent=True) or {}
    text=data.get("text","") if isinstance(data,dict) else ""
    if not isinstance(text,str) or not text.strip() or len(text)>3000:
        return jsonify(error="Voice text must contain 1 to 3000 characters."),400
    if data.get("consent") is not True:
        return jsonify(error="Online voice consent is required."),400
    try:
        from voice_output import render_tamil
        audio=render_tamil(text)
    except ImportError:
        return jsonify(error="Install the voice dependency from requirements.txt and restart."),503
    except Exception:
        return jsonify(error="Microsoft speech service is unavailable. Check your internet connection and try again."),502
    return Response(audio,mimetype="audio/mpeg",headers={"Cache-Control":"no-store"})


@app.get("/api/chat/voice-capabilities")
@signed_in
def chat_voice_capabilities(u):
    return jsonify(transcription=bool(os.environ.get("TRANSCRIPTION_API_KEY")))


@app.post("/api/chat/transcribe")
@signed_in
def chat_transcribe(u):
    key=os.environ.get("TRANSCRIPTION_API_KEY")
    if not key:
        return jsonify(error="Server transcription is not configured."), 503
    audio=request.files.get("audio")
    if not audio or not audio.mimetype.startswith("audio/"):
        return jsonify(error="A valid audio recording is required."), 400
    content=audio.read(5*1024*1024+1)
    if not content or len(content)>5*1024*1024:
        return jsonify(error="Audio must be under 5 MB."), 400
    ext={"audio/webm":"webm","audio/ogg":"ogg","audio/mp4":"m4a","audio/wav":"wav"}.get(audio.mimetype,"webm")
    boundary="placement-"+secrets.token_hex(16)
    model=os.environ.get("TRANSCRIPTION_MODEL","whisper-1")
    if not model.replace("-","").replace(".","").replace("_","").isalnum():
        return jsonify(error="Invalid transcription configuration."), 503
    nl=bytes((13,10))
    first=f'--{boundary}' + chr(13)+chr(10) + 'Content-Disposition: form-data; name="model"' + chr(13)+chr(10)+chr(13)+chr(10) + model + chr(13)+chr(10)
    second=f'--{boundary}' + chr(13)+chr(10) + f'Content-Disposition: form-data; name="file"; filename="recording.{ext}"' + chr(13)+chr(10) + f'Content-Type: {audio.mimetype}' + chr(13)+chr(10)+chr(13)+chr(10)
    body=(first+second).encode()+content+nl+f'--{boundary}--'.encode()+nl
    url=os.environ.get("TRANSCRIPTION_API_URL","https://api.openai.com/v1/audio/transcriptions")
    req=urllib.request.Request(url,data=body,headers={"Authorization":"Bearer "+key,
        "Content-Type":"multipart/form-data; boundary="+boundary},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=40) as response:
            result=json.loads(response.read().decode("utf-8"))
        return jsonify(text=str(result.get("text",""))[:500])
    except Exception:
        return jsonify(error="Transcription service could not be reached. Please try again."), 502


from enhancements import configure, migrate
configure(app, db, eligible, missing_skills, llm_answer, effective_job)
if not os.environ.get("MYSQL_HOST"):
    init_db()
    from contextlib import closing
    with closing(sqlite3.connect(DB)) as migration_connection:
        migrate(migration_connection)

@app.errorhandler(400)
@app.errorhandler(401)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(413)
def workspace_error(error):
    if request.path.startswith("/api/"):
        return jsonify(error=error.description), error.code
    return error

if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", 5000)), debug=os.environ.get("FLASK_DEBUG") == "1")
