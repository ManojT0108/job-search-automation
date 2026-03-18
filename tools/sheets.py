# tools/sheets.py
import os
import logging
from datetime import datetime
from typing import Optional

import gspread
from google.oauth2.service_account import Credentials
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


class SheetsManager:
    """Manages job application tracking in Google Sheets."""

    SHEET_NAME: str = "Job Applications"
    HEADERS: list[str] = [
        "#", "Company", "Role", "JD URL", "Match Score",
        "Matched Skills", "Missing Skills", "Status",
        "Date Applied", "Next Step", "Notes",
        "Tailored Resume",
    ]
    STATUS_OPTIONS: list[str] = [
        "Applied", "Phone Screen", "Technical",
        "Final Round", "Offer", "Rejected", "Ghosted",
    ]

    def __init__(self) -> None:
        """Authenticate with Google Sheets API and open the target spreadsheet.

        Uses GOOGLE_SHEETS_CREDENTIALS_PATH (default: ./credentials.json) for
        service-account credentials and GOOGLE_SHEET_ID for the spreadsheet ID.

        Raises:
            FileNotFoundError: If the credentials file is missing.
            ValueError: If GOOGLE_SHEET_ID is not set.
            gspread.exceptions.APIError: If authentication or access fails.
        """
        creds_path: str = os.getenv("GOOGLE_SHEETS_CREDENTIALS_PATH", "./credentials.json")
        sheet_id: Optional[str] = os.getenv("GOOGLE_SHEET_ID")

        if not os.path.exists(creds_path):
            raise FileNotFoundError(
                f"Google credentials file not found at '{creds_path}'. "
                "To obtain it:\n"
                "  1. Go to https://console.cloud.google.com/\n"
                "  2. Create a project (or select an existing one).\n"
                "  3. Enable the Google Sheets API and Google Drive API.\n"
                "  4. Go to IAM & Admin > Service Accounts and create a service account.\n"
                "  5. Create a JSON key for the service account and download it.\n"
                "  6. Save the file as 'credentials.json' in the project root "
                "(or set GOOGLE_SHEETS_CREDENTIALS_PATH to its location).\n"
                "  7. Share your Google Sheet with the service account email address."
            )

        if not sheet_id:
            raise ValueError(
                "GOOGLE_SHEET_ID environment variable is not set. "
                "Set it to the ID of your Google Sheet "
                "(the long string in the sheet URL between /d/ and /edit)."
            )

        scopes: list[str] = [
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive",
        ]

        try:
            credentials: Credentials = Credentials.from_service_account_file(
                creds_path, scopes=scopes
            )
            self.client: gspread.Client = gspread.authorize(credentials)
            self.spreadsheet: gspread.Spreadsheet = self.client.open_by_key(sheet_id)
        except Exception as exc:
            logger.error("Failed to authenticate with Google Sheets: %s", exc)
            raise

        # Open or create the worksheet
        try:
            self.sheet: gspread.Worksheet = self.spreadsheet.worksheet(self.SHEET_NAME)
            logger.info("Opened existing worksheet '%s'.", self.SHEET_NAME)
        except gspread.exceptions.WorksheetNotFound:
            self.sheet = self.spreadsheet.add_worksheet(
                title=self.SHEET_NAME, rows=1000, cols=len(self.HEADERS)
            )
            logger.info("Created new worksheet '%s'.", self.SHEET_NAME)

        self.ensure_headers()

    def ensure_headers(self) -> None:
        """Create the header row if the sheet is empty or headers don't match."""
        try:
            first_row: list[str] = self.sheet.row_values(1)
        except Exception:
            first_row = []

        if first_row != self.HEADERS:
            self.sheet.update("A1", [self.HEADERS])
            logger.info("Header row written to sheet.")
        else:
            logger.info("Header row already present and correct.")

    def _next_row_number(self) -> int:
        """Return the next auto-incremented row number (#) based on existing data."""
        all_values: list[list[str]] = self.sheet.get_all_values()
        # Rows beyond the header
        data_rows: list[list[str]] = all_values[1:] if len(all_values) > 1 else []
        if not data_rows:
            return 1
        # Find the maximum existing "#" value
        max_num: int = 0
        for row in data_rows:
            try:
                num: int = int(row[0])
                if num > max_num:
                    max_num = num
            except (ValueError, IndexError):
                continue
        return max_num + 1

    def log_job(self, job_data: dict) -> int:
        """Append a new job application row to the sheet.

        Args:
            job_data: Dictionary with keys: company, role, jd_url, match_score,
                matched_skills, missing_skills, tailored_resume.
                matched_skills and missing_skills can be lists (joined with ", ").

        Returns:
            The auto-incremented row number (#).
        """
        row_number: int = self._next_row_number()

        matched_skills_raw = job_data.get("matched_skills", "")
        missing_skills_raw = job_data.get("missing_skills", "")

        matched_skills: str = (
            ", ".join(matched_skills_raw)
            if isinstance(matched_skills_raw, list)
            else str(matched_skills_raw)
        )
        missing_skills: str = (
            ", ".join(missing_skills_raw)
            if isinstance(missing_skills_raw, list)
            else str(missing_skills_raw)
        )

        new_row: list[str] = [
            str(row_number),
            job_data.get("company", ""),
            job_data.get("role", ""),
            job_data.get("jd_url", ""),
            str(job_data.get("match_score", "")),
            matched_skills,
            missing_skills,
            "Applied",
            datetime.now().strftime("%Y-%m-%d"),
            "",  # Next Step
            "",  # Notes
            job_data.get("tailored_resume", ""),
        ]

        self.sheet.append_row(new_row, value_input_option="USER_ENTERED")
        logger.info(
            "Logged job #%d: %s at %s.",
            row_number,
            job_data.get("role", "N/A"),
            job_data.get("company", "N/A"),
        )
        return row_number

    def update_status(self, row_id: int, status: str) -> bool:
        """Update the status column for a given job row.

        Args:
            row_id: The '#' value (not the spreadsheet row index).
            status: Must be one of STATUS_OPTIONS.

        Returns:
            True if the update succeeded, False otherwise.
        """
        if status not in self.STATUS_OPTIONS:
            logger.error(
                "Invalid status '%s'. Must be one of: %s",
                status,
                ", ".join(self.STATUS_OPTIONS),
            )
            return False

        return self.update_field(row_id, "Status", status)

    def update_field(self, row_id: int, field: str, value: str) -> bool:
        """Update any field by column name for a given job row.

        Args:
            row_id: The '#' value (not the spreadsheet row index).
            field: Column name (must exist in HEADERS).
            value: New value to set.

        Returns:
            True if the update succeeded, False otherwise.
        """
        if field not in self.HEADERS:
            logger.error(
                "Invalid field '%s'. Must be one of: %s",
                field,
                ", ".join(self.HEADERS),
            )
            return False

        col_index: int = self.HEADERS.index(field) + 1  # 1-based
        spreadsheet_row: int = row_id + 1  # +1 for header row

        try:
            self.sheet.update_cell(spreadsheet_row, col_index, value)
            logger.info(
                "Updated field '%s' for job #%d to '%s'.",
                field, row_id, value,
            )
            return True
        except Exception as exc:
            logger.error(
                "Failed to update field '%s' for job #%d: %s",
                field, row_id, exc,
            )
            return False

    def get_all_jobs(self) -> list[dict]:
        """Return all job rows as a list of dicts keyed by HEADERS.

        Returns:
            List of dictionaries, one per job row. Empty list if no data rows.
        """
        try:
            all_values: list[list[str]] = self.sheet.get_all_values()
        except Exception as exc:
            logger.error("Failed to retrieve jobs: %s", exc)
            return []

        if len(all_values) <= 1:
            logger.info("No job data rows found.")
            return []

        sheet_headers: list[str] = all_values[0]
        data_rows: list[list[str]] = all_values[1:]
        jobs: list[dict] = []
        for row in data_rows:
            # Pad row to match sheet header length
            padded: list[str] = row + [""] * (len(sheet_headers) - len(row))
            jobs.append(dict(zip(sheet_headers, padded)))

        logger.info("Retrieved %d job(s) from sheet.", len(jobs))
        return jobs

    def get_job(self, row_id: int) -> dict:
        """Return a single job row as a dict.

        Args:
            row_id: The '#' value (not the spreadsheet row index).

        Returns:
            Dictionary keyed by HEADERS. Empty dict if not found.
        """
        spreadsheet_row: int = row_id + 1  # +1 for header

        try:
            row_values: list[str] = self.sheet.row_values(spreadsheet_row)
        except Exception as exc:
            logger.error("Failed to retrieve job #%d: %s", row_id, exc)
            return {}

        if not row_values:
            logger.error("No data found for job #%d.", row_id)
            return {}

        padded: list[str] = row_values + [""] * (len(self.HEADERS) - len(row_values))
        job: dict = dict(zip(self.HEADERS, padded))
        logger.info("Retrieved job #%d: %s at %s.", row_id, job.get("Role", "N/A"), job.get("Company", "N/A"))
        return job

    def get_jobs_by_status(self, status: str) -> list[dict]:
        """Filter and return jobs matching the given status.

        Args:
            status: Status string to filter by.

        Returns:
            List of matching job dicts. Empty list if none found.
        """
        all_jobs: list[dict] = self.get_all_jobs()
        filtered: list[dict] = [job for job in all_jobs if job.get("Status") == status]
        logger.info("Found %d job(s) with status '%s'.", len(filtered), status)
        return filtered
