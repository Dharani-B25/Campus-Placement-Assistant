"""Campus Placement Assistant — session-only Streamlit demo."""
import io
import re
import streamlit as st
from enhancements import found_skills, match, communication

st.set_page_config(page_title="Campus Placement Assistant", page_icon="🎓", layout="wide")
st.markdown("""<style>
[data-testid="stAppViewContainer"]{background:linear-gradient(135deg,#edf5f7,#f8fafc 55%,#e4f2ec)}
[data-testid="stSidebar"]{background:#123044}
[data-testid="stSidebar"] *{color:#f1f6fa}
.hero{padding:24px;border-radius:18px;background:linear-gradient(120deg,#123044,#116b70);color:white;margin-bottom:20px}
.hero h1{color:white;margin:0;font-size:2.1rem}.hero p{color:#d8f4ed;margin-bottom:0}
[data-testid="stMetric"]{background:white;border:1px solid #d5e4e8;padding:14px;border-radius:14px}
</style>""", unsafe_allow_html=True)
JOBS=[
 {"company":"Nova Systems (Demo)","role":"Software Trainee","skills":["Python","SQL","Git"],"cgpa":6.5},
 {"company":"Orbit Analytics (Demo)","role":"Data Analyst","skills":["Python","SQL","Excel"],"cgpa":7.0},
 {"company":"Vertex Labs (Demo)","role":"Web Developer","skills":["HTML","CSS","JavaScript"],"cgpa":6.0}]
for key,value in {"profile":{"name":"Student","cgpa":7.0,"skills":["Python","SQL"]},
                  "applications":{},"history":[],"messages":[],"resume_result":None,"notes":[],"voice_feedback":None}.items():
    if key not in st.session_state: st.session_state[key]=value

def banner(title,subtitle):
    st.markdown(f'<div class="hero"><h1>{title}</h1><p>{subtitle}</p></div>',unsafe_allow_html=True)

def missing(job):
    have={s.lower() for s in st.session_state.profile["skills"]}
    return [s for s in job["skills"] if s.lower() not in have]

st.sidebar.title("🎓 Placement Assistant")
st.sidebar.caption("Student workspace · Demo")
page=st.sidebar.radio("Navigation",["Overview","Job recommendations","Resume analyzer","Skill gap","Learning roadmap","Placement chatbot","Voice practice","Coding assessment","Readiness","Notifications"])
st.sidebar.caption("Changes last only for this browser session. Jobs are sample data.")
if page=="Overview":
    banner("Campus Placement Assistant","Your placement preparation workspace")
    a,b,c=st.columns(3)
    a.metric("CGPA",st.session_state.profile["cgpa"])
    b.metric("Skills",len(st.session_state.profile["skills"]))
    c.metric("Applications",len(st.session_state.applications))
    with st.form("profile"):
        name=st.text_input("Display name",st.session_state.profile["name"])
        cgpa=st.number_input("CGPA / 10",0.0,10.0,float(st.session_state.profile["cgpa"]),0.1)
        skills=st.text_input("Skills (comma separated)",", ".join(st.session_state.profile["skills"]))
        if st.form_submit_button("Save profile"):
            st.session_state.profile={"name":name[:80],"cgpa":cgpa,"skills":[x.strip() for x in skills.split(",") if x.strip()][:40]}
            st.success("Profile saved for this session.")
elif page=="Job recommendations":
    banner(page,"Explore sample roles matched to your skills")
    for i,j in enumerate(JOBS):
        with st.container(border=True):
            st.subheader(j["company"]+" · "+j["role"])
            score=match(st.session_state.profile["skills"],j["skills"])
            st.progress(score/100,text=f"Skill match {score}%")
            st.write("Required skills:",", ".join(j["skills"]))
            st.caption("Minimum CGPA: "+str(j["cgpa"]))
            if st.session_state.profile["cgpa"]<j["cgpa"]: st.warning("CGPA below sample requirement.")
            elif i in st.session_state.applications: st.success("Applied")
            elif st.button("Apply to demo role",key=f"apply{i}"):
                st.session_state.applications[i]="Applied"
                st.session_state.notes.insert(0,"Applied to "+j["role"])
                st.rerun()
elif page=="Resume analyzer":
    banner(page,"Review resume keywords against a sample job")
    j=JOBS[st.selectbox("Target role",range(len(JOBS)),format_func=lambda i:JOBS[i]["role"])]
    upload=st.file_uploader("Upload PDF, DOCX or TXT",type=["pdf","docx","txt"])
    pasted=st.text_area("Or paste resume text")
    if st.button("Analyze resume"):
        try:
            text=pasted
            if upload:
                raw=upload.getvalue()
                if len(raw)>5*1024*1024: raise ValueError("File must be under 5 MB.")
                ext=upload.name.rsplit(".",1)[-1].lower()
                if ext=="pdf":
                    from pypdf import PdfReader
                    text="\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(raw)).pages[:30])
                elif ext=="docx":
                    from docx import Document
                    text="\n".join(p.text for p in Document(io.BytesIO(raw)).paragraphs)
                else: text=raw.decode("utf-8",errors="replace")
            if not text.strip(): raise ValueError("Provide readable resume text.")
            found=found_skills(text)
            st.session_state.resume_result={"skills":found,"score":match(found,j["skills"]),"missing":[s for s in j["skills"] if s.lower() not in {x.lower() for x in found}]}
        except Exception:
            st.error("Could not read the resume. Check the file or paste its text.")
    if st.session_state.resume_result:
        r=st.session_state.resume_result
        st.metric("Last keyword match",str(r["score"])+"%")
        st.write("Detected:",", ".join(r["skills"]) or "None")
        st.write("Missing:",", ".join(r["missing"]) or "None")
        st.caption("Keyword matching is a guide, not a hiring decision.")
elif page in ("Skill gap","Learning roadmap"):
    banner(page,"Identify skills to practice for a target role")
    j=JOBS[st.selectbox("Target role",range(len(JOBS)),format_func=lambda i:JOBS[i]["role"])]
    gaps=missing(j)
    if page=="Skill gap":
        st.write("Required skills:",", ".join(j["skills"]))
        st.progress((len(j["skills"])-len(gaps))/len(j["skills"]),text="Skills covered")
        if gaps: st.warning("Missing: "+", ".join(gaps))
        else: st.success("All listed skills covered.")
    else:
        if not gaps: st.success("All listed skills covered.")
        for n,s in enumerate(gaps,1):
            st.checkbox(f"Week {n} · Practice {s}",key="task"+j["role"]+s)
            st.caption("Study fundamentals, complete a small exercise and review your work.")
elif page=="Placement chatbot":
    banner(page,"English and Tamil placement guidance")
    st.caption("Prepared guidance runs locally. No external AI service is connected.")
    for m in st.session_state.messages:
        with st.chat_message(m["role"]): st.write(m["text"])
    if q:=st.chat_input("Ask about resume, Python, aptitude or placements"):
        lower=q.lower()
        if re.search(r"[\u0b80-\u0bff]",q):
            answer="Resume-ல் உங்கள் skills, projects, achievements சேர்க்கவும். Skill gap பகுதியில் role தேர்வு செய்து பயிற்சி செய்ய வேண்டிய skills பார்க்கலாம்."
        elif "resume" in lower: answer="Tailor your resume to the role. Include relevant skills, projects and measurable achievements."
        elif "python" in lower: answer="Practice functions, collections, exceptions and small coding problems."
        elif "aptitude" in lower: answer="Practice percentages, ratios, logical reasoning and timed questions."
        elif "skill" in lower: answer="Open Skill gap, select a role and compare the listed skills with your profile."
        else: answer="Review your resume, job requirements and coding fundamentals. Ask me about resume, Python, aptitude or skills."
        st.session_state.messages.extend([{"role":"user","text":q},{"role":"assistant","text":answer}])
        st.rerun()
elif page=="Voice practice":
    banner(page,"Record and review speaking practice")
    audio=st.audio_input("Record your answer")
    if audio: st.audio(audio)
    with st.form("voice"):
        transcript=st.text_area("Type your transcript for feedback")
        duration=st.number_input("Speaking duration (seconds)",1,600,30)
        if st.form_submit_button("Review speaking pace") and transcript.strip():
            st.session_state.voice_feedback=communication(transcript,duration)
    if st.session_state.voice_feedback:
        r=st.session_state.voice_feedback
        st.metric("Estimated words per minute",r["words_per_minute"])
        for tip in r["suggestions"]: st.write("• "+tip)
    st.caption("Microphone requires browser permission. Feedback uses your typed transcript.")
elif page=="Coding assessment":
    banner(page,"Coding assessment practice")
    st.subheader("Sum of integers")
    st.write("Read space-separated integers and print their sum.")
    st.code("Input: 1 2 3\nOutput: 6")
    answer=st.text_input("Expected output for -4 4 0")
    if st.button("Check answer"):
        if answer.strip()=="0": st.success("Correct!")
        else: st.warning("Try again.")
    st.caption("This demo checks answers only. It does not execute code.")
elif page=="Readiness":
    banner(page,"Review available placement indicators")
    if st.button("Assess readiness"):
        scores={"Academic":st.session_state.profile["cgpa"]*10,"Technical":min(100,len(st.session_state.profile["skills"])*20)}
        if st.session_state.resume_result: scores["Resume keyword match"]=st.session_state.resume_result["score"]
        st.session_state.history.append(scores)
    if st.session_state.history:
        scores=st.session_state.history[-1]
        st.metric("Overall estimate",f"{sum(scores.values())/len(scores):.1f}/100")
        for label,value in scores.items(): st.progress(value/100,text=f"{label}: {value:.1f}/100")
        st.caption(f"Assessments this session: {len(st.session_state.history)}")
    else: st.info("Select Assess readiness to calculate your estimate.")
elif page=="Notifications":
    banner(page,"Session notifications")
    if st.session_state.notes:
        for note in st.session_state.notes: st.info(note)
    else: st.info("No notifications yet. Applying to a demo role adds one.")
