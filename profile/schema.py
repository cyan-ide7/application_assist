from typing import List, Dict, Optional
from pydantic import BaseModel, EmailStr, Field


class LinkProfile(BaseModel):
    github: Optional[str] = None
    linkedin: Optional[str] = None
    portfolio: Optional[str] = None
    blog: Optional[str] = None


class PersonalInfo(BaseModel):
    full_name: str
    email: EmailStr
    phone: str
    location: str
    links: LinkProfile = Field(default_factory=LinkProfile)


class WorkExperience(BaseModel):
    company: str
    title: str
    location: str
    start_date: str
    end_date: str = "Present"
    highlights: List[str]
    technologies: List[str] = Field(default_factory=list)


class Education(BaseModel):
    institution: str
    degree: str
    field_of_study: str
    graduation_year: int
    gpa: Optional[float] = None


class Project(BaseModel):
    name: str
    description: str
    role: str
    technologies: List[str]
    link: Optional[str] = None
    highlights: List[str] = Field(default_factory=list)


class ScreeningAnswers(BaseModel):
    work_authorization: str = "Authorized to work in the US without sponsorship"
    requires_sponsorship: bool = False
    notice_period_weeks: int = 2
    preferred_locations: List[str] = Field(default_factory=lambda: ["Remote", "Hybrid", "San Francisco, CA"])
    min_desired_salary_usd: Optional[int] = None
    custom_qa: Dict[str, str] = Field(default_factory=dict)


class CandidateProfile(BaseModel):
    personal_info: PersonalInfo
    summary: str
    core_skills: List[str]
    secondary_skills: List[str] = Field(default_factory=list)
    experience: List[WorkExperience]
    education: List[Education]
    projects: List[Project] = Field(default_factory=list)
    screening_answers: ScreeningAnswers = Field(default_factory=ScreeningAnswers)
