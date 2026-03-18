# Job Search Automation

## Architecture

Split pipeline with two stages:
1. **Real-time scoring** (cheap) — OpenAI scores each job against your resume as they're scraped
2. **Batch tailoring** (expensive) — Qualifying jobs are submitted to Anthropic Batch API (50% discount) with 1-hour prompt caching for resume tailoring

## Key Files

- `cli.py` — Main entry point. `--collect` scrapes/scores/batches, `--check-batches` polls for results, `--retry-new` retries failed jobs
- `backend/prompts.py` — All LLM prompts (analyze JD, score resume, tailor resume). Users should customize these for their own job search
- `backend/main.py` — FastAPI app with REST endpoints
- `backend/models.py` — Pydantic models
- `graph/nodes.py` — LangGraph node functions (scrape, analyze, score, tailor)
- `graph/pipeline.py` — LangGraph graph builder
- `tools/batch_api.py` — Anthropic Batch API client with prompt caching
- `tools/job_db.py` — SQLite for job tracking, pipeline runs, pending batches
- `tools/linkedin_scraper.py` — LinkedIn job search and scraping
- `tools/sheets.py` — Google Sheets integration
- `tools/scraper.py` — Generic URL scraper (BeautifulSoup)
- `frontend/src/components/PipelineStatus.jsx` — Pipeline dashboard
- `data/base_resume.txt` — User's resume (not committed, user provides their own)

## Data Flow

```
cli.py --collect
  → linkedin_scraper: search LinkedIn, filter by time
  → job_db: dedup against seen_jobs table
  → scraper: fetch full JD text
  → nodes.py (get_llm): analyze JD + score resume via OpenAI
  → jobs scoring >= threshold → batch_api: submit to Anthropic Batch API
  → job_db: save pending batch

cli.py --check-batches
  → job_db: get pending batches
  → batch_api: poll Anthropic for results
  → sheets.py: log completed jobs to Google Sheets
  → job_db: mark batch complete
```

## Config

- `.env` — API keys, model settings, scoring threshold (see `.env.example`)
- `credentials.json` — Google service account for Sheets API (not committed)
- Scoring model: `MODEL_PROVIDER` + `MODEL_NAME` (default: openai / gpt-5-mini)
- Tailoring model: `WRITING_MODEL_PROVIDER` + `WRITING_MODEL_NAME` (default: anthropic / claude-sonnet-4-6)

## Scheduling (macOS)

Three LaunchAgents in `launchd/`:
- Morning collect (8 AM)
- Evening collect (6 PM)
- Batch result checker (every 30 min)

The batch checker plist must NOT have StandardOutPath/StandardErrorPath — the script handles its own logging to avoid macOS TCC permission issues (exit code 78).

## Common Operations

- Add/change prompts: edit `backend/prompts.py`
- Change scoring threshold: `MIN_SCORE_THRESHOLD` in `.env`
- Change models: `MODEL_PROVIDER`/`MODEL_NAME` and `WRITING_MODEL_PROVIDER`/`WRITING_MODEL_NAME` in `.env`
- LLM calls have 120s timeout with 3 retries (see `_llm_invoke_with_retry` in `cli.py`)
- All LLM providers configured in `graph/nodes.py` `_make_llm()`
