import logging
import random
from typing import Dict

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
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

_SELECTORS = [
    ".job-description",
    "#job-details",
    "[data-job-description]",
    ".jobsearch-JobComponent-description",
    ".description__text",
    ".show-more-less-html__markup",
    "main",
    "article",
]

_STRIP_TAGS = ["nav", "footer", "header", "script", "style", "noscript", "iframe", "aside"]


def _extract_text(soup: BeautifulSoup) -> str:
    """Try multiple selectors to find job-relevant text, fall back to body."""
    for selector in _SELECTORS:
        element = soup.select_one(selector)
        if element and element.get_text(strip=True):
            return element.get_text(separator="\n", strip=True)

    body = soup.find("body")
    if body:
        return body.get_text(separator="\n", strip=True)

    return soup.get_text(separator="\n", strip=True)


def _guess_title(soup: BeautifulSoup) -> str:
    """Best-effort extraction of job title from page."""
    for selector in ["h1.job-title", "h1.topcard__title", "h1"]:
        el = soup.select_one(selector)
        if el and el.get_text(strip=True):
            return el.get_text(strip=True)
    title_tag = soup.find("title")
    if title_tag:
        return title_tag.get_text(strip=True).split("|")[0].split("-")[0].strip()
    return ""


def _guess_company(soup: BeautifulSoup) -> str:
    """Best-effort extraction of company name from page."""
    for selector in [
        ".company-name",
        ".topcard__org-name-link",
        "[data-company-name]",
        ".jobsearch-InlineCompanyRating a",
    ]:
        el = soup.select_one(selector)
        if el and el.get_text(strip=True):
            return el.get_text(strip=True)
    return ""


def scrape_jd(url: str) -> Dict[str, str]:
    """Scrape a job description from the given URL.

    Returns a dict with keys: raw_text, company_name, job_title, url.
    On failure returns an error key with the reason and empty raw_text.
    """
    logger.info("Scraping JD from %s", url)

    if not url or not url.startswith(("http://", "https://")):
        logger.error("Invalid URL provided: %s", url)
        return {"error": f"Invalid URL: {url}", "raw_text": "", "company_name": "", "job_title": "", "url": url}

    try:
        response = requests.get(url, headers=_get_headers(), timeout=15, allow_redirects=True)
    except requests.exceptions.Timeout:
        logger.error("Request timed out for %s", url)
        return {"error": "Request timed out after 10s", "raw_text": "", "company_name": "", "job_title": "", "url": url}
    except requests.exceptions.ConnectionError as exc:
        logger.error("Connection error for %s: %s", url, exc)
        return {"error": f"Connection error: {exc}", "raw_text": "", "company_name": "", "job_title": "", "url": url}
    except requests.exceptions.RequestException as exc:
        logger.error("Request failed for %s: %s", url, exc)
        return {"error": f"Request failed: {exc}", "raw_text": "", "company_name": "", "job_title": "", "url": url}

    if response.status_code == 403:
        logger.error("403 Forbidden for %s", url)
        return {"error": "403 Forbidden - site blocked scraping", "raw_text": "", "company_name": "", "job_title": "", "url": url}

    if response.status_code == 429:
        logger.error("429 Too Many Requests for %s", url)
        return {"error": "429 Too Many Requests - rate limited", "raw_text": "", "company_name": "", "job_title": "", "url": url}

    if response.status_code != 200:
        logger.error("HTTP %d for %s", response.status_code, url)
        return {
            "error": f"HTTP {response.status_code}",
            "raw_text": "",
            "company_name": "",
            "job_title": "",
            "url": url,
        }

    soup = BeautifulSoup(response.text, "html.parser")

    # Strip non-content tags
    for tag_name in _STRIP_TAGS:
        for tag in soup.find_all(tag_name):
            tag.decompose()

    raw_text = _extract_text(soup)
    company_name = _guess_company(soup)
    job_title = _guess_title(soup)

    if not raw_text.strip():
        logger.warning("Scraped page had no meaningful text: %s", url)
        return {"error": "No text content found on page", "raw_text": "", "company_name": "", "job_title": "", "url": url}

    logger.info(
        "Scraped %d chars from %s (company=%s, title=%s)",
        len(raw_text),
        url,
        company_name or "unknown",
        job_title or "unknown",
    )

    return {
        "raw_text": raw_text,
        "company_name": company_name,
        "job_title": job_title,
        "url": url,
    }
