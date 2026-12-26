"""Placement workspace extensions. All student records are scoped to the signed-in user."""
import io
import csv
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from flask import Blueprint, abort, jsonify, render_template, request, send_file, session, Response

bp = Blueprint("workspace", __name__)
execution_slots=threading.BoundedSemaphore(2)

SCHEMA = """
CREATE TABLE IF NOT EXISTS resume_analyses (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 job_id INTEGER REFERENCES jobs(id), filename TEXT NOT NULL, extracted_text TEXT NOT NULL,
 result TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS ix_resume_user ON resume_analyses(user_id,id);
CREATE TABLE IF NOT EXISTS gap_analyses (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 job_id INTEGER NOT NULL REFERENCES jobs(id), result TEXT NOT NULL,
 created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS ix_gap_user ON gap_analyses(user_id,id);
CREATE TABLE IF NOT EXISTS notifications (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 event_key TEXT NOT NULL, message TEXT NOT NULL, kind TEXT NOT NULL,
 read_at TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(user_id,event_key));
CREATE TABLE IF NOT EXISTS notification_preferences (
 user_id INTEGER PRIMARY KEY REFERENCES users(id), opportunities INTEGER NOT NULL DEFAULT 1,
 interviews INTEGER NOT NULL DEFAULT 1, applications INTEGER NOT NULL DEFAULT 1,
 learning INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS career_preferences (
 user_id INTEGER PRIMARY KEY REFERENCES users(id), interests TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS coding_questions (
 id INTEGER PRIMARY KEY, title TEXT NOT NULL UNIQUE, topic TEXT NOT NULL,
 difficulty TEXT NOT NULL, description TEXT NOT NULL, tests TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS coding_submissions (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 question_id INTEGER NOT NULL REFERENCES coding_questions(id), language TEXT NOT NULL,
 source TEXT NOT NULL, result TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS ix_coding_user ON coding_submissions(user_id,id);
CREATE TABLE IF NOT EXISTS voice_sessions (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 prompt TEXT NOT NULL, transcript TEXT NOT NULL, duration REAL NOT NULL,
 audio BLOB NOT NULL, mime TEXT NOT NULL, result TEXT NOT NULL,
 created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS ix_voice_user ON voice_sessions(user_id,id);
"""

QUESTIONS = [
 ("Sum of integers", "Basics", "Easy", "Read one line of space-separated integers. Print their sum.",
  [["1 2 3\n","6"],["-4 4 0\n","0"],["12 8\n","20"]]),
 ("Reverse words", "Strings", "Easy", "Read one line of words. Print the words in reverse order, separated by single spaces.",
  [["hello world\n","world hello"],["one two three\n","three two one"],["solo\n","solo"]]),
 ("First unique character", "Hash maps", "Medium", "Read a string of lowercase letters. Print the first character occurring once, or -1 if none exists.",
  [["swiss\n","w"],["aabb\n","-1"],["aabc\n","b"]]),
 ("Longest increasing subsequence", "Dynamic programming", "Hard",
  "Read a line of integers. Print the length of the longest strictly increasing subsequence.",
  [["10 9 2 5 3 7 101 18\n","4"],["3 3 3\n","1"],["1 2 3\n","3"]])
]

SKILLS = ["Python","Java","JavaScript","TypeScript","C++","C#","C","SQL","HTML","CSS",
          "React","Flask","Django","Docker","Git","AWS","Linux","DSA","Machine Learning",
          "Data Analysis","Excel","Power BI","Communication","Teamwork","Leadership",
          "Problem Solving","Time Management","Presentation"]
RESOURCES = {
 "Python":"https://docs.python.org/3/tutorial/", "Java":"https://dev.java/learn/",
 "SQL":"https://www.postgresql.org/docs/current/tutorial.html",
 "JavaScript":"https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide",
 "Communication":"https://www.toastmasters.org/resources/public-speaking-tips",
 "Git":"https://git-scm.com/book/en/v2", "Docker":"https://docs.docker.com/get-started/",
 "DSA":"https://visualgo.net/en", "HTML":"https://developer.mozilla.org/en-US/docs/Learn_web_development",
 "CSS":"https://developer.mozilla.org/en-US/docs/Learn_web_development"
}

def configure(app, database, eligibility, missing, language_model=None, normalize_job=None):
    global db, eligible, missing_skills, llm, effective_job
    db, eligible, missing_skills = database, eligibility, missing
    llm=language_model
    effective_job=normalize_job
    app.register_blueprint(bp)

def migrate(conn):
    conn.executescript(SCHEMA)
    conn.execute("""UPDATE jobs SET company_id=(SELECT id FROM companies WHERE name=jobs.company LIMIT 1)
                    WHERE company_id IS NULL""")
    conn.execute("""INSERT OR IGNORE INTO eligibility_criteria
                    (job_id,min_cgpa,max_backlogs,eligible_departments,required_skills,graduation_year)
                    SELECT id,min_cgpa,max_arrears,eligible_departments,required_skills,graduation_year FROM jobs""")
    for title, topic, difficulty, desc, tests in QUESTIONS:
        conn.execute("INSERT OR IGNORE INTO coding_questions(title,topic,difficulty,description,tests) VALUES(?,?,?,?,?)",
                     (title,topic,difficulty,desc,json.dumps(tests)))
    conn.commit()

def current(admin=False):
    u = db().execute("SELECT * FROM users WHERE id=?", (session.get("uid"),)).fetchone()
    if not u: abort(401)
    if bool(u["admin"]) != admin: abort(403)
    return u

def split(value):
    return [x.strip() for x in (value or "").split(",") if x.strip()]

def found_skills(text):
    return [s for s in SKILLS if re.search(r"(?<![\w+#])"+re.escape(s)+r"(?![\w+#])", text, re.I)]

def match(skills, required):
    have = {s.lower() for s in skills}
    return round(100 * sum(s.lower() in have for s in required)/len(required)) if required else None

def similarity(profile, description):
    """TF-IDF cosine similarity across the two documents."""
    from collections import Counter
    import math
    docs=[Counter(re.findall(r"[a-z0-9+#]+",s.lower())) for s in (profile,description)]
    terms=set(docs[0])|set(docs[1])
    vectors=[{t:(1+math.log(d[t]))*(1+math.log(3/(1+sum(t in x for x in docs)))) for t in d} for d in docs]
    norm=[math.sqrt(sum(v*v for v in d.values())) for d in vectors]
    return round(100*sum(vectors[0].get(t,0)*vectors[1].get(t,0) for t in terms)/(norm[0]*norm[1])) if all(norm) else 0

def eligibility_reasons(u,j):
    j=effective_job(j); reasons=[]
    if u["cgpa"] is None or u["cgpa"]<(j["min_cgpa"] or 0): reasons.append("Minimum CGPA "+str(j["min_cgpa"] or 0))
    if u["arrears"] is None or u["arrears"]>(j["max_arrears"] if j["max_arrears"] is not None else 99):
        reasons.append("Maximum backlogs "+str(j["max_arrears"]))
    depts=split(j["eligible_departments"])
    if depts and not any(d.lower() in ("all","*") for d in depts) and (u["department"] or "").lower() not in {d.lower() for d in depts}:
        reasons.append("Eligible departments: "+", ".join(depts))
    if j["graduation_year"] and u["graduation_year"]!=j["graduation_year"]:
        reasons.append("Graduation year "+str(j["graduation_year"]))
    return reasons

def gap_result(u, j):
    j=effective_job(j)
    have = split(u["skills"])
    row = db().execute("SELECT result FROM resume_analyses WHERE user_id=? ORDER BY id DESC LIMIT 1",(u["id"],)).fetchone()
    if row: have += json.loads(row["result"]).get("skills", [])
    required = split(j["required_skills"])
    levels = {r["skill"].lower(): (r["level"] or "").lower() for r in db().execute(
        "SELECT skill,level FROM student_skills WHERE user_id=?",(u["id"],))}
    acquired, partial, missing = [], [], []
    for s in required:
        if levels.get(s.lower()) == "partial": partial.append(s)
        elif levels.get(s.lower()) == "missing": missing.append(s)
        elif s.lower() in {x.lower() for x in have} or levels.get(s.lower()) == "acquired": acquired.append(s)
        else: missing.append(s)
    return {"match":match(acquired,required),"acquired":acquired,"partial":partial,"missing":missing,
            "roadmap":[{"skill":s,"week":i+1,"resource":RESOURCES.get(s,
              "https://www.google.com/search?q="+__import__("urllib.parse",fromlist=["quote"]).quote(s+" official learning documentation"))}
              for i,s in enumerate(partial+missing)]}

def sync_notifications(u):
    conn=db()
    pref=conn.execute("SELECT * FROM notification_preferences WHERE user_id=?",(u["id"],)).fetchone()
    def emit(key, message, kind):
        if not pref or pref[kind]:
            conn.execute("INSERT OR IGNORE INTO notifications(user_id,event_key,message,kind) VALUES(?,?,?,?)",
                         (u["id"],key,message,kind))
    for j in conn.execute("SELECT * FROM jobs WHERE last_date>=date('now','localtime')"):
        emit("job:"+str(j["id"]),f"New opportunity: {j['company']} · {j['role']}. Deadline {j['last_date']}.","opportunities")
        if eligible(u,j):
            emit("eligible:"+str(j["id"]),f"You meet the academic criteria for {j['company']} · {j['role']}.","opportunities")
        from datetime import date, timedelta
        try:
            deadline=date.fromisoformat(j["last_date"])
            if date.today()<=deadline<=date.today()+timedelta(days=7):
                emit("deadline:"+str(j["id"])+":"+j["last_date"],f"{j['company']} applications close on {j['last_date']}.","opportunities")
        except (TypeError,ValueError): pass
    for r in conn.execute("SELECT * FROM interview_schedule WHERE user_id=? AND status='Scheduled'",(u["id"],)):
        emit("interview:"+str(r["id"]),f"Interview scheduled for {r['interview_date']} at {r['interview_time']}.","interviews")
    for r in conn.execute("SELECT a.id,a.status,j.company FROM applications a JOIN jobs j ON j.id=a.job_id WHERE a.user_id=?",(u["id"],)):
        emit("application:"+str(r["id"])+":"+r["status"],f"{r['company']} application: {r['status']}.","applications")
    r=conn.execute("SELECT id,result FROM gap_analyses WHERE user_id=? ORDER BY id DESC LIMIT 1",(u["id"],)).fetchone()
    if r and json.loads(r["result"])["missing"]:
        emit("gap:"+str(r["id"]),"Your skill roadmap has new learning goals.","learning")
    conn.commit()

@bp.get("/api/workspace/unread")
def unread():
    u=current()
    sync_notifications(u)
    count=db().execute("SELECT COUNT(*) FROM notifications WHERE user_id=? AND read_at IS NULL",(u["id"],)).fetchone()[0]
    return jsonify(count=count)

@bp.get("/workspace/<section>")
def page(section):
    if section in ("analytics","officer","office-notifications"): u=current(True)
    else: u=current()
    allowed = ("recommendations","resume","skills","learning","coding","voice","notifications","analytics","officer","office-notifications")
    if section not in allowed: abort(404)
    return render_template("workspace.html", section=section, user=u)

@bp.get("/api/workspace/<section>")
def read(section):
    if section in ("analytics","officer","office-notifications"): u=current(True)
    else: u=current()
    conn=db(); uid=u["id"]
    if section=="recommendations":
        rows=[]
        pref=conn.execute("SELECT interests FROM career_preferences WHERE user_id=?",(uid,)).fetchone()
        resume=conn.execute("SELECT extracted_text FROM resume_analyses WHERE user_id=? ORDER BY id DESC LIMIT 1",(uid,)).fetchone()
        profile=(u["skills"] or "")+" "+(u["department"] or "")+" "+(pref[0] if pref else "")+" "+(resume[0] if resume else "")
        for raw in conn.execute("SELECT * FROM jobs WHERE last_date>=date('now','localtime')"):
            j=effective_job(raw)
            gap=gap_result(u,j)
            semantic=similarity(profile," ".join(str(j[k] or "") for k in ("role","description","required_skills")))
            score=round(.75*gap["match"]+.25*semantic) if gap["match"] is not None else semantic
            rows.append({"id":j["id"],"company":j["company"],"role":j["role"],"eligible":bool(eligible(u,j)),
                         "match":score,"skill_match":gap["match"],"text_similarity":semantic,"missing":gap["missing"],"partial":gap["partial"],
                         "eligibility_gaps":eligibility_reasons(u,j),
                         "requirements":f"CGPA ≥ {j['min_cgpa']}, backlogs ≤ {j['max_arrears']}",
                         "department":j["eligible_departments"],"reason":"Academic criteria met" if eligible(u,j) else "Academic criteria not met"})
        return jsonify(sorted(rows,key=lambda r:(r["eligible"],r["match"] or 0),reverse=True))
    if section=="resume":
        return jsonify([{"id":r["id"],"filename":r["filename"],"created_at":r["created_at"],"result":json.loads(r["result"])}
          for r in conn.execute("SELECT * FROM resume_analyses WHERE user_id=? ORDER BY id DESC",(uid,))])
    if section=="skills":
        return jsonify([{"id":r["id"],"job_id":r["job_id"],"result":json.loads(r["result"])}
          for r in conn.execute("SELECT * FROM gap_analyses WHERE user_id=? ORDER BY id DESC",(uid,))])
    if section=="learning":
        rows=[]
        for r in conn.execute(
          "SELECT p.id,p.task,p.completed,r.week_number,r.title,r.target_job_id FROM student_progress p JOIN learning_roadmaps r ON r.id=p.roadmap_id WHERE p.user_id=? ORDER BY r.week_number,p.id",(uid,)):
            item=dict(r)
            if r["target_job_id"] and " · " in r["task"]:
                skill=r["task"].split(" · ")[0]
                item["resource"]=RESOURCES.get(skill,"https://www.google.com/search?q="+__import__("urllib.parse",fromlist=["quote"]).quote(skill+" official documentation"))
            rows.append(item)
        return jsonify(rows)
    if section=="notifications":
        sync_notifications(u)
        pref=conn.execute("SELECT * FROM notification_preferences WHERE user_id=?",(uid,)).fetchone()
        return jsonify({"items":[dict(r) for r in conn.execute("SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC",(uid,))],
                        "preferences":dict(pref) if pref else {k:1 for k in ("opportunities","interviews","applications","learning")}})
    if section=="office-notifications":
        return jsonify([dict(r) for r in conn.execute(
            "SELECT event_key,message,MIN(created_at) AS created_at,COUNT(*) AS recipients FROM notifications WHERE event_key LIKE 'announcement:%' GROUP BY event_key,message ORDER BY created_at DESC")])
    if section=="coding":
        return jsonify({"questions":[{**dict(r),"sample":json.loads(r["tests"])[0],"tests":None}
                           for r in conn.execute("SELECT * FROM coding_questions")],
          "history":[{"id":r["id"],"question_id":r["question_id"],"language":r["language"],"result":json.loads(r["result"]),"created_at":r["created_at"]}
                     for r in conn.execute("SELECT * FROM coding_submissions WHERE user_id=? ORDER BY id DESC",(uid,))]})
    if section=="voice":
        return jsonify([{**{k:r[k] for k in ("id","prompt","transcript","duration","created_at")},"result":json.loads(r["result"])}
                        for r in conn.execute("SELECT * FROM voice_sessions WHERE user_id=? ORDER BY id DESC",(uid,))])
    if section=="analytics": return jsonify(analytics())
    abort(404)

def job_record(job_id):
    if not isinstance(job_id,(int,str)) or not str(job_id).isdigit(): abort(400)
    row=db().execute("SELECT * FROM jobs WHERE id=?",(job_id,)).fetchone()
    if not row: abort(404)
    return effective_job(row)

def payload():
    data=request.get_json(silent=True)
    if not isinstance(data,dict): abort(400)
    return data

@bp.post("/api/workspace/interests")
def interests():
    u=current(); value=payload().get("interests","")
    if not isinstance(value,str) or len(value)>300: abort(400)
    db().execute("INSERT OR REPLACE INTO career_preferences(user_id,interests) VALUES(?,?)",(u["id"],value))
    db().commit()
    return jsonify(success=True)

@bp.get("/api/workspace/interests")
def get_interests():
    u=current()
    r=db().execute("SELECT interests FROM career_preferences WHERE user_id=?",(u["id"],)).fetchone()
    return jsonify(interests=r[0] if r else "")

@bp.get("/api/workspace/jobs")
def jobs():
    if not session.get("uid"): abort(401)
    rows=[]
    for r in db().execute("SELECT * FROM jobs ORDER BY company,role"):
        j=effective_job(r)
        rows.append({k:j[k] for k in ("id","company","role","required_skills")})
    return jsonify(rows)

@bp.post("/api/workspace/resume")
def analyze_resume():
    u=current()
    f=request.files.get("resume")
    if not f or not f.filename: return jsonify(error="Choose a PDF or DOCX file."),400
    ext=f.filename.rsplit(".",1)[-1].lower()
    try:
        if ext=="pdf":
            from pypdf import PdfReader
            reader=PdfReader(f.stream)
            if len(reader.pages)>30: raise ValueError("Maximum 30 pages.")
            text="\n".join(p.extract_text() or "" for p in reader.pages)
        elif ext=="docx":
            from docx import Document
            import zipfile
            with zipfile.ZipFile(f.stream) as archive:
                if sum(x.file_size for x in archive.infolist())>20*1024*1024:
                    raise ValueError("Expanded document is too large.")
            f.stream.seek(0)
            doc=Document(f.stream)
            text="\n".join(p.text for p in doc.paragraphs)
            text+="\n"+"\n".join(c.text for t in doc.tables for row in t.rows for c in row.cells)
        else: raise ValueError("Only PDF and DOCX are supported.")
        if not text.strip(): raise ValueError("No selectable text found. Scanned PDFs need OCR first.")
        if len(text)>200000: raise ValueError("Resume text is too long.")
    except Exception as exc:
        return jsonify(error=str(exc) if isinstance(exc,ValueError) else "Unable to read this document."),400
    job=job_record(request.form["job_id"]) if request.form.get("job_id") else None
    skills=found_skills(text)
    if job:
        for s in split(job["required_skills"]):
            if re.search(r"(?<![\w+#])"+re.escape(s)+r"(?![\w+#])",text,re.I) and s.lower() not in {x.lower() for x in skills}: skills.append(s)
    patterns={"Education":r"education|qualification|university|college|bachelor|degree",
              "Projects":r"projects?|portfolio","Experience":r"experience|internship|employment",
              "Certifications":r"certifications?|certificates?","Skills":r"skills|technologies|competencies"}
    sections={k:bool(re.search(r"\b(?:"+v+r")\b",text,re.I)) for k,v in patterns.items()}
    details={}; active=None
    for line in text.splitlines():
        heading=re.match(r"^\s*(education|qualifications?|projects?|experience|internships?|certifications?|skills|technologies)\s*(?::|$)",line,re.I)
        if heading:
            label=heading.group(1).lower()
            active=("Education" if label.startswith(("education","qualif")) else "Projects" if label.startswith("project")
                    else "Experience" if label.startswith(("experience","intern")) else "Certifications" if label.startswith("cert")
                    else "Skills")
            details.setdefault(active,[])
            line=line[heading.end():]
        if active and line.strip() and len(details[active])<12: details[active].append(line.strip()[:250])
    absent=[k for k,v in sections.items() if not v]
    required=split(job["required_skills"]) if job else []
    missing=[s for s in required if s.lower() not in {x.lower() for x in skills}]
    # Transparent heuristic based on detected content, not a hiring prediction.
    score=min(100, sum(sections.values())*14 + min(20,len(skills)*4) + (10 if re.search(r"\d+\s*%|\b(increased|reduced|improved)\b",text,re.I) else 0))
    suggestions=["Add a clearly labeled "+s.lower()+" section where relevant." for s in absent]
    if missing: suggestions.append("If you have these skills, provide evidence for: "+", ".join(missing)+".")
    if not re.search(r"\d+\s*%",text): suggestions.append("Quantify project outcomes where you can verify the numbers.")
    summary="Candidate with "+(", ".join(skills[:6])+" skills" if skills else "experience described in the resume")+"."
    if sections["Projects"]: summary+=" Project experience is included in the resume."
    result={"score":score,"skills":skills,"sections":sections,"missing":missing,"match":match(skills,required),
            "section_details":details,"soft_skills":[s for s in skills if s in ("Communication","Teamwork","Leadership","Problem Solving","Time Management","Presentation")],
            "suggestions":suggestions,"summary":summary,
            "method":"Content checklist and keyword matching",
            "formatting_notes":["Text extraction cannot verify visual layout. Review headings and spacing in the original." ]}
    # Optional configured LLM receives only extracted skill names and section flags.
    if llm and os.environ.get("RESUME_LLM_ENABLED")=="1":
        response=llm("Return JSON with a summary string and suggestions array of strings for an entry-level resume. "
                     "Do not invent achievements or experience. Detected skills: "+", ".join(skills)+
                     ". Missing sections: "+", ".join(absent)+". Missing job skills: "+", ".join(missing))
        try:
            parsed=json.loads(response or "")
            if isinstance(parsed.get("summary"),str) and isinstance(parsed.get("suggestions"),list):
                result["summary"]=parsed["summary"][:1000]
                result["suggestions"]=[x[:500] for x in parsed["suggestions"][:10] if isinstance(x,str)]
                result["method"]+=" with optional AI suggestions"
        except (ValueError,TypeError,AttributeError): pass
    cur=db().execute("INSERT INTO resume_analyses(user_id,job_id,filename,extracted_text,result) VALUES(?,?,?,?,?)",
                     (u["id"],job["id"] if job else None,Path(f.filename).name,text,json.dumps(result)))
    db().commit()
    return jsonify(id=cur.lastrowid,result=result)

@bp.post("/api/workspace/skills")
def analyze_gap():
    u=current(); data=payload(); j=job_record(data.get("job_id"))
    result=gap_result(u,j)
    db().execute("INSERT INTO gap_analyses(user_id,job_id,result) VALUES(?,?,?)",(u["id"],j["id"],json.dumps(result)))
    db().commit()
    return jsonify(result)

@bp.post("/api/workspace/skill-level")
def skill_level():
    u=current(); data=payload(); skill=str(data.get("skill","")).strip(); level=data.get("level")
    if not skill or len(skill)>80 or level not in ("acquired","partial","missing"): abort(400)
    conn=db()
    conn.execute("DELETE FROM student_skills WHERE user_id=? AND lower(skill)=lower(?)",(u["id"],skill))
    conn.execute("INSERT INTO student_skills(user_id,skill,level) VALUES(?,?,?)",(u["id"],skill,level))
    conn.commit()
    return jsonify(success=True)

@bp.post("/api/workspace/learning")
def plan():
    u=current(); data=payload(); j=job_record(data.get("job_id")); level=data.get("level","beginner")
    if level not in ("beginner","intermediate","advanced"): abort(400)
    gap=gap_result(u,j); skills=gap["partial"]+gap["missing"]
    if not skills: return jsonify(error="No missing skills for this role."),400
    conn=db()
    existing=conn.execute("SELECT id FROM learning_roadmaps WHERE user_id=? AND target_job_id=? AND title=?",
                           (u["id"],j["id"],level.title()+" · "+j["role"])).fetchone()
    if existing: return jsonify(success=True,existing=True)
    stages={"beginner":["Study fundamentals","Complete a guided exercise","Build a small example"],
            "intermediate":["Review core concepts","Solve an applied exercise","Build a portfolio example"],
            "advanced":["Review advanced concepts","Optimize a practical solution","Document trade-offs"]}
    for i,s in enumerate(skills,1):
        tasks=[s+" · "+t for t in stages[level]]
        cur=conn.execute("INSERT INTO learning_roadmaps(user_id,week_number,title,tasks,target_job_id) VALUES(?,?,?,?,?)",
                         (u["id"],i,level.title()+" · "+j["role"],json.dumps(tasks),j["id"]))
        for task in tasks:
            conn.execute("INSERT INTO student_progress(user_id,roadmap_id,task,completed) VALUES(?,?,?,0)",
                         (u["id"],cur.lastrowid,task))
    conn.commit()
    return jsonify(success=True)

@bp.post("/api/workspace/notifications")
def notification_action():
    u=current(); data=payload(); conn=db()
    if "preferences" in data:
        p=data["preferences"]
        if not isinstance(p,dict): abort(400)
        vals=[int(bool(p.get(k,False))) for k in ("opportunities","interviews","applications","learning")]
        conn.execute("INSERT OR REPLACE INTO notification_preferences(user_id,opportunities,interviews,applications,learning) VALUES(?,?,?,?,?)",(u["id"],*vals))
    elif data.get("all"):
        conn.execute("UPDATE notifications SET read_at=CURRENT_TIMESTAMP WHERE user_id=? AND read_at IS NULL",(u["id"],))
    elif data.get("id"):
        conn.execute("UPDATE notifications SET read_at=CURRENT_TIMESTAMP WHERE user_id=? AND id=?",(u["id"],data["id"]))
    else: abort(400)
    conn.commit()
    return jsonify(success=True)

@bp.post("/api/workspace/office-notifications")
def publish_announcement():
    current(True); message=payload().get("message","")
    if not isinstance(message,str) or not 1<=len(message.strip())<=500: abort(400)
    message=message.strip()
    import hashlib
    key="announcement:"+hashlib.sha256(message.casefold().encode()).hexdigest()
    conn=db()
    for u in conn.execute("SELECT id FROM users WHERE admin=0").fetchall():
        pref=conn.execute("SELECT opportunities FROM notification_preferences WHERE user_id=?",(u["id"],)).fetchone()
        if not pref or pref[0]:
            conn.execute("INSERT OR IGNORE INTO notifications(user_id,event_key,message,kind) VALUES(?,?,?,'opportunities')",
                         (u["id"],key,message))
    conn.commit()
    return jsonify(success=True)

def communication(text,duration):
    words=re.findall(r"[\w']+",text.lower())
    fillers=sum(words.count(w) for w in ("um","uh","like","basically","actually"))
    wpm=round(len(words)*60/duration,1)
    suggestions=[]
    if fillers: suggestions.append("Pause briefly instead of using filler words.")
    if wpm>170: suggestions.append("Slow down and pause between ideas.")
    elif wpm<90: suggestions.append("Practice a steady pace with short, connected sentences.")
    if len(words)<35: suggestions.append("Add a concrete example and a clear conclusion.")
    if not re.search(r"[.!?]",text): suggestions.append("Review sentence boundaries and punctuation.")
    if re.search(r"\b(\w+)\s+\1\b",text,re.I): suggestions.append("Review repeated words in the transcript.")
    if not suggestions: suggestions.append("Review the transcript for a clear opening, example and conclusion.")
    return {"words":len(words),"words_per_minute":wpm,"possible_fillers":fillers,"suggestions":suggestions,
            "note":"Pace and filler counts are estimates. Grammar and clarity require human review."}

@bp.post("/api/workspace/voice")
def save_voice():
    u=current(); audio=request.files.get("audio")
    if not audio or not audio.mimetype.startswith("audio/"): abort(400)
    try: duration=float(request.form.get("duration",0))
    except ValueError: abort(400)
    text=request.form.get("transcript","").strip(); prompt=request.form.get("prompt","").strip()
    if not 0<duration<=600 or not text or len(text)>30000 or len(prompt)>500: abort(400)
    raw=audio.read(5*1024*1024)
    if not raw: abort(400)
    result=communication(text,duration)
    db().execute("INSERT INTO voice_sessions(user_id,prompt,transcript,duration,audio,mime,result) VALUES(?,?,?,?,?,?,?)",
                 (u["id"],prompt,text,duration,raw,audio.mimetype,json.dumps(result)))
    db().commit()
    return jsonify(result)

@bp.get("/api/workspace/voice/<int:record_id>/audio")
def voice_audio(record_id):
    u=current()
    r=db().execute("SELECT audio,mime FROM voice_sessions WHERE id=? AND user_id=?",(record_id,u["id"])).fetchone()
    if not r: abort(404)
    return send_file(io.BytesIO(r["audio"]),mimetype=r["mime"])

def run_isolated(source,language,tests):
    """Run only in an explicitly installed local Docker image, with no network."""
    images={"python":("python:3.12-slim","python /src/main.py"),
            "java":("eclipse-temurin:21-jdk","javac -d /tmp /src/Main.java && java -Xmx128m -cp /tmp Main"),
            "c":("gcc:13","gcc /src/main.c -o /tmp/main && /tmp/main")}
    if language not in images or not shutil.which("docker"):
        return {"status":"Unavailable","error":"Install Docker and the language image described in README.","passed":0,"failed":0,"score":0}
    image,command=images[language]
    filename={"python":"main.py","java":"Main.java","c":"main.c"}[language]
    results=[]; start=time.monotonic()
    with tempfile.TemporaryDirectory() as folder:
        Path(folder,filename).write_text(source,encoding="utf-8")
        for inp,expected in tests:
            name="placement-"+secrets.token_hex(8)
            args=["docker","run","--pull","never","--name",name,"--rm","-i","--network","none",
                  "--read-only","--cap-drop","ALL","--security-opt","no-new-privileges",
                  "--pids-limit","64","--memory","256m","--cpus","1","--user","65534:65534",
                  "--tmpfs","/tmp:rw,exec,nosuid,size=128m","--mount",
                  f"type=bind,source={folder},target=/src,readonly",image,"sh","-c",command]
            try:
                p=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                output=[bytearray(),bytearray()]
                overflow=threading.Event()
                def collect(pipe,buffer):
                    try:
                        while chunk:=pipe.read(4096):
                            if len(buffer)+len(chunk)>65536:
                                overflow.set(); p.kill(); break
                            buffer.extend(chunk)
                    finally: pipe.close()
                readers=[threading.Thread(target=collect,args=(pipe,buf),daemon=True)
                         for pipe,buf in zip((p.stdout,p.stderr),output)]
                for reader in readers: reader.start()
                try:
                    p.stdin.write(inp.encode()); p.stdin.close()
                    p.wait(timeout=15)
                except (BrokenPipeError,subprocess.TimeoutExpired):
                    p.kill(); p.wait(timeout=5)
                    raise subprocess.TimeoutExpired(args,15)
                finally:
                    for reader in readers: reader.join(timeout=2)
                if p.returncode==125:
                    return {"status":"Unavailable","error":"Docker or the required image is unavailable.","passed":0,"failed":0,"score":0}
                passed=p.returncode==0 and not overflow.is_set() and output[0].decode(errors="replace").strip()==expected.strip()
                results.append({"passed":passed,"status":"Output limit exceeded" if overflow.is_set() else
                                ("OK" if p.returncode==0 else "Execution error")})
            except subprocess.TimeoutExpired:
                results.append({"passed":False,"status":"Time limit exceeded"})
            except OSError:
                return {"status":"Unavailable","error":"Docker could not be started.","passed":0,"failed":0,"score":0}
            finally:
                try: subprocess.run(["docker","rm","-f",name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
                except (OSError,subprocess.TimeoutExpired): pass
    passed=sum(r["passed"] for r in results)
    return {"status":"Evaluated","passed":passed,"failed":len(results)-passed,"score":round(100*passed/len(results)),
            "seconds":round(time.monotonic()-start,2),"tests":results}

@bp.post("/api/workspace/coding")
def submit_code():
    u=current(); data=payload(); source=data.get("source",""); language=data.get("language","")
    if not isinstance(source,str) or not 0<len(source)<=20000 or language not in ("python","java","c"): abort(400)
    q=db().execute("SELECT * FROM coding_questions WHERE id=?",(data.get("question_id"),)).fetchone()
    if not q: abort(404)
    if not execution_slots.acquire(blocking=False):
        return jsonify(error="The coding lab is busy. Try again shortly."),429
    try: result=run_isolated(source,language,json.loads(q["tests"]))
    finally: execution_slots.release()
    if result["status"]=="Unavailable": return jsonify(result),503
    db().execute("INSERT INTO coding_submissions(user_id,question_id,language,source,result) VALUES(?,?,?,?,?)",
                 (u["id"],q["id"],language,source,json.dumps(result)))
    db().commit()
    return jsonify(result)

def analytics():
    conn=db(); args=[]; where=["u.admin=0"]
    for key,col in (("department","u.department"),("year","u.graduation_year")):
        value=request.args.get(key)
        if value: where.append(col+"=?"); args.append(value)
    company=request.args.get("company")
    if company:
        where.append("EXISTS(SELECT 1 FROM applications af JOIN jobs jf ON jf.id=af.job_id WHERE af.user_id=u.id AND jf.company=?)")
        args.append(company)
    status=request.args.get("status")
    if status=="placed": where.append("EXISTS(SELECT 1 FROM applications ap WHERE ap.user_id=u.id AND ap.status='Selected')")
    elif status=="seeking": where.append("NOT EXISTS(SELECT 1 FROM applications ap WHERE ap.user_id=u.id AND ap.status='Selected')")
    students=conn.execute("SELECT u.* FROM users u WHERE "+" AND ".join(where),args).fetchall()
    ids={s["id"] for s in students}; jobs=conn.execute("SELECT * FROM jobs").fetchall()
    apps=[r for r in conn.execute("SELECT a.*,j.company,j.package FROM applications a JOIN jobs j ON j.id=a.job_id") if r["user_id"] in ids and (not company or r["company"]==company)]
    placed={a["user_id"] for a in apps if a["status"]=="Selected"}
    eligible_count=sum(any(eligible(s,j) for j in jobs if not company or j["company"]==company) for s in students)
    departments={}; companies={}; statuses={}; skills={}; years={}; salaries=[]
    for s in students:
        dept=s["department"] or "Not set"; departments.setdefault(dept,{"students":0,"placed":0})
        departments[dept]["students"]+=1; departments[dept]["placed"]+=int(s["id"] in placed)
        year=str(s["graduation_year"] or "Not set"); years.setdefault(year,{"students":0,"placed":0})
        years[year]["students"]+=1; years[year]["placed"]+=int(s["id"] in placed)
        for skill in set(split(s["skills"])): skills[skill]=skills.get(skill,0)+1
    for a in apps:
        statuses[a["status"]]=statuses.get(a["status"],0)+1
        if a["status"]=="Selected":
            companies[a["company"]]=companies.get(a["company"],0)+1
            m=re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*LPA\s*",a["package"] or "",re.I)
            if m: salaries.append(float(m.group(1)))
    return {"total":len(students),"eligible":eligible_count,"placed":len(placed),"seeking":len(students)-len(placed),
            "rate":round(100*len(placed)/len(students),1) if students else None,
            "average_lpa":round(sum(salaries)/len(salaries),2) if salaries else None,
            "highest_lpa":max(salaries) if salaries else None,"departments":departments,"companies":companies,
            "statuses":statuses,"skills":skills,"graduation_years":years,
            "filters":{"departments":[r[0] for r in conn.execute("SELECT DISTINCT department FROM users WHERE admin=0 AND department IS NOT NULL")],
                       "years":[r[0] for r in conn.execute("SELECT DISTINCT graduation_year FROM users WHERE admin=0 AND graduation_year IS NOT NULL")],
                       "companies":[r[0] for r in conn.execute("SELECT name FROM companies ORDER BY name")]}}

@bp.get("/api/workspace/report")
def report():
    current(True)
    data=analytics(); out=io.StringIO(); writer=csv.writer(out)
    def safe(v):
        s=str(v) if v is not None else ""
        return "'"+s if s.startswith(("=","+","-","@","\t","\r")) else s
    writer.writerow(["Metric","Value"])
    for k in ("total","eligible","placed","seeking","rate","average_lpa","highest_lpa"):
        writer.writerow([k,safe(data[k])])
    for group in ("departments","companies","statuses","skills","graduation_years"):
        writer.writerow([]);writer.writerow([group,"Value"])
        for k,v in data[group].items(): writer.writerow([safe(k),safe(json.dumps(v) if isinstance(v,dict) else v)])
    return Response(out.getvalue(),mimetype="text/csv",headers={"Content-Disposition":"attachment; filename=placement-report.csv"})

@bp.get("/api/workspace/officer")
def officer_info():
    current(True)
    return jsonify(help=["How many students are eligible for TCS?","Show CSE students with CGPA above 8",
                         "Find students who know Python and SQL","Show upcoming interviews",
                         "Which students have not applied?","Generate a placement summary report"])

@bp.post("/api/workspace/officer")
def officer_query():
    current(True); data=payload(); q=data.get("query",data.get("message",""))
    if not isinstance(q,str) or not 1<=len(q)<=500: abort(400)
    low=q.lower(); conn=db()
    if "department" in low and "highest" in low and "placement" in low:
        groups=analytics()["departments"]
        ranked=sorted(groups.items(),key=lambda x:x[1]["placed"]/max(1,x[1]["students"]),reverse=True)
        return jsonify(answer="Department placement rates",data=[{"department":k,**v,"rate":round(100*v["placed"]/v["students"],1)} for k,v in ranked])
    if "report" in low or "summary" in low or "placement rate" in low:
        return jsonify(answer="Placement summary",data=analytics())
    if "interview" in low:
        rows=conn.execute("SELECT u.name,j.company,i.interview_date,i.interview_time FROM interview_schedule i JOIN users u ON u.id=i.user_id LEFT JOIN jobs j ON j.id=i.job_id WHERE i.status='Scheduled' AND i.interview_date>=date('now','localtime') ORDER BY i.interview_date")
        return jsonify(answer="Upcoming interviews",data=[dict(r) for r in rows])
    students=conn.execute("SELECT * FROM users WHERE admin=0").fetchall()
    companies=conn.execute("SELECT DISTINCT company FROM jobs").fetchall()
    company=next((r[0] for r in companies if r[0] and r[0].lower() in low),None)
    if company and "eligible" in low:
        jobs=conn.execute("SELECT * FROM jobs WHERE company=?",(company,)).fetchall()
        want_ineligible=any(x in low for x in ("not eligible","ineligible"))
        students=[s for s in students if any(eligible(s,j) for j in jobs)!=want_ineligible]
    elif "not applied" in low or "no applications" in low:
        applied={r[0] for r in conn.execute("SELECT DISTINCT user_id FROM applications")}
        students=[s for s in students if s["id"] not in applied]
    elif any(x in low for x in ("know ","skill","python","sql","java")):
        requested=[s for s in SKILLS if re.search(r"(?<![\w+#])"+re.escape(s)+r"(?![\w+#])",q,re.I)]
        if not requested: return jsonify(answer="Specify the skills to search for.",data=[])
        students=[s for s in students if all(k.lower() in {x.lower() for x in split(s["skills"])} for k in requested)]
    else:
        dept=next((s["department"] for s in students if s["department"] and re.search(r"\b"+re.escape(s["department"].lower())+r"\b",low)),None)
        threshold=re.search(r"cgpa\s*(?:above|over|>=|>)\s*(\d+(?:\.\d+)?)",low)
        named=[s for s in students if (s["name"] and s["name"].lower() in low) or (s["student_id"] and s["student_id"].lower() in low)]
        if not dept and not threshold and not named:
            return jsonify(answer="Try a company eligibility, department, CGPA, skill, interview or placement summary query.",data=[])
        if named: students=named
        if dept: students=[s for s in students if s["department"]==dept]
        if threshold: students=[s for s in students if (s["cgpa"] or 0)>float(threshold.group(1))]
    result=[{k:s[k] for k in ("student_id","name","department","cgpa","arrears","skills")} for s in students]
    if company and "eligible" in low and any(x in low for x in ("not eligible","ineligible")):
        for s,r in zip(students,result):
            r["reasons"]=[{"role":j["role"],"minimum_cgpa":j["min_cgpa"],"max_backlogs":j["max_arrears"],
                           "departments":j["eligible_departments"],"graduation_year":j["graduation_year"]} for j in jobs]
    return jsonify(answer=f"{len(students)} matching students",data=result)
