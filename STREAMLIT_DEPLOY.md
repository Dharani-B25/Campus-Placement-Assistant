# Streamlit Community Cloud

The Streamlit entry point is streamlit_app.py. The original Flask application remains in app.py.

1. Commit streamlit_app.py, streamlit_backend.py and requirements.txt to GitHub.
2. Open https://share.streamlit.io/ and select the repository and main branch.
3. Set the main file path to streamlit_app.py and select Python 3.12 in Advanced settings.
4. Deploy and open the HTTPS URL.

For local testing, install requirements and run python -m streamlit run streamlit_app.py.

The Streamlit app uses the Flask project's analysis and placement APIs with an isolated temporary database per browser session. It starts with fictional records. The Student and Placement officer modes are demonstrations and do not provide production authentication. Records disappear when the session ends. Do not enter real student information.

Skill gaps include skills from the profile and latest resume analysis, plus explicitly saved skill levels. Git is missing for the sample Software Trainee role until it is acquired or marked acquired. Coding execution requires the original isolated Docker runner and may be unavailable on Community Cloud. Voice feedback uses a typed transcript. Chat uses the original response logic and may use an external model only if explicitly configured.
