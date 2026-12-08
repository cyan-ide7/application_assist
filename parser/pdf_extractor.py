import re
import os
from typing import Dict, Any, List, Optional
import pypdf
from user_profile.schema import (
    CandidateProfile,
    PersonalInfo,
    LinkProfile,
    WorkExperience,
    Education,
    Project,
    ScreeningAnswers
)


def extract_text_from_pdf(pdf_path: str) -> str:
    """Extracts raw text from a PDF file using pypdf."""
    reader = pypdf.PdfReader(pdf_path)
    text_chunks = []
    for page in reader.pages:
        page_text = page.extract_text()
        if page_text:
            text_chunks.append(page_text)
    return "\n".join(text_chunks)


def parse_resume_text(raw_text: str) -> CandidateProfile:
    """Parses raw resume text into a structured CandidateProfile."""
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]

    # 1. Extract Name (typically first non-empty line)
    full_name = "Candidate"
    for line in lines[:5]:
        clean = re.sub(r'[^a-zA-Z\s]', '', line).strip()
        if len(clean.split()) >= 2 and len(clean) < 40 and "resume" not in clean.lower():
            full_name = clean
            break

    # 2. Extract Email
    email_match = re.search(r'[\w\.-]+@[\w\.-]+\.\w+', raw_text)
    email = email_match.group(0) if email_match else "candidate@example.com"

    # 3. Extract Phone
    phone_match = re.search(r'(\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}', raw_text)
    phone = phone_match.group(0) if phone_match else ""

    # 4. Extract Links
    github = ""
    linkedin = ""
    for token in re.findall(r'(?:https?://)?(?:www\.)?(github\.com/[\w-]+|linkedin\.com/in/[\w-]+)', raw_text, re.I):
        if "github.com" in token.lower():
            github = f"https://{token}" if not token.startswith("http") else token
        elif "linkedin.com" in token.lower():
            linkedin = f"https://{token}" if not token.startswith("http") else token

    # Fallback pattern for username
    if not github:
        gh_match = re.search(r'github\.com/([a-zA-Z0-9_-]+)', raw_text, re.I)
        if gh_match:
            github = f"https://github.com/{gh_match.group(1)}"
    if not linkedin:
        li_match = re.search(r'linkedin\.com/in/([a-zA-Z0-9_-]+)', raw_text, re.I)
        if li_match:
            linkedin = f"https://linkedin.com/in/{li_match.group(1)}"

    # 5. Extract Education
    education_list: List[Education] = []
    edu_keywords = ["university", "institute", "college", "b.tech", "bachelor", "master", "m.tech", "degree"]
    for i, line in enumerate(lines):
        if any(kw in line.lower() for kw in ["education", "academic"]):
            # look ahead 5 lines
            for sub_line in lines[i:i+8]:
                if any(k in sub_line.lower() for k in edu_keywords):
                    year_match = re.search(r'(20\d{2})', sub_line)
                    year = int(year_match.group(1)) if year_match else 2026
                    education_list.append(Education(
                        institution=sub_line,
                        degree="Bachelor of Technology",
                        field_of_study="Computer Science and Engineering",
                        graduation_year=year
                    ))
                    break
            break

    if not education_list:
        education_list.append(Education(
            institution="University / College",
            degree="Bachelor of Science / Technology",
            field_of_study="Computer Science",
            graduation_year=2026
        ))

    # 6. Extract Skills
    skill_taxonomy = [
        "Python", "C", "C++", "Java", "JavaScript", "TypeScript", "Go", "Rust",
        "Linux", "Docker", "Git", "Kubernetes", "AWS", "GCP", "FastAPI", "Flask", "Django",
        "React", "Node.js", "PostgreSQL", "MySQL", "MongoDB", "Redis", "REST APIs",
        "ROS", "ROS 2", "PyTorch", "TensorFlow", "OpenCV", "YOLO", "CoppeliaSim",
        "Control Systems", "PID", "LQR", "MPC", "Jenkins", "CI/CD", "Playwright"
    ]
    core_skills = []
    for skill in skill_taxonomy:
        pattern = r'\b' + re.escape(skill) + r'\b'
        if re.search(pattern, raw_text, re.IGNORECASE):
            core_skills.append(skill)

    if not core_skills:
        core_skills = ["Python", "C++", "Linux", "Git", "REST APIs"]

    # 7. Extract Experience / Projects heuristics
    experience_list: List[WorkExperience] = []
    exp_idx = -1
    for i, line in enumerate(lines):
        if line.lower() in ["experience", "work experience", "professional experience"]:
            exp_idx = i
            break

    if exp_idx != -1:
        # Collect top 2 experience entries
        chunk = lines[exp_idx+1:exp_idx+25]
        curr_company = "Engineering Organization"
        curr_title = "Software Engineer"
        highlights = []
        for line in chunk:
            if any(h in line.lower() for h in ["projects", "education", "skills"]):
                break
            if len(line) > 30:
                highlights.append(line)
        if highlights:
            experience_list.append(WorkExperience(
                company=curr_company,
                title=curr_title,
                location="Bengaluru, India",
                start_date="2024-06",
                end_date="Present",
                highlights=highlights[:3],
                technologies=core_skills[:5]
            ))

    # Build CandidateProfile
    profile = CandidateProfile(
        personal_info=PersonalInfo(
            full_name=full_name,
            email=email,
            phone=phone,
            location="Bengaluru, India",
            links=LinkProfile(github=github, linkedin=linkedin, portfolio=github)
        ),
        summary=f"{full_name} is a software engineer with expertise in {', '.join(core_skills[:5])}.",
        core_skills=core_skills[:12],
        secondary_skills=core_skills[12:20] if len(core_skills) > 12 else [],
        experience=experience_list,
        education=education_list,
        projects=[],
        screening_answers=ScreeningAnswers(
            work_authorization="Authorized to work without sponsorship",
            requires_sponsorship=False,
            notice_period_weeks=4,
            preferred_locations=["Bengaluru, India", "Remote", "Hybrid"]
        )
    )
    return profile
