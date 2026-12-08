# Career Search & Application Assistant

A local-first job discovery and application preparation tool. It matches openings to your verified resume profile, prepares application forms in a visible browser, and stops for your review. You submit each application yourself.

---

## 🚀 Quick Start (One Click)

Install dependencies once:

```powershell
python -m pip install -r requirements.txt
python -m playwright install chromium
```

### Option 1: Start Application UI (Web / Desktop)
Double-click `start_app.bat` or run:
```powershell
python app.py
```
This automatically boots the local backend server and opens **http://127.0.0.1:8000** in your default web browser.

---

## Two work areas

### 1. Find jobs

Search by role and location (Bengaluru, Mumbai, or other locations worldwide), choose remote options, and compare fit scores and skill gaps. Live results come from the configured JobSpy sources. Sample data is clearly marked and is never substituted for a failed live search.

### 2. Prepare & review applications

Select roles to open their application pages in a visible Playwright browser. The assistant can fill common contact fields and attach your PDF, then pauses for your review. Unknown required answers prompt you. The assistant does not click Apply/Submit; you review and submit in the browser yourself. Confirming “submitted” in the app records that you completed the action.

The app does not create email mailboxes or store portal passwords. You can create an email account with your chosen provider yourself, then update your contact email in Settings. Some portals require you to create an account; complete passwords, CAPTCHA, and verification directly in the visible browser.

Resume uploads are limited to PDF files up to 10 MB and are kept for browser attachments. They do not overwrite your verified candidate profile. Review and update profile facts in Settings.

When `OPENAI_API_KEY` is configured, tailored cover-letter generation sends the job description and relevant resume experience/projects to OpenAI. Contact details and personal links stay local. Without a key, the app uses its local template.

---

## 🛠️ CLI Mode (Command-Line Interface)

You can also run all workflows directly via CLI:
```powershell
# Search jobs
python main.py search --query "Software Engineer" --location "Bengaluru, India" --limit 10

# 3. Match & score
python main.py match --min-score 50

# 4. Tailor cover letter & resume highlights
python main.py tailor --job-id <JOB_ID>

# Apply with interactive review; submit manually in the visible browser
python main.py apply --job-id <JOB_ID> --review
```

---

## Architecture Overview

```
job_apply/
├── user_profile/
│   ├── schema.py               # Pydantic profile schema & QA validation
│   ├── candidate_profile.yaml  # Verified source of truth for candidate data
│   └── loader.py               # Profile parser & saver
├── parser/
│   └── pdf_extractor.py        # PDF text & structure extractor
├── server/
│   └── api.py                  # FastAPI REST & WebSocket backend
├── web/
│   └── index.html              # Modern single-page interactive application UI
├── storage/
│   └── db.py                   # SQLite storage for jobs, fit evaluations, & submissions
├── scraper/
│   └── job_scraper.py          # JobSpy scraper wrapper + explicit demo data
├── matcher/
│   └── matcher.py              # Semantic matching, skill gap analysis & recommendation
├── tailor/
│   └── generator.py            # Grounded cover letter & resume bullet point generator
├── applier/
│   ├── interactive_runner.py   # WebSocket live applier with live Q&A prompts
│   └── playwright_applier.py   # Browser automation with review checkpoint
├── app.py                      # One-command app launcher (opens browser)
├── start_app.bat               # Windows double-click shortcut
├── main.py                     # Unified CLI
└── requirements.txt            # Project dependencies
```
*Output displays a color-coded table showing Match Score, Recommendation (APPLY/REVIEW/SKIP), Matched Skills, and Missing Gaps.*

### 5. Generate Tailored Materials
```bash
python main.py tailor --job-id <JOB_ID>
```

### 6. Run Application Bot with Review Checkpoint
```bash
# Opens browser, autofills fields, and pauses for your approval before final submission
python main.py apply --job-id <JOB_ID> --review
```
