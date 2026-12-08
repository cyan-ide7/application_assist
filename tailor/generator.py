import os
from typing import Dict, Any, List
from user_profile.schema import CandidateProfile


class TailorEngine:
    def __init__(self, profile: CandidateProfile, openai_api_key: str = ""):
        self.profile = profile
        self.openai_api_key = openai_api_key or os.getenv("OPENAI_API_KEY", "")

    def generate_cover_letter(self, job: Dict[str, Any], evaluation: Dict[str, Any]) -> str:
        """Generates a truthful, tailored cover letter grounded strictly in the candidate's real profile."""
        if self.openai_api_key:
            try:
                return self._generate_cover_letter_llm(job, evaluation)
            except Exception:
                pass
        return self._generate_cover_letter_template(job, evaluation)

    def generate_tailored_resume_highlights(self, job: Dict[str, Any], evaluation: Dict[str, Any]) -> str:
        """Selects and prioritizes the most relevant highlights from the candidate's actual background."""
        matched = [m.lower() for m in evaluation.get("matched_skills", [])]
        relevant_highlights = []

        # Find experience highlights matching job keywords
        for exp in self.profile.experience:
            for hl in exp.highlights:
                if any(m in hl.lower() for m in matched) or len(relevant_highlights) < 3:
                    relevant_highlights.append(f"- [{exp.company}] {hl}")

        for proj in self.profile.projects:
            for hl in proj.highlights:
                relevant_highlights.append(f"- [Project: {proj.name}] {hl}")

        return "\n".join(relevant_highlights[:5])

    def _generate_cover_letter_template(self, job: Dict[str, Any], evaluation: Dict[str, Any]) -> str:
        name = self.profile.personal_info.full_name
        email = self.profile.personal_info.email
        phone = self.profile.personal_info.phone
        company = job.get("company", "the team")
        title = job.get("title", "this position")
        matched_str = ", ".join(evaluation.get("matched_skills", self.profile.core_skills[:3]))

        top_experience = self.profile.experience[0] if self.profile.experience else None
        top_exp_line = (
            f"In my current role at {top_experience.company} as a {top_experience.title}, "
            f"{top_experience.highlights[0].lower()}"
            if top_experience else ""
        )

        top_project = self.profile.projects[0] if self.profile.projects else None
        top_proj_line = (
            f"Additionally, in my open-source work on {top_project.name}, {top_project.highlights[0].lower()}"
            if top_project else ""
        )

        letter = f"""Dear Hiring Team at {company},

I am writing to express my enthusiastic interest in the {title} role. With a strong background in {matched_str}, I am excited about the opportunity to contribute to {company}'s engineering objectives.

{top_exp_line}

{top_proj_line}

My technical foundation spans {', '.join(self.profile.core_skills[:5])}, focusing on building high-reliability, low-latency software. I look forward to discussing how my experience aligns with the needs of your engineering team.

Thank you for your time and consideration.

Sincerely,
{name}
{email} | {phone}
{self.profile.personal_info.links.github or ''}
"""
        return letter.strip()

    def _generate_cover_letter_llm(self, job: Dict[str, Any], evaluation: Dict[str, Any]) -> str:
        from openai import OpenAI
        client = OpenAI(api_key=self.openai_api_key)

        prompt = f"""
Write a professional, concise, and compelling 3-paragraph cover letter for:
Candidate: the applicant (do not invent or include contact details)

Target Role: {job.get('title')} at {job.get('company')}
Job Description: {job.get('description')}
Matched Skills: {', '.join(evaluation.get('matched_skills', []))}

Strict Grounding Rules:
1. ONLY mention work experience, projects, and skills explicitly provided below. DO NOT invent past employers or credentials.
Experience: {[f"{e.company} ({e.title}): " + "; ".join(e.highlights) for e in self.profile.experience]}
Projects: {[f"{p.name}: " + "; ".join(p.highlights) for p in self.profile.projects]}
2. Tone: Professional, direct, low-latency engineering focus.
3. Do not include a candidate name, email address, phone number, or personal links. Those remain local to the application.
"""
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}]
        )
        return response.choices[0].message.content.strip()
