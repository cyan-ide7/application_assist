import sqlite3
import json
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone

DEFAULT_DB_PATH = Path(__file__).parent.parent / "data" / "jobs.db"


class JobDatabase:
    def __init__(self, db_path: Optional[Path | str] = None):
        if db_path == ":memory:":
            self.db_path = ":memory:"
            self._shared_conn = sqlite3.connect(":memory:")
            self._shared_conn.row_factory = sqlite3.Row
        else:
            self._shared_conn = None
            self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        if self._shared_conn is not None:
            return self._shared_conn
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn


    def _init_db(self):
        with self._get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    company TEXT NOT NULL,
                    location TEXT,
                    job_url TEXT UNIQUE NOT NULL,
                    site TEXT,
                    description TEXT,
                    is_remote INTEGER DEFAULT 0,
                    date_posted TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS evaluations (
                    job_id TEXT PRIMARY KEY,
                    match_score REAL NOT NULL,
                    recommendation TEXT NOT NULL,
                    matched_skills TEXT,
                    missing_skills TEXT,
                    reasoning TEXT,
                    evaluated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (job_id) REFERENCES jobs(id)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS applications (
                    job_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    tailored_cover_letter TEXT,
                    tailored_highlights TEXT,
                    applied_at TEXT,
                    notes TEXT,
                    FOREIGN KEY (job_id) REFERENCES jobs(id)
                )
            """)
            conn.commit()

    def insert_jobs(self, jobs: List[Dict[str, Any]]) -> int:
        inserted = 0
        with self._get_connection() as conn:
            for job in jobs:
                try:
                    cur = conn.execute("""
                        INSERT OR IGNORE INTO jobs (
                            id, title, company, location, job_url, site, description, is_remote, date_posted
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        job["id"],
                        job.get("title", "Unknown Title"),
                        job.get("company", "Unknown Company"),
                        job.get("location", ""),
                        job["job_url"],
                        job.get("site", "direct"),
                        job.get("description", ""),
                        1 if job.get("is_remote") else 0,
                        job.get("date_posted", datetime.now(timezone.utc).strftime("%Y-%m-%d"))
                    ))
                    if cur.rowcount > 0:
                        inserted += 1
                except Exception:
                    continue
            conn.commit()
        return inserted

    def get_all_jobs(self) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            rows = conn.execute("SELECT * FROM jobs ORDER BY created_at DESC").fetchall()
            return [dict(r) for r in rows]

    def get_job_by_id(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            return dict(row) if row else None

    def save_evaluation(self, job_id: str, evaluation: Dict[str, Any]):
        with self._get_connection() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO evaluations (
                    job_id, match_score, recommendation, matched_skills, missing_skills, reasoning
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                job_id,
                evaluation["match_score"],
                evaluation["recommendation"],
                json.dumps(evaluation.get("matched_skills", [])),
                json.dumps(evaluation.get("missing_skills", [])),
                evaluation.get("reasoning", "")
            ))
            conn.commit()

    def get_evaluation(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM evaluations WHERE job_id = ?", (job_id,)).fetchone()
            if not row:
                return None
            res = dict(row)
            res["matched_skills"] = json.loads(res.get("matched_skills") or "[]")
            res["missing_skills"] = json.loads(res.get("missing_skills") or "[]")
            return res

    def save_application(self, job_id: str, status: str, cover_letter: Optional[str] = None, highlights: Optional[str] = None, notes: Optional[str] = None):
        with self._get_connection() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO applications (
                    job_id, status, tailored_cover_letter, tailored_highlights, applied_at, notes
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                job_id,
                status,
                cover_letter,
                highlights,
                datetime.now(timezone.utc).isoformat() if status == "APPLIED" else None,
                notes
            ))
            conn.commit()

    def get_application(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM applications WHERE job_id = ?", (job_id,)).fetchone()
            return dict(row) if row else None

