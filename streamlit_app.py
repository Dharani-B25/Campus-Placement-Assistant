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
import streamlit_backend as service

if "workspace" not in st.session_state:
    st.session_state.workspace=service.create_workspace()
workspace=st.session_state.workspace

def api(path, data=None, role="student", upload=None, field="resume"):
    try:
        return service.call(workspace,path,"POST" if data is not None or upload else "GET",
                            data,role,upload,field)
    except ValueError as exc:
        st.error(str(exc))
        return None

def banner(title,subtitle):
    st.markdown(f'<div class="hero"><span class="eyebrow">Placement workspace</span><h1>{title}</h1><p>{subtitle}</p></div>',unsafe_allow_html=True)

def show_gap(result):
    if not result: return
    if result["match"] is not None:
        st.metric("Skill match",str(result["match"])+"%")
        st.progress(result["match"]/100)
    for label,key in [("Already acquired","acquired"),("Partially acquired","partial"),("Missing skills","missing")]:
        st.write("**"+label+"**",", ".join(result[key]) or "None")
    if result["roadmap"]:
        st.markdown("#### Suggested learning")
        for item in result["roadmap"]:
            st.markdown(f"Week {item['week']} · [{item['skill']}]({item['resource']})")

def chat_reply(q,role):
    result=api("/api/chat",{"message":q[:500]},role=role)
    if result: return result.get("answer","No response.")
    return "Could not answer this question."

st.sidebar.markdown("### 🎓 CP  Placement Assistant")
mode=st.sidebar.selectbox("Demo workspace",["Student","Placement officer"])
role="student" if mode=="Student" else "officer"
st.sidebar.caption("STUDENT WORKSPACE" if role=="student" else "PLACEMENT OFFICE")
pages=(["Overview","Job recommendations","Resume studio","Skill gap","Learning roadmap","Coding lab","Voice practice","Notifications","Preparation","Readiness"]
       if role=="student" else ["Overview","Placement analytics","Officer assistant","Announcements"])
page=st.sidebar.radio("Navigation",pages,label_visibility="collapsed")
st.sidebar.caption("Isolated demo · Sample records")
if "chat_messages" not in st.session_state: st.session_state.chat_messages=[]
if role=="student":
    with st.container(key="assistant_panel"):
        with st.popover("✦ Placement AI Assistant"):
            st.markdown("#### Placement Assistant")
            st.caption("English and Tamil · Answers use your demo records.")
            for m in st.session_state.chat_messages[-8:]:
                with st.chat_message(m["role"]): st.write(m["text"])
            if st.session_state.chat_messages:
                last=st.session_state.chat_messages[-1]["text"]
                consent_voice=st.checkbox("Allow sending reply text to Microsoft speech",key="speech_consent")
                if st.button("Read Tamil reply aloud",disabled=not consent_voice):
                    try: st.audio(service.speech(workspace,last),format="audio/mp3")
                    except ValueError as exc: st.warning(str(exc))
            capabilities=api("/api/chat/voice-capabilities") or {}
            if capabilities.get("transcription"):
                recording=st.audio_input("Record a question",key="chat_recording")
                consent=st.checkbox("Allow sending audio for transcription",key="transcribe_consent")
                if st.button("Transcribe question",disabled=not recording or not consent):
                    result=api("/api/chat/transcribe",{},upload=("question.wav",recording.getvalue()),field="audio")
                    if result:
                        st.session_state["chat_draft"]=result["text"]
                        st.rerun()
            else:
                st.caption("Microphone transcription requires a configured speech API.")
            with st.form("assistant_message",clear_on_submit=True):
                q=st.text_input("Ask a placement question",key="chat_draft")
                if st.form_submit_button("Send") and q.strip():
                    answer=chat_reply(q,"student")
                    st.session_state.chat_messages.extend([{"role":"user","text":q},{"role":"assistant","text":answer}])
                    st.rerun()

user,jobs,applications=service.dashboard(workspace)
labels={j["id"]:j["company"]+" · "+j["role"] for j in jobs}
def target():
    return st.selectbox("Target job",list(labels),format_func=labels.get)

if page=="Overview" and role=="student":
    banner("Hello, "+__import__("html").escape(user["name"]),"Your placement dashboard")
    cols=st.columns(4)
    interviews=service.interviews(workspace)
    eligible=[j for j in jobs if user["cgpa"]>=j["min_cgpa"] and user["arrears"]<=j["max_arrears"]]
    for col,label,value in zip(cols,["Open drives","Eligible","Applications","Interviews"],[len(jobs),len(eligible),len(applications),len(interviews)]):
        col.metric(label,value)
    st.markdown("### Eligible companies")
    esc=__import__("html").escape
    for j in eligible: st.markdown(f'<div class="eligible-card"><b>{esc(j["company"])}</b> · {esc(j["role"])} <span class="tag">Eligible</span></div>',unsafe_allow_html=True)
    left,right=st.columns([2,1],gap="large")
    with left:
        st.markdown("### Open drives")
        search=st.text_input("Search company or role").lower()
        applied={a["id"] for a in applications}
        for j in jobs:
            if search and search not in labels[j["id"]].lower(): continue
            esc=__import__("html").escape
            st.markdown(f'<div class="drive-card"><span class="eyebrow">{esc(j["company"])}</span><h3>{esc(j["role"])}</h3><div class="criteria">CGPA ≥ {j["min_cgpa"]} · {esc(j["required_skills"] or "")}</div></div>',unsafe_allow_html=True)
            if j["id"] in applied: st.success("Applied")
            elif j in eligible:
                if st.button("Apply now",key="apply"+str(j["id"]),type="primary"):
                    service.apply_to_job(workspace,j["id"])
                    st.rerun()
            else: st.warning("Not academically eligible")
        st.markdown("### My applications")
        for a in applications: st.write(a["company"],"·",a["role"],"·",a["status"])
        if not applications: st.info("No applications yet.")
    with right:
        st.markdown("### Upcoming interviews")
        if not interviews: st.caption("No interviews scheduled.")
        for i in interviews: st.write(i["company"],i["role"],i["interview_date"],i["interview_time"])
        st.markdown("### Profile")
        with st.form("profile"):
            cgpa=st.number_input("CGPA / 10",0.0,10.0,float(user["cgpa"]),0.1)
            arrears=st.number_input("Arrears",0,100,int(user["arrears"]))
            dept=st.text_input("Department",user["department"] or "")
            year=st.number_input("Graduation year (0 if unknown)",0,2100,int(user["graduation_year"] or 0))
            skills=st.text_area("Skills (comma separated)",user["skills"] or "")
            aptitude=st.number_input("Aptitude score",0,100,int(user["aptitude_score"] or 0))
            comm=st.number_input("Communication score",0,100,int(user["communication_score"] or 0))
            if st.form_submit_button("Save profile",type="primary"):
                service.save_profile(workspace,cgpa,arrears,dept,year or None,skills,aptitude,comm)
                st.success("Profile saved.")
elif page=="Job recommendations":
    banner(page,"Eligible opportunities and personalized skill matching")
    pref=api("/api/workspace/interests") or {}
    with st.form("interests"):
        interests=st.text_input("Career interests",pref.get("interests",""))
        if st.form_submit_button("Save interests"):
            api("/api/workspace/interests",{"interests":interests})
    for j in api("/api/workspace/recommendations") or []:
        with st.container(border=True):
            st.subheader(j["company"]+" · "+j["role"])
            st.write(j["reason"],"·",j["requirements"])
            st.progress(j["match"]/100,text=f"Match {j['match']}%")
            st.write("Skills to build:",", ".join(j["missing"]+j["partial"]) or "None")
            if j["eligibility_gaps"]: st.warning(", ".join(j["eligibility_gaps"]))
elif page=="Resume studio":
    banner(page,"Resume analysis, skills and suggestions")
    job=target()
    upload=st.file_uploader("PDF or DOCX",type=["pdf","docx"])
    if st.button("Analyze resume",type="primary"):
        if not upload: st.warning("Choose a file first.")
        elif upload.size>5*1024*1024: st.warning("Maximum file size is 5 MB.")
        else: api("/api/workspace/resume",{"job_id":str(job)},upload=(upload.name,upload.getvalue()))
    for row in api("/api/workspace/resume") or []:
        r=row["result"]
        with st.expander(row["filename"],expanded=True):
            st.metric("Content checklist score",r["score"])
            if r["match"] is not None: st.metric("Job skill match",str(r["match"])+"%")
            st.write("Detected skills:",", ".join(r["skills"]) or "None")
            st.write("Missing:",", ".join(r["missing"]) or "None")
            for tip in r["suggestions"]: st.write("• "+tip)
            st.write("Suggested summary",r["summary"])
            for section,lines in r["section_details"].items(): st.write(section,": ",", ".join(lines))
            for note in r["formatting_notes"]: st.caption(note)
elif page=="Skill gap":
    banner(page,"Compare your profile and latest resume with a target role")
    job=target()
    if st.button("Analyze gap",type="primary"):
        result=api("/api/workspace/skills",{"job_id":job})
        if result: st.markdown("### Analysis result"); show_gap(result)
    with st.form("skill_level"):
        skill=st.text_input("Skill name")
        level=st.selectbox("Level",["acquired","partial","missing"])
        if st.form_submit_button("Save level") and skill.strip():
            api("/api/workspace/skill-level",{"skill":skill,"level":level})
            st.success("Level saved. Run Analyze gap again.")
    st.markdown("### Saved analyses")
    for row in api("/api/workspace/skills") or []:
        with st.expander(labels.get(row["job_id"],"Job")): show_gap(row["result"])
elif page=="Learning roadmap":
    banner(page,"Generate a plan from your missing and partial skills")
    job=target()
    level=st.selectbox("Learning level",["beginner","intermediate","advanced"])
    if st.button("Generate weekly plan",type="primary"):
        if api("/api/workspace/learning",{"job_id":job,"level":level}): st.success("Plan ready.")
    rows=api("/api/workspace/learning") or []
    if rows: st.progress(sum(bool(r["completed"]) for r in rows)/len(rows),text="Overall progress")
    for r in rows:
        done=st.checkbox(f"Week {r['week_number']} · {r['task']}",value=bool(r["completed"]),key="progress"+str(r["id"]))
        if done!=bool(r["completed"]): service.progress(workspace,r["id"],done); st.rerun()
        if r.get("resource"): st.markdown(f"[Learning resource]({r['resource']})")
    if not rows: st.info("Generate a plan to get started.")
elif page=="Coding lab":
    banner(page,"Practice coding questions and review submissions")
    data=api("/api/workspace/coding") or {}
    questions=data.get("questions",[])
    if questions:
        q=st.selectbox("Question",questions,format_func=lambda x:x["difficulty"]+" · "+x["title"])
        st.write(q["description"])
        st.code("Input: "+q["sample"][0]+"Output: "+q["sample"][1])
        language=st.selectbox("Language",["python","java","c"])
        source=st.text_area("Source code",height=200)
        if st.button("Run assessment"):
            result=api("/api/workspace/coding",{"question_id":q["id"],"language":language,"source":source})
            if result: st.write(result)
    st.markdown("### Submission history")
    for h in data.get("history",[]): st.write(h["language"],h["result"],h["created_at"])
    st.caption("Code execution requires the configured isolated Docker runner. Cloud may report unavailable.")
elif page=="Voice practice":
    banner(page,"Record and review speaking practice")
    prompt=st.text_input("Practice prompt","Tell me about a project you built.")
    audio=st.audio_input("Record your answer")
    transcript=st.text_area("Review or type your transcript")
    duration=st.number_input("Duration in seconds",1,600,30)
    if st.button("Save voice review"):
        if audio and transcript.strip():
            api("/api/workspace/voice",{"prompt":prompt,"transcript":transcript,"duration":str(duration)},upload=("recording.wav",audio.getvalue()),field="audio")
        else: st.warning("Record audio and provide a transcript first.")
    for row in api("/api/workspace/voice") or []:
        with st.expander(row["prompt"]):
            st.metric("Estimated words/min",row["result"]["words_per_minute"])
            for tip in row["result"]["suggestions"]: st.write(tip)
    st.caption("Microphone permission is required. Feedback uses your transcript.")
elif page=="Notifications":
    banner(page,"Manage placement notifications")
    data=api("/api/workspace/notifications") or {}
    prefs=data.get("preferences",{})
    with st.form("preferences"):
        choices={k:st.checkbox(k.title(),bool(prefs.get(k,True))) for k in ["opportunities","interviews","applications","learning"]}
        if st.form_submit_button("Save preferences"): api("/api/workspace/notifications",{"preferences":choices})
    if st.button("Mark all read"): api("/api/workspace/notifications",{"all":True}); st.rerun()
    for row in data.get("items",[]): st.write(row["message"],"·", "Read" if row["read_at"] else "Unread")
elif page=="Preparation":
    banner(page,"Aptitude, technical and HR preparation")
    aptitude,technical,hr,mock=st.tabs(["Aptitude","Technical","HR","Mock interview"])
    with aptitude:
        for q in service.aptitude_questions(workspace):
            st.markdown("#### "+q["category"])
            answer=st.radio(q["question"],q["options"],index=None,key="apt"+str(q["id"]))
            if answer is not None:
                feedback=service.aptitude_check(workspace,q["id"],answer)
                st.info(("Correct. " if feedback["correct"] else "Try again. ")+feedback["explanation"])
    with technical:
        for topic in ["Python","Java","C","C++","SQL","DBMS","Operating Systems","Computer Networks","Data Structures"]:
            with st.expander(topic): st.write("Review fundamentals and practice a small coding exercise.")
    with hr:
        for q in ["Tell me about yourself","What are your strengths and weaknesses?","What are your career goals?","Why should we hire you?","Why this company?"]:
            with st.expander(q): st.write("Structure your answer around a situation, action and result.")
    with mock:
        topic=st.selectbox("Topic",["Python","SQL","HR","DSA"])
        if st.button("Start mock interview"):
            result=api("/api/mock/start",{"topic":topic})
            if result: st.session_state.mock_question=result["question"]
        if "mock_question" in st.session_state:
            st.write(st.session_state.mock_question)
            answer=st.text_area("Your answer")
            if st.button("Evaluate answer") and answer.strip():
                result=api("/api/mock/evaluate",{"question":st.session_state.mock_question,"answer":answer})
                if result: st.metric("Score",str(result["score"])+"/100"); st.write(result["feedback"])
elif page=="Readiness":
    banner(page,"Placement readiness")
    if st.button("Reassess readiness",type="primary"):
        result=api("/api/readiness/assess",{})
        if result: st.session_state.last_assessment=result
    if "last_assessment" in st.session_state:
        r=st.session_state.last_assessment
        st.metric("Overall score",str(r["score"])+"/100" if r["score"] is not None else "Pending")
        st.write(r["level"])
        for label,value in r["components"].items():
            if value is None: st.caption(label.replace("_"," ").title()+": Not assessed")
            else: st.progress(min(1.0,max(0.0,value/100)),text=label.replace("_"," ").title()+f": {value:.1f}/100")
    st.caption("Readiness uses available profile, resume and assessment scores.")
elif role=="officer":
    banner(page,"Placement office demo")
    if page in ("Overview","Placement analytics"):
        data=api("/api/workspace/analytics",role="officer") or {}
        for k in ["total","eligible","placed","seeking","rate"]:
            st.metric(k.title(),data.get(k) if data.get(k) is not None else "—")
        if page=="Overview":
            records=service.office_records(workspace)
            st.markdown("### Students"); st.dataframe(records["students"])
            st.markdown("### Applications"); st.dataframe(records["applications"])
            with st.form("new_job"):
                company=st.text_input("Company"); name=st.text_input("Role")
                skills=st.text_input("Required skills"); cgpa=st.number_input("Minimum CGPA",0.0,10.0,6.0)
                arrears=st.number_input("Maximum arrears",0,100,2)
                if st.form_submit_button("Add demo drive") and company.strip() and name.strip():
                    service.office_update(workspace,"job",(company,name,skills,cgpa,arrears)); st.rerun()
            with st.form("schedule_interview"):
                student_id=st.selectbox("Student",records["students"],format_func=lambda r:r["name"])
                job_id=st.selectbox("Job",records["jobs"],format_func=lambda r:r["company"]+" · "+r["role"])
                date=st.date_input("Interview date")
                kind=st.text_input("Interview type","Technical")
                if st.form_submit_button("Schedule interview"):
                    service.office_update(workspace,"interview",(student_id["id"],job_id["id"],date.isoformat(),kind))
                    st.success("Interview scheduled.")
            if records["applications"]:
                aid=st.selectbox("Application ID",[a["id"] for a in records["applications"]])
                status=st.selectbox("Status",["Applied","Shortlisted","Interview","Selected","Rejected"])
                if st.button("Update status"): service.office_update(workspace,"status",(aid,status)); st.rerun()
        else:
            for k in ["departments","companies","statuses","skills","graduation_years"]:
                st.markdown("### "+k.replace("_"," ").title()); st.write(data.get(k,{}))
    elif page=="Officer assistant":
        q=st.text_input("Ask about placement records")
        if st.button("Search records") and q: st.write(chat_reply(q,"officer"))
    elif page=="Announcements":
        message=st.text_input("Announcement")
        if st.button("Publish") and message:
            if api("/api/workspace/office-notifications",{"message":message},role="officer"): st.success("Published.")
        for row in api("/api/workspace/office-notifications",role="officer") or []: st.write(row["message"])
