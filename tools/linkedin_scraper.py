"""LinkedIn job scraper using the public guest API (no auth required)."""

import logging
import random
import re
import time
from typing import Dict, List, Optional
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

_USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.3 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:124.0) Gecko/20100101 Firefox/124.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36 Edg/122.0.0.0",
]


def _get_headers() -> Dict[str, str]:
    return {
        "User-Agent": random.choice(_USER_AGENTS),
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }

# Search configuration
ROLES = [
    "Software Engineer",
    "Backend Engineer",
    "Backend Developer",
    "Software Developer",
    "Full Stack Engineer",
    "Data Engineer",
]

ENTRY_MODIFIERS = ["entry level", "new grad", "junior"]

# LinkedIn time filter: r3600 = last hour, r86400 = last 24h
DEFAULT_TIME_FILTER = "r86400"


def _generate_search_combos(
    roles: Optional[List[str]] = None,
    modifiers: Optional[List[str]] = None,
    location: str = "United States",
    time_filter: str = DEFAULT_TIME_FILTER,
) -> List[Dict[str, str]]:
    """Generate search query combinations (role x modifier)."""
    roles = roles or ROLES
    modifiers = modifiers or ENTRY_MODIFIERS
    combos = []
    for role in roles:
        for modifier in modifiers:
            combos.append({
                "keywords": f"{modifier} {role}",
                "location": location,
                "f_TPR": time_filter,
                "start": "0",
            })
    return combos


def search_linkedin_jobs(
    roles: Optional[List[str]] = None,
    modifiers: Optional[List[str]] = None,
    location: str = "United States",
    time_filter: str = DEFAULT_TIME_FILTER,
    delay: float = 5.0,
) -> List[Dict]:
    """Search LinkedIn guest API and return parsed job cards.

    Returns list of dicts with: job_id, url, title, company, job_location,
    fetched_date, fetched_time, source, keywords.
    """
    combos = _generate_search_combos(roles, modifiers, location, time_filter)
    logger.info("Generated %d search combinations", len(combos))

    all_html = []
    for i, combo in enumerate(combos):
        logger.info("Search %d/%d: %s", i + 1, len(combos), combo["keywords"])
        try:
            resp = requests.get(
                "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search",
                params={
                    "keywords": combo["keywords"],
                    "location": combo["location"],
                    "f_TPR": combo["f_TPR"],
                    "start": combo["start"],
                },
                headers=_get_headers(),
                timeout=15,
            )
            if resp.status_code == 200:
                all_html.append((resp.text, combo["keywords"]))
            else:
                logger.warning("HTTP %d for query: %s", resp.status_code, combo["keywords"])
        except requests.RequestException as exc:
            logger.error("Request failed for %s: %s", combo["keywords"], exc)

        if i < len(combos) - 1:
            time.sleep(delay + random.uniform(0, 3))

    return _parse_job_cards(all_html)


def _parse_job_cards(html_results: List[tuple]) -> List[Dict]:
    """Parse LinkedIn HTML search results into structured job cards."""
    seen_ids = set()
    jobs = []
    now = datetime.now(ZoneInfo("America/Chicago"))

    for html, keywords in html_results:
        # Split on the entity URN to get individual cards
        chunks = html.split('data-entity-urn="urn:li:jobPosting:')

        for chunk in chunks[1:]:  # skip first chunk (before first card)
            # Extract job_id
            job_id_match = re.match(r'(\d+)"', chunk)
            if not job_id_match:
                continue
            job_id = job_id_match.group(1)

            if job_id in seen_ids:
                continue
            seen_ids.add(job_id)

            soup = BeautifulSoup(chunk, "html.parser")

            # Title
            title_el = soup.select_one("h3.base-search-card__title")
            title = title_el.get_text(strip=True) if title_el else ""

            # Company
            company_el = soup.select_one("h4.base-search-card__subtitle")
            company = company_el.get_text(strip=True) if company_el else ""

            # Location
            location_el = soup.select_one("span.job-search-card__location")
            job_location = location_el.get_text(strip=True) if location_el else ""

            # URL - extract from href, strip query params
            link_el = soup.select_one("a[href*='linkedin.com/jobs']")
            if link_el and link_el.get("href"):
                url = link_el["href"].split("?")[0]
            else:
                url = f"https://www.linkedin.com/jobs/view/{job_id}"

            jobs.append({
                "job_id": job_id,
                "url": url,
                "title": title,
                "company": company,
                "job_location": job_location,
                "fetched_date": now.strftime("%Y-%m-%d"),
                "fetched_time": now.strftime("%H:%M:%S"),
                "source": "linkedin",
                "keywords": keywords,
            })

    logger.info("Parsed %d unique jobs from %d search results", len(jobs), len(html_results))
    return jobs


def fetch_job_description(job_id: str, delay: float = 0, job_url: str = "") -> Dict:
    """Fetch the full job description using the regular page scraper.

    Uses the actual LinkedIn job page URL (same as the frontend) instead of the
    guest API endpoint which gets aggressively authwalled.

    Returns dict with: jd_text, jd_len, bad_page.
    """
    if delay > 0:
        actual_delay = delay + random.uniform(0, 3)
        time.sleep(actual_delay)

    from tools.scraper import scrape_jd

    url = job_url or f"https://www.linkedin.com/jobs/view/{job_id}"
    result = scrape_jd(url)

    if result.get("error"):
        logger.warning("Scraper error for job %s: %s", job_id, result["error"])
        return {"jd_text": "", "jd_len": 0, "bad_page": True}

    jd_text = (result.get("raw_text") or "")[:8000]

    # Detect bad pages (authwall, rate limit)
    bad_markers = ["too many requests", "authwall", "sign in", "join linkedin"]
    bad_page = any(marker in jd_text.lower() for marker in bad_markers)

    if bad_page:
        logger.warning("Bad page detected for job %s", job_id)

    return {
        "jd_text": jd_text,
        "jd_len": len(jd_text),
        "bad_page": bad_page,
    }


# ---------------------------------------------------------------------------
# Filters (ported from n8n workflow)
# ---------------------------------------------------------------------------

_TITLE_INCLUDE = [
    "software engineer", "software developer", "backend engineer",
    "backend developer", "full stack", "full-stack", "fullstack",
    "data engineer", "platform engineer", "api engineer",
]

_TITLE_EXCLUDE = [
    "senior", "sr.", "sr ", "staff", "principal", "lead", "architect",
    "manager", "director", "vp", "ii", "iii", "level 2", "level 3",
    "level 4", "level 5", "level 6", "c#", "java",
    "qa", "quality assurance", "test engineer", "tester", "sdet",
    "automation engineer", "mechanical", "electrical", "civil",
    "nurse", "physician", "technician",
]

_JD_HARD_EXCLUDES = [
    "no sponsorship", "will not sponsor", "does not sponsor",
    "cannot sponsor", "unable to sponsor", "not able to sponsor",
    "u.s. citizen", "us citizen", "security clearance",
    "ts/sci", "top secret", "polygraph",
]

_HIGH_EXPERIENCE = ["7+ years", "8+ years", "9+ years", "10+ years",
                    "12+ years", "15+ years"]


def filter_by_title(job: Dict) -> bool:
    """Return True if the job title passes include/exclude filters."""
    title = job.get("title", "").lower()
    company = job.get("company", "").lower()
    combined = title + " " + company

    has_include = any(kw in title for kw in _TITLE_INCLUDE)
    has_exclude = any(kw in combined for kw in _TITLE_EXCLUDE)

    return has_include and not has_exclude


def pre_gpt_filter(jd_text: str, title: str = "") -> tuple:
    """Quick hard-exclude filter before LLM scoring.

    Returns (passes: bool, reasons: list[str]).
    """
    reasons = []
    text_lower = jd_text.lower()
    title_lower = title.lower()

    for pattern in _JD_HARD_EXCLUDES:
        if pattern in text_lower:
            reasons.append(f"jd_exclude: {pattern}")

    for pattern in _HIGH_EXPERIENCE:
        if pattern in text_lower:
            reasons.append(f"high_exp: {pattern}")

    title_excludes = ["staff", "principal", "lead", "sr.", "sr ",
                      "senior", "architect", "manager", "director", "vp"]
    for pattern in title_excludes:
        if pattern in title_lower:
            reasons.append(f"title_exclude: {pattern}")

    if len(jd_text) < 500:
        reasons.append("jd_too_short")

    return (len(reasons) == 0, reasons)
