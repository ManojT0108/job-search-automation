"""CLI entry point for the Job Search Automation System."""

import argparse
import json
import logging
import os
import sys

from dotenv import load_dotenv

load_dotenv()

import time as _time

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def _llm_invoke_with_retry(llm, prompt, retries=3, delay=5):
    """Invoke LLM with retry on failure (timeout, network errors, etc.)."""
    for attempt in range(1, retries + 1):
        try:
            return llm.invoke(prompt)
        except Exception as exc:
            if attempt == retries:
                raise
            print(f"  LLM call failed (attempt {attempt}/{retries}): {exc}")
            print(f"  Retrying in {delay}s...")
            _time.sleep(delay)


def main() -> None:
    parser = argparse.ArgumentParser(description="Job Search Automation CLI")
    parser.add_argument("--url", type=str, help="Job posting URL to process")
    parser.add_argument("--force-tailor", action="store_true",
                        help="Force tailoring even if score is below threshold")
    parser.add_argument("--list-jobs", action="store_true",
                        help="List all tracked job applications")
    parser.add_argument("--collect", action="store_true",
                        help="Auto-collect jobs from LinkedIn, filter, and process")
    parser.add_argument("--time-filter", type=str, default="r86400",
                        help="LinkedIn time filter (r3600=1h, r86400=24h, r604800=7d)")
    parser.add_argument("--dry-run", action="store_true",
                        help="With --collect, show filtered jobs without processing")
    parser.add_argument("--check-batches", action="store_true",
                        help="Check pending Anthropic batches and collect results")
    parser.add_argument("--update-status", action="store_true",
                        help="Update status of a job application")
    parser.add_argument("--retry-new", action="store_true",
                        help="Retry jobs stuck at 'new' status (from failed runs)")
    parser.add_argument("--row", type=int, help="Row ID for status update")
    parser.add_argument("--status", type=str, help="New status value")
    args = parser.parse_args()

    if args.check_batches:
        _check_batches()
    elif args.retry_new:
        _retry_new_jobs()
    elif args.collect:
        _collect_jobs(args.time_filter, args.dry_run)
    elif args.url:
        _process_job(args.url, args.force_tailor)
    elif args.list_jobs:
        _list_jobs()
    elif args.update_status:
        if not args.row or not args.status:
            parser.error("--update-status requires --row and --status")
        _update_status(args.row, args.status)
    else:
        parser.print_help()


def _process_job(url: str, force_tailor: bool = False) -> None:
    """Run the full pipeline for a job URL."""
    import os
    if force_tailor:
        os.environ["MIN_SCORE_THRESHOLD"] = "0"

    from graph.pipeline import run_pipeline

    logger.info("Processing job URL: %s", url)
    result = run_pipeline(url)

    if result.get("error"):
        logger.error("Pipeline error: %s", result["error"])
        sys.exit(1)

    print("\n" + "=" * 60)
    print(f"  Company:  {result.get('company_name', 'N/A')}")
    print(f"  Role:     {result.get('job_title', 'N/A')}")
    print(f"  Score:    {result.get('match_score', 0)}/100")
    print(f"  Time:     {result.get('processing_time', 0):.1f}s")
    print("=" * 60)

    matched = result.get("matched_skills", [])
    missing = result.get("missing_skills", [])
    if matched:
        print(f"\n  Matched Skills: {', '.join(matched)}")
    if missing:
        print(f"  Missing Skills: {', '.join(missing)}")

    gap = result.get("gap_analysis", [])
    if gap:
        print("\n  Gap Analysis:")
        for item in gap:
            print(f"    - {item}")

    if result.get("tailored_resume"):
        print("\n--- Tailored Resume ---")
        print(result["tailored_resume"])

    if result.get("logged_to_sheets"):
        print(f"\n  Logged to Google Sheets (row {result.get('sheet_row_id')})")
    else:
        print("\n  (Not logged to Google Sheets)")

    print()


def _list_jobs() -> None:
    """List all tracked jobs from Google Sheets."""
    try:
        from tools.sheets import SheetsManager
        sheets = SheetsManager()
        jobs = sheets.get_all_jobs()
    except Exception as exc:
        logger.error("Failed to connect to Google Sheets: %s", exc)
        sys.exit(1)

    if not jobs:
        print("No jobs tracked yet.")
        return

    print(f"\n{'#':<4} {'Company':<20} {'Role':<30} {'Score':<7} {'Status':<15} {'Date':<12}")
    print("-" * 88)
    for job in jobs:
        print(
            f"{job.get('#', ''):<4} "
            f"{job.get('Company', ''):<20} "
            f"{job.get('Role', ''):<30} "
            f"{job.get('Match Score', ''):<7} "
            f"{job.get('Status', ''):<15} "
            f"{job.get('Date Applied', ''):<12}"
        )
    print()


def _update_status(row_id: int, status: str) -> None:
    """Update the status of a job application."""
    try:
        from tools.sheets import SheetsManager
        sheets = SheetsManager()
        success = sheets.update_status(row_id, status)
    except Exception as exc:
        logger.error("Failed to update status: %s", exc)
        sys.exit(1)

    if success:
        print(f"Updated row {row_id} status to '{status}'")
    else:
        print(f"Failed to update row {row_id}")
        sys.exit(1)


def _collect_jobs(time_filter: str, dry_run: bool) -> None:
    """Search LinkedIn, filter, dedup, score in real-time, then batch tailor resumes."""
    from tools.linkedin_scraper import (
        search_linkedin_jobs,
        fetch_job_description,
        filter_by_title,
        pre_gpt_filter,
    )
    from tools.job_db import (
        mark_seen, update_status, stats, save_batch,
        create_pipeline_run, update_pipeline_phase, finish_pipeline_run,
    )
    from tools.resume_parser import load_resume
    from graph.nodes import get_llm, _parse_json_response
    from backend.prompts import ANALYZE_JD_PROMPT, SCORE_RESUME_PROMPT
    from tools.batch_api import submit_batch

    run_id = create_pipeline_run("collect")
    detail = {}

    try:
        logger.info("Searching LinkedIn (time_filter=%s)...", time_filter)
        update_pipeline_phase(run_id, "scraping", {"message": "Searching LinkedIn..."})
        jobs = search_linkedin_jobs(time_filter=time_filter)
        print(f"\nFound {len(jobs)} raw jobs from LinkedIn")

        # Title filter
        filtered = [j for j in jobs if filter_by_title(j)]
        print(f"After title filter: {len(filtered)} jobs")

        if dry_run:
            from tools.job_db import get_seen_ids
            seen = get_seen_ids()
            new_jobs = [j for j in filtered if j["job_id"] not in seen]
            detail = {"jobs_found": len(jobs), "after_filter": len(filtered), "new_jobs": len(new_jobs)}
            update_pipeline_phase(run_id, "completed", detail)
            finish_pipeline_run(run_id, "completed")
            print(f"New (not seen before): {len(new_jobs)} jobs")
            print(f"\n{'#':<4} {'Title':<40} {'Company':<25} {'Location':<20}")
            print("-" * 89)
            for i, job in enumerate(new_jobs, 1):
                print(f"{i:<4} {job['title'][:39]:<40} {job['company'][:24]:<25} {job['job_location'][:19]:<20}")
            print(f"\n{len(new_jobs)} new jobs would be processed. Use --collect without --dry-run to process them.")
            return

        # Dedup against SQLite
        new_jobs = mark_seen(filtered)
        print(f"New (not seen before): {len(new_jobs)} jobs")

        detail = {"jobs_found": len(jobs), "after_filter": len(filtered), "new_jobs": len(new_jobs)}
        update_pipeline_phase(run_id, "scraping", detail)

        if not new_jobs:
            db_stats = stats()
            finish_pipeline_run(run_id, "completed")
            print(f"No new jobs to process. DB total: {db_stats.get('total', 0)} seen jobs.")
            return

        # Load resume and LLM once for all scoring
        base_resume = load_resume()
        llm = get_llm()
        threshold = int(os.getenv("MIN_MATCH_SCORE", "60"))

        qualifying_jobs = []
        skipped = 0
        scored = 0

        for i, job in enumerate(new_jobs, 1):
            print(f"\n[{i}/{len(new_jobs)}] {job['title']} @ {job['company']}")

            detail.update({"scoring_progress": i, "scoring_total": len(new_jobs),
                           "scored": scored, "skipped": skipped, "qualifying": len(qualifying_jobs)})
            update_pipeline_phase(run_id, "scoring", detail)

            # Fetch full JD
            jd_result = fetch_job_description(job["job_id"], delay=5.0 if i > 1 else 0, job_url=job["url"])
            if jd_result["bad_page"] or jd_result["jd_len"] == 0:
                print(f"  Skipped: bad page or empty JD")
                update_status(job["job_id"], "skipped", "bad_page")
                skipped += 1
                continue

            # Pre-GPT filter
            passes, reasons = pre_gpt_filter(jd_result["jd_text"], job["title"])
            if not passes:
                print(f"  Skipped: {', '.join(reasons)}")
                update_status(job["job_id"], "skipped", "; ".join(reasons))
                skipped += 1
                continue

            # Analyze JD
            try:
                prompt = ANALYZE_JD_PROMPT.format(jd_text=jd_result["jd_text"])
                response = _llm_invoke_with_retry(llm, prompt)
                jd_parsed = _parse_json_response(response.content)
            except Exception as exc:
                print(f"  Error analyzing JD: {exc}")
                update_status(job["job_id"], "error", f"analyze: {exc}")
                continue

            company_name = job.get("company", "") or jd_parsed.get("company_name", "")
            job_title = job.get("title", "") or jd_parsed.get("job_title", "")

            # Score resume
            try:
                prompt = SCORE_RESUME_PROMPT.format(
                    resume=base_resume,
                    jd_parsed=json.dumps(jd_parsed, indent=2),
                )
                response = _llm_invoke_with_retry(llm, prompt)
                score_result = _parse_json_response(response.content)
            except Exception as exc:
                print(f"  Error scoring: {exc}")
                update_status(job["job_id"], "error", f"score: {exc}")
                continue

            score = int(score_result.get("match_score", 0))
            scored += 1
            print(f"  Score: {score}/100", end="")

            if score < threshold:
                print(f" -> below threshold ({threshold}), logging without tailoring")
                try:
                    from tools.sheets import SheetsManager
                    sheets = SheetsManager()
                    row_id = sheets.log_job({
                        "company": company_name,
                        "role": job_title,
                        "jd_url": job["url"],
                        "match_score": score,
                        "matched_skills": score_result.get("matched_skills", []),
                        "missing_skills": score_result.get("missing_skills", []),
                        "tailored_resume": "",
                    })
                    print(f" -> logged to sheets (row {row_id})")
                except Exception as exc:
                    print(f" -> sheets error: {exc}")
                update_status(job["job_id"], "processed", match_score=score)
                continue

            print(f" -> qualifies for tailoring (>= {threshold})")
            qualifying_jobs.append({
                "job_id": job["job_id"],
                "job_title": job_title,
                "company_name": company_name,
                "jd_url": job["url"],
                "jd_parsed": jd_parsed,
                "match_score": score,
                "matched_skills": score_result.get("matched_skills", []),
                "missing_skills": score_result.get("missing_skills", []),
                "gap_analysis": score_result.get("gap_analysis", []),
            })

        # Phase 2: Submit qualifying jobs as a batch for tailoring
        detail.update({"scored": scored, "skipped": skipped, "qualifying": len(qualifying_jobs)})

        if qualifying_jobs:
            print(f"\n--- Submitting batch: {len(qualifying_jobs)} jobs for resume tailoring ---")
            batch_submitted = False
            for attempt in range(1, 4):
                try:
                    batch_id = submit_batch(qualifying_jobs, base_resume)
                    save_batch(batch_id, qualifying_jobs)
                    detail["batch_id"] = batch_id
                    update_pipeline_phase(run_id, "batch_submitted", detail)
                    print(f"Batch submitted: {batch_id}")
                    print(f"Results will be collected by the batch checker (runs every 30 min)")
                    batch_submitted = True
                    break
                except Exception as exc:
                    logger.error("Batch submission failed (attempt %d/3): %s", attempt, exc)
                    print(f"Batch submission failed (attempt {attempt}/3): {exc}")
                    if attempt < 3:
                        print(f"Retrying in 10s...")
                        _time.sleep(10)
            if not batch_submitted:
                print("Batch submission failed after 3 attempts")
                for job in qualifying_jobs:
                    update_status(job["job_id"], "batch_failed", f"submit: {exc}", job["match_score"])
        else:
            print("\nNo jobs qualified for tailoring.")
            update_pipeline_phase(run_id, "completed", detail)

        finish_pipeline_run(run_id, "completed")
        db_stats = stats()
        print(f"\nDone: {scored} scored, {skipped} skipped, {len(qualifying_jobs)} batched out of {len(new_jobs)} new jobs")
        print(f"DB stats: {db_stats}")

    except Exception as exc:
        logger.error("Collect run failed: %s", exc)
        finish_pipeline_run(run_id, "failed", str(exc))
        raise


def _retry_new_jobs() -> None:
    """Retry jobs stuck at 'new' status from failed/interrupted runs."""
    from tools.linkedin_scraper import fetch_job_description, pre_gpt_filter
    from tools.job_db import (
        _get_conn, update_status, save_batch, stats,
        create_pipeline_run, update_pipeline_phase, finish_pipeline_run,
    )
    from tools.resume_parser import load_resume
    from graph.nodes import get_llm, _parse_json_response
    from backend.prompts import ANALYZE_JD_PROMPT, SCORE_RESUME_PROMPT
    from tools.batch_api import submit_batch

    conn = _get_conn()
    rows = conn.execute(
        "SELECT job_id, title, company, url FROM seen_jobs WHERE status = 'new'"
    ).fetchall()
    conn.close()

    if not rows:
        print("No stuck jobs to retry.")
        return

    jobs = [{"job_id": r[0], "title": r[1], "company": r[2], "url": r[3]} for r in rows]
    print(f"Found {len(jobs)} jobs stuck at 'new' status — retrying")

    run_id = create_pipeline_run("collect")
    detail = {"new_jobs": len(jobs)}
    update_pipeline_phase(run_id, "scoring", detail)

    base_resume = load_resume()
    llm = get_llm()
    threshold = int(os.getenv("MIN_MATCH_SCORE", "60"))

    qualifying_jobs = []
    skipped = 0
    scored = 0

    try:
        for i, job in enumerate(jobs, 1):
            print(f"\n[{i}/{len(jobs)}] {job['title']} @ {job['company']}")

            detail.update({"scoring_progress": i, "scoring_total": len(jobs),
                           "scored": scored, "skipped": skipped, "qualifying": len(qualifying_jobs)})
            update_pipeline_phase(run_id, "scoring", detail)

            jd_result = fetch_job_description(job["job_id"], delay=5.0 if i > 1 else 0, job_url=job["url"])
            if jd_result["bad_page"] or jd_result["jd_len"] == 0:
                print(f"  Skipped: bad page or empty JD")
                update_status(job["job_id"], "skipped", "bad_page")
                skipped += 1
                continue

            passes, reasons = pre_gpt_filter(jd_result["jd_text"], job["title"])
            if not passes:
                print(f"  Skipped: {', '.join(reasons)}")
                update_status(job["job_id"], "skipped", "; ".join(reasons))
                skipped += 1
                continue

            try:
                prompt = ANALYZE_JD_PROMPT.format(jd_text=jd_result["jd_text"])
                response = _llm_invoke_with_retry(llm, prompt)
                jd_parsed = _parse_json_response(response.content)
            except Exception as exc:
                print(f"  Error analyzing JD: {exc}")
                update_status(job["job_id"], "error", f"analyze: {exc}")
                continue

            company_name = job.get("company", "") or jd_parsed.get("company_name", "")
            job_title = job.get("title", "") or jd_parsed.get("job_title", "")

            try:
                prompt = SCORE_RESUME_PROMPT.format(
                    resume=base_resume,
                    jd_parsed=json.dumps(jd_parsed, indent=2),
                )
                response = _llm_invoke_with_retry(llm, prompt)
                score_result = _parse_json_response(response.content)
            except Exception as exc:
                print(f"  Error scoring: {exc}")
                update_status(job["job_id"], "error", f"score: {exc}")
                continue

            score = int(score_result.get("match_score", 0))
            scored += 1
            print(f"  Score: {score}/100", end="")

            if score < threshold:
                print(f" -> below threshold ({threshold})")
                try:
                    from tools.sheets import SheetsManager
                    sheets = SheetsManager()
                    row_id = sheets.log_job({
                        "company": company_name,
                        "role": job_title,
                        "jd_url": job["url"],
                        "match_score": score,
                        "matched_skills": score_result.get("matched_skills", []),
                        "missing_skills": score_result.get("missing_skills", []),
                        "tailored_resume": "",
                    })
                    print(f" -> logged to sheets (row {row_id})")
                except Exception as exc:
                    print(f" -> sheets error: {exc}")
                update_status(job["job_id"], "processed", match_score=score)
                continue

            print(f" -> qualifies for tailoring (>= {threshold})")
            qualifying_jobs.append({
                "job_id": job["job_id"],
                "job_title": job_title,
                "company_name": company_name,
                "jd_url": job["url"],
                "jd_parsed": jd_parsed,
                "match_score": score,
                "matched_skills": score_result.get("matched_skills", []),
                "missing_skills": score_result.get("missing_skills", []),
                "gap_analysis": score_result.get("gap_analysis", []),
            })

        detail.update({"scored": scored, "skipped": skipped, "qualifying": len(qualifying_jobs)})

        if qualifying_jobs:
            print(f"\n--- Submitting batch: {len(qualifying_jobs)} jobs for resume tailoring ---")
            batch_submitted = False
            for attempt in range(1, 4):
                try:
                    batch_id = submit_batch(qualifying_jobs, base_resume)
                    save_batch(batch_id, qualifying_jobs)
                    detail["batch_id"] = batch_id
                    update_pipeline_phase(run_id, "batch_submitted", detail)
                    print(f"Batch submitted: {batch_id}")
                    print(f"Results will be collected by the batch checker (runs every 30 min)")
                    batch_submitted = True
                    break
                except Exception as exc:
                    logger.error("Batch submission failed (attempt %d/3): %s", attempt, exc)
                    print(f"Batch submission failed (attempt {attempt}/3): {exc}")
                    if attempt < 3:
                        print(f"Retrying in 10s...")
                        _time.sleep(10)
            if not batch_submitted:
                print("Batch submission failed after 3 attempts")
                for job in qualifying_jobs:
                    update_status(job["job_id"], "batch_failed", f"submit: {exc}", job["match_score"])
        else:
            print("\nNo jobs qualified for tailoring.")
            update_pipeline_phase(run_id, "completed", detail)

        finish_pipeline_run(run_id, "completed")
        print(f"\nDone: {scored} scored, {skipped} skipped, {len(qualifying_jobs)} batched out of {len(jobs)} retried jobs")

    except Exception as exc:
        logger.exception("Retry run failed")
        finish_pipeline_run(run_id, "failed", str(exc))
        raise


def _check_batches() -> None:
    """Check pending Anthropic batches, collect results, and log to sheets."""
    from tools.job_db import (
        get_pending_batches, get_batch_job_data, mark_batch_complete, update_status,
        create_pipeline_run, update_pipeline_phase, finish_pipeline_run,
    )
    from tools.batch_api import check_batch_status, retrieve_batch_results

    run_id = create_pipeline_run("batch_check")

    try:
        pending = get_pending_batches()
        if not pending:
            print("No pending batches.")
            update_pipeline_phase(run_id, "completed", {"pending_batches": 0})
            finish_pipeline_run(run_id, "completed")
            return

        print(f"Found {len(pending)} pending batch(es)")

        for batch_info in pending:
            batch_id = batch_info["batch_id"]
            print(f"\nBatch {batch_id} (submitted {batch_info['submitted_at']}, {len(batch_info['job_ids'])} jobs)")

            update_pipeline_phase(run_id, "batch_polling", {
                "pending_batches": len(pending),
                "batch_id": batch_id,
                "jobs_in_batch": len(batch_info["job_ids"]),
            })

            # Check status
            status = check_batch_status(batch_id)
            print(f"  Status: {status['status']} | succeeded={status['succeeded']}, "
                  f"errored={status['errored']}, processing={status['processing']}")

            if status["status"] != "ended":
                update_pipeline_phase(run_id, "batch_polling", {
                    "pending_batches": len(pending),
                    "batch_id": batch_id,
                    "batch_status": "processing",
                    "succeeded": status["succeeded"],
                    "processing": status["processing"],
                })
                print(f"  Still processing, will check again later.")
                continue

            # Batch is done — retrieve results
            print(f"  Collecting results...")
            update_pipeline_phase(run_id, "results_collecting", {
                "batch_id": batch_id,
                "batch_status": "ended",
            })

            results = retrieve_batch_results(batch_id)

            from tools.sheets import SheetsManager
            sheets = SheetsManager()

            logged = 0
            errors = 0
            for job_id, result in results.items():
                job_data = get_batch_job_data(job_id)
                if not job_data:
                    logger.warning("No stored data for job_id %s, skipping", job_id)
                    errors += 1
                    continue

                if result.get("error"):
                    print(f"  {job_data['job_title']} @ {job_data['company_name']}: ERROR - {result['error']}")
                    update_status(job_id, "batch_error", result["error"], job_data.get("match_score"))
                    errors += 1
                    continue

                try:
                    row_id = sheets.log_job({
                        "company": job_data["company_name"],
                        "role": job_data["job_title"],
                        "jd_url": job_data["jd_url"],
                        "match_score": job_data["match_score"],
                        "matched_skills": job_data["matched_skills"],
                        "missing_skills": job_data["missing_skills"],
                        "tailored_resume": result["tailored_resume"],
                    })
                    print(f"  {job_data['job_title']} @ {job_data['company_name']}: "
                          f"score={job_data['match_score']} -> logged to sheets (row {row_id})")
                    update_status(job_id, "processed", match_score=job_data["match_score"])
                    logged += 1
                except Exception as exc:
                    print(f"  {job_data['job_title']} @ {job_data['company_name']}: sheets error - {exc}")
                    update_status(job_id, "batch_error", f"sheets: {exc}", job_data.get("match_score"))
                    errors += 1

            mark_batch_complete(batch_id)
            update_pipeline_phase(run_id, "results_collected", {
                "batch_id": batch_id,
                "logged": logged,
                "errors": errors,
            })
            print(f"  Batch complete: {logged} logged, {errors} errors")

        finish_pipeline_run(run_id, "completed")

    except Exception as exc:
        logger.error("Batch check failed: %s", exc)
        finish_pipeline_run(run_id, "failed", str(exc))
        raise


if __name__ == "__main__":
    main()
