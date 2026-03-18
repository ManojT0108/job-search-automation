"""SQLite-based job dedup and tracking. Zero-config, ~microsecond lookups."""

import json
import os
import sqlite3
import uuid
from typing import Dict, List, Optional, Set

_DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "jobs.db")


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(_DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")  # faster concurrent reads
    conn.execute("""
        CREATE TABLE IF NOT EXISTS seen_jobs (
            source TEXT NOT NULL,
            job_id TEXT NOT NULL,
            title TEXT,
            company TEXT,
            job_location TEXT,
            url TEXT,
            status TEXT DEFAULT 'new',
            skip_reason TEXT,
            match_score INTEGER,
            created_at TEXT DEFAULT (datetime('now')),
            PRIMARY KEY (source, job_id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pending_batches (
            batch_id TEXT PRIMARY KEY,
            job_ids TEXT NOT NULL,
            submitted_at TEXT DEFAULT (datetime('now')),
            status TEXT DEFAULT 'in_progress',
            completed_at TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS batch_job_data (
            job_id TEXT PRIMARY KEY,
            batch_id TEXT NOT NULL,
            jd_parsed TEXT,
            gap_analysis TEXT,
            match_score INTEGER,
            matched_skills TEXT,
            missing_skills TEXT,
            job_title TEXT,
            company_name TEXT,
            jd_url TEXT,
            FOREIGN KEY (batch_id) REFERENCES pending_batches(batch_id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pipeline_runs (
            run_id TEXT PRIMARY KEY,
            run_type TEXT NOT NULL,
            started_at TEXT DEFAULT (datetime('now')),
            finished_at TEXT,
            status TEXT DEFAULT 'running',
            phase TEXT DEFAULT 'starting',
            phase_detail TEXT DEFAULT '{}',
            error TEXT,
            batch_id TEXT
        )
    """)
    conn.commit()
    return conn


def get_seen_ids(source: str = "linkedin") -> Set[str]:
    """Return all known job_ids for a source. Fast set lookup."""
    conn = _get_conn()
    rows = conn.execute(
        "SELECT job_id FROM seen_jobs WHERE source = ?", (source,)
    ).fetchall()
    conn.close()
    return {r[0] for r in rows}


def mark_seen(jobs: List[Dict], source: str = "linkedin") -> List[Dict]:
    """Insert jobs, return only the truly new ones (not seen before)."""
    if not jobs:
        return []

    conn = _get_conn()
    new_jobs = []
    for job in jobs:
        try:
            conn.execute(
                """INSERT INTO seen_jobs (source, job_id, title, company, job_location, url)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (source, job["job_id"], job.get("title"), job.get("company"),
                 job.get("job_location"), job.get("url")),
            )
            new_jobs.append(job)
        except sqlite3.IntegrityError:
            pass  # already seen
    conn.commit()
    conn.close()
    return new_jobs


def update_status(job_id: str, status: str, skip_reason: str = "",
                  match_score: Optional[int] = None, source: str = "linkedin") -> None:
    """Update a job's status and/or score."""
    conn = _get_conn()
    conn.execute(
        """UPDATE seen_jobs SET status = ?, skip_reason = ?, match_score = ?
           WHERE source = ? AND job_id = ?""",
        (status, skip_reason, match_score, source, job_id),
    )
    conn.commit()
    conn.close()


def stats(source: str = "linkedin") -> Dict[str, int]:
    """Quick stats: total seen, by status."""
    conn = _get_conn()
    rows = conn.execute(
        "SELECT status, COUNT(*) FROM seen_jobs WHERE source = ? GROUP BY status",
        (source,),
    ).fetchall()
    conn.close()
    result = {r[0]: r[1] for r in rows}
    result["total"] = sum(result.values())
    return result


# ---------------------------------------------------------------------------
# Batch tracking
# ---------------------------------------------------------------------------

def save_batch(batch_id: str, jobs: List[Dict]) -> None:
    """Record a submitted batch and its per-job intermediate state."""
    conn = _get_conn()
    job_ids = [j["job_id"] for j in jobs]
    conn.execute(
        "INSERT INTO pending_batches (batch_id, job_ids) VALUES (?, ?)",
        (batch_id, json.dumps(job_ids)),
    )
    for job in jobs:
        conn.execute(
            """INSERT OR REPLACE INTO batch_job_data
               (job_id, batch_id, jd_parsed, gap_analysis, match_score,
                matched_skills, missing_skills, job_title, company_name, jd_url)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                job["job_id"],
                batch_id,
                json.dumps(job.get("jd_parsed", {})),
                json.dumps(job.get("gap_analysis", [])),
                job.get("match_score"),
                json.dumps(job.get("matched_skills", [])),
                json.dumps(job.get("missing_skills", [])),
                job.get("job_title", ""),
                job.get("company_name", ""),
                job.get("jd_url", ""),
            ),
        )
    # Mark these jobs as awaiting batch results
    for jid in job_ids:
        conn.execute(
            "UPDATE seen_jobs SET status = 'batch_pending' WHERE job_id = ?",
            (jid,),
        )
    conn.commit()
    conn.close()


def get_pending_batches() -> List[Dict]:
    """Return all in-progress batches."""
    conn = _get_conn()
    rows = conn.execute(
        "SELECT batch_id, job_ids, submitted_at FROM pending_batches WHERE status = 'in_progress'"
    ).fetchall()
    conn.close()
    return [
        {"batch_id": r[0], "job_ids": json.loads(r[1]), "submitted_at": r[2]}
        for r in rows
    ]


def get_batch_job_data(job_id: str) -> Optional[Dict]:
    """Retrieve the intermediate pipeline state for a batched job."""
    conn = _get_conn()
    row = conn.execute(
        "SELECT * FROM batch_job_data WHERE job_id = ?", (job_id,)
    ).fetchone()
    conn.close()
    if not row:
        return None
    cols = ["job_id", "batch_id", "jd_parsed", "gap_analysis", "match_score",
            "matched_skills", "missing_skills", "job_title", "company_name", "jd_url"]
    data = dict(zip(cols, row))
    data["jd_parsed"] = json.loads(data["jd_parsed"])
    data["gap_analysis"] = json.loads(data["gap_analysis"])
    data["matched_skills"] = json.loads(data["matched_skills"])
    data["missing_skills"] = json.loads(data["missing_skills"])
    return data


def mark_batch_complete(batch_id: str) -> None:
    """Mark a batch as completed."""
    conn = _get_conn()
    conn.execute(
        "UPDATE pending_batches SET status = 'completed', completed_at = datetime('now') WHERE batch_id = ?",
        (batch_id,),
    )
    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Pipeline run tracking
# ---------------------------------------------------------------------------

def create_pipeline_run(run_type: str) -> str:
    """Create a new pipeline run record. Returns the run_id."""
    run_id = str(uuid.uuid4())[:8]
    conn = _get_conn()
    conn.execute(
        "INSERT INTO pipeline_runs (run_id, run_type) VALUES (?, ?)",
        (run_id, run_type),
    )
    conn.commit()
    conn.close()
    return run_id


def update_pipeline_phase(run_id: str, phase: str, detail: Dict) -> None:
    """Update the current phase and detail for a pipeline run."""
    conn = _get_conn()
    conn.execute(
        "UPDATE pipeline_runs SET phase = ?, phase_detail = ? WHERE run_id = ?",
        (phase, json.dumps(detail), run_id),
    )
    conn.commit()
    conn.close()


def finish_pipeline_run(run_id: str, status: str, error: str = None) -> None:
    """Mark a pipeline run as finished."""
    conn = _get_conn()
    conn.execute(
        "UPDATE pipeline_runs SET status = ?, finished_at = datetime('now'), error = ? WHERE run_id = ?",
        (status, error, run_id),
    )
    conn.commit()
    conn.close()


def get_recent_runs(limit: int = 20) -> List[Dict]:
    """Return recent pipeline runs, newest first."""
    conn = _get_conn()
    rows = conn.execute(
        """SELECT run_id, run_type, started_at, finished_at, status, phase,
                  phase_detail, error, batch_id
           FROM pipeline_runs ORDER BY started_at DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    conn.close()
    cols = ["run_id", "run_type", "started_at", "finished_at", "status",
            "phase", "phase_detail", "error", "batch_id"]
    results = []
    for row in rows:
        d = dict(zip(cols, row))
        d["phase_detail"] = json.loads(d["phase_detail"]) if d["phase_detail"] else {}
        results.append(d)
    return results


def get_run_detail(run_id: str) -> Optional[Dict]:
    """Return full detail for a single pipeline run."""
    conn = _get_conn()
    row = conn.execute(
        """SELECT run_id, run_type, started_at, finished_at, status, phase,
                  phase_detail, error, batch_id
           FROM pipeline_runs WHERE run_id = ?""",
        (run_id,),
    ).fetchone()
    conn.close()
    if not row:
        return None
    cols = ["run_id", "run_type", "started_at", "finished_at", "status",
            "phase", "phase_detail", "error", "batch_id"]
    d = dict(zip(cols, row))
    d["phase_detail"] = json.loads(d["phase_detail"]) if d["phase_detail"] else {}
    return d
