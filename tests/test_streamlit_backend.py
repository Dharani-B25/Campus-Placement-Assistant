import io
import subprocess
import sys
import unittest
from pathlib import Path

class StreamlitBackendTests(unittest.TestCase):
    def test_isolated_workspace(self):
        script = """
import streamlit_backend as s
from docx import Document
import io
w=s.create_workspace()
assert s.call(w,'/api/workspace/skills','POST',{'job_id':1})['missing']==['Git']
s.call(w,'/api/workspace/skill-level','POST',{'skill':'Git','level':'partial'})
assert s.call(w,'/api/workspace/skills','POST',{'job_id':1})['partial']==['Git']
s.call(w,'/api/workspace/learning','POST',{'job_id':1,'level':'beginner'})
assert s.call(w,'/api/workspace/learning')
d=Document(); d.add_paragraph('Skills: Python, SQL, Git. Projects and education.')
buf=io.BytesIO(); d.save(buf)
r=s.call(w,'/api/workspace/resume','POST',{'job_id':'1'},upload=('sample.docx',buf.getvalue()))
assert 'Git' in r['result']['skills']
s.save_profile(w,8,0,'CSE',None,'Python, SQL, Git',None,None)
assert not s.call(w,'/api/workspace/skills','POST',{'job_id':1})['missing']
other=s.create_workspace()
assert s.call(other,'/api/workspace/skills','POST',{'job_id':1})['missing']==['Git']
s.apply_to_job(w,1)
assert s.dashboard(w)[2]
assert s.call(w,'/api/workspace/analytics',role='officer')['total']>=1
assert s.call(w,'/api/chat','POST',{'message':'My application status'})['answer']
assert s.call(w,'/api/readiness/assess','POST',{})['components']
assert s.aptitude_questions(w)
"""
        subprocess.run([sys.executable,"-c",script],cwd=Path(__file__).resolve().parents[1],check=True)

if __name__=="__main__":
    unittest.main()
