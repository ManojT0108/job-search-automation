"""Anthropic Batch API client with prompt caching for resume tailoring."""

import json
import logging
import os
import re
from typing import Dict, List, Optional

import anthropic
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from anthropic.types.messages.batch_create_params import Request

from backend.prompts import TAILOR_RESUME_PROMPT

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Prompt splitting — separate static prefix from variable suffix
# ---------------------------------------------------------------------------

# Static instructions (everything before the variable placeholders)
TAILOR_SYSTEM_PROMPT = """You are a professional resume writer. You will receive a base resume in the system context \
and job-specific details in the user message. Rewrite the resume following the rules below.

POSITIONING:
- This resume should clearly read as a resume for the target role, not a generic software engineer resume
- Lead with the most relevant experience for this specific role type
- Reorder bullets so the most relevant work for this role comes first within each position

WORDING:
- Do NOT copy-paste phrases from the JD verbatim — rephrase naturally in your own words
- Use industry-standard terminology so it reads like real experience, not keyword-optimized
- Translate the candidate's existing work into the JD's domain language (e.g. if they built data pipelines in Python, describe it as "ETL pipeline development" if the JD uses that term)

TOOL/TECHNOLOGY SUBSTITUTION:
- If the JD mentions a tool and the candidate used something equivalent, swap in the JD's tool naturally into the bullet point (e.g. Postgres -> Snowflake, cron -> Airflow, pandas transforms -> dbt models)
- Only substitute within the same category — don't swap unrelated tools
- Weave these into existing bullets so they read naturally, not as a list of buzzwords
- This is critical: the bullet must still describe real work, just with the JD-relevant tool name

SKILLS SECTION:
- Include tools from the JD that appear in any experience or project bullet (including substituted ones)
- Also include the candidate's original tools that are still relevant
- Remove anything that has zero connection to the resume content

BULLET LENGTH:
- Each bullet point should be 1.5-2.5 lines when rendered (roughly 20-35 words). Not shorter, not longer.
- One main accomplishment per bullet, but you can include a supporting detail or result.
- Do NOT chain two completely separate ideas with semicolons — but a cause-and-result pair is fine.
- Ban filler/meta phrases like "demonstrating X within Y", "enabling cross-functional teams to access". Just state what you built and the result.

METRICS:
- When including metrics, add context: mention dataset sizes, baseline comparisons, or runtime improvements
- Example: instead of "improved throughput 3x", say "improved pipeline throughput from 2hr to 40min for 26M-record daily batch"

PAGE FIT (CRITICAL):
- The resume MUST fit on ONE page. This means:
  - Experience section: 5 bullets for the main role, 2 for the internship
  - Projects: 3-4 bullets per project
  - Skills: 2-3 lines, organized by category, only list actual tools and languages
- If it might spill to page 2, tighten bullet wording rather than removing bullets
- Projects should complement experience, not duplicate it

GENERAL:
- Only rephrase or reorder existing experience — do NOT fabricate anything
- Tool substitution (same category) is allowed, but do not invent entire experiences
- Keep the same overall structure and number of positions
- Return the rewritten resume as valid LaTeX using EXACTLY this template structure, no explanations before or after

OUTPUT FORMAT (LaTeX — use these exact commands):
- \\resumeSubheading{{Title}}{{Dates}}{{Company}}{{Location}} for experience entries
- \\resumeItem{{bullet text}} for bullet points
- \\resumeProjectHeading{{\\textbf{{Project Name}} $|$ \\emph{{tech stack}}}}{{Year}} for projects
- \\resumeItemListStart / \\resumeItemListEnd to wrap bullets
- \\resumeSubHeadingListStart / \\resumeSubHeadingListEnd to wrap sections
- Skills section uses \\begin{{itemize}} with \\textbf{{Category}}{{: tools list}}
- Keep the full document structure including \\documentclass, preamble, \\begin{{document}} through \\end{{document}}
- Keep the header (name, contact info) and education section EXACTLY as-is — do not modify them
- Escape special LaTeX characters: use \\% for %, \\& for &, \\$ for $

SELF-CHECK (verify before returning):
- Does this resume clearly read as a targeted resume for this role, not a generic SWE resume?
- Are there any JD phrases copied word-for-word? If so, rephrase them
- Does every skill in the skills section appear in at least one bullet?
- Do metrics have context (dataset size, before/after, runtime)?
- Is every bullet 1.5-2.5 lines? Too short looks empty, too long looks like a wall of text
- Are there any filler phrases like "demonstrating", "enabling teams to"? Remove them
- Count total bullets: 5 + 2 experience, 3-4 + 3-4 projects
- Skills section: 2-3 lines, tools only, no buzzwords like "Scalable Data Architecture"
- Would this fit on one page with the original LaTeX template margins? Tighten wording if needed"""


def _get_client() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))


def _get_model() -> str:
    return os.getenv("WRITING_MODEL_NAME", "claude-sonnet-4-6")


def submit_batch(
    jobs: List[Dict],
    base_resume: str,
) -> str:
    """Submit a batch of resume tailoring requests to Anthropic.

    Args:
        jobs: List of dicts with keys: job_id, job_title, company_name, jd_parsed, gap_analysis
        base_resume: The base resume text (same for all jobs)

    Returns:
        The batch ID string.
    """
    client = _get_client()
    model = _get_model()
    requests = []

    for job in jobs:
        jd_parsed_str = json.dumps(job.get("jd_parsed", {}), indent=2)
        gap_str = json.dumps(job.get("gap_analysis", []), indent=2)
        job_title = job.get("job_title", "the role")
        company_name = job.get("company_name", "the company")

        requests.append(
            Request(
                custom_id=f"tailor_{job['job_id']}",
                params=MessageCreateParamsNonStreaming(
                    model=model,
                    max_tokens=4096,
                    system=[
                        {
                            "type": "text",
                            "text": TAILOR_SYSTEM_PROMPT,
                        },
                        {
                            "type": "text",
                            "text": f"Base Resume:\n{base_resume}",
                            "cache_control": {"type": "ephemeral", "ttl": "1h"},
                        },
                    ],
                    messages=[
                        {
                            "role": "user",
                            "content": (
                                f"Tailor the resume for a **{job_title}** role at **{company_name}**.\n\n"
                                f"Job Description Keywords and Requirements:\n{jd_parsed_str}\n\n"
                                f"Match Score Gaps to Address:\n{gap_str}"
                            ),
                        }
                    ],
                ),
            )
        )

    logger.info("Submitting batch with %d requests (%d jobs)", len(requests), len(jobs))
    batch = client.messages.batches.create(requests=requests)
    logger.info("Batch created: %s (status=%s)", batch.id, batch.processing_status)
    return batch.id


def check_batch_status(batch_id: str) -> Dict:
    """Check the status of a batch.

    Returns:
        Dict with keys: status, succeeded, errored, expired, processing
    """
    client = _get_client()
    batch = client.messages.batches.retrieve(batch_id)
    return {
        "status": batch.processing_status,
        "succeeded": batch.request_counts.succeeded,
        "errored": batch.request_counts.errored,
        "expired": batch.request_counts.expired,
        "processing": batch.request_counts.processing,
    }


def retrieve_batch_results(batch_id: str) -> Dict[str, Dict]:
    """Retrieve results from a completed batch.

    Returns:
        Dict mapping job_id -> {tailored_resume, error}
    """
    client = _get_client()
    results: Dict[str, Dict] = {}

    for result in client.messages.batches.results(batch_id):
        custom_id = result.custom_id
        # Parse "tailor_{job_id}"
        parts = custom_id.split("_", 1)
        if len(parts) != 2:
            logger.warning("Unexpected custom_id format: %s", custom_id)
            continue

        job_id = parts[1]

        if result.result.type == "succeeded":
            text = result.result.message.content[0].text.strip()
            # Strip markdown fences
            text = re.sub(r"^```(?:latex|markdown)?\s*\n?", "", text)
            text = re.sub(r"\n?```\s*$", "", text)
            text = text.strip()

            usage = result.result.message.usage
            cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0
            cache_write = getattr(usage, "cache_creation_input_tokens", 0) or 0
            logger.info(
                "Result %s: input=%d, output=%d, cache_read=%d, cache_write=%d",
                custom_id,
                usage.input_tokens,
                usage.output_tokens,
                cache_read,
                cache_write,
            )

            results[job_id] = {"tailored_resume": text, "error": None}
        else:
            error_msg = f"Batch request {result.result.type}"
            if result.result.type == "errored":
                error_msg = getattr(result.result.error, "message", str(result.result.error))
            logger.error("Result %s: %s", custom_id, error_msg)
            results[job_id] = {"tailored_resume": "", "error": error_msg}

    return results
