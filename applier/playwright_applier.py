import time
import logging
from typing import Dict, Any, Optional
from user_profile.schema import CandidateProfile

logger = logging.getLogger(__name__)


class PlaywrightApplier:
    def __init__(self, profile: CandidateProfile, headless: bool = False, review_mode: bool = True):
        self.profile = profile
        self.headless = headless
        self.review_mode = review_mode

    def apply_to_job(self, job: Dict[str, Any], cover_letter: Optional[str] = None) -> Dict[str, Any]:
        """Launches Playwright browser to autofill job application fields."""
        url = job.get("job_url", "")
        if not url:
            return {"status": "FAILED", "reason": "No application URL provided."}
        if not url.startswith(("https://", "http://")):
            return {"status": "FAILED", "reason": "Unsupported application URL scheme."}
        if job.get("site") == "sample_ats":
            return {"status": "SAMPLE_ONLY", "reason": "This is a demonstration posting."}

        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            return {
                "status": "SIMULATED",
                "message": "Playwright is not installed. Run 'pip install playwright && playwright install' to enable live browser submission."
            }

        logger.info(f"Navigating to {url} in browser (review_mode={self.review_mode})...")

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self.headless)
            context = browser.new_context()
            page = context.new_page()

            try:
                page.goto(url, timeout=30000)
                page.wait_for_load_state("domcontentloaded")
                time.sleep(2)

                # Detect ATS platform and autofill
                current_url = page.url.lower()
                if "greenhouse.io" in current_url:
                    self._autofill_greenhouse(page, cover_letter)
                elif "lever.co" in current_url:
                    self._autofill_lever(page, cover_letter)
                else:
                    self._autofill_generic(page, cover_letter)

                if self.review_mode:
                    print("\n" + "=" * 60)
                    print(f" [HUMAN-IN-THE-LOOP REVIEW] Form autofilled for {job.get('company')}.")
                    print(" Review the inputs and submit manually in the browser if you choose.")
                    print(" Type 'submitted' after you submit, or press ENTER to leave it unsubmitted:")
                    print("=" * 60)
                    user_action = input("> ").strip().lower()

                    if user_action == "submitted":
                        return {"status": "SUBMITTED", "url": url}
                    else:
                        return {"status": "REVIEWED_SAVED", "url": url}
                else:
                    return {"status": "READY_FOR_REVIEW", "url": url}

            except Exception as e:
                logger.error(f"Error during browser automation: {e}")
                return {"status": "ERROR", "error": str(e)}
            finally:
                browser.close()

    def _autofill_greenhouse(self, page, cover_letter: Optional[str]):
        pi = self.profile.personal_info
        names = pi.full_name.split(" ", 1)
        first_name = names[0]
        last_name = names[1] if len(names) > 1 else ""

        # Greenhouse selectors
        self._safe_fill(page, "#first_name", first_name)
        self._safe_fill(page, "#last_name", last_name)
        self._safe_fill(page, "#email", pi.email)
        self._safe_fill(page, "#phone", pi.phone)

        if pi.links.linkedin:
            self._safe_fill(page, "input[name*='linkedin'], input[id*='linkedin']", pi.links.linkedin)
        if pi.links.github:
            self._safe_fill(page, "input[name*='github'], input[id*='github'], input[name*='website']", pi.links.github)

        if cover_letter:
            self._safe_fill(page, "#cover_letter_text, textarea[name*='cover_letter']", cover_letter)

    def _autofill_lever(self, page, cover_letter: Optional[str]):
        pi = self.profile.personal_info
        self._safe_fill(page, "input[name='name']", pi.full_name)
        self._safe_fill(page, "input[name='email']", pi.email)
        self._safe_fill(page, "input[name='phone']", pi.phone)
        self._safe_fill(page, "input[name='org']", self.profile.experience[0].company if self.profile.experience else "")

        if pi.links.linkedin:
            self._safe_fill(page, "input[name*='urls[LinkedIn]']", pi.links.linkedin)
        if pi.links.github:
            self._safe_fill(page, "input[name*='urls[GitHub]']", pi.links.github)
        if pi.links.portfolio:
            self._safe_fill(page, "input[name*='urls[Portfolio]']", pi.links.portfolio)

        if cover_letter:
            self._safe_fill(page, "textarea[name='comments']", cover_letter)

    def _autofill_generic(self, page, cover_letter: Optional[str]):
        pi = self.profile.personal_info
        self._safe_fill(page, "input[name*='name' i], input[id*='name' i]", pi.full_name)
        self._safe_fill(page, "input[type='email'], input[name*='email' i]", pi.email)
        self._safe_fill(page, "input[type='tel'], input[name*='phone' i]", pi.phone)

        if cover_letter:
            self._safe_fill(page, "textarea[name*='cover' i], textarea[name*='letter' i]", cover_letter)

    def _safe_fill(self, page, selector: str, value: str):
        try:
            element = page.query_selector(selector)
            if element and element.is_visible():
                element.fill(value)
        except Exception:
            pass

