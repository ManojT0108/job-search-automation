import logging
import os
import re

logger = logging.getLogger(__name__)

_RESUME_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data",
    "base_resume.txt",
)

_PLACEHOLDER_PATTERNS = [
    r"^\s*\[?your\s+name\]?\s*$",
    r"^\s*\[?insert\b",
    r"^\s*TODO\b",
    r"^\s*PLACEHOLDER\b",
]


def load_resume(path: str | None = None) -> str:
    """Load the base resume from disk and return it as a clean string.

    Args:
        path: Optional override for the resume file path.
              Defaults to data/base_resume.txt in the project root.

    Returns:
        The full resume text with excessive whitespace normalised.

    Raises:
        FileNotFoundError: If the resume file does not exist.
        ValueError: If the file appears to contain only placeholder text.
    """
    resume_path = path or _RESUME_PATH
    logger.info("Loading base resume from %s", resume_path)

    if not os.path.isfile(resume_path):
        raise FileNotFoundError(
            f"Base resume not found at {resume_path}. "
            "Please place your resume in data/base_resume.txt"
        )

    with open(resume_path, "r", encoding="utf-8") as fh:
        content = fh.read()

    if not content.strip():
        raise ValueError(
            f"Resume file at {resume_path} is empty. "
            "Please add your resume content."
        )

    # Check for placeholder text
    first_lines = content.strip().splitlines()[:5]
    for line in first_lines:
        for pattern in _PLACEHOLDER_PATTERNS:
            if re.search(pattern, line, re.IGNORECASE):
                raise ValueError(
                    f"Resume file appears to contain placeholder text: '{line.strip()}'. "
                    "Please replace with your actual resume."
                )

    # Normalise whitespace: collapse runs of 3+ newlines into 2
    cleaned = re.sub(r"\n{3,}", "\n\n", content)
    cleaned = cleaned.strip()

    logger.info("Loaded resume: %d characters, %d lines", len(cleaned), cleaned.count("\n") + 1)
    return cleaned
