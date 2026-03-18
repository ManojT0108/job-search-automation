"""LLM prompt templates for the job search automation pipeline."""

ANALYZE_JD_PROMPT = """
You are a job description analyst. Extract the following from this job description in JSON format only, no markdown:
{{
  "required_skills": ["list of must-have technical skills"],
  "nice_to_have_skills": ["list of preferred skills"],
  "keywords": ["important keywords for ATS systems"],
  "seniority": "entry/mid/senior",
  "company_name": "company name",
  "job_title": "exact job title",
  "responsibilities": ["key responsibilities"]
}}

Job Description:
{jd_text}
"""

SCORE_RESUME_PROMPT = """
You are a resume scoring expert. Compare this resume against the job requirements and return JSON only, no markdown:
{{
  "match_score": <integer 0-100>,
  "matched_skills": ["skills in resume that match JD"],
  "missing_skills": ["required skills NOT in resume"],
  "gap_analysis": ["specific actionable gaps"],
  "recommendation": "brief 1-sentence recommendation"
}}

Resume:
{resume}

Job Requirements:
{jd_parsed}
"""

TAILOR_RESUME_PROMPT = """
You are a professional resume writer tailoring a resume for a **{job_title}** role at **{company_name}**.

Rewrite the resume below to better align with the job description. Follow these rules strictly:

POSITIONING:
- This resume should clearly read as a {job_title} resume, not a generic software engineer resume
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
- Return the rewritten resume as valid LaTeX using EXACTLY this template structure, no explanations before or after:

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
- Does this resume clearly read as a {job_title} resume, not a generic SWE resume?
- Are there any JD phrases copied word-for-word? If so, rephrase them
- Does every skill in the skills section appear in at least one bullet?
- Do metrics have context (dataset size, before/after, runtime)?
- Is every bullet 1.5-2.5 lines? Too short looks empty, too long looks like a wall of text
- Are there any filler phrases like "demonstrating", "enabling teams to"? Remove them
- Count total bullets: 5 + 2 experience, 3-4 + 3-4 projects
- Skills section: 2-3 lines, tools only, no buzzwords like "Scalable Data Architecture"
- Would this fit on one page with the original LaTeX template margins? Tighten wording if needed

Original Resume:
{resume}

Job Description Keywords and Requirements:
{jd_parsed}

Match Score Gaps to Address:
{gap_analysis}
"""
