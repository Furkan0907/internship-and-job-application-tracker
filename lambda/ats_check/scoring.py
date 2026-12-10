"""Rule-based ATS-friendliness check for a CV.

Pure functions only (no AWS, no PDF parsing) so the rules are easy to unit test.
This is a heuristic, not the result of any real Applicant Tracking System.
"""

import re
from dataclasses import dataclass, field

PASS_THRESHOLD = 70
MIN_TEXT_CHARS = 200
MAX_GOOD_SIZE_BYTES = 2 * 1024 * 1024
MIN_ALNUM_RATIO = 0.7

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
# A run of digits with spaces, dots, dashes or brackets in between, on a single line.
PHONE_CANDIDATE_RE = re.compile(r"\+?\(?\d[\d \t().\-]{7,}\d")

SECTIONS = {
    "Education": r"education|eğitim|öğrenim",
    "Experience": r"experience|internships?|deneyim|tecrübe|staj",
    "Skills": r"skills|yetenekler|beceriler",
}


@dataclass
class AtsResult:
    score: int = 0
    issues: list[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        return "passed" if self.score >= PASS_THRESHOLD else "needs_attention"


def _normalise(text: str) -> str:
    # Python lower-cases Turkish dotted capital I to "i" plus a combining dot; avoid that.
    return text.replace("İ", "i").casefold()


def _has_phone(text: str) -> bool:
    for match in PHONE_CANDIDATE_RE.finditer(text):
        digits = sum(ch.isdigit() for ch in match.group())
        if 10 <= digits <= 15:
            return True
    return False


def _alnum_ratio(text: str) -> float:
    visible = [ch for ch in text if not ch.isspace()]
    if not visible:
        return 0.0
    return sum(ch.isalnum() for ch in visible) / len(visible)


def score_cv(text: str, page_count: int, size_bytes: int) -> AtsResult:
    result = AtsResult()

    def check(passed: bool, points: int, issue: str) -> None:
        if passed:
            result.score += points
        else:
            result.issues.append(issue)

    text_ok = len(text.strip()) >= MIN_TEXT_CHARS
    check(
        text_ok,
        25,
        "Little or no text could be extracted; the CV may be a scanned image. "
        "ATS software cannot read image-only CVs.",
    )

    if 1 <= page_count <= 2:
        result.score += 15
    elif page_count == 3:
        result.score += 7
        result.issues.append("The CV has 3 pages; 1-2 pages is recommended.")
    else:
        result.issues.append(f"The CV has {page_count} pages; 1-2 pages is recommended.")

    if text_ok:
        normalised = _normalise(text)
        check(bool(EMAIL_RE.search(text)), 10, "No email address found.")
        check(_has_phone(text), 10, "No phone number found.")
        for name, pattern in SECTIONS.items():
            found = re.search(rf"\b(?:{pattern})\b", normalised) is not None
            check(found, 10, f"No {name} section found.")

    check(size_bytes <= MAX_GOOD_SIZE_BYTES, 5, "File is larger than 2 MB.")

    if text_ok:
        check(
            _alnum_ratio(text) >= MIN_ALNUM_RATIO,
            5,
            "Text contains many unreadable characters (tables, icons or broken encoding).",
        )

    return result
