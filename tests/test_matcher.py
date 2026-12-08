import pytest
from user_profile.loader import load_candidate_profile
from matcher.matcher import JobMatcher


def test_matcher_high_fit():
    profile = load_candidate_profile()
    matcher = JobMatcher(profile)

    high_fit_job = {
        "id": "test_fit_1",
        "title": "Robotics & Control Systems Engineer",
        "company": "NextGen Robotics",
        "description": "Looking for an engineer skilled in Python, ROS 2, PyTorch, Control Systems, PID, and Linux."
    }

    eval_result = matcher.evaluate_job(high_fit_job)
    assert eval_result["match_score"] >= 60.0
    assert eval_result["recommendation"] in ["APPLY", "REVIEW"]
    assert "Python" in eval_result["matched_skills"] or "python" in [s.lower() for s in eval_result["matched_skills"]]


def test_matcher_low_fit():
    profile = load_candidate_profile()
    matcher = JobMatcher(profile)

    low_fit_job = {
        "id": "test_low_1",
        "title": "Senior React Native Mobile Developer",
        "company": "Mobile Apps Corp",
        "description": "Requires Swift, Kotlin, React Native, iOS SDK, Android SDK, and UI design skills."
    }

    eval_result = matcher.evaluate_job(low_fit_job)
    assert eval_result["match_score"] < 50.0
    assert eval_result["recommendation"] in ["SKIP", "REVIEW"]
