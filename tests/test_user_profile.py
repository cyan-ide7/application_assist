import os
import tempfile
import pytest
from pathlib import Path
from user_profile.schema import CandidateProfile, PersonalInfo, WorkExperience, Education
from user_profile.loader import load_candidate_profile, save_candidate_profile


def test_candidate_profile_schema_validation():
    profile = CandidateProfile(
        personal_info=PersonalInfo(
            full_name="Test User",
            email="test@example.com",
            phone="+91-1234567890",
            location="Bengaluru, India"
        ),
        summary="A test summary",
        core_skills=["Python", "C++", "Linux"],
        secondary_skills=["Docker"],
        experience=[
            WorkExperience(
                company="Test Corp",
                title="Engineer",
                location="Bengaluru",
                start_date="2024-01",
                end_date="Present",
                highlights=["Developed feature X", "Optimized Y"],
                technologies=["Python"]
            )
        ],
        education=[
            Education(
                institution="Test University",
                degree="B.Tech",
                field_of_study="CSE",
                graduation_year=2026
            )
        ]
    )
    assert profile.personal_info.full_name == "Test User"
    assert len(profile.core_skills) == 3
    assert profile.experience[0].company == "Test Corp"


def test_load_and_save_profile_yaml():
    with tempfile.NamedTemporaryFile(suffix=".yaml", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    try:
        profile = load_candidate_profile()
        assert profile.personal_info.full_name is not None
        assert profile.personal_info.email is not None

        # Modify and save to temp file
        profile.personal_info.full_name = "Subham Dey (Verified)"
        save_candidate_profile(profile, tmp_path)

        # Reload from temp file
        reloaded = load_candidate_profile(tmp_path)
        assert reloaded.personal_info.full_name == "Subham Dey (Verified)"
        assert reloaded.personal_info.email == profile.personal_info.email
        assert len(reloaded.core_skills) > 0
    finally:
        if tmp_path.exists():
            os.remove(tmp_path)
