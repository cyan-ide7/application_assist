import os
import sys
import json
import asyncio
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional
from fastapi import FastAPI, UploadFile, File, Form, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from pydantic import BaseModel

# Add parent directory to path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from user_profile.loader import load_candidate_profile, save_candidate_profile
from user_profile.schema import CandidateProfile
from parser.pdf_extractor import extract_text_from_pdf
from storage.db import JobDatabase
from scraper.job_scraper import scrape_jobs_with_jobspy, generate_mock_jobs
from matcher.matcher import JobMatcher
from tailor.generator import TailorEngine
from applier.interactive_runner import InteractiveApplierRunner

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("job_apply_api")

app = FastAPI(title="Job Application Automation & Accurate Match Hub")
db = JobDatabase()
DRAFT_PROFILE_PATH = BASE_DIR / "data" / "candidate_profile_draft.json"
PROFILE_STATE_PATH = BASE_DIR / "data" / "candidate_profile_state.json"

# Active WebSocket connections
active_connections: List[WebSocket] = []
active_runners: Dict[str, InteractiveApplierRunner] = {}


class SearchRequest(BaseModel):
    query: str = "Software Engineer"
    location: str = "Bengaluru, India"
    country_indeed: str = "India"
    remote: bool = False
    limit: int = 10
    mock: bool = False
    sites: Optional[List[str]] = ["linkedin", "indeed", "glassdoor"]


class TailorRequest(BaseModel):
    job_id: str


def _profile_is_reviewed() -> bool:
    if not DRAFT_PROFILE_PATH.exists():
        return True
    try:
        with PROFILE_STATE_PATH.open("r", encoding="utf-8") as stream:
            return json.load(stream).get("reviewed") is True
    except (OSError, json.JSONDecodeError):
        return False


def _require_reviewed_profile():
    if not _profile_is_reviewed():
        raise HTTPException(status_code=409, detail="Review and save the imported candidate profile before searching or preparing applications.")


@app.get("/", response_class=HTMLResponse)
async def get_index():
    index_file = BASE_DIR / "web" / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return "<h1>Job Application Hub Ready</h1>"


@app.get("/api/profile")
async def get_profile():
    profile = load_candidate_profile()
    return profile.model_dump()


@app.get("/api/profile/draft")
async def get_profile_draft():
    if not DRAFT_PROFILE_PATH.exists():
        raise HTTPException(status_code=404, detail="No imported profile draft is available.")
    try:
        with DRAFT_PROFILE_PATH.open("r", encoding="utf-8") as stream:
            draft = json.load(stream)
        CandidateProfile.model_validate(draft["profile"])
        return draft
    except (OSError, json.JSONDecodeError, KeyError, ValueError) as error:
        raise HTTPException(status_code=500, detail=f"Could not load profile draft: {error}")


@app.get("/api/profile/status")
async def get_profile_status():
    return {"reviewed": _profile_is_reviewed(), "needs_review": DRAFT_PROFILE_PATH.exists() and not _profile_is_reviewed()}


@app.post("/api/profile")
async def update_profile(profile_data: Dict[str, Any]):
    try:
        profile = CandidateProfile(**profile_data)
        if DRAFT_PROFILE_PATH.exists() and not _profile_is_reviewed():
            with DRAFT_PROFILE_PATH.open("r", encoding="utf-8") as stream:
                draft = json.load(stream)
            required_companies = {item["company"] for item in draft["profile"].get("experience", [])}
            submitted_companies = {item.company for item in profile.experience}
            if not required_companies.issubset(submitted_companies):
                raise HTTPException(status_code=409, detail="Load and review the imported experience before saving the candidate profile.")
        save_candidate_profile(profile)
        if DRAFT_PROFILE_PATH.exists():
            PROFILE_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
            temp_state = PROFILE_STATE_PATH.with_suffix(".tmp")
            with temp_state.open("w", encoding="utf-8") as stream:
                json.dump({"reviewed": True}, stream)
            temp_state.replace(PROFILE_STATE_PATH)
        return {"status": "SUCCESS", "message": "Candidate profile updated successfully."}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid profile format: {str(e)}")


@app.post("/api/profile/upload-pdf")
async def upload_resume_pdf(file: UploadFile = File(...)):
    """Store a resume for application uploads without changing verified profile data."""
    try:
        if not file.filename or not file.filename.lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail="Upload a PDF resume.")
        save_path = BASE_DIR / "uploaded_resume.pdf"
        contents = await file.read(10 * 1024 * 1024 + 1)
        if len(contents) > 10 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Resume PDF must be 10 MB or smaller.")
        if not contents.startswith(b"%PDF-"):
            raise HTTPException(status_code=400, detail="The uploaded file is not a valid PDF.")
        with open(save_path, "wb") as f:
            f.write(contents)

        raw_text = extract_text_from_pdf(str(save_path))

        return {
            "status": "SUCCESS",
            "message": f"Resume '{file.filename}' is stored for application uploads. Your verified profile was not changed.",
            "extracted_chars": len(raw_text)
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing PDF: {str(e)}")


@app.post("/api/search")
async def search_jobs(req: SearchRequest):
    """Scrapes jobs matching user filters, indexes them, and scores fit."""
    _require_reviewed_profile()
    profile = load_candidate_profile()
    matcher = JobMatcher(profile)

    if req.mock:
        jobs = generate_mock_jobs(req.query, req.location, req.limit, req.remote)
    else:
        jobs = scrape_jobs_with_jobspy(
            search_term=req.query,
            location=req.location,
            results_wanted=req.limit,
            is_remote=req.remote,
            sites=req.sites,
            country_indeed=req.country_indeed
        )
        # Never present sample postings as live results. A user could otherwise
        # mistake a demo link for a real opening and send personal data to it.

    db.insert_jobs(jobs)

    results = []
    for j in jobs:
        evaluation = matcher.evaluate_job(j)
        db.save_evaluation(j["id"], evaluation)
        item = dict(j)
        item["is_sample"] = item.get("site") == "sample_ats"
        item["evaluation"] = evaluation
        results.append(item)

    return {
        "status": "SUCCESS",
        "count": len(results),
        "source": "sample" if req.mock else "live",
        "jobs": results
    }


@app.get("/api/jobs")
async def get_all_jobs():
    """Returns all scraped jobs with evaluations and application status."""
    _require_reviewed_profile()
    profile = load_candidate_profile()
    matcher = JobMatcher(profile)
    jobs = db.get_all_jobs()
    results = []

    for j in jobs:
        eval_data = db.get_evaluation(j["id"])
        if not eval_data:
            eval_data = matcher.evaluate_job(j)
            db.save_evaluation(j["id"], eval_data)
        item = dict(j)
        item["is_sample"] = item.get("site") == "sample_ats"
        item["evaluation"] = eval_data
        results.append(item)

    return {"status": "SUCCESS", "jobs": results}


@app.post("/api/tailor")
async def tailor_application(req: TailorRequest):
    """Generates tailored resume highlights and cover letter for a job."""
    _require_reviewed_profile()
    profile = load_candidate_profile()
    job = db.get_job_by_id(req.job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")

    eval_data = db.get_evaluation(req.job_id) or JobMatcher(profile).evaluate_job(job)
    tailor_engine = TailorEngine(profile)

    cover_letter = tailor_engine.generate_cover_letter(job, eval_data)
    highlights = tailor_engine.generate_tailored_resume_highlights(job, eval_data)
    db.save_application(req.job_id, "TAILORED", cover_letter, highlights)

    return {
        "status": "SUCCESS",
        "job": job,
        "evaluation": eval_data,
        "cover_letter": cover_letter,
        "highlights": highlights
    }


@app.websocket("/ws/apply")
async def websocket_apply_endpoint(websocket: WebSocket):
    await websocket.accept()
    if not _profile_is_reviewed():
        await websocket.send_text(json.dumps({"type": "LOG", "message": "Review the imported candidate profile before preparing an application.", "level": "warning"}))
        await websocket.close(code=1008)
        return
    active_connections.append(websocket)
    profile = load_candidate_profile()

    async def broadcast(data: Dict[str, Any]):
        for conn in list(active_connections):
            try:
                await conn.send_text(json.dumps(data))
            except Exception:
                pass

    resume_candidates = [
        BASE_DIR / "data" / "candidate_docs" / "resume.pdf",
        BASE_DIR / "uploaded_resume.pdf",
        BASE_DIR / "resume_subham.pdf",
    ]
    resume_file = next((candidate for candidate in resume_candidates if candidate.is_file()), None)

    runner = InteractiveApplierRunner(
        profile=profile,
        db=db,
        broadcast_callback=broadcast,
        headless=False,
        resume_pdf_path=str(resume_file) if resume_file else None
    )

    try:
        while True:
            msg_text = await websocket.receive_text()
            data = json.loads(msg_text)
            msg_type = data.get("type")

            if msg_type == "START_APPLY":
                job_ids = data.get("job_ids", [])
                await broadcast({
                    "type": "LOG",
                    "message": f"Starting application batch for {len(job_ids)} selected jobs...",
                    "level": "info"
                })

                for jid in job_ids:
                    job = db.get_job_by_id(jid)
                    if not job:
                        continue
                    eval_data = db.get_evaluation(jid) or {}
                    tailor_engine = TailorEngine(profile)
                    cover_letter = tailor_engine.generate_cover_letter(job, eval_data)

                    result = await runner.apply_to_job(job, cover_letter)
                    status = result.get("status", "COMPLETED")
                    db.save_application(jid, status, cover_letter=cover_letter)

                    await broadcast({
                        "type": "JOB_STATUS_UPDATE",
                        "job_id": jid,
                        "status": status
                    })

                await broadcast({
                    "type": "LOG",
                    "message": "All selected applications processed successfully!",
                    "level": "success"
                })

            elif msg_type == "ANSWER_USER":
                question_id = data.get("question_id")
                answer = data.get("answer", "")
                runner.answer_question(question_id, answer)

    except WebSocketDisconnect:
        active_connections.remove(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        if websocket in active_connections:
            active_connections.remove(websocket)
