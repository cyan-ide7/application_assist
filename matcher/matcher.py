import re
import os
import json
from typing import Dict, Any, List, Set, Tuple
from user_profile.schema import CandidateProfile


class JobMatcher:
    def __init__(self, profile: CandidateProfile, openai_api_key: str = ""):
        self.profile = profile
        self.openai_api_key = openai_api_key or os.getenv("OPENAI_API_KEY", "")

    def evaluate_job(self, job: Dict[str, Any]) -> Dict[str, Any]:
        """Evaluates how well the candidate profile matches a specific job description."""
        if self.openai_api_key:
            try:
                return self._evaluate_with_llm(job)
            except Exception:
                pass
        return self._evaluate_with_heuristics(job)

    def _get_candidate_skill_universe(self) -> Set[str]:
        skills = set()
        for s in self.profile.core_skills:
            skills.add(s.lower())
        for s in self.profile.secondary_skills:
            skills.add(s.lower())
        for exp in self.profile.experience:
            for tech in exp.technologies:
                skills.add(tech.lower())
        for proj in self.profile.projects:
            for tech in proj.technologies:
                skills.add(tech.lower())
        return skills

    def _evaluate_with_heuristics(self, job: Dict[str, Any]) -> Dict[str, Any]:
        jd_text = (job.get("title", "") + " " + job.get("description", "")).lower()
        candidate_skills = self._get_candidate_skill_universe()

        # Common tech taxonomy for keyword recognition
        taxonomy = [
            "c", "c++", "python", "linux", "linux kernel", "device drivers", "embedded",
            "ros", "ros 2", "rtos", "freertos", "zephyr", "cmake", "opencv", "pytorch",
            "kunit", "gdb", "qemu", "hitl", "mavlink", "docker", "react", "typescript",
            "django", "rust", "cuda", "i2c", "spi", "can", "uart", "arm", "risc-v"
        ]

        found_in_jd = []
        for term in taxonomy:
            # Word boundary check
            pattern = rf"\b{re.escape(term)}\b"
            if re.search(pattern, jd_text):
                found_in_jd.append(term)

        matched = []
        missing = []
        for term in found_in_jd:
            if term in candidate_skills or any(term in s for s in candidate_skills):
                matched.append(term.title())
            else:
                missing.append(term.title())

        # Scoring calculation
        if not found_in_jd:
            score = 65.0
            reasoning = "General match evaluation based on role title and summary."
        else:
            base_ratio = len(matched) / len(found_in_jd)
            # Give bonus weight for core skills present in job title
            title_lower = job.get("title", "").lower()
            title_bonus = 0.15 if any(s in title_lower for s in ["embedded", "systems", "c++", "linux", "robotics", "software"]) else 0.0
            raw_score = min(1.0, base_ratio + title_bonus) * 100
            score = round(raw_score, 1)

            reasoning = (
                f"Matched {len(matched)} of {len(found_in_jd)} detected key requirements. "
                f"Strong overlap in: {', '.join(matched[:4]) if matched else 'general skills'}."
            )

        if score >= 75.0:
            rec = "APPLY"
        elif score >= 55.0:
            rec = "REVIEW"
        else:
            rec = "SKIP"

        return {
            "match_score": score,
            "recommendation": rec,
            "matched_skills": matched,
            "missing_skills": missing,
            "reasoning": reasoning
        }

    def _evaluate_with_llm(self, job: Dict[str, Any]) -> Dict[str, Any]:
        from openai import OpenAI
        client = OpenAI(api_key=self.openai_api_key)

        prompt = f"""
You are an expert technical recruiter and ATS matcher. Compare the Candidate Profile with the Job Description.

Candidate Profile:
- Core Skills: {', '.join(self.profile.core_skills)}
- Experience: {[f"{e.title} at {e.company}: {', '.join(e.technologies)}" for e in self.profile.experience]}
- Projects: {[f"{p.name}: {', '.join(p.technologies)}" for p in self.profile.projects]}

Job Description:
Title: {job.get('title')}
Company: {job.get('company')}
Description: {job.get('description')}

Instructions:
1. Calculate a match score between 0.0 and 100.0 based on real technical alignment and requirements.
2. Provide list of matched skills and missing skills.
3. Recommend one of: 'APPLY' (>=75), 'REVIEW' (55-74), or 'SKIP' (<55).
4. Return ONLY valid JSON in this exact structure:
{{
  "match_score": 85.0,
  "recommendation": "APPLY",
  "matched_skills": ["C++", "Linux Kernel"],
  "missing_skills": ["Rust"],
  "reasoning": "Strong match on embedded Linux systems."
}}
"""
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"}
        )
        data = json.loads(response.choices[0].message.content)
        return data
