"""LangGraph node functions for the job search automation pipeline."""

import json
import logging
import os
import re
import time
from typing import Dict

from dotenv import load_dotenv
from langchain_anthropic import ChatAnthropic
from langchain_openai import ChatOpenAI

from .state import JobSearchState
from tools.scraper import scrape_jd as scrape_url
from tools.resume_parser import load_resume
from backend.prompts import (
    ANALYZE_JD_PROMPT,
    SCORE_RESUME_PROMPT,
    TAILOR_RESUME_PROMPT,
)

load_dotenv()

logger = logging.getLogger(__name__)


def _make_llm(provider: str, model: str, timeout: int = 120):
    """Instantiate an LLM by provider name."""
    if provider == "openai":
        return ChatOpenAI(
            model=model,
            api_key=os.getenv("OPENAI_API_KEY"),
            timeout=timeout,
        )
    else:
        return ChatAnthropic(
            model=model,
            api_key=os.getenv("ANTHROPIC_API_KEY"),
            timeout=timeout,
        )


def get_llm():
    """Return the default LLM (for JD analysis and scoring)."""
    provider = os.getenv("MODEL_PROVIDER", "openai")
    model = os.getenv("MODEL_NAME", "gpt-5-mini")
    return _make_llm(provider, model)


def get_writing_llm():
    """Return the writing LLM (for resume tailoring).
    Falls back to the default LLM if not configured."""
    provider = os.getenv("WRITING_MODEL_PROVIDER", "")
    model = os.getenv("WRITING_MODEL_NAME", "")
    if not provider or not model:
        return get_llm()
    return _make_llm(provider, model)


def _parse_json_response(text: str) -> dict:
    """Safely parse JSON from an LLM response, stripping markdown fences if present."""
    cleaned = text.strip()
    # Remove markdown code fences
    cleaned = re.sub(r"^```(?:json)?\s*\n?", "", cleaned)
    cleaned = re.sub(r"\n?```\s*$", "", cleaned)
    cleaned = cleaned.strip()
    return json.loads(cleaned)


# ---------------------------------------------------------------------------
# Node 1: scrape_jd
# ---------------------------------------------------------------------------

def scrape_jd(state: JobSearchState) -> Dict:
    """Scrape the job description from the URL in state, or skip if already provided."""
    # Skip scraping if JD text was pre-populated (e.g. from LinkedIn collector)
    if state.get("jd_raw_text", "").strip():
        logger.info("Node [scrape_jd] — skipping (JD already provided, %d chars)", len(state["jd_raw_text"]))
        return {"error": None, "processing_time": 0.0}

    logger.info("Node [scrape_jd] — starting for URL: %s", state.get("jd_url", ""))
    start = time.time()

    try:
        result = scrape_url(state["jd_url"])
    except Exception as exc:
        logger.error("Node [scrape_jd] — unexpected error: %s", exc)
        return {
            "error": f"Scraping failed: {exc}",
            "jd_raw_text": "",
            "processing_time": time.time() - start,
        }

    if result.get("error"):
        logger.warning("Node [scrape_jd] — scraper returned error: %s", result["error"])
        return {
            "error": result["error"],
            "jd_raw_text": "",
            "processing_time": time.time() - start,
        }

    elapsed = time.time() - start
    logger.info("Node [scrape_jd] — completed in %.2fs", elapsed)

    return {
        "jd_raw_text": result["raw_text"],
        "company_name": result.get("company_name", ""),
        "job_title": result.get("job_title", ""),
        "processing_time": elapsed,
        "error": None,
    }


# ---------------------------------------------------------------------------
# Node 2: analyze_jd
# ---------------------------------------------------------------------------

def analyze_jd(state: JobSearchState) -> Dict:
    """Use the LLM to parse the raw JD text into structured fields."""
    logger.info("Node [analyze_jd] — starting")
    start = time.time()

    try:
        llm = get_llm()
        prompt = ANALYZE_JD_PROMPT.format(jd_text=state["jd_raw_text"])
        response = llm.invoke(prompt)
        parsed = _parse_json_response(response.content)
    except json.JSONDecodeError as exc:
        logger.error("Node [analyze_jd] — failed to parse LLM JSON: %s", exc)
        return {
            "error": f"Failed to parse JD analysis JSON: {exc}",
            "jd_parsed": {},
            "processing_time": (state.get("processing_time") or 0) + (time.time() - start),
        }
    except Exception as exc:
        logger.error("Node [analyze_jd] — error: %s", exc)
        return {
            "error": f"JD analysis failed: {exc}",
            "jd_parsed": {},
            "processing_time": (state.get("processing_time") or 0) + (time.time() - start),
        }

    # If scraper didn't find company/title, use LLM-extracted values
    updates: Dict = {
        "jd_parsed": parsed,
        "processing_time": (state.get("processing_time") or 0) + (time.time() - start),
        "error": None,
    }
    if not state.get("company_name") and parsed.get("company_name"):
        updates["company_name"] = parsed["company_name"]
    if not state.get("job_title") and parsed.get("job_title"):
        updates["job_title"] = parsed["job_title"]

    elapsed = time.time() - start
    logger.info("Node [analyze_jd] — completed in %.2fs", elapsed)
    return updates


# ---------------------------------------------------------------------------
# Node 3: score_resume
# ---------------------------------------------------------------------------

def score_resume(state: JobSearchState) -> Dict:
    """Score the base resume against the parsed JD requirements."""
    logger.info("Node [score_resume] — starting")
    start = time.time()

    try:
        llm = get_llm()
        prompt = SCORE_RESUME_PROMPT.format(
            resume=state["base_resume"],
            jd_parsed=json.dumps(state.get("jd_parsed", {}), indent=2),
        )
        response = llm.invoke(prompt)
        result = _parse_json_response(response.content)
    except json.JSONDecodeError as exc:
        logger.error("Node [score_resume] — failed to parse LLM JSON: %s", exc)
        return {
            "error": f"Failed to parse scoring JSON: {exc}",
            "match_score": 0,
            "matched_skills": [],
            "missing_skills": [],
            "gap_analysis": [],
            "processing_time": (state.get("processing_time") or 0) + (time.time() - start),
        }
    except Exception as exc:
        logger.error("Node [score_resume] — error: %s", exc)
        return {
            "error": f"Resume scoring failed: {exc}",
            "match_score": 0,
            "matched_skills": [],
            "missing_skills": [],
            "gap_analysis": [],
            "processing_time": (state.get("processing_time") or 0) + (time.time() - start),
        }

    elapsed = time.time() - start
    logger.info(
        "Node [score_resume] — score=%d, matched=%d, missing=%d (%.2fs)",
        result.get("match_score", 0),
        len(result.get("matched_skills", [])),
        len(result.get("missing_skills", [])),
        elapsed,
    )

    return {
        "match_score": int(result.get("match_score", 0)),
        "matched_skills": result.get("matched_skills", []),
        "missing_skills": result.get("missing_skills", []),
        "gap_analysis": result.get("gap_analysis", []),
        "processing_time": (state.get("processing_time") or 0) + elapsed,
        "error": None,
    }


# ---------------------------------------------------------------------------
# Node 4: tailor_resume
# ---------------------------------------------------------------------------

def tailor_resume(state: JobSearchState) -> Dict:
    """Use the LLM to rewrite resume bullets to better match the JD."""
    logger.info("Node [tailor_resume] — starting (score=%d)", state.get("match_score", 0))
    start = time.time()

    try:
        llm = get_writing_llm()
        prompt = TAILOR_RESUME_PROMPT.format(
            resume=state["base_resume"],
            jd_parsed=json.dumps(state.get("jd_parsed", {}), indent=2),
            gap_analysis=json.dumps(state.get("gap_analysis", []), indent=2),
            job_title=state.get("job_title", "the role"),
            company_name=state.get("company_name", "the company"),
        )
        response = llm.invoke(prompt)
        tailored = response.content.strip()
        # Strip markdown fences if present (```latex ... ``` or ``` ... ```)
        tailored = re.sub(r"^```(?:latex)?\s*\n?", "", tailored)
        tailored = re.sub(r"\n?```\s*$", "", tailored)
        tailored = tailored.strip()
    except Exception as exc:
        logger.error("Node [tailor_resume] — error: %s", exc)
        return {
            "error": f"Resume tailoring failed: {exc}",
            "tailored_resume": "",
            "processing_time": (state.get("processing_time") or 0) + (time.time() - start),
        }

    elapsed = time.time() - start
    logger.info("Node [tailor_resume] — completed in %.2fs (%d chars)", elapsed, len(tailored))

    return {
        "tailored_resume": tailored,
        "processing_time": (state.get("processing_time") or 0) + elapsed,
        "error": None,
    }


# ---------------------------------------------------------------------------
# Node 5: log_to_sheets
# ---------------------------------------------------------------------------

def log_to_sheets(state: JobSearchState) -> Dict:
    """Log job application data to Google Sheets."""
    logger.info(
        "Node [log_to_sheets] — logging (company=%s, title=%s, score=%d)",
        state.get("company_name", ""),
        state.get("job_title", ""),
        state.get("match_score", 0),
    )

    try:
        from tools.sheets import SheetsManager
        sheets = SheetsManager()
        job_data = {
            "company": state.get("company_name", ""),
            "role": state.get("job_title", ""),
            "jd_url": state.get("jd_url", ""),
            "match_score": state.get("match_score", 0),
            "matched_skills": state.get("matched_skills", []),
            "missing_skills": state.get("missing_skills", []),
            "tailored_resume": state.get("tailored_resume", ""),
        }
        row_id = sheets.log_job(job_data)
        logger.info("Node [log_to_sheets] — logged to row %d", row_id)
        return {
            "logged_to_sheets": True,
            "sheet_row_id": row_id,
        }
    except Exception as exc:
        logger.warning("Node [log_to_sheets] — failed to log to sheets: %s", exc)
        return {
            "logged_to_sheets": False,
            "sheet_row_id": None,
        }


# ---------------------------------------------------------------------------
# Node 7: handle_error
# ---------------------------------------------------------------------------

def handle_error(state: JobSearchState) -> Dict:
    """Log the current error and pass state through."""
    error_msg = state.get("error", "Unknown error")
    logger.error("Node [handle_error] — pipeline error: %s", error_msg)

    return {
        "error": error_msg,
        "logged_to_sheets": False,
    }
