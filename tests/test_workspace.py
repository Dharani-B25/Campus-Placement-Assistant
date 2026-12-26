import io
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

class WorkspaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        path=Path(cls.tmp.name)/"test.db"
        shutil.copy2(ROOT/"placement.db",path)
        os.environ["PLACEMENT_DB"]=str(path)
        os.environ.pop("MYSQL_HOST",None)
        import app
        cls.app=app
        app.app.config.update(TESTING=True)
        with app.app.app_context():
            cls.student=app.db().execute("SELECT id FROM users WHERE admin=0 LIMIT 1").fetchone()[0]
            cls.admin=app.db().execute("SELECT id FROM users WHERE admin=1 LIMIT 1").fetchone()[0]
            cls.job=app.db().execute("SELECT id FROM jobs WHERE required_skills IS NOT NULL AND required_skills!='' LIMIT 1").fetchone()[0]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.client=self.app.app.test_client()
        self.login_as(self.student)

    def login_as(self,uid):
        with self.client.session_transaction() as s:
            s.clear(); s["uid"]=uid; s["csrf"]="test-token"

    def post(self,path,data):
        return self.client.post(path,json=data,headers={"X-CSRF-Token":"test-token"})

    def test_existing_pages(self):
        for path in ("/dashboard","/preparation","/readiness"):
            self.assertEqual(self.client.get(path).status_code,200,path)
        self.assertEqual(self.post("/api/chat",{"message":"My application status"}).status_code,200)

    def test_workspace_pages(self):
        for section in ("recommendations","resume","skills","learning","coding","voice","notifications"):
            self.assertEqual(self.client.get("/workspace/"+section).status_code,200,section)
            self.assertEqual(self.client.get("/api/workspace/"+section).status_code,200,section)

    def test_access_and_csrf(self):
        self.assertEqual(self.client.get("/api/workspace/analytics").status_code,403)
        self.assertEqual(self.post("/api/workspace/office-notifications",{"message":"Test"}).status_code,403)
        self.assertEqual(self.post("/api/workspace/officer",{"query":"Find students"}).status_code,403)
        self.assertEqual(self.client.post("/api/workspace/skills",json={"job_id":self.job}).status_code,400)
        self.login_as(self.admin)
        self.assertEqual(self.client.get("/admin").status_code,200)
        self.assertEqual(self.client.get("/api/workspace/analytics").status_code,200)
        self.assertEqual(self.post("/api/workspace/officer",{"query":"Show upcoming interviews"}).status_code,200)
        self.assertEqual(self.post("/api/chat",{"message":"Show upcoming interviews"}).status_code,200)
        self.assertEqual(self.post("/api/workspace/office-notifications",{"message":"Placement office hours"}).status_code,200)
        self.assertEqual(self.client.get("/api/workspace/office-notifications").status_code,200)
        self.assertEqual(self.client.get("/api/workspace/resume").status_code,403)

    def test_gap_and_learning(self):
        self.assertEqual(self.post("/api/workspace/skills",{"job_id":self.job}).status_code,200)
        self.assertEqual(self.post("/api/workspace/skill-level",{"skill":"Python","level":"partial"}).status_code,200)
        r=self.post("/api/workspace/learning",{"job_id":self.job,"level":"beginner"})
        self.assertEqual(r.status_code,200)
        rows=self.client.get("/api/workspace/learning").json
        self.assertTrue(rows)
        self.assertEqual(self.post("/api/progress/"+str(rows[0]["id"]),{"completed":True}).status_code,200)

    def test_resume_docx(self):
        from docx import Document
        doc=Document()
        doc.add_paragraph("Education: Bachelor degree. Skills: Python, SQL. Projects: built a Flask app.")
        buf=io.BytesIO(); doc.save(buf); buf.seek(0)
        r=self.client.post("/api/workspace/resume",data={"resume":(buf,"resume.docx"),"job_id":str(self.job)},
                           headers={"X-CSRF-Token":"test-token"})
        self.assertEqual(r.status_code,200)
        self.assertIn("Python",r.json["result"]["skills"])
        self.assertTrue(self.client.get("/api/workspace/resume").json)

    def test_notifications_deduplicated(self):
        a=self.client.get("/api/workspace/notifications").json["items"]
        b=self.client.get("/api/workspace/notifications").json["items"]
        self.assertEqual(len(a),len(b))
        self.assertEqual(self.post("/api/workspace/notifications",{"all":True}).status_code,200)
        self.assertTrue(all(x["read_at"] for x in self.client.get("/api/workspace/notifications").json["items"]))

    def test_voice_and_private_audio(self):
        r=self.client.post("/api/workspace/voice",data={"audio":(io.BytesIO(b"test audio"),"test.webm","audio/webm"),
            "duration":"10","transcript":"I built a Python project.","prompt":"Describe a project"},
            headers={"X-CSRF-Token":"test-token"})
        self.assertEqual(r.status_code,200)
        row=self.client.get("/api/workspace/voice").json[0]
        self.assertEqual(self.client.get("/api/workspace/voice/"+str(row["id"])+"/audio").status_code,200)
        self.login_as(self.app.app.config.get("OTHER_USER",self.admin))
        self.assertEqual(self.client.get("/api/workspace/voice/"+str(row["id"])+"/audio").status_code,403)

    def test_coding_requires_isolation(self):
        question=self.client.get("/api/workspace/coding").json["questions"][0]["id"]
        with patch("enhancements.shutil.which",return_value=None):
            r=self.post("/api/workspace/coding",{"question_id":question,"language":"python","source":"print(1)"})
        self.assertEqual(r.status_code,503)
        self.assertEqual(self.post("/api/workspace/coding",{"question_id":question,"language":"bad","source":"x"}).status_code,400)

    def test_invalid_upload(self):
        r=self.client.post("/api/workspace/resume",data={"resume":(io.BytesIO(b"bad"),"x.exe")},
                           headers={"X-CSRF-Token":"test-token"})
        self.assertEqual(r.status_code,400)

    def test_registration_and_login(self):
        client=self.app.app.test_client()
        client.get("/register")
        with client.session_transaction() as s: token=s["csrf"]
        r=client.post("/register",data={"csrf":token,"name":"Test Student","email":"test-student@example.test",
            "password":"test-password-123","cgpa":"8","arrears":"0","student_id":"TEST-001",
            "department":"CSE","graduation_year":"2027","skills":"Python,SQL"})
        self.assertEqual(r.status_code,302)
        client.get("/dashboard")
        with client.session_transaction() as s:
            self.assertIn("uid",s); token=s["csrf"]
        client.post("/logout",data={"csrf":token})
        client.get("/login")
        with client.session_transaction() as s: token=s["csrf"]
        r=client.post("/login",data={"csrf":token,"email":"test-student@example.test","password":"test-password-123"})
        self.assertEqual(r.status_code,302)
        with client.session_transaction() as s: self.assertIn("uid",s)

    def test_management_and_login(self):
        self.login_as(self.admin)
        token={"csrf":"test-token"}
        r=self.client.post("/admin/company",data={**token,"name":"Integration Test Company","company_id":"TESTCO"})
        self.assertEqual(r.status_code,302)
        r=self.client.post("/admin/job",data={**token,"company":"Integration Test Company","role":"Developer",
            "package":"5 LPA","min_cgpa":"0","max_arrears":"99","last_date":"2099-12-31",
            "eligible_departments":"","required_skills":"Python","graduation_year":"","description":"Build apps"})
        self.assertEqual(r.status_code,302)
        with self.app.app.app_context():
            job=self.app.db().execute("SELECT id FROM jobs WHERE company=? ORDER BY id DESC LIMIT 1",
                                      ("Integration Test Company",)).fetchone()[0]
        self.login_as(self.student)
        r=self.client.post("/apply/"+str(job),data=token)
        self.assertEqual(r.status_code,302)
        self.login_as(self.admin)
        r=self.client.post("/admin/interview",data={**token,"user_id":self.student,"job_id":job,
            "interview_date":"2099-01-01","interview_time":"10:00","interview_type":"Technical","status":"Scheduled"})
        self.assertEqual(r.status_code,302)
        self.assertEqual(self.client.get("/api/workspace/report").status_code,200)

    def test_assistant_widget_and_voice_configuration(self):
        for path in ("/dashboard","/workspace/resume","/readiness"):
            html=self.client.get(path).get_data(as_text=True)
            self.assertEqual(html.count('id="pa-launch"'),1)
            self.assertIn("assistant.js",html)
            self.assertIn("polish.css",html)
        with patch.dict(os.environ,{},clear=False):
            os.environ.pop("TRANSCRIPTION_API_KEY",None)
            self.assertFalse(self.client.get("/api/chat/voice-capabilities").json["transcription"])
            r=self.client.post("/api/chat/transcribe",headers={"X-CSRF-Token":"test-token"})
            self.assertEqual(r.status_code,503)

    def test_transcription_request_format(self):
        from unittest.mock import MagicMock
        response=MagicMock()
        response.__enter__.return_value.read.return_value=b'{"text":"Hello"}'
        with patch.dict(os.environ,{"TRANSCRIPTION_API_KEY":"test-key"}), patch("urllib.request.urlopen",return_value=response) as call:
            r=self.client.post("/api/chat/transcribe",data={"audio":(io.BytesIO(b"sample"),"test.webm","audio/webm")},
                               headers={"X-CSRF-Token":"test-token"})
            self.assertEqual(r.status_code,200)
            self.assertEqual(r.json["text"],"Hello")
            body=call.call_args.args[0].data
            self.assertIn(bytes((13,10,13,10)),body)
            self.assertIn(b'name="file"',body)

    def test_tamil_voice_requires_consent(self):
        from unittest.mock import patch
        with patch("voice_output.render_tamil",return_value=b"test-mp3") as render:
            headers={"X-CSRF-Token":"test-token"}
            denied=self.client.post("/api/chat/tamil-voice",json={"text":"Test","consent":False},headers=headers)
            self.assertEqual(denied.status_code,400)
            render.assert_not_called()
            r=self.client.post("/api/chat/tamil-voice",json={"text":"Test","consent":True},headers=headers)
            self.assertEqual(r.status_code,200)
            self.assertEqual(r.mimetype,"audio/mpeg")
            self.assertEqual(r.data,b"test-mp3")

if __name__=="__main__": unittest.main()
