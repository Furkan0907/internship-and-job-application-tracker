import time

import pytest

from pdf_factory import SAMPLE_CV_LINES
from scoring import NOT_A_CV_MAX_SCORE, PASS_THRESHOLD, score_cv

FULL_TEXT = "\n".join(SAMPLE_CV_LINES)
ONE_MB = 1024 * 1024


def score(text, pages=1, size=200_000):
    return score_cv(text, page_count=pages, size_bytes=size)


def without(*parts):
    text = FULL_TEXT
    for part in parts:
        assert part in text
        text = text.replace(part, "")
    return text


def test_complete_cv_gets_full_score_and_passes():
    result = score(FULL_TEXT)
    assert result.issues == []
    assert result.score == 100
    assert result.status == "passed"


# --- Readability ------------------------------------------------------------


def test_empty_text_is_flagged_as_scanned_and_skips_text_checks():
    result = score("")
    # only page count (5) and file size (5) can still score
    assert result.score == 10
    assert result.status == "needs_attention"
    assert len(result.issues) == 1
    assert "scanned" in result.issues[0]


def test_short_text_counts_as_not_extractable():
    assert score("Jane Doe jane@example.com").score == 10


def test_page_count_rules():
    assert score(FULL_TEXT, pages=2).score == 100
    assert score(FULL_TEXT, pages=3).score == 97
    assert score(FULL_TEXT, pages=5).score == 95


def test_large_file_loses_size_points():
    result = score(FULL_TEXT, size=3 * ONE_MB)
    assert result.score == 95
    assert any("2 MB" in issue for issue in result.issues)


def test_garbled_text_fails_character_ratio_check():
    result = score(FULL_TEXT + ("|| •• ▪▪ ## ~~ " * 100))
    assert result.score == 95
    assert any("unreadable characters" in issue for issue in result.issues)


# --- Contact details --------------------------------------------------------


def test_missing_contact_details_reported():
    result = score(without("jane.doe@example.com", "+90 555 123 45 67", "linkedin.com/in/janedoe"))
    assert result.score == 80
    assert "No email address found." in result.issues
    assert "No phone number found." in result.issues
    assert any("LinkedIn" in issue for issue in result.issues)


@pytest.mark.parametrize("phone", ["(555) 123-4567", "0555 123 4567", "+1-202-555-0143"])
def test_other_phone_formats(phone):
    assert score(FULL_TEXT.replace("+90 555 123 45 67", phone)).score == 100


def test_year_ranges_are_not_mistaken_for_phone_numbers():
    assert "No phone number found." in score(without("+90 555 123 45 67")).issues


@pytest.mark.parametrize("link", ["github.com/janedoe", "https://janedoe.dev", "LinkedIn: janedoe"])
def test_other_profile_links(link):
    assert score(FULL_TEXT.replace("linkedin.com/in/janedoe", link)).score == 100


# --- Sections ---------------------------------------------------------------


def test_turkish_section_headings_are_recognised():
    text = (
        FULL_TEXT.replace("EDUCATION", "EĞİTİM BİLGİLERİ")
        .replace("EXPERIENCE", "İŞ DENEYİMİ")
        .replace("SKILLS", "YETENEKLER")
    )
    assert score(text).score == 100


@pytest.mark.parametrize("heading", ["STAJ", "Work Experience", "Professional Experience:", "Internships"])
def test_other_experience_headings(heading):
    assert score(FULL_TEXT.replace("EXPERIENCE", heading)).score == 100


def test_student_cv_without_experience_still_passes():
    result = score(FULL_TEXT.replace("EXPERIENCE", "VOLUNTEERING"))
    assert result.score == 90
    assert result.issues == ["No Experience section found."]
    assert result.status == "passed"


def test_section_word_only_inside_a_sentence_gets_half_the_points():
    text = FULL_TEXT.replace("EXPERIENCE\n", "I have some experience in software companies, for example:\n")
    result = score(text)
    assert result.score == 95
    assert "Experience" in result.issues[0] and "own line" in result.issues[0]


def test_heading_on_the_same_line_as_its_content_counts():
    assert score(FULL_TEXT.replace("SKILLS\nPython", "SKILLS: Python")).score == 100
    assert score(FULL_TEXT.replace("SKILLS\nPython", "SKILLS.Python")).score == 100


# --- Content ----------------------------------------------------------------


def test_missing_dates_reported():
    result = score(without("09/2023 - 06/2027", "06/2025 - 09/2025"))
    assert result.score == 95
    assert any("dates" in issue for issue in result.issues)


def test_one_ongoing_period_is_enough_for_dates():
    text = without("09/2023 - 06/2027").replace("06/2025 - 09/2025", "June 2025 - Present")
    assert score(text).score == 100


def test_too_few_skills_reported():
    result = score(FULL_TEXT.replace("Python, JavaScript, SQL, Terraform, Docker, Git, Linux", "Python, SQL"))
    assert result.score == 95
    assert any("at least 5 skills" in issue for issue in result.issues)


def test_skills_can_be_a_bullet_list_and_stop_at_the_next_heading():
    bullets = FULL_TEXT.replace(
        "Python, JavaScript, SQL, Terraform, Docker, Git, Linux", "• Python\n• Java\n• SQL\n• Docker\n• Git"
    )
    assert score(bullets).score == 100
    short = FULL_TEXT.replace(
        "Python, JavaScript, SQL, Terraform, Docker, Git, Linux",
        "Python, SQL\nLANGUAGES\nEnglish, Turkish, German, French, Spanish",
    )
    assert score(short).score == 95


def test_skills_grouped_by_category_are_counted():
    grouped = FULL_TEXT.replace(
        "Python, JavaScript, SQL, Terraform, Docker, Git, Linux",
        "Languages: Java, Python, SQL\nFrameworks: React, Flask\nTools: Git, Docker",
    )
    assert score(grouped).score == 100


def test_missing_action_verbs_reported():
    text = FULL_TEXT
    for verb in ["Built", "deployed", "Wrote", "improved", "Presented", "Designed", "developed", "Automated"]:
        text = text.replace(verb, "Responsible for")
    result = score(text)
    assert result.score == 95
    assert any("action verbs" in issue for issue in result.issues)


def test_turkish_action_verbs_count():
    text = FULL_TEXT
    for verb in ["deployed", "Wrote", "improved", "Presented", "developed", "Automated"]:
        text = text.replace(verb, "-")
    text = text.replace("Built", "Geliştirdim").replace("Designed", "Tasarladım")
    assert score(text).score == 100


def test_length_rules():
    assert any("very short" in issue for issue in score(FULL_TEXT[: FULL_TEXT.index("PROJECTS")]).issues)
    long = score(FULL_TEXT + "\nand more words about it" * 300)
    assert long.score == 95
    assert any("very long" in issue for issue in long.issues)


# --- Outcome ----------------------------------------------------------------


def test_status_threshold():
    assert PASS_THRESHOLD == 70
    text = without("jane.doe@example.com", "+90 555 123 45 67", "linkedin.com/in/janedoe", "EXPERIENCE")
    result = score(text)  # 70 exactly
    assert result.score == 70
    assert result.status == "passed"


# A short, readable PDF that is not a CV (a Git cheat sheet that once scored 70).
NOT_A_CV = """GIT CHEAT SHEET
Git is the open source distributed version control system.
education@example.com
https://example.com/skills/experience
education.example.com/skills
education
Teach and learn better, together.
git clone [url]  retrieve an entire repository from a hosted location via URL
git commit -m "[descriptive message]"  commit your staged content as a snapshot
"""


def test_document_that_is_not_a_cv_cannot_pass():
    result = score(NOT_A_CV, pages=2)
    assert result.score <= NOT_A_CV_MAX_SCORE < PASS_THRESHOLD
    assert result.status == "needs_attention"
    assert "does not look like a CV" in result.issues[0]


def test_article_that_only_mentions_the_section_words_is_not_a_cv():
    article = (
        "This guide from 2024, updated in 2025, explains what our team built and improved for students. "
        "Every student needs education, skills and experience, and this page describes how to get them. "
    ) * 5 + "Contact: team@example.com, +90 555 123 45 67, https://example.com"
    result = score(article)
    assert result.score <= NOT_A_CV_MAX_SCORE
    assert "does not look like a CV" in result.issues[0]


def test_section_words_inside_emails_and_links_do_not_count():
    issues = score(NOT_A_CV.replace("\neducation\n", "\n")).issues
    for name in ("Education", "Experience", "Skills"):
        assert f"No {name} section found." in issues


@pytest.mark.parametrize("piece", ["a-", "1 ", "a.", "a@b", "A\n", "Skills ", " ", "("])
def test_hostile_text_is_checked_quickly(piece):
    started = time.perf_counter()
    score("x" * 200 + piece * 500_000)
    assert time.perf_counter() - started < 3
