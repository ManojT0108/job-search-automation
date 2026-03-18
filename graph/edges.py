"""Conditional edge functions for the LangGraph pipeline."""

import logging
import os

from .state import JobSearchState

logger = logging.getLogger(__name__)


def route_after_scrape(state: JobSearchState) -> str:
    """Route to error handler if scraping failed, otherwise continue to analysis."""
    if state.get("error"):
        logger.info("Edge [route_after_scrape] -> handle_error (error: %s)", state["error"])
        return "handle_error"
    logger.info("Edge [route_after_scrape] -> analyze_jd")
    return "analyze_jd"


def route_after_scoring(state: JobSearchState) -> str:
    """Route to tailoring if score meets threshold, otherwise skip to logging."""
    threshold = int(os.getenv("MIN_MATCH_SCORE", "60"))
    score = state.get("match_score", 0)

    if score >= threshold:
        logger.info(
            "Edge [route_after_scoring] -> tailor_resume (score %d >= %d)",
            score,
            threshold,
        )
        return "tailor_resume"
    else:
        logger.info(
            "Edge [route_after_scoring] -> log_to_sheets (score %d < %d, skipping tailoring)",
            score,
            threshold,
        )
        return "log_to_sheets"
