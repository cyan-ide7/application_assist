import pytest
from fastapi.testclient import TestClient
from server.api import app


@pytest.fixture
def client():
    return TestClient(app)


def test_api_get_profile(client):
    response = client.get("/api/profile")
    assert response.status_code == 200
    data = response.json()
    assert "personal_info" in data
    assert "full_name" in data["personal_info"]


def test_api_search_jobs_mock(client):
    response = client.post("/api/search", json={
        "query": "Embedded Systems Software Engineer",
        "location": "Bengaluru, India",
        "limit": 3,
        "mock": True
    })
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "SUCCESS"
    assert data["count"] > 0
    assert len(data["jobs"]) > 0
    first_job = data["jobs"][0]
    assert "evaluation" in first_job
    assert "match_score" in first_job["evaluation"]


def test_api_search_forwards_selected_indeed_country(client, monkeypatch):
    captured_args = {}

    def fake_scrape_jobs(**kwargs):
        captured_args.update(kwargs)
        return []

    monkeypatch.setattr("server.api.scrape_jobs_with_jobspy", fake_scrape_jobs)

    response = client.post("/api/search", json={
        "query": "Software Engineer",
        "location": "Bengaluru, India",
        "country_indeed": "India",
        "limit": 10
    })

    assert response.status_code == 200
    assert captured_args["location"] == "Bengaluru, India"
    assert captured_args["country_indeed"] == "India"


def test_api_get_jobs(client):
    response = client.get("/api/jobs")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "SUCCESS"
    assert "jobs" in data


def test_api_tailor_job(client):
    # First search to ensure we have a job in the DB
    search_res = client.post("/api/search", json={"query": "Robotics", "mock": True})
    jobs = search_res.json()["jobs"]
    target_job_id = jobs[0]["id"]

    tailor_res = client.post("/api/tailor", json={"job_id": target_job_id})
    assert tailor_res.status_code == 200
    tailor_data = tailor_res.json()
    assert tailor_data["status"] == "SUCCESS"
    assert "cover_letter" in tailor_data
    assert "highlights" in tailor_data
