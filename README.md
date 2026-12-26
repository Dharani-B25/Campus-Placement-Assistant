# Campus Placement Assistant

An extension of the supplied Flask project with student and placement officer workspaces, responsive navigation, animated dashboards and database-backed tools.

## Run in VS Code on Windows

Open this folder in VS Code, then open its PowerShell terminal. Python 3.11 or 3.12 is recommended.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:SECRET_KEY = "replace-with-a-long-random-secret"
.\.venv\Scripts\python.exe app.py
```

Visit http://127.0.0.1:5000. If `py -3.12` is unavailable, use `python -m venv .venv` with your installed Python. The included VS Code launch configuration runs `app.py` using the selected Python interpreter.

Students can register on the login page. A fresh database creates an officer account and prints its initial password in the terminal. Set `ADMIN_PASSWORD` before the first run to choose that password. The supplied database may already contain an officer account, whose password is unchanged. To reset an existing officer password, use the interactive command below.

```powershell
.\.venv\Scripts\python.exe manage_admin.py
```

Keep `SECRET_KEY` stable across restarts and private. For a randomly generated value, run `python -c "import secrets; print(secrets.token_hex(32))"`.

## What is included

- Resume studio extracts PDF and DOCX text, checks sections and skills, compares job requirements, saves analysis history and suggests improvements. The score is a transparent content checklist. It cannot validate visual layout or predict hiring decisions. Scanned PDFs require OCR beforehand.
- Job recommendations combine academic eligibility, skill coverage and TF-IDF text similarity using profile, career interests, resume and job descriptions.
- Skill gaps distinguish acquired, partial and missing skills. Weekly learning plans use the selected role and level, with progress tracking and learning resources.
- Officer analytics use database records and support department, graduation year, company and status filters. Charts refresh every 30 seconds while visible. Filtered reports export as CSV. Package statistics include selected applications with a numeric LPA package.
- Notifications are derived from saved opportunities, eligibility, deadlines, interviews, application statuses and skill gaps. They synchronize on sign-in page loads, periodic unread checks and application or interview changes. Officers can publish announcements. Preferences and read status are stored.
- Coding lab supports Python, Java and C through isolated Docker containers. Without Docker and the required local images, submission returns an unavailable message. No submitted code is executed by the Flask process.
- Voice practice requests microphone permission, records locally in the browser, supports replay and editable transcription, and saves communication estimates and history. Browser speech recognition may use the browser provider's online service. Manual transcription is available when recognition is unsupported.
- The officer assistant routes supported questions to database-backed tools. Student sessions cannot access officer tools or another student's records.

## Optional coding execution

Install and start Docker Desktop. Download only the images you intend to use.

```powershell
docker pull python:3.12-slim
docker pull eclipse-temurin:21-jdk
docker pull gcc:13
```

Containers run without network access, with a read-only root, dropped capabilities, memory, CPU, process, output and time limits. Use a dedicated isolated worker and additional infrastructure controls before exposing this service to untrusted public users.

## Optional AI suggestions

The existing OpenAI-compatible assistant accepts these environment variables. Resume suggestions can be enabled separately. Only detected skill names and section flags are sent by that feature.

```powershell
$env:LLM_API_KEY = "your-key"
$env:LLM_API_URL = "https://api.openai.com/v1/chat/completions"
$env:LLM_MODEL = "gpt-4o-mini"
$env:RESUME_LLM_ENABLED = "1"
```

Without a configured model, resume feedback uses deterministic checks and recommendations use TF-IDF and skill matching. Student chat can send the signed-in student's profile to the configured provider. Review your institution's privacy requirements before enabling it.

## Database and migration

The supplied project uses SQLite. The included `placement.db` retains the supplied records. Startup adds new tables and indexes, links matching company IDs and fills missing eligibility criteria. Back up your database before using it with real data. Existing records are not removed. Destructive student and company deletion actions are disabled to preserve history.

New tables include `resume_analyses`, `gap_analyses`, `career_preferences`, `notifications`, `notification_preferences`, `coding_questions`, `coding_submissions` and `voice_sessions`. Learning uses the existing roadmap and progress tables.

For MySQL 8, create an empty database and a database user with permission to create tables, indexes and foreign keys. The following command copies the SQLite data into that empty database. It refuses to overwrite an existing schema. Keep a backup and verify the copied counts before switching.

```powershell
$env:MYSQL_HOST = "127.0.0.1"
$env:MYSQL_PORT = "3306"
$env:MYSQL_USER = "placement_user"
$env:MYSQL_PASSWORD = "your-password"
$env:MYSQL_DATABASE = "placement"
.\.venv\Scripts\python.exe migrate_mysql.py --source placement.db
.\.venv\Scripts\python.exe app.py
```

Unset `MYSQL_HOST` to return to SQLite. The migration reads its source without modifying it. MySQL DDL is not transactional. If migration fails, inspect the error and use a new empty target database for a retry. Live MySQL and Docker execution require your local services and were not available for verification in this environment.

## Verification

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests use a temporary copy of the included database. They cover existing pages, management routes, role restrictions, CSRF, resume parsing, skill plans, notifications, voice persistence and coding isolation failure handling. Live microphone access, browser speech services, Docker and MySQL require local verification.

## Implementation map

| Area | Files |
| --- | --- |
| Existing application and access controls | `app.py` |
| New APIs, analysis, notifications and officer tools | `enhancements.py` |
| MySQL compatibility and copy migration | `mysql_compat.py`, `migrate_mysql.py` |
| Navigation and workspace pages | `templates/` |
| Responsive theme, animation and interactions | `static/theme.css`, `static/workspace.js` |
| Automated checks | `tests/test_workspace.py` |

The original preparation and readiness features remain available. Readiness reassessment preserves previously saved roadmap progress. The Flask development server is intended for local use. For institutional deployment, add a production WSGI server, HTTPS, secure cookies, rate limiting, backups and a privacy and retention policy.


## Assistant and voice input

The AI Assistant button is available on every signed-in page. Select English or Tamil, click Mic, review the transcript and click Send. Chrome on localhost or HTTPS is recommended. Allow microphone access when the browser asks. Speech recognition depends on browser support and may use the browser provider's online speech service.

If browser speech recognition is unavailable, an optional recording fallback can send audio to a configured transcription provider after the user confirms. Configure it before starting the app if your institution permits sending recordings to that provider.

    $env:TRANSCRIPTION_API_KEY = "your-transcription-provider-key"
    $env:TRANSCRIPTION_API_URL = "https://api.openai.com/v1/audio/transcriptions"
    $env:TRANSCRIPTION_MODEL = "whisper-1"

The default URL and model are used only when a transcription key is configured. The browser microphone and the optional transcription service require local verification. For chatbot model responses, configure the LLM settings described above. Without them the assistant uses the existing database tools and built-in answers.

After updating templates or Python files, stop the running Flask process with Ctrl+C, start it again and use Ctrl+F5 in the browser.


## Spoken assistant replies

Open AI Assistant and enable **Speak replies** to read new responses aloud. Use **Listen** on an individual reply or **Stop voice** to stop playback. Speech output uses the browser's installed speech voices. Tamil playback requires a compatible Tamil voice on the device. Voice availability varies by browser and operating system.


### Online Tamil voice

The **Online Tamil voice** option uses the optional Microsoft Edge speech service through edge-tts. Enabling it asks for consent to send Tamil reply text to Microsoft for audio generation. The text may contain student information. Leave it disabled if your institution does not permit this transfer. Internet access is required. Use **Test Tamil voice** to check playback, then enable **Speak replies** for automatic playback. If the browser blocks automatic audio, press Play on the displayed audio controls.
