"""Isolated, temporary workspaces for the Streamlit demonstration."""
import contextvars
import io
import os
import sqlite3
import tempfile
from contextlib import contextmanager, closing, redirect_stdout

# Never open the project's database or a configured external database in the demo.
if os.environ.get("MYSQL_HOST"):
    raise RuntimeError("Disable MYSQL_HOST for the isolated Streamlit demo.")
_bootstrap = tempfile.TemporaryDirectory()
os.environ["PLACEMENT_DB"] = os.path.join(_bootstrap.name, "bootstrap.db")
with redirect_stdout(io.StringIO()):
    import app as backend
from enhancements import migrate

_path = contextvars.ContextVar("workspace_database")
class DatabasePath:
    def __fspath__(self):
        return _path.get()

backend.DB = DatabasePath()

@contextmanager
def using(workspace):
    token = _path.set(workspace["folder"].name + os.sep + "workspace.db")
    try:
        yield
    finally:
        _path.reset(token)

def create_workspace():
    folder = tempfile.TemporaryDirectory()
    workspace = {"folder": folder}
    with using(workspace):
        with redirect_stdout(io.StringIO()):
            backend.init_db()
        with closing(sqlite3.connect(backend.DB)) as conn:
            migrate(conn)
            for name,email,cgpa,skills,admin in [
                ("Student","student@example.invalid",7.5,"Python, SQL",0),
                ("Demo Officer","officer@example.invalid",0,"",1),
                ("Sample Student A","a@example.invalid",8.2,"Java, SQL, Git",0),
                ("Sample Student B","b@example.invalid",7.0,"HTML, CSS",0)]:
                conn.execute("INSERT INTO users(name,email,password,cgpa,arrears,skills,admin,department) VALUES(?,?,?, ?,0,?,?,?)",
                             (name,email,"disabled",cgpa,skills,admin,"CSE"))
            for company,role,skills,cgpa in [
                ("Nova Systems","Software Trainee","Python, SQL, Git",6.5),
                ("Orbit Analytics","Data Analyst","Python, SQL, Excel",7.0),
                ("Vertex Labs","Web Developer","HTML, CSS, JavaScript",6.0)]:
                conn.execute("INSERT INTO companies(name) VALUES(?)",(company,))
                cid=conn.execute("SELECT last_insert_rowid()").fetchone()[0]
                conn.execute("INSERT INTO jobs(company,role,package,min_cgpa,max_arrears,last_date,company_id,required_skills,description) VALUES(?,?,?, ?,2,'2099-12-31',?,?,?)",
                             (company,role,"Demo package",cgpa,cid,skills,role+" "+skills))
            conn.commit()
            workspace["student"]=conn.execute("SELECT id FROM users WHERE email='student@example.invalid'").fetchone()[0]
            workspace["officer"]=conn.execute("SELECT id FROM users WHERE email='officer@example.invalid'").fetchone()[0]
    return workspace

def call(workspace, path, method="GET", data=None, role="student", upload=None, field="resume"):
    with using(workspace):
        client=backend.app.test_client()
        with client.session_transaction() as session:
            session["uid"]=workspace[role]
            session["csrf"]="demo-session-token"
        if upload:
            data=dict(data or {})
            data[field]=(io.BytesIO(upload[1]),upload[0])
            data["csrf"]="demo-session-token"
            response=client.post(path,data=data,headers={"X-CSRF-Token":"demo-session-token"})
        elif method=="POST":
            response=client.post(path,json=data or {},headers={"X-CSRF-Token":"demo-session-token"})
        else:
            response=client.get(path)
        result=response.get_json(silent=True)
        if response.status_code>=400:
            raise ValueError((result or {}).get("error","Request could not be completed."))
        return result
def dashboard(workspace):
    with using(workspace), closing(sqlite3.connect(backend.DB)) as conn:
        conn.row_factory=sqlite3.Row
        uid=workspace["student"]
        user=dict(conn.execute("SELECT * FROM users WHERE id=?",(uid,)).fetchone())
        jobs=[dict(r) for r in conn.execute("SELECT * FROM jobs ORDER BY id")]
        apps=[dict(r) for r in conn.execute("SELECT a.status,j.company,j.role,j.id FROM applications a JOIN jobs j ON j.id=a.job_id WHERE a.user_id=? ORDER BY a.id DESC",(uid,))]
        return user,jobs,apps

def save_profile(workspace, cgpa, arrears, department, year, skills, aptitude, communication):
    if not 0<=cgpa<=10 or arrears<0: raise ValueError("Invalid academic values.")
    with using(workspace), closing(sqlite3.connect(backend.DB)) as conn:
        conn.execute("UPDATE users SET cgpa=?,arrears=?,department=?,graduation_year=?,skills=?,aptitude_score=?,communication_score=? WHERE id=?",
                     (cgpa,arrears,department,year,skills,aptitude,communication,workspace["student"]))
        conn.commit()

def apply_to_job(workspace, job_id):
    with using(workspace):
        client=backend.app.test_client()
        with client.session_transaction() as s:
            s["uid"]=workspace["student"]
            s["csrf"]="demo-session-token"
        client.post("/apply/"+str(int(job_id)),data={"csrf":"demo-session-token"})

def progress(workspace, task_id, completed):
    return call(workspace,"/api/progress/"+str(int(task_id)),"POST",{"completed":completed})
def office_update(workspace, action, values):
    with using(workspace), closing(sqlite3.connect(backend.DB)) as conn:
        if action=="job":
            company,role,skills,cgpa,arrears=values
            conn.execute("INSERT INTO companies(name) VALUES(?)",(company,))
            cid=conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute("INSERT INTO jobs(company,role,required_skills,min_cgpa,max_arrears,last_date,company_id,description) VALUES(?,?,?,?,?,'2099-12-31',?,?)",
                         (company,role,skills,cgpa,arrears,cid,role+" "+skills))
        elif action=="status":
            app_id,status=values
            if status not in backend.STATUSES: raise ValueError("Invalid status")
            conn.execute("UPDATE applications SET status=? WHERE id=?",(status,app_id))
        elif action=="interview":
            user_id,job_id,date,kind=values
            conn.execute("INSERT INTO interview_schedule(user_id,job_id,interview_date,interview_time,interview_type,status) VALUES(?,?,?,'10:00',?,'Scheduled')",
                         (user_id,job_id,date,kind))
        else: raise ValueError("Unknown action")
        conn.commit()

def office_records(workspace):
    with using(workspace), closing(sqlite3.connect(backend.DB)) as conn:
        conn.row_factory=sqlite3.Row
        return {
            "students":[dict(r) for r in conn.execute("SELECT id,name,cgpa,department FROM users WHERE admin=0")],
            "applications":[dict(r) for r in conn.execute("SELECT a.id,u.name,j.role,a.status FROM applications a JOIN users u ON u.id=a.user_id JOIN jobs j ON j.id=a.job_id")],
            "jobs":[dict(r) for r in conn.execute("SELECT id,company,role FROM jobs")]}
def aptitude_questions(workspace):
    import json
    with using(workspace), closing(sqlite3.connect(backend.DB)) as conn:
        conn.row_factory=sqlite3.Row
        return [{**dict(r),"options":json.loads(r["options"])} for r in conn.execute(
            "SELECT id,category,question,options FROM aptitude_questions ORDER BY category")]

def aptitude_check(workspace, question_id, answer):
    with using(workspace), closing(sqlite3.connect(backend.DB)) as conn:
        row=conn.execute("SELECT answer,explanation FROM aptitude_questions WHERE id=?",(question_id,)).fetchone()
        if not row: raise ValueError("Question not found.")
        return {"correct":answer==row[0],"explanation":row[1]}
def speech(workspace, text):
    with using(workspace):
        client=backend.app.test_client()
        with client.session_transaction() as s:
            s["uid"]=workspace["student"]
            s["csrf"]="demo-session-token"
        response=client.post("/api/chat/tamil-voice",json={"text":text[:3000],"consent":True},
                             headers={"X-CSRF-Token":"demo-session-token"})
        if response.status_code!=200:
            raise ValueError("Speech service is unavailable.")
        return response.data
def interviews(workspace):
    with using(workspace), closing(sqlite3.connect(backend.DB)) as conn:
        conn.row_factory=sqlite3.Row
        return [dict(r) for r in conn.execute(
            "SELECT i.*,j.company,j.role FROM interview_schedule i LEFT JOIN jobs j ON j.id=i.job_id WHERE i.user_id=? ORDER BY i.interview_date,i.interview_time",
            (workspace["student"],))]
