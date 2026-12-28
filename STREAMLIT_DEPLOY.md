# Streamlit Community Cloud demo

The Flask application remains available as app.py. The Streamlit entry point is streamlit_app.py.

1. Install dependencies with python -m pip install -r requirements.txt
2. Run locally with python -m streamlit run streamlit_app.py
3. Commit streamlit_app.py and requirements.txt to GitHub.
4. At https://share.streamlit.io/ create an app using the repository, main branch and streamlit_app.py.
5. In Advanced settings select Python 3.12 and deploy.

The Streamlit version uses sample jobs and per-session state. It does not connect to the Flask database or provide officer accounts. The chatbot uses prepared guidance, voice feedback uses a typed transcript, and coding practice checks an answer without executing code. Session data is temporary. Do not commit real student data, resumes, credentials or database files.

The Streamlit interface follows the Flask dashboard's navy and teal palette, dashboard sections and assistant launcher. Streamlit widgets differ from the Flask HTML interface. Officer accounts, persistent records and the full Flask chatbot are not included in this demo.
