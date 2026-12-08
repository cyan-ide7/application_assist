import asyncio
import pytest
from user_profile.loader import load_candidate_profile, save_candidate_profile
from storage.db import JobDatabase
from applier.interactive_runner import InteractiveApplierRunner, is_candidate_input


def test_session_and_hidden_fields_are_not_candidate_inputs():
    assert not is_candidate_input("hidden", "session_key", "session_key")
    assert not is_candidate_input("text", "csrf_token", "csrf_token")
    assert is_candidate_input("text", "years_of_experience", "experience")


def test_interactive_runner_user_prompt(monkeypatch, tmp_path):
    async def _async_test():
        profile = load_candidate_profile()
        profile.screening_answers.custom_qa = {}  # start clean
        db = JobDatabase(":memory:")

        # Avoid modifying real candidate_profile.yaml during test
        tmp_yaml = tmp_path / "test_profile.yaml"
        monkeypatch.setattr(
            "applier.interactive_runner.save_candidate_profile",
            lambda p: save_candidate_profile(p, tmp_yaml)
        )

        broadcast_events = []

        async def mock_broadcast(msg):
            broadcast_events.append(msg)

        runner = InteractiveApplierRunner(
            profile=profile,
            db=db,
            broadcast_callback=mock_broadcast,
            headless=True
        )

        # 1. Test prompt user and live response resolution
        prompt_task = asyncio.create_task(
            runner._prompt_user_for_field("job_test_01", "Security Clearance Status", "Screening Question")
        )

        # Wait until the PROMPT_USER event is in broadcast_events
        for _ in range(20):
            if any(e.get("type") == "PROMPT_USER" for e in broadcast_events):
                break
            await asyncio.sleep(0.05)

        prompt_events = [e for e in broadcast_events if e.get("type") == "PROMPT_USER"]
        assert len(prompt_events) == 1
        q_id = prompt_events[0]["question_id"]

        # Resolve question with candidate input
        runner.answer_question(q_id, "None / Not Applicable")

        answer = await prompt_task
        assert answer == "None / Not Applicable"

        # 2. Verify subsequent query for same field reuses saved answer without prompting
        cached_answer = await runner._prompt_user_for_field("job_test_02", "Security Clearance Status", "Screening Question")
        assert cached_answer == "None / Not Applicable"

    asyncio.run(_async_test())


def test_signup_assistance_is_disabled_by_default(monkeypatch):
    async def _async_test():
        profile = load_candidate_profile()
        runner = InteractiveApplierRunner(
            profile=profile,
            db=JobDatabase(":memory:"),
            broadcast_callback=lambda message: None,
        )

        class Page:
            def locator(self, selector):
                raise AssertionError("page should not be inspected when signup assistance is disabled")

        monkeypatch.delenv("ENABLE_PORTAL_SIGNUP", raising=False)
        await runner._assist_portal_signup(Page(), "job_1", "https://jobs.example.com/apply")

    asyncio.run(_async_test())


def test_one_time_prompt_does_not_save_answer(monkeypatch):
    async def _async_test():
        profile = load_candidate_profile()
        profile.screening_answers.custom_qa = {}
        events = []

        async def broadcast(message):
            events.append(message)

        runner = InteractiveApplierRunner(profile, JobDatabase(":memory:"), broadcast)
        task = asyncio.create_task(
            runner._prompt_user_for_field("job_1", "Portal signup", "Enter done", save_answer=False)
        )
        while not events:
            await asyncio.sleep(0)
        runner.answer_question(events[0]["question_id"], "done")

        assert await task == "done"
        assert events[0]["save_answer"] is False
        assert profile.screening_answers.custom_qa == {}

    asyncio.run(_async_test())




