# Job Search Automation

Automated pipeline that scrapes LinkedIn job postings, analyzes and scores them against your resume, tailors your resume for qualifying jobs, and tracks everything in Google Sheets.

Runs twice daily on autopilot via macOS LaunchAgents.

> **Getting started:** Clone this repo, open it in [Claude Code](https://claude.ai/code), [Antigravity](https://antigravity.ai), or any AI coding CLI, and tell it to set things up for you. It will read this README and the `CLAUDE.md` file and walk you through everything — API keys, resume, prompts, scheduling. You can also just follow the manual setup below.

## What You'll Need

- **Your own API keys** — this project does not include any API keys. You'll need:
  - An [OpenAI API key](https://platform.openai.com/api-keys) for job analysis and scoring
  - An [Anthropic API key](https://console.anthropic.com/) for resume tailoring (optional — see [Lightweight Mode](#lightweight-mode--scraping--scoring-only) to skip this)
  - [Google Cloud service account credentials](https://console.cloud.google.com/) for logging to Google Sheets
- **Your resume** as a text file (LaTeX recommended)
- **Python 3.10+** and **Node.js 18+** (for the web UI)

## How It Works

```
LinkedIn Search
     |
     v
Scrape & Filter Jobs ──> Score Resume (OpenAI, real-time)
                              |
                    ┌─────────┴──────────┐
                    |                    |
              Score < 60           Score >= 60
              Log to Sheets        Submit to Anthropic Batch API
                                         |
                                         v
                                   Tailor Resume (Claude, 50% cheaper)
                                         |
                                         v
                                   Log to Sheets
```

**Cost optimization:**
- Scoring uses OpenAI (cheap, real-time)
- Resume tailoring uses Anthropic Batch API (50% discount) with 1-hour prompt caching (90% discount on cache hits)
- Typical batch of 15-20 jobs costs ~$0.50

## Setup

### 1. Python Dependencies

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Environment Variables

```bash
cp .env.example .env
```

Edit `.env` and fill in:

- **`OPENAI_API_KEY`** - Get from [OpenAI Platform](https://platform.openai.com/api-keys)
- **`ANTHROPIC_API_KEY`** - Get from [Anthropic Console](https://console.anthropic.com/)
- **`GOOGLE_SHEET_ID`** - The ID from your Google Sheets URL (`https://docs.google.com/spreadsheets/d/SHEET_ID/edit`)
- **`MODEL_PROVIDER`** - `openai` (default) or `anthropic`
- **`MODEL_NAME`** - Model for analysis/scoring (default: `gpt-5-mini`)
- **`WRITING_MODEL_PROVIDER`** / **`WRITING_MODEL_NAME`** - Model for resume tailoring (default: `anthropic` / `claude-sonnet-4-6`)
- **`MIN_SCORE_THRESHOLD`** - Jobs below this score skip tailoring (default: `60`)

### 3. Google Sheets Credentials

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a project and enable the **Google Sheets API** and **Google Drive API**
3. Create a Service Account and download the JSON key
4. Save it as `credentials.json` in the project root
5. Share your Google Sheet with the service account email address

### 4. Resume

Paste your resume into `data/base_resume.txt`. We recommend using LaTeX (.tex) format — the LLM reads it natively and returns tailored output in the same format, ready to compile into a PDF.

### 5. Frontend

```bash
cd frontend
npm install
```

## Usage

### Automated (Recommended)

Set up macOS LaunchAgents to run the pipeline automatically:

```bash
# 1. Edit run_collect.sh and run_check_batches.sh — set PROJECT_DIR and PYTHON path
# 2. Edit the plist templates in launchd/ — replace USERNAME and paths
# 3. Copy to ~/Library/LaunchAgents/ and load:
cp launchd/*.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.USERNAME.jobcollect.morning.plist
launchctl load ~/Library/LaunchAgents/com.USERNAME.jobcollect.evening.plist
launchctl load ~/Library/LaunchAgents/com.USERNAME.jobcollect.batchcheck.plist
```

This sets up:
- **8:00 AM** — Scrape LinkedIn, score jobs, submit qualifying ones for batch tailoring
- **6:00 PM** — Same as above
- **Every 30 min** — Check if batch results are ready, collect and log to Sheets

> **Note:** LaunchAgents only run while your laptop is awake. If the laptop is asleep at the scheduled time, the job will run when it wakes.

> **Troubleshooting:** If the batch checker fails with exit code 78, do NOT include `StandardOutPath`/`StandardErrorPath` in the plist — let the script handle its own logging. This is a macOS TCC permission issue.

### CLI

```bash
# Process a single job URL
python cli.py --url "https://www.linkedin.com/jobs/view/12345"

# Scrape, score, and batch — same as the automated run
python cli.py --collect --time-filter r43200

# Check pending batch results
python cli.py --check-batches

# Retry jobs that failed in a previous run
python cli.py --retry-new

# List all tracked jobs
python cli.py --list-jobs

# Update job status
python cli.py --update-status --row 5 --status "Phone Screen"
```

### Web UI

```bash
# Terminal 1 — backend
uvicorn backend.main:app --reload --port 8000

# Terminal 2 — frontend
cd frontend && npm run dev
```

Open http://localhost:3000

**Tabs:**
- **New Application** — Process a single job URL with live results
- **Job Tracker** — View and manage all tracked jobs from Google Sheets
- **Pipeline Status** — Real-time dashboard showing scraping, scoring, batch submission, and results

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/process-job` | Run full pipeline for a job URL |
| GET | `/api/jobs` | List all tracked jobs (filterable by status/company) |
| GET | `/api/jobs/{row_id}` | Get single job details |
| PATCH | `/api/jobs/{row_id}/status` | Update job status |
| GET | `/api/pipeline/runs` | List recent pipeline runs |
| GET | `/api/pipeline/runs/{run_id}` | Get details for a single run |
| GET | `/api/pipeline/stats` | Pipeline dashboard stats |
| GET | `/api/health` | Health check |

## Project Structure

```
├── cli.py                  # CLI entry point
├── backend/
│   ├── main.py             # FastAPI app
│   ├── models.py           # Pydantic models
│   └── prompts.py          # LLM prompts
├── graph/
│   ├── nodes.py            # LangGraph node functions
│   ├── edges.py            # Conditional routing
│   ├── pipeline.py         # Graph builder
│   └── state.py            # State schema
├── tools/
│   ├── scraper.py          # JD scraper (BeautifulSoup)
│   ├── linkedin_scraper.py # LinkedIn search + scraping
│   ├── job_db.py           # SQLite job tracking + pipeline runs
│   ├── batch_api.py        # Anthropic Batch API client
│   ├── sheets.py           # Google Sheets integration
│   └── resume_parser.py    # Resume loader
├── frontend/               # React + Vite UI
├── data/
│   ├── base_resume.txt     # Your resume (not committed)
│   └── jobs.db             # SQLite database (not committed)
├── launchd/                # LaunchAgent plist templates
├── run_collect.sh          # Collect script for launchd
└── run_check_batches.sh    # Batch check script for launchd
```

## Customization

This project is meant to be forked and made your own. You don't have to use everything — pick what works for you:

| Feature | Required? | What you need |
|---------|-----------|---------------|
| Job scraping + scoring | Core | OpenAI API key |
| Resume tailoring | Optional | Anthropic API key |
| Google Sheets tracking | Optional | Google Cloud service account |
| Web dashboard | Optional | Node.js |
| Automated scheduling | Optional | macOS (LaunchAgents) |

The easiest way to customize is to open the project in an AI coding assistant like [Claude Code](https://claude.ai/code), [Antigravity](https://antigravity.ai), or any CLI-based coding tool — describe what you want changed in plain English and let it handle the code changes for you.

### Job Search Keywords

Edit `tools/linkedin_scraper.py` to change what jobs are scraped. At the top of the file you'll find:

```python
ROLES = [
    "Software Engineer",
    "Backend Engineer",
    "Backend Developer",
    "Software Developer",
    "Full Stack Engineer",
    "Data Engineer",
]

ENTRY_MODIFIERS = ["entry level", "new grad", "junior"]
```

Change `ROLES` to the job titles you're targeting and `ENTRY_MODIFIERS` to your experience level. The scraper searches LinkedIn for every combination of role + modifier (e.g., "entry level Software Engineer", "junior Data Engineer").

You can also change the location (default: `"United States"`) and time filter (default: `r86400` = last 24 hours) in the same file.

### Prompts

The prompts in `backend/prompts.py` are written for my resume and job search — you should change them to fit yours. Edit:
- **`ANALYZE_JD_PROMPT`** — How job descriptions are parsed
- **`SCORE_RESUME_PROMPT`** — How your resume is scored against a JD
- **`TAILOR_RESUME_PROMPT`** — How your resume is tailored for a specific role

These are the core of how the system evaluates and tailors. Tweak the scoring criteria, what skills matter, how the resume gets rewritten — whatever fits your goals.

### Scoring Threshold

Set `MIN_SCORE_THRESHOLD` in `.env`. Jobs scoring below this are logged to Sheets but skip the (more expensive) resume tailoring step.

### Models

You're free to use whatever LLMs you want. The system supports OpenAI and Anthropic out of the box, but you can add any provider supported by LangChain (Gemini, Mistral, Groq, local models via Ollama, etc.) — just add the LangChain integration to `requirements.txt` and update `_make_llm()` in `graph/nodes.py`.

To swap models, change these in `.env`:
- `MODEL_PROVIDER` / `MODEL_NAME` — for JD analysis and resume scoring
- `WRITING_MODEL_PROVIDER` / `WRITING_MODEL_NAME` — for resume tailoring

> **Note:** The batch tailoring step (`tools/batch_api.py`) currently uses the Anthropic Batch API directly. If you switch the tailoring model to a non-Anthropic provider, you'll need to modify `batch_api.py` or switch to real-time tailoring instead of batch.

### Lightweight Mode — Scraping + Scoring Only

You don't have to use the full pipeline. If you just want to find relevant jobs early and apply on your own, set `MIN_SCORE_THRESHOLD` to a very high value (like `999`) — the system will scrape, analyze, and score jobs but skip all resume tailoring. No Anthropic API needed, just OpenAI for scoring.

This is useful if you prefer to tailor your resume manually or just want a daily feed of scored job matches in your Google Sheet.

Alternatively, if you don't want to run your own scraper at all, you can use [Apify](https://apify.com) through [Claude.ai's connectors](https://claude.ai) to scrape LinkedIn jobs directly into a format you can work with.

### Costs

Here's what my setup costs with ~20-30 jobs per run, twice daily:

| Step | Model | Cost |
|------|-------|------|
| JD Analysis + Scoring | OpenAI `gpt-5-mini` | ~$0.01-0.02 per job |
| Resume Tailoring | Anthropic `claude-sonnet-4-6` via Batch API | ~$0.02-0.03 per job |

**Cost optimizations built in:**
- **Anthropic Batch API** — 50% discount on token costs vs real-time API calls
- **1-hour prompt caching** — System prompt + base resume are cached across batch requests. Cache hits cost 90% less. First request in a batch pays full price, the rest hit cache.
- **Scoring threshold** — Jobs below the threshold skip the expensive tailoring step entirely

**Real-world example:** A batch of 22 jobs cost ~$0.48 total (~$0.02/job). Without batch + caching optimizations, the same batch would have cost ~$1.65 (71% savings).

At 2 runs/day with ~15 qualifying jobs each, expect roughly **$1-2/day** or **$30-60/month**.
