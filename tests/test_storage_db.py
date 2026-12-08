import os
import tempfile
import pytest
from storage.db import JobDatabase


def test_database_lifecycle():
    # Use in-memory SQLite database to test lifecycle cleanly
    db = JobDatabase(db_path=":memory:")
    sample_jobs = [
        {
            "id": "job_001",
            "title": "Robotics Engineer",
            "company": "Apex Robotics",
            "location": "Bengaluru, India",
            "job_url": "https://example.com/apply/001",
            "description": "Looking for ROS 2 and Python engineer."
        },
        {
            "id": "job_002",
            "title": "Embedded Linux Developer",
            "company": "Silicon Labs",
            "location": "Remote",
            "job_url": "https://example.com/apply/002",
            "description": "C/C++ and Linux kernel experience required."
        }
    ]

    # 1. Insert jobs & check deduplication
    inserted_count = db.insert_jobs(sample_jobs)
    assert inserted_count == 2

    # Re-inserting the same jobs should insert 0 new
    re_inserted = db.insert_jobs(sample_jobs)
    assert re_inserted == 0

    # 2. Get all jobs
    all_jobs = db.get_all_jobs()
    assert len(all_jobs) == 2

    # 3. Get job by ID
    job = db.get_job_by_id("job_001")
    assert job is not None
    assert job["title"] == "Robotics Engineer"

    # 4. Save & retrieve evaluation
    eval_data = {
        "match_score": 85.5,
        "recommendation": "APPLY",
        "matched_skills": ["Python", "ROS 2"],
        "missing_skills": ["Docker"]
    }
    db.save_evaluation("job_001", eval_data)
    saved_eval = db.get_evaluation("job_001")
    assert saved_eval is not None
    assert saved_eval["match_score"] == 85.5
    assert saved_eval["recommendation"] == "APPLY"

    # 5. Save application history
    db.save_application("job_001", "APPLIED", cover_letter="Dear Hiring Team...", notes="Submitted via UI")
    app_record = db.get_application("job_001")
    assert app_record is not None
    assert app_record["status"] == "APPLIED"

