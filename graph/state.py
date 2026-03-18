from typing import TypedDict, List, Optional


class JobSearchState(TypedDict):
    """Full state schema for the job search automation pipeline."""

    jd_url: str
    base_resume: str
    jd_raw_text: str
    company_name: str
    job_title: str
    jd_parsed: dict
    match_score: int
    matched_skills: List[str]
    missing_skills: List[str]
    gap_analysis: List[str]
    tailored_resume: str
    logged_to_sheets: bool
    sheet_row_id: Optional[int]
    error: Optional[str]
    processing_time: Optional[float]
