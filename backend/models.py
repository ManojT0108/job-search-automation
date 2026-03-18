"""Pydantic models for the Job Search Automation API."""

from typing import Optional

from pydantic import BaseModel, Field


class ProcessJobRequest(BaseModel):
    """Request model for processing a job listing."""

    jd_url: str = Field(..., description="URL of the job description to process")


class ProcessJobResponse(BaseModel):
    """Response model after processing a job listing."""

    match_score: int = Field(..., description="Match score as a percentage (0-100)")
    matched_skills: list[str] = Field(
        default_factory=list, description="Skills that match the job description"
    )
    missing_skills: list[str] = Field(
        default_factory=list, description="Skills missing for the job"
    )
    gap_analysis: list[str] = Field(
        default_factory=list, description="Gap analysis details"
    )
    tailored_resume: str = Field(
        default="", description="Resume tailored to the job description"
    )
    company_name: str = Field(default="", description="Company name extracted from JD")
    job_title: str = Field(default="", description="Job title extracted from JD")
    sheet_row_id: Optional[int] = Field(
        default=None, description="Row ID in the Google Sheet"
    )
    processing_time: Optional[float] = Field(
        default=None, description="Processing time in seconds"
    )


class UpdateStatusRequest(BaseModel):
    """Request model for updating job application status."""

    status: str = Field(..., description="New status for the job application")


class JobRecord(BaseModel):
    """Model representing a single job record from the tracking sheet."""

    row_id: int = Field(..., description="Row ID in the Google Sheet")
    company: Optional[str] = Field(default=None, description="Company name")
    role: Optional[str] = Field(default=None, description="Job role/title")
    jd_url: Optional[str] = Field(default=None, description="Job description URL")
    match_score: Optional[str] = Field(default=None, description="Match score")
    matched_skills: Optional[str] = Field(default=None, description="Matched skills")
    missing_skills: Optional[str] = Field(default=None, description="Missing skills")
    status: Optional[str] = Field(default=None, description="Application status")
    date_applied: Optional[str] = Field(default=None, description="Date applied")
    next_step: Optional[str] = Field(default=None, description="Next step to take")
    notes: Optional[str] = Field(default=None, description="Additional notes")
    tailored_resume: Optional[str] = Field(
        default=None, description="Tailored resume content"
    )


class JobListResponse(BaseModel):
    """Response model for listing jobs."""

    jobs: list[JobRecord] = Field(
        default_factory=list, description="List of job records"
    )


class HealthResponse(BaseModel):
    """Response model for the health check endpoint."""

    status: str = Field(..., description="Service status")
    llm_configured: bool = Field(
        ..., description="Whether the LLM API key is configured"
    )
    sheets_configured: bool = Field(
        ..., description="Whether Google Sheets credentials are configured"
    )


class PipelineRun(BaseModel):
    """Model representing a single pipeline run."""

    run_id: str
    run_type: str
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    status: str
    phase: str
    phase_detail: dict = Field(default_factory=dict)
    error: Optional[str] = None
    batch_id: Optional[str] = None


class PipelineRunsResponse(BaseModel):
    """Response for listing pipeline runs."""

    runs: list[PipelineRun] = Field(default_factory=list)
    db_stats: dict = Field(default_factory=dict)


class PipelineStatsResponse(BaseModel):
    """Summary stats for the pipeline dashboard."""

    total_seen: int = 0
    by_status: dict = Field(default_factory=dict)
    pending_batches: int = 0
    last_run: Optional[PipelineRun] = None


class ErrorResponse(BaseModel):
    """Standard error response model."""

    detail: str = Field(..., description="Error detail message")
