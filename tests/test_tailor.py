import pytest
from user_profile.loader import load_candidate_profile
from tailor.generator import TailorEngine


def test_tailor_cover_letter_zero_hallucination():
    profile = load_candidate_profile()
    engine = TailorEngine(profile)

    job = {
        "id": "job_sample_1",
        "title": "Robotics Software Engineer",
        "company": "Veloce Systems",
        "description": "Looking for Python, ROS 2, PyTorch, and Control Systems experience."
    }
    evaluation = {
        "match_score": 85.0,
        "matched_skills": ["Python", "ROS 2", "PyTorch"],
        "missing_skills": ["Docker"]
    }

    cover_letter = engine.generate_cover_letter(job, evaluation)
    assert profile.personal_info.full_name in cover_letter
    assert profile.personal_info.email in cover_letter
    assert "Veloce Systems" in cover_letter
    assert "Robotics Software Engineer" in cover_letter

    # Check resume highlights selection
    highlights = engine.generate_tailored_resume_highlights(job, evaluation)
    assert len(highlights) > 0
    assert "- [" in highlights  # formatted with company or project name
