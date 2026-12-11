"""Rule-based ATS-friendliness check for a CV.

An Applicant Tracking System turns a CV into plain text, splits it into sections and fills
in fields: contact details, dates, skills. The rules follow those steps and estimate whether
that would work. They do not judge the candidate, and this is a heuristic, not the result
of any real ATS.

Pure functions only (no AWS, no PDF parsing) so the rules are easy to unit test.

Points (100 in total):
    Readability  30   text 15, characters 5, pages 5, file size 5
    Contact      20   email 10, phone 5, profile link 5
    Sections     30   Education, Experience, Skills: 10 each, 5 without a clear heading
    Content      20   dates 5, number of skills 5, action verbs 5, length 5
"""

import re
from dataclasses import dataclass, field

PASS_THRESHOLD = 70
MIN_TEXT_CHARS = 200
MAX_TEXT_CHARS = 100_000  # far more than any CV; keeps the check fast for odd uploads
MAX_GOOD_SIZE_BYTES = 2 * 1024 * 1024
MIN_ALNUM_RATIO = 0.7
MIN_SKILLS = 5
MIN_ACTION_VERBS = 2
MIN_WORDS, MAX_WORDS = 100, 1200
# Any short, readable PDF earns the readability points. Without at least two of the three
# usual sections, one of them under a real heading, it is probably not a CV, so the score
# is capped well below passing.
MIN_CV_SECTIONS = 2
NOT_A_CV_MAX_SCORE = 40

# Repetitions are bounded so that a long meaningless text cannot slow the check down.
EMAIL_RE = re.compile(r"[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,5}")
URL_RE = re.compile(
    r"(?:https?://|www\.)\S+|\b[\w-]{1,63}(?:\.[\w-]{1,63}){0,4}\.(?:com|org|net|io|dev|edu|gov)\b\S*",
    re.IGNORECASE,
)
# A run of digits with spaces, dots, dashes or brackets in between, on a single line.
PHONE_CANDIDATE_RE = re.compile(r"\+?\(?\d[\d \t().\-]{7,}\d")
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
ONGOING_RE = re.compile(r"\b(?:present|current|ongoing|halen|devam|günümüz)\b")

SECTIONS = {
    "Education": r"education|academic background|eğitim|öğrenim",
    "Experience": (
        r"experiences?|internships?|employment|work history"
        r"|deneyim(?:i|ler|lerim)?|tecrübe(?:ler|lerim)?|staj(?:lar|larım)?"
    ),
    "Skills": r"skills|yetenek(?:ler|lerim)|beceri(?:ler|lerim)|yetkinlik(?:ler|lerim)",
}
# Headings that are not scored but show where the previous section ends.
OTHER_HEADINGS = (
    r"projects?|languages?|certifi\w+|courses|awards|interests|hobbies|references|summary|profile|about"
    r"|volunteer\w*|publications|projeler|diller|yabancı dil\w*|sertifika\w*|kurslar|ödüller|ilgi alanları"
    r"|hobiler|referanslar|özet|hakkımda"
)
MAX_HEADING_WORDS = 5

ACTION_VERBS_RE = re.compile(
    r"\b(?:achieved|analy[sz]ed|automated|built|collaborated|configured|contributed|coordinated|created"
    r"|delivered|deployed|designed|developed|implemented|improved|increased|integrated|introduced|launched|led"
    r"|maintained|managed|migrated|optimi[sz]ed|organi[sz]ed|prepared|presented|reduced|researched|resolved"
    r"|supported|taught|tested|trained|wrote"
    r"|(?:geliştir|tasarla|oluştur|yönet|iyileştir|hazırla|uygula|kur|yaz|araştır|düzenle|yürüt|gerçekleştir)"
    r"(?:dım|dim|dum|düm|tım|tim|tum|tüm|dı|di|du|dü|tı|ti|tu|tü))\b"
)


@dataclass
class AtsResult:
    score: int = 0
    issues: list[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        return "passed" if self.score >= PASS_THRESHOLD else "needs_attention"

    def check(self, passed: bool, points: int, issue: str) -> None:
        if passed:
            self.score += points
        else:
            self.issues.append(issue)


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


def _heading_content(line: str, pattern: str) -> str | None:
    """If the line is a heading for `pattern`, return the text after it, otherwise None.

    A heading is a short capitalised line ("Work Experience") or a line that starts with
    the word and a separator ("SKILLS: Python, SQL").
    """
    line = line.strip(" \t•·▪|-–—*#")
    if not line or not line[0].isupper():
        return None
    normalised = _normalise(line)
    inline = re.match(rf"(?:\w+ ){{0,2}}(?:{pattern})\s*[:.|–—-]\s*", normalised)
    if inline:
        return normalised[inline.end():]
    if len(line.split()) <= MAX_HEADING_WORDS and re.search(rf"\b(?:{pattern})\b", normalised):
        return ""
    return None


def _count_skills(lines: list[str]) -> int:
    """Number of comma, bullet or line separated items under the Skills heading."""
    others = "|".join([SECTIONS["Education"], SECTIONS["Experience"], OTHER_HEADINGS])
    content: list[str] | None = None
    for line in lines:
        if content is None:
            rest = _heading_content(line, SECTIONS["Skills"])
            content = None if rest is None else [rest]
        # Only a heading on its own line ends the section: "Languages: Java, Python" is a
        # common way to group skills.
        elif _heading_content(line, others) == "":
            break
        else:
            content.append(line)
    items = re.split(r"[,;|•·▪\n]", "\n".join(content or []))
    return sum(1 for item in items if any(ch.isalnum() for ch in item))


def _check_readability(result: AtsResult, text: str, text_ok: bool, page_count: int, size_bytes: int) -> None:
    result.check(
        text_ok,
        15,
        "Little or no text could be extracted; the CV may be a scanned image. "
        "ATS software cannot read image-only CVs.",
    )
    if text_ok:
        result.check(
            _alnum_ratio(text) >= MIN_ALNUM_RATIO,
            5,
            "Text contains many unreadable characters (tables, icons or broken encoding).",
        )
    if 1 <= page_count <= 2:
        result.score += 5
    else:
        result.score += 2 if page_count == 3 else 0
        result.issues.append(f"The CV has {page_count} pages; 1-2 pages is recommended.")
    result.check(size_bytes <= MAX_GOOD_SIZE_BYTES, 5, "File is larger than 2 MB.")


def _check_contact(result: AtsResult, text: str) -> None:
    result.check(bool(EMAIL_RE.search(text)), 10, "No email address found.")
    result.check(_has_phone(text), 5, "No phone number found.")
    links = URL_RE.search(EMAIL_RE.sub(" ", text)) or "linkedin" in text.casefold()
    result.check(
        bool(links),
        5,
        "No LinkedIn, GitHub or portfolio address found; write it out as text, not only as a link.",
    )


def _check_sections(result: AtsResult, text: str) -> tuple[int, int]:
    """Returns (sections found at all, sections with a clear heading)."""
    lines = text.splitlines()
    normalised = _normalise(text)
    found = headings = 0
    for name, pattern in SECTIONS.items():
        if any(_heading_content(line, pattern) is not None for line in lines):
            found += 1
            headings += 1
            result.score += 10
        elif re.search(rf"\b(?:{pattern})\b", normalised):
            found += 1
            result.score += 5
            result.issues.append(
                f"{name} is mentioned but has no clear heading; put the heading on its own line."
            )
        else:
            result.issues.append(f"No {name} section found.")
    return found, headings


def _check_content(result: AtsResult, text: str) -> None:
    normalised = _normalise(text)
    without_phones = PHONE_CANDIDATE_RE.sub(
        lambda m: m.group() if YEAR_RE.match(m.group()) else " ", normalised
    )
    dates = len(YEAR_RE.findall(without_phones)) + len(ONGOING_RE.findall(normalised))
    result.check(
        dates >= 2,
        5,
        "Few or no dates found; give each job and school a period, for example 06/2025 - 09/2025.",
    )

    lines = text.splitlines()
    # Without a Skills heading the section rule has already reported the problem.
    if any(_heading_content(line, SECTIONS["Skills"]) is not None for line in lines):
        result.check(
            _count_skills(lines) >= MIN_SKILLS,
            5,
            f"List at least {MIN_SKILLS} skills, separated by commas; recruiters search for them by name.",
        )

    result.check(
        len(set(ACTION_VERBS_RE.findall(normalised))) >= MIN_ACTION_VERBS,
        5,
        "Few action verbs found; describe what you did with words such as built, improved or led.",
    )

    words = len(text.split())
    if words < MIN_WORDS:
        result.issues.append(f"The CV is very short ({words} words).")
    elif words > MAX_WORDS:
        result.issues.append(f"The CV is very long ({words} words).")
    else:
        result.score += 5


def score_cv(text: str, page_count: int, size_bytes: int) -> AtsResult:
    result = AtsResult()
    text = text[:MAX_TEXT_CHARS]
    text_ok = len(text.strip()) >= MIN_TEXT_CHARS
    _check_readability(result, text, text_ok, page_count, size_bytes)
    if not text_ok:
        return result

    _check_contact(result, text)
    # Addresses and links are not headings: "education@example.com" is no Education section.
    prose = URL_RE.sub(" ", EMAIL_RE.sub(" ", text))
    found, headings = _check_sections(result, prose)
    _check_content(result, prose)

    if found < MIN_CV_SECTIONS or headings == 0:
        result.score = min(result.score, NOT_A_CV_MAX_SCORE)
        result.issues.insert(
            0,
            "This does not look like a CV: at least two of the Education, Experience "
            "and Skills sections are expected.",
        )
    return result
