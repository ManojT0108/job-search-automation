"""FastAPI backend for the Job Search Automation System."""

import asyncio
import logging
import os
import time
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.models import (
    ErrorResponse,
    HealthResponse,
    JobListResponse,
    JobRecord,
    PipelineRun,
    PipelineRunsResponse,
    PipelineStatsResponse,
    ProcessJobRequest,
    ProcessJobResponse,
    UpdateStatusRequest,
)

# ---------------------------------------------------------------------------
# Logging configuration
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Valid status values
# ---------------------------------------------------------------------------
VALID_STATUSES: list[str] = [
    "Applied",
    "Phone Screen",
    "Technical",
    "Final Round",
    "Offer",
    "Rejected",
    "Ghosted",
]

# ---------------------------------------------------------------------------
# Real implementations
# ---------------------------------------------------------------------------

from graph.pipeline import run_pipeline as _run_pipeline_sync
from tools.sheets import SheetsManager


async def _run_pipeline_async(url: str) -> dict:
    """Run the synchronous pipeline in a thread to avoid blocking the event loop."""
    import asyncio
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _run_pipeline_sync, url)


run_pipeline = _run_pipeline_async

try:
    sheets_manager = SheetsManager()
except Exception as exc:
    logger.warning("SheetsManager not available: %s. Using placeholder.", exc)

    class _SheetsPlaceholder:
        def get_all_jobs(self) -> list[dict]: return []
        def get_job(self, row_id: int) -> dict: return {}
        def update_status(self, row_id: int, status: str) -> bool: return True
        def get_jobs_by_status(self, status: str) -> list[dict]: return []
        def log_job(self, job_data: dict) -> int: return -1

    sheets_manager = _SheetsPlaceholder()

# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan: startup and shutdown logic."""
    logger.info("Job Search Automation API starting up")
    logger.info(
        "LLM configured: %s",
        bool(os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY")),
    )
    logger.info(
        "Sheets configured: %s",
        bool(os.getenv("GOOGLE_SHEETS_CREDENTIALS_PATH") and os.getenv("GOOGLE_SHEET_ID")),
    )
    yield
    logger.info("Job Search Automation API shutting down")


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Job Search Automation API",
    description="Backend API for automated job application processing",
    version="1.0.0",
    lifespan=lifespan,
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)

# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    """Log every incoming request and its response status."""
    start_time = time.time()
    logger.info("Incoming request: %s %s", request.method, request.url.path)

    response = await call_next(request)

    duration_ms = (time.time() - start_time) * 1000
    logger.info(
        "Completed %s %s -> %s (%.1fms)",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@app.post(
    "/api/process-job",
    response_model=ProcessJobResponse,
    responses={400: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
    summary="Process a job listing",
    description="Accepts a job description URL, runs the analysis pipeline, and returns match results.",
)
async def process_job(request: ProcessJobRequest) -> ProcessJobResponse:
    """Process a job description URL through the analysis pipeline."""
    logger.info("Processing job URL: %s", request.jd_url)

    if not request.jd_url.strip():
        raise HTTPException(status_code=400, detail="jd_url must not be empty")

    start_time = time.time()

    try:
        result: dict = await asyncio.wait_for(
            run_pipeline(request.jd_url),
            timeout=300.0,
        )
    except asyncio.TimeoutError:
        logger.error("Pipeline timed out for URL: %s", request.jd_url)
        raise HTTPException(
            status_code=500,
            detail="Pipeline processing timed out after 300 seconds",
        )
    except Exception as exc:
        logger.exception("Pipeline error for URL: %s", request.jd_url)
        raise HTTPException(
            status_code=500,
            detail=f"Pipeline processing failed: {str(exc)}",
        )

    if result.get("error"):
        raise HTTPException(status_code=500, detail=result["error"])

    processing_time = time.time() - start_time

    response = ProcessJobResponse(
        match_score=result.get("match_score", 0),
        matched_skills=result.get("matched_skills", []),
        missing_skills=result.get("missing_skills", []),
        gap_analysis=result.get("gap_analysis", []),
        tailored_resume=result.get("tailored_resume", ""),
        company_name=result.get("company_name", ""),
        job_title=result.get("job_title", ""),
        sheet_row_id=result.get("sheet_row_id"),
        processing_time=round(processing_time, 2),
    )

    logger.info(
        "Job processed: %s at %s — score %d in %.2fs",
        response.job_title,
        response.company_name,
        response.match_score,
        processing_time,
    )
    return response


@app.get(
    "/api/jobs",
    response_model=JobListResponse,
    responses={500: {"model": ErrorResponse}},
    summary="List all tracked jobs",
    description="Returns all jobs from the tracking sheet, with optional status and company filters.",
)
async def list_jobs(
    status: Optional[str] = Query(default=None, description="Filter by application status"),
    company: Optional[str] = Query(default=None, description="Filter by company name"),
) -> JobListResponse:
    """Return all jobs, optionally filtered by status and/or company."""
    logger.info("Listing jobs (status=%s, company=%s)", status, company)

    try:
        if status:
            raw_jobs: list[dict] = sheets_manager.get_jobs_by_status(status)
        else:
            raw_jobs = sheets_manager.get_all_jobs()

        if company:
            company_lower = company.lower()
            raw_jobs = [
                j
                for j in raw_jobs
                if j.get("Company", "").lower().find(company_lower) != -1
            ]

        def _safe_int(val, default=0):
            try:
                return int(val)
            except (ValueError, TypeError):
                return default

        def _map_job(j: dict) -> JobRecord:
            return JobRecord(
                row_id=_safe_int(j.get("#", 0)),
                company=j.get("Company"),
                role=j.get("Role"),
                jd_url=j.get("JD URL"),
                match_score=j.get("Match Score"),
                matched_skills=j.get("Matched Skills"),
                missing_skills=j.get("Missing Skills"),
                status=j.get("Status"),
                date_applied=j.get("Date Applied"),
                next_step=j.get("Next Step"),
                notes=j.get("Notes"),
                tailored_resume=j.get("Tailored Resume"),
            )

        jobs = [_map_job(job) for job in raw_jobs]
        return JobListResponse(jobs=jobs)

    except Exception as exc:
        logger.exception("Failed to list jobs")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve jobs: {str(exc)}",
        )


@app.patch(
    "/api/jobs/{row_id}/status",
    response_model=JobRecord,
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
    summary="Update job application status",
    description="Update the status of a tracked job application.",
)
async def update_job_status(row_id: int, request: UpdateStatusRequest) -> JobRecord:
    """Update the status of a job identified by its row_id."""
    logger.info("Updating status for row %d to '%s'", row_id, request.status)

    if request.status not in VALID_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Invalid status '{request.status}'. "
                f"Must be one of: {', '.join(VALID_STATUSES)}"
            ),
        )

    try:
        success: bool = sheets_manager.update_status(row_id, request.status)
        if not success:
            raise HTTPException(
                status_code=404,
                detail=f"Job with row_id {row_id} not found",
            )

        updated_job: dict = sheets_manager.get_job(row_id)
        if not updated_job:
            raise HTTPException(
                status_code=404,
                detail=f"Job with row_id {row_id} not found after update",
            )

        return _map_job(updated_job)

    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to update status for row %d", row_id)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to update job status: {str(exc)}",
        )


@app.get(
    "/api/jobs/{row_id}",
    response_model=JobRecord,
    responses={404: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
    summary="Get a single job record",
    description="Retrieve details for a single tracked job by its row ID.",
)
async def get_job(row_id: int) -> JobRecord:
    """Return a single job record by row_id."""
    logger.info("Fetching job with row_id %d", row_id)

    try:
        job: dict = sheets_manager.get_job(row_id)
        if not job:
            raise HTTPException(
                status_code=404,
                detail=f"Job with row_id {row_id} not found",
            )
        return _map_job(job)

    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to fetch job with row_id %d", row_id)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve job: {str(exc)}",
        )


@app.get(
    "/api/pipeline/runs",
    response_model=PipelineRunsResponse,
    summary="List recent pipeline runs",
)
async def get_pipeline_runs(limit: int = Query(default=20, ge=1, le=100)) -> PipelineRunsResponse:
    """Return recent pipeline runs with DB stats."""
    from tools.job_db import get_recent_runs, stats

    try:
        runs_raw = get_recent_runs(limit=limit)
        runs = [PipelineRun(**r) for r in runs_raw]
        db_stats = stats()
        return PipelineRunsResponse(runs=runs, db_stats=db_stats)
    except Exception as exc:
        logger.exception("Failed to get pipeline runs")
        raise HTTPException(status_code=500, detail=str(exc))


@app.get(
    "/api/pipeline/runs/{run_id}",
    response_model=PipelineRun,
    summary="Get details for a single pipeline run",
)
async def get_pipeline_run(run_id: str) -> PipelineRun:
    """Return detail for a single pipeline run."""
    from tools.job_db import get_run_detail

    try:
        detail = get_run_detail(run_id)
        if not detail:
            raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
        return PipelineRun(**detail)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to get pipeline run %s", run_id)
        raise HTTPException(status_code=500, detail=str(exc))


@app.get(
    "/api/pipeline/stats",
    response_model=PipelineStatsResponse,
    summary="Pipeline dashboard stats",
)
async def get_pipeline_stats() -> PipelineStatsResponse:
    """Return summary stats for the pipeline dashboard."""
    from tools.job_db import stats, get_pending_batches, get_recent_runs

    try:
        db_stats = stats()
        pending = get_pending_batches()
        runs = get_recent_runs(limit=1)
        last_run = PipelineRun(**runs[0]) if runs else None

        return PipelineStatsResponse(
            total_seen=db_stats.get("total", 0),
            by_status=db_stats,
            pending_batches=len(pending),
            last_run=last_run,
        )
    except Exception as exc:
        logger.exception("Failed to get pipeline stats")
        raise HTTPException(status_code=500, detail=str(exc))


@app.get(
    "/api/health",
    response_model=HealthResponse,
    summary="Health check",
    description="Verify that the API is running and check LLM / Sheets configuration.",
)
async def health_check() -> HealthResponse:
    """Return service health and configuration status."""
    llm_configured = bool(
        os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
    )
    sheets_configured = bool(
        os.getenv("GOOGLE_SHEETS_CREDENTIALS_PATH") and os.getenv("GOOGLE_SHEET_ID")
    )

    return HealthResponse(
        status="healthy",
        llm_configured=llm_configured,
        sheets_configured=sheets_configured,
    )
