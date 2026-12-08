import sys
from types import SimpleNamespace

import pandas as pd

from scraper.job_scraper import scrape_jobs_with_jobspy


def test_scraper_supports_jobspy_without_hours_old(monkeypatch):
    captured_args = {}

    def legacy_scrape_jobs(site_name, search_term, location, results_wanted, is_remote, country_indeed):
        captured_args.update(locals())
        return pd.DataFrame()

    monkeypatch.setitem(sys.modules, "jobspy", SimpleNamespace(scrape_jobs=legacy_scrape_jobs))

    jobs = scrape_jobs_with_jobspy(
        "Software Engineer",
        "Bengaluru, India",
        results_wanted=3,
        hours_old=24,
        sites=["indeed"],
        country_indeed="India"
    )

    assert jobs == []
    assert captured_args["country_indeed"] == "India"
    assert "hours_old" not in captured_args


def test_scraper_continues_when_one_source_fails(monkeypatch):
    def fake_scrape_jobs(site_name, **kwargs):
        if site_name == "indeed":
            raise RuntimeError("HTTP 403")
        return pd.DataFrame([{
            "job_url": "https://example.com/jobs/1",
            "title": "Software Engineer",
            "company": "Example Company",
            "location": "Bengaluru, India",
            "site": "linkedin",
            "description": "Python",
            "is_remote": False
        }])

    monkeypatch.setitem(sys.modules, "jobspy", SimpleNamespace(scrape_jobs=fake_scrape_jobs))

    jobs = scrape_jobs_with_jobspy(
        "Software Engineer",
        "Bengaluru, India",
        results_wanted=1,
        sites=["indeed", "linkedin"],
        country_indeed="India"
    )

    assert len(jobs) == 1
    assert jobs[0]["company"] == "Example Company"