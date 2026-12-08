import hashlib
import inspect
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone

logger = logging.getLogger(__name__)



def generate_job_id(company: str, title: str, job_url: str) -> str:
    raw = f"{company.strip().lower()}_{title.strip().lower()}_{job_url.strip()}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()[:12]


def scrape_jobs_with_jobspy(
    search_term: str,
    location: str = "United States",
    results_wanted: int = 15,
    hours_old: int = 72,
    is_remote: bool = False,
    sites: Optional[List[str]] = None,
    country_indeed: str = "USA"
) -> List[Dict[str, Any]]:
    """Scrapes jobs using the open-source python-jobspy library if installed."""
    if sites is None:
        sites = ["linkedin", "indeed", "glassdoor"]

    try:
        from jobspy import scrape_jobs
    except ImportError:
        logger.warning("python-jobspy not installed; no live search results are available.")
        return []

    logger.info(f"Querying JobSpy for '{search_term}' in '{location}' across {sites}...")
    jobs = []
    successful_search = False
    for site in sites:
        if len(jobs) >= results_wanted:
            break

        scrape_args = {
            "site_name": site,
            "search_term": search_term,
            "location": location,
            "results_wanted": results_wanted - len(jobs),
            "is_remote": is_remote,
            "country_indeed": country_indeed
        }
        if "hours_old" in inspect.signature(scrape_jobs).parameters:
            scrape_args["hours_old"] = hours_old

        try:
            df = scrape_jobs(**scrape_args)
        except Exception as error:
            logger.warning("JobSpy could not search %s: %s", site, error)
            continue

        successful_search = True

        for _, row in df.iterrows():
            url = str(row.get("job_url", "")).strip()
            if not url or url == "nan":
                continue
            title = str(row.get("title", "Unknown Role"))
            company = str(row.get("company", "Unknown Company"))
            job_id = generate_job_id(company, title, url)
            jobs.append({
                "id": job_id,
                "title": title,
                "company": company,
                "location": str(row.get("location", location)),
                "job_url": url,
                "site": str(row.get("site", site)),
                "description": str(row.get("description", "")),
                "is_remote": bool(row.get("is_remote", is_remote)),
                "date_posted": str(row.get("date_posted", datetime.utcnow().strftime("%Y-%m-%d")))
            })

    if jobs:
        return jobs

    if successful_search:
        return []

    logger.warning("No live job results were returned.")
    return []


def generate_mock_jobs(search_term: str, location: str, count: int = 5, is_remote: bool = False) -> List[Dict[str, Any]]:
    """Generates realistic sample job descriptions for testing the POC pipeline."""
    sample_templates = [
        {
            "title": "Embedded Systems Engineer - Linux Kernel",
            "company": "Apex Aerospace Systems",
            "location": "San Jose, CA" if not is_remote else "Remote",
            "url": "https://boards.greenhouse.io/apexaerospace/jobs/4829102",
            "description": """
About the role:
Apex Aerospace is looking for an Embedded Systems Engineer to build flight-critical software.
Requirements:
- 3+ years of experience in C and modern C++.
- Hands-on experience developing Linux device drivers, RTOS, or kernel modules.
- Proficiency in debugging tools: GDB, QEMU, logic analyzers.
- Familiarity with hardware interfaces (SPI, I2C, CAN, UART).
- Experience with unit testing frameworks (e.g. KUnit, GoogleTest).
- Experience with ROS 2 or MAVLink is a strong plus.
            """
        },
        {
            "title": "Robotics Software Engineer (Control & Vision)",
            "company": "Veloce Robotics",
            "location": "San Francisco, CA" if not is_remote else "Remote",
            "url": "https://jobs.lever.co/velocerobotics/847291-robotics-sw",
            "description": """
Veloce Robotics builds next-generation autonomous mobile manipulators.
Responsibilities:
- Design real-time sensor ingestion pipelines (LiDAR, RGB-D cameras) using ROS 2 and C++.
- Develop computer vision algorithms using OpenCV and PyTorch.
- Implement HITL (Hardware-in-the-loop) simulation in Gazebo.
Qualifications:
- BS/MS in EECS, Robotics, or Computer Science.
- Strong skills in modern C++ (C++17/20) and Python.
- Proven experience with ROS 2 communication, DDS, and shared memory.
            """
        },
        {
            "title": "Full Stack Web Developer (React / Django)",
            "company": "SaaS Platform Inc.",
            "location": "New York, NY" if not is_remote else "Remote",
            "url": "https://boards.greenhouse.io/saasplatform/jobs/192834",
            "description": """
We are looking for a Web Developer to scale our customer dashboard.
Requirements:
- 3+ years in React, TypeScript, and CSS.
- Backend proficiency in Django or Ruby on Rails.
- Experience with PostgreSQL and AWS infrastructure.
            """
        }
    ]

    mock_jobs = []
    for item in sample_templates[:count]:
        job_id = generate_job_id(item["company"], item["title"], item["url"])
        mock_jobs.append({
            "id": job_id,
            "title": item["title"],
            "company": item["company"],
            "location": item["location"],
            "job_url": item["url"],
            "site": "sample_ats",
            "description": item["description"].strip(),
            "is_remote": is_remote,
            "date_posted": datetime.now(timezone.utc).strftime("%Y-%m-%d")
        })
    return mock_jobs
