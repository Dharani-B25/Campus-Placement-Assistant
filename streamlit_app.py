"""Campus Placement Assistant — session-only Streamlit demo."""
import io
import re
import streamlit as st
from enhancements import found_skills, match, communication

st.set_page_config(page_title="Campus Placement Assistant", page_icon="🎓", layout="wide")
st.markdown("""<style>
[data-testid="stAppViewContainer"]{background:radial-gradient(ellipse at 90% 0%,#dbeeea,transparent 34rem),linear-gradient(145deg,#f7f9fc,#edf3f8);color:#16283f}
[data-testid="stSidebar"]{background:linear-gradient(165deg,#11283f,#163a4b 70%,#164b54);box-shadow:5px 0 20px #16324922}
[data-testid="stSidebar"] *{color:#edf5fa}
[data-testid="stSidebar"] [role="radiogroup"] label{padding:8px 12px;border-radius:10px;transition:background .2s,transform .2s}
[data-testid="stSidebar"] [role="radiogroup"] label:hover{background:#ffffff18;transform:translateX(3px)}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked){background:linear-gradient(90deg,#2f9b9c70,#ffffff12)}
[data-testid="stSidebar"] [role="radiogroup"] label>div:first-child{display:none}
.hero{position:relative;overflow:hidden;padding:28px 32px;border-radius:18px;background:linear-gradient(110deg,#102a43,#174c63 58%,#16796f);color:white;margin-bottom:20px;box-shadow:0 12px 28px #16394d28}
.hero h1{color:white;margin:4px 0;font-size:2.25rem}.hero p{color:#d8f4ed;margin:0}
.hero .eyebrow{color:#b6f5e4}
.hero:after{content:"";position:absolute;inset:0;pointer-events:none;background:linear-gradient(110deg,transparent 30%,#ffffff16 46%,transparent 62%);animation:sheen 7s ease-in-out infinite}
@keyframes sheen{0%,65%{transform:translateX(-100%)}90%,100%{transform:translateX(100%)}}
.eyebrow{font-size:.78rem;text-transform:uppercase;letter-spacing:.09em;font-weight:750;color:#176e83}
[data-testid="stMetric"],.drive-card,.eligible-card{background:#fff;border:1px solid #dce5ee;padding:16px;border-radius:14px;box-shadow:0 5px 18px #17354d0b}
[data-testid="stMetric"]{border-top:3px solid #238c94}
.drive-card,.eligible-card{margin:10px 0;animation:enter .45s ease both}
@keyframes enter{from{opacity:.5;transform:translateY(8px)}to{opacity:1;transform:translateY(0)}}
.drive-card h3,.eligible-card h3{margin:0 0 5px;color:#16283f}
.tag{display:inline-block;background:#d9f0e9;color:#086b59;padding:4px 10px;border-radius:20px;font-size:.85rem;font-weight:700}
.criteria{color:#52657a;font-size:.92rem;margin-top:9px}
.stButton button,.stPopover button{border-radius:11px;transition:transform .2s,box-shadow .2s}
.stButton button:hover,.stPopover button:hover{transform:translateY(-2px);box-shadow:0 6px 14px #14748630}
button[kind="primary"]{background:linear-gradient(120deg,#14687d,#137c72);color:white}
.st-key-assistant_panel{position:fixed;right:24px;bottom:20px;width:auto!important;z-index:999}
.st-key-assistant_panel button{background:linear-gradient(125deg,#123b54,#08796e);color:white;border-radius:16px;box-shadow:0 8px 22px #103c5250}
@media(prefers-reduced-motion:reduce){*,*:before,*:after{animation-duration:.01ms!important;transition-duration:.01ms!important}}
</style>""",unsafe_allow_html=True)
JOBS=[
 {"company":"Nova Systems (Demo)","role":"Software Trainee","skills":["Python","SQL","Git"],"cgpa":6.5},
 {"company":"Orbit Analytics (Demo)","role":"Data Analyst","skills":["Python","SQL","Excel"],"cgpa":7.0},
 {"company":"Vertex Labs (Demo)","role":"Web Developer","skills":["HTML","CSS","JavaScript"],"cgpa":6.0}]
for key,value in {"profile":{"name":"Student","cgpa":7.0,"skills":["Python","SQL"]},
                  "applications":{},"history":[],"messages":[],"resume_result":None,"notes":[],"voice_feedback":None}.items():
    if key not in st.session_state: st.session_state[key]=value

def banner(title,subtitle):
    st.markdown(f'<div class="hero"><span class="eyebrow">Student workspace</span><h1>{title}</h1><p>{subtitle}</p></div>',unsafe_allow_html=True)

def missing(job):
    have={s.lower() for s in st.session_state.profile["skills"]}
    return [s for s in job["skills"] if s.lower() not in have]

def reply(q):
    t=q.lower()
    if re.search(r"[\u0b80-\u0bff]",q):
        return "Resume-ல் உங்கள் skills, projects, achievements சேர்க்கவும். Skill gap பகுதியில் role தேர்வு செய்து பயிற்சி செய்ய வேண்டிய skills பார்க்கலாம்."
    if "resume" in t: return "Tailor your resume to the role. Include relevant skills, projects and measurable achievements."
    if "python" in t: return "Practice functions, collections, exceptions and small coding problems."
    if "aptitude" in t: return "Practice percentages, ratios, logical reasoning and timed questions."
    if "skill" in t: return "Open Skill gap, select a role and compare the listed skills with your profile."
    return "Review your resume, job requirements and coding fundamentals. Ask about resume, Python, aptitude or skills."

st.sidebar.markdown("### 🟦 CP  Placement Assistant")
st.sidebar.caption("STUDENT WORKSPACE")
page=st.sidebar.radio("Navigation",["Overview","Job recommendations","Resume studio","Skill gap","Learning roadmap","Coding lab","Voice practice","Notifications","Preparation","Readiness"],label_visibility="collapsed")
st.sidebar.caption("Demo workspace · Session-only data")
with st.container(key="assistant_panel"):
    with st.popover("✦ Placement AI Assistant"):
        st.markdown("#### Placement Assistant")
        st.caption("English & Tamil · Prepared guidance")
        for m in st.session_state.messages[-8:]:
            with st.chat_message(m["role"]): st.write(m["text"])
        with st.form("assistant_message",clear_on_submit=True):
            q=st.text_input("Ask a placement question")
            if st.form_submit_button("Send") and q.strip():
                st.session_state.messages.extend([{"role":"user","text":q[:1000]},{"role":"assistant","text":reply(q)}])
                st.rerun()

if page=="Overview":
    banner("Hello, "+__import__("html").escape(st.session_state.profile["name"]),"Your placement dashboard")
    a,b,c,d=st.columns(4)
    eligible_count=sum(st.session_state.profile["cgpa"]>=j["cgpa"] for j in JOBS)
    a.metric("Open drives",len(JOBS))
    b.metric("Eligible",eligible_count)
    c.metric("Applications",len(st.session_state.applications))
    d.metric("Interviews",0)
    st.markdown("### Eligible companies")
    for j in JOBS:
        if st.session_state.profile["cgpa"]>=j["cgpa"]:
            st.markdown(f'<div class="eligible-card"><b>{j["company"]}</b> · {j["role"]} &nbsp; <span class="tag">Eligible</span></div>',unsafe_allow_html=True)
    left,right=st.columns([2,1],gap="large")
    with left:
        st.markdown("### Open drives")
        search=st.text_input("Search company or role").lower()
        for i,j in enumerate(JOBS):
            if search and search not in (j["company"]+" "+j["role"]).lower(): continue
            st.markdown(f'<div class="drive-card"><span class="eyebrow">{j["company"]}</span><h3>{j["role"]}</h3><div class="criteria">CGPA ≥ {j["cgpa"]} · {", ".join(j["skills"])}</div></div>',unsafe_allow_html=True)
            if i in st.session_state.applications: st.success("Applied")
            elif st.session_state.profile["cgpa"]>=j["cgpa"]:
                if st.button("Apply now",key=f"overview_apply{i}",type="primary"):
                    st.session_state.applications[i]="Applied"
                    st.session_state.notes.insert(0,"Applied to "+j["role"])
                    st.rerun()
            else: st.warning("CGPA below requirement")
        st.markdown("### My applications")
        if not st.session_state.applications: st.info("Apply to a demo drive to track it here.")
        for i,status in st.session_state.applications.items():
            st.write(JOBS[i]["role"],"·",status)
    with right:
        st.markdown("### Upcoming interviews")
        st.info("No interviews scheduled.")
        st.markdown("### Profile")
        with st.form("profile"):
            name=st.text_input("Display name",st.session_state.profile["name"])
            cgpa=st.number_input("CGPA / 10",0.0,10.0,float(st.session_state.profile["cgpa"]),0.1)
            skills=st.text_area("Skills (comma separated)",", ".join(st.session_state.profile["skills"]))
            if st.form_submit_button("Save profile",type="primary"):
                st.session_state.profile={"name":name[:80],"cgpa":cgpa,"skills":[x.strip() for x in skills.split(",") if x.strip()][:40]}
                st.success("Profile saved for this session.")
        st.markdown("### Resume")
        st.caption("Open Resume studio from the sidebar to analyze your resume.")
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
elif page=="Resume studio":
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
elif page=="Coding lab":
    banner(page,"Coding assessment practice")
    st.subheader("Sum of integers")
    st.write("Read space-separated integers and print their sum.")
    st.code("Input: 1 2 3\nOutput: 6")
    answer=st.text_input("Expected output for -4 4 0")
    if st.button("Check answer"):
        if answer.strip()=="0": st.success("Correct!")
        else: st.warning("Try again.")
    st.caption("This demo checks answers only. It does not execute code.")
elif page=="Preparation":
    banner(page,"Practice for your next placement interview")
    for topic,tip in [("Technical","Review Python, SQL and data structures."),("Aptitude","Practice ratios, percentages and logical reasoning."),("HR","Prepare a short introduction and examples of your work.")]:
        with st.expander(topic): st.write(tip)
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
