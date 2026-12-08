import os
import time
import asyncio
import logging
import re
from typing import Dict, Any, List, Optional, Callable
from datetime import datetime, timezone
from urllib.parse import urlparse
from user_profile.schema import CandidateProfile
from user_profile.loader import save_candidate_profile, load_candidate_profile
from storage.db import JobDatabase

logger = logging.getLogger(__name__)


def is_candidate_input(field_type: str, field_name: str, field_id: str) -> bool:
    """Returns whether a required field can contain candidate-provided data."""
    field_metadata = f"{field_name} {field_id}".lower()
    return field_type.lower() != "hidden" and "session" not in field_metadata and "csrf" not in field_metadata


class InteractiveApplierRunner:
    """Manages live application submissions with real-time WebSocket communication

    and zero-hallucination interactive question prompts.
    """

    def __init__(
        self,
        profile: CandidateProfile,
        db: JobDatabase,
        broadcast_callback: Callable[[Dict[str, Any]], Any],
        headless: bool = False,
        resume_pdf_path: Optional[str] = None
    ):
        self.profile = profile
        self.db = db
        self.broadcast = broadcast_callback
        self.headless = headless
        self.resume_pdf_path = resume_pdf_path
        self._pending_questions: Dict[str, asyncio.Future] = {}
        self._is_cancelled = False

    def answer_question(self, question_id: str, answer: str):
        """Resolves a pending question future with the user's live answer."""
        if question_id in self._pending_questions:
            future = self._pending_questions[question_id]
            if not future.done():
                future.set_result(answer)

    def cancel(self):
        self._is_cancelled = True
        for fut in self._pending_questions.values():
            if not fut.done():
                fut.cancel()

    async def _emit_log(self, job_id: str, message: str, level: str = "info"):
        await self.broadcast({
            "type": "LOG",
            "job_id": job_id,
            "message": message,
            "level": level,
            "timestamp": time.strftime("%H:%M:%S")
        })

    async def _prompt_user_for_field(
        self,
        job_id: str,
        field_name: str,
        context_hint: str,
        save_answer: bool = True,
        prompt_type: str = "question",
    ) -> str:
        """Zero-Hallucination Safe Guard:

        When a form field value is unknown, prompt the candidate live via WebSocket.
        """
        # 1. Check if we already have it in custom_qa
        if save_answer:
            for q, a in self.profile.screening_answers.custom_qa.items():
                if field_name.lower() in q.lower() or q.lower() in field_name.lower():
                    await self._emit_log(job_id, f"Using verified saved answer for '{field_name}'", "info")
                    return a

        # 2. Prompt live user in the application UI
        question_id = f"{job_id}_{int(time.time()*1000)}"
        future = asyncio.get_running_loop().create_future()
        self._pending_questions[question_id] = future

        await self.broadcast({
            "type": "PROMPT_USER",
            "question_id": question_id,
            "job_id": job_id,
            "field_name": field_name,
            "context_hint": context_hint,
            "save_answer": save_answer,
            "prompt_type": prompt_type,
            "message": f"Application requires information for: '{field_name}' ({context_hint}). Please enter accurate details:"
        })

        await self._emit_log(job_id, f"Paused: Waiting for candidate input on '{field_name}'...", "warning")

        try:
            answer = await future
        except asyncio.CancelledError:
            return ""
        finally:
            self._pending_questions.pop(question_id, None)

        # 3. Save into custom_qa so user is never asked again
        if answer.strip() and save_answer:
            self.profile.screening_answers.custom_qa[field_name] = answer.strip()
            save_candidate_profile(self.profile)
            await self._emit_log(job_id, f"Saved verified answer for '{field_name}' to candidate profile.", "success")

        return answer.strip()

    async def _assist_portal_signup(self, page, job_id: str, application_url: str):
        if os.getenv("ENABLE_PORTAL_SIGNUP", "").strip().lower() not in {"1", "true", "yes"}:
            return

        try:
            password_count = await page.locator("input[type='password']:visible").count()
            page_text = await page.locator("body").inner_text()
        except Exception:
            return
        if not password_count or not re.search(r"create account|sign up|register|create your profile", page_text, re.I):
            return

        await self._emit_log(job_id, "Portal signup detected; filling your name and email.", "info")
        personal_info = self.profile.personal_info
        name_parts = personal_info.full_name.split(maxsplit=1)
        fields = (
            ('input[autocomplete="given-name"]', name_parts[0]),
            ('input[name*="first" i], input[id*="first" i]', name_parts[0]),
            ('input[autocomplete="family-name"]', name_parts[1] if len(name_parts) > 1 else ""),
            ('input[name*="last" i], input[id*="last" i]', name_parts[1] if len(name_parts) > 1 else ""),
            ('input[autocomplete="name"]', personal_info.full_name),
            ('input[name="full_name" i], input[name="fullName" i], input[id="full_name" i]', personal_info.full_name),
            ('input[type="email"]', personal_info.email),
        )
        for selector, value in fields:
            if not value:
                continue
            try:
                field = page.locator(selector).first
                if await field.count() and await field.is_visible() and not await field.input_value():
                    await field.fill(value)
            except Exception:
                continue

        started_at = datetime.now(timezone.utc)
        response = await self._prompt_user_for_field(
            job_id,
            "Finish creating your portal account",
            "Set your portal password and submit signup in the visible browser, then enter done here. Your password is not stored.",
            save_answer=False,
            prompt_type="signup",
        )
        if response.strip().lower() != "done":
            await self._emit_log(job_id, "Portal signup paused; continuing without inbox verification.", "warning")
            return

        from mailer.imap_client import MailerConfigError, wait_for_verification_email

        portal_host = urlparse(application_url).hostname or ""
        await self._emit_log(job_id, "Waiting for a recent verification email from the portal...", "info")
        try:
            details = await asyncio.to_thread(
                wait_for_verification_email,
                started_at,
                120,
                5,
                portal_host,
            )
        except MailerConfigError as error:
            await self._emit_log(job_id, str(error), "warning")
            return
        except Exception as error:
            await self._emit_log(job_id, f"Could not read verification email: {str(error)[:120]}", "warning")
            return

        if not details:
            await self._emit_log(job_id, "No matching verification email arrived before timeout.", "warning")
            return

        if details.get("otp"):
            for selector in (
                'input[autocomplete="one-time-code"]',
                'input[name*="code" i]',
                'input[id*="code" i]',
            ):
                try:
                    field = page.locator(selector).first
                    if await field.count() and await field.is_visible():
                        await field.fill(details["otp"])
                        break
                except Exception:
                    continue

        instructions = "Verification code filled if the portal exposed a code field. Review the browser, complete verification, then enter done."
        if details.get("link"):
            instructions += f" Open this link in the browser if needed: {details['link']}"
        await self._emit_log(job_id, f"Verification email received: {details['subject']}", "success")
        await self._prompt_user_for_field(
            job_id,
            "Complete portal email verification",
            instructions,
            save_answer=False,
            prompt_type="verification",
        )

    async def apply_to_job(self, job: Dict[str, Any], cover_letter: str = "") -> Dict[str, Any]:
        """Applies to a single job using Playwright with real-time user prompts."""
        job_id = job.get("id", "")
        title = job.get("title", "Software Engineer")
        company = job.get("company", "Company")
        url = job.get("job_url", "")

        await self._emit_log(job_id, f"Starting application for {title} @ {company}...", "info")

        if not url:
            await self._emit_log(job_id, "No application URL available for this posting.", "error")
            return {"status": "FAILED", "reason": "No URL"}

        if not url.startswith(("https://", "http://")):
            await self._emit_log(job_id, "Blocked an application link that is not an HTTP(S) URL.", "error")
            return {"status": "FAILED", "reason": "Unsupported application URL scheme"}
        if job.get("site") == "sample_ats":
            await self._emit_log(job_id, "Sample postings are for demonstration only and cannot be applied to.", "error")
            return {"status": "SAMPLE_ONLY", "reason": "This is a demonstration posting"}

        # Try Playwright automation
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            await self._emit_log(job_id, "Playwright not found. Simulating application steps safely...", "warning")
            await asyncio.sleep(1.5)
            await self._emit_log(job_id, f"Autofilled candidate: {self.profile.personal_info.full_name}", "info")
            await asyncio.sleep(1.0)
            await self._emit_log(job_id, f"Autofilled contact: {self.profile.personal_info.email} | {self.profile.personal_info.phone}", "info")
            await asyncio.sleep(1.0)
            await self._emit_log(job_id, "Application simulated and logged successfully.", "success")
            return {"status": "SIMULATION_ONLY", "url": url}

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=self.headless)
                context = await browser.new_context()
                page = await context.new_page()

                await self._emit_log(job_id, f"Opening application page: {url}", "info")
                try:
                    await page.goto(url, timeout=30000)
                    await page.wait_for_load_state("domcontentloaded")
                except Exception as e:
                    await self._emit_log(job_id, f"Page load note: {str(e)[:100]}", "warning")

                await asyncio.sleep(2)
                current_url = page.url.lower()

                await self._assist_portal_signup(page, job_id, url)

                # Step: Personal Details
                pi = self.profile.personal_info
                names = pi.full_name.split(" ", 1)
                first_name = names[0]
                last_name = names[1] if len(names) > 1 else ""

                await self._emit_log(job_id, "Filling personal information...", "info")

                # Try filling first name
                first_selectors = ['input[name*="first_name" i]', '#first_name', 'input[id*="first" i]', 'input[autocomplete="given-name"]']
                for sel in first_selectors:
                    el = await page.query_selector(sel)
                    if el and await el.is_visible():
                        await el.fill(first_name)
                        break

                # Try filling last name
                last_selectors = ['input[name*="last_name" i]', '#last_name', 'input[id*="last" i]', 'input[autocomplete="family-name"]']
                for sel in last_selectors:
                    el = await page.query_selector(sel)
                    if el and await el.is_visible():
                        await el.fill(last_name)
                        break

                # Try filling full name
                full_selectors = ['input[name*="name" i]', '#name', 'input[id*="name" i]', 'input[autocomplete="name"]']
                for sel in full_selectors:
                    el = await page.query_selector(sel)
                    if el and await el.is_visible():
                        val = await el.input_value()
                        if not val:
                            await el.fill(pi.full_name)
                        break

                # Email
                email_selectors = ['input[type="email"]', 'input[name*="email" i]', '#email', 'input[id*="email" i]']
                for sel in email_selectors:
                    el = await page.query_selector(sel)
                    if el and await el.is_visible():
                        await el.fill(pi.email)
                        break

                # Phone
                phone_selectors = ['input[type="tel"]', 'input[name*="phone" i]', '#phone', 'input[id*="phone" i]']
                for sel in phone_selectors:
                    el = await page.query_selector(sel)
                    if el and await el.is_visible():
                        await el.fill(pi.phone)
                        break

                # LinkedIn URL
                if pi.links.linkedin:
                    li_selectors = ['input[name*="linkedin" i]', 'input[id*="linkedin" i]', 'input[placeholder*="linkedin" i]']
                    for sel in li_selectors:
                        el = await page.query_selector(sel)
                        if el and await el.is_visible():
                            await el.fill(pi.links.linkedin)
                            break

                # GitHub URL
                if pi.links.github:
                    gh_selectors = ['input[name*="github" i]', 'input[id*="github" i]', 'input[placeholder*="github" i]']
                    for sel in gh_selectors:
                        el = await page.query_selector(sel)
                        if el and await el.is_visible():
                            await el.fill(pi.links.github)
                            break

                # Resume PDF Upload
                if self.resume_pdf_path and os.path.exists(self.resume_pdf_path):
                    await self._emit_log(job_id, f"Uploading resume PDF ({os.path.basename(self.resume_pdf_path)})...", "info")
                    file_inputs = await page.query_selector_all('input[type="file"]')
                    for fi in file_inputs:
                        try:
                            await fi.set_input_files(self.resume_pdf_path)
                            await self._emit_log(job_id, "Resume PDF attached successfully.", "success")
                            break
                        except Exception:
                            pass

                # Cover Letter
                if cover_letter:
                    cl_selectors = ['textarea[name*="cover" i]', 'textarea[id*="cover" i]', '#cover_letter']
                    for sel in cl_selectors:
                        el = await page.query_selector(sel)
                        if el and await el.is_visible():
                            await el.fill(cover_letter)
                            await self._emit_log(job_id, "Tailored cover letter attached.", "info")
                            break

                # Scan for unfulfilled required fields / custom questions
                required_inputs = await page.query_selector_all('input[required], textarea[required], select[required]')
                for inp in required_inputs:
                    field_type = await inp.get_attribute("type") or ""
                    name_attr = await inp.get_attribute("name") or ""
                    id_attr = await inp.get_attribute("id") or ""
                    if not await inp.is_visible() or not is_candidate_input(field_type, name_attr, id_attr):
                        continue

                    try:
                        val = await inp.input_value()
                    except Exception:
                        val = ""
                    if not val:
                        # Extract label or placeholder
                        placeholder = await inp.get_attribute("placeholder") or ""
                        field_label = placeholder or name_attr or id_attr
                        if field_label:
                            answer = await self._prompt_user_for_field(job_id, field_label, f"Field ID: {id_attr}")
                            if answer:
                                try:
                                    await inp.fill(answer)
                                except Exception:
                                    pass

                await self._emit_log(job_id, "Application form is ready for your review in the browser.", "success")
                review_action = await self._prompt_user_for_field(
                    job_id,
                    "Review and submit the application",
                    "Inspect the filled form. Click Apply/Submit in the browser yourself, then enter submitted. Enter reviewed to leave it unsubmitted.",
                    save_answer=False,
                    prompt_type="review",
                )
                await browser.close()
                if review_action.strip().lower() in {"submitted", "applied"}:
                    await self._emit_log(job_id, "User confirmed the application was submitted.", "success")
                    return {"status": "APPLIED_SUCCESS", "url": url}
                return {"status": "READY_FOR_REVIEW", "url": url}

        except Exception as e:
            await self._emit_log(job_id, f"Automation note: {str(e)[:150]}", "warning")
            return {"status": "ERROR", "url": url, "reason": "Browser automation failed; no submission was confirmed."}
