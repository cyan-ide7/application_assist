import os
from pathlib import Path
import pytest
from parser.pdf_extractor import extract_text_from_pdf, parse_resume_text

RESUME_PDF = Path(__file__).resolve().parent.parent / "resume_subham.pdf"


def test_extract_text_from_pdf():
    if not RESUME_PDF.exists():
        pytest.skip("resume_subham.pdf not found in workspace")
    text = extract_text_from_pdf(str(RESUME_PDF))
    assert len(text) > 500
    assert "subham" in text.lower() or "pes university" in text.lower()


def test_parse_resume_text():
    sample_text = """
    Jane Doe
    jane.doe@example.com
    +1 (555) 123-4567
    github.com/janedoe
    linkedin.com/in/janedoe

    Education
    Stanford University, BS Computer Science 2025

    Skills
    Python, C++, Linux, Docker, ROS 2, PyTorch, REST APIs

    Experience
    Tech Systems Inc.
    Software Engineer
    Built high-speed data ingestion pipeline in Python with 99.9% uptime.
    Optimized multi-threaded backend communication using REST APIs.
    """
    profile = parse_resume_text(sample_text)
    assert profile.personal_info.email == "jane.doe@example.com"
    assert "github.com/janedoe" in profile.personal_info.links.github
    assert "Python" in profile.core_skills
    assert "Docker" in profile.core_skills
    assert len(profile.education) > 0
