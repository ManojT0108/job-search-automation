"""Assemble, compile, and run the LangGraph job search pipeline."""

import logging
from typing import Optional

from langgraph.graph import StateGraph, END

from .state import JobSearchState
from .nodes import (
    scrape_jd,
    analyze_jd,
    score_resume,
    tailor_resume,
    log_to_sheets,
    handle_error,
)
from .edges import route_after_scrape, route_after_scoring
from tools.resume_parser import load_resume

logger = logging.getLogger(__name__)


def build_graph() -> StateGraph:
    """Construct the full pipeline graph (uncompiled)."""
    graph = StateGraph(JobSearchState)

    # --- Add nodes ---
    graph.add_node("scrape_jd", scrape_jd)
    graph.add_node("analyze_jd", analyze_jd)
    graph.add_node("score_resume", score_resume)
    graph.add_node("tailor_resume", tailor_resume)
    graph.add_node("log_to_sheets", log_to_sheets)
    graph.add_node("handle_error", handle_error)

    # --- Entry point ---
    graph.set_entry_point("scrape_jd")

    # --- Edges ---
    # After scraping, conditionally route
    graph.add_conditional_edges(
        "scrape_jd",
        route_after_scrape,
        {
            "analyze_jd": "analyze_jd",
            "handle_error": "handle_error",
        },
    )

    # analyze_jd -> score_resume (always)
    graph.add_edge("analyze_jd", "score_resume")

    # After scoring, conditionally route
    graph.add_conditional_edges(
        "score_resume",
        route_after_scoring,
        {
            "tailor_resume": "tailor_resume",
            "log_to_sheets": "log_to_sheets",
        },
    )

    # tailor_resume -> log_to_sheets -> END
    graph.add_edge("tailor_resume", "log_to_sheets")
    graph.add_edge("log_to_sheets", END)

    # handle_error -> END
    graph.add_edge("handle_error", END)

    return graph


def compile_graph():
    """Build and compile the pipeline graph."""
    graph = build_graph()
    return graph.compile()


# Module-level compiled graph (lazy singleton)
_compiled_graph = None


def _get_compiled_graph():
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = compile_graph()
    return _compiled_graph


def run_pipeline(
    jd_url: str,
    resume_path: Optional[str] = None,
    jd_text: str = "",
    job_title: str = "",
    company_name: str = "",
) -> JobSearchState:
    """Run the full job search pipeline for a given JD URL.

    Args:
        jd_url: The URL of the job description to process.
        resume_path: Optional path to a resume file. Defaults to data/base_resume.txt.
        jd_text: Pre-fetched JD text. If provided, skips scraping.
        job_title: Pre-extracted job title.
        company_name: Pre-extracted company name.

    Returns:
        The final JobSearchState with all fields populated.
    """
    logger.info("Pipeline starting for URL: %s", jd_url)

    # Load the base resume
    try:
        base_resume = load_resume(path=resume_path)
    except (FileNotFoundError, ValueError) as exc:
        logger.error("Failed to load resume: %s", exc)
        return JobSearchState(
            jd_url=jd_url,
            base_resume="",
            jd_raw_text="",
            company_name="",
            job_title="",
            jd_parsed={},
            match_score=0,
            matched_skills=[],
            missing_skills=[],
            gap_analysis=[],
            tailored_resume="",
            logged_to_sheets=False,
            sheet_row_id=None,
            error=f"Resume load error: {exc}",
            processing_time=0.0,
        )

    # Initialise state
    initial_state: JobSearchState = {
        "jd_url": jd_url,
        "base_resume": base_resume,
        "jd_raw_text": jd_text,
        "company_name": company_name,
        "job_title": job_title,
        "jd_parsed": {},
        "match_score": 0,
        "matched_skills": [],
        "missing_skills": [],
        "gap_analysis": [],
        "tailored_resume": "",
        "logged_to_sheets": False,
        "sheet_row_id": None,
        "error": None,
        "processing_time": 0.0,
    }

    compiled = _get_compiled_graph()
    final_state = compiled.invoke(initial_state)

    logger.info(
        "Pipeline complete — company=%s, title=%s, score=%d, time=%.2fs, error=%s",
        final_state.get("company_name", ""),
        final_state.get("job_title", ""),
        final_state.get("match_score", 0),
        final_state.get("processing_time", 0),
        final_state.get("error"),
    )

    return final_state
