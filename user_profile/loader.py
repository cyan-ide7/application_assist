from pathlib import Path
from typing import Optional
import yaml
from .schema import CandidateProfile

DEFAULT_PROFILE_PATH = Path(__file__).parent / "candidate_profile.yaml"


def load_candidate_profile(path: Optional[str | Path] = None) -> CandidateProfile:
    file_path = Path(path) if path else DEFAULT_PROFILE_PATH
    if not file_path.exists():
        raise FileNotFoundError(f"Candidate profile not found at {file_path}")

    with open(file_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    return CandidateProfile.model_validate(data)


def save_candidate_profile(profile: CandidateProfile, path: Optional[str | Path] = None):
    file_path = Path(path) if path else DEFAULT_PROFILE_PATH
    data = profile.model_dump()
    with open(file_path, "w", encoding="utf-8") as f:
        yaml.dump(data, f, default_flow_style=False, sort_keys=False, allow_unicode=True)

