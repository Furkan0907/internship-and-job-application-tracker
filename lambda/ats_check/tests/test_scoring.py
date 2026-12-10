from scoring import PASS_THRESHOLD, score_cv

FULL_TEXT = """Jane Doe
jane.doe@example.com | +90 555 123 45 67 | Istanbul
EDUCATION
BSc Computer Engineering, Example University, 2023 - 2027
EXPERIENCE
Software Engineering Intern, Example Corp, Summer 2025
Built a REST API with Python and deployed it on a cloud platform.
Wrote unit tests and improved build times by thirty percent.
SKILLS
Python, JavaScript, SQL, Terraform, Docker, Git, Linux
"""

ONE_MB = 1024 * 1024


def test_complete_cv_gets_full_score_and_passes():
    result = score_cv(FULL_TEXT, page_count=1, size_bytes=200_000)
    assert result.score == 100
    assert result.issues == []
    assert result.status == "passed"


def test_empty_text_is_flagged_as_scanned_and_skips_text_checks():
    result = score_cv("", page_count=1, size_bytes=200_000)
    # only page count (15) and file size (5) can still score
    assert result.score == 20
    assert result.status == "needs_attention"
    assert any("scanned" in issue for issue in result.issues)
    assert not any("email" in issue.lower() for issue in result.issues)


def test_short_text_counts_as_not_extractable():
    result = score_cv("Jane Doe jane@example.com", page_count=1, size_bytes=1000)
    assert result.score == 20


def test_missing_skills_section_costs_ten_points():
    text = FULL_TEXT.replace("SKILLS", "TOOLS")
    result = score_cv(text, page_count=1, size_bytes=1000)
    assert result.score == 90
    assert result.issues == ["No Skills section found."]


def test_missing_contact_details_reported():
    text = FULL_TEXT.replace("jane.doe@example.com | +90 555 123 45 67 | Istanbul", "Istanbul")
    result = score_cv(text, page_count=1, size_bytes=1000)
    assert result.score == 80
    assert "No email address found." in result.issues
    assert "No phone number found." in result.issues


def test_page_count_rules():
    assert score_cv(FULL_TEXT, page_count=2, size_bytes=1000).score == 100
    assert score_cv(FULL_TEXT, page_count=3, size_bytes=1000).score == 92
    assert score_cv(FULL_TEXT, page_count=5, size_bytes=1000).score == 85


def test_large_file_loses_size_points():
    result = score_cv(FULL_TEXT, page_count=1, size_bytes=3 * ONE_MB)
    assert result.score == 95
    assert any("2 MB" in issue for issue in result.issues)


def test_turkish_section_headings_are_recognised():
    text = (
        FULL_TEXT.replace("EDUCATION", "EĞİTİM")
        .replace("EXPERIENCE", "DENEYİM")
        .replace("SKILLS", "YETENEKLER")
    )
    assert score_cv(text, page_count=1, size_bytes=1000).score == 100


def test_internship_heading_counts_as_experience():
    text = FULL_TEXT.replace("EXPERIENCE", "STAJ")
    assert score_cv(text, page_count=1, size_bytes=1000).score == 100


def test_other_phone_formats():
    for phone in ["(555) 123-4567", "0555 123 4567", "+1-202-555-0143"]:
        text = FULL_TEXT.replace("+90 555 123 45 67", phone)
        assert "No phone number found." not in score_cv(text, 1, 1000).issues, phone


def test_year_ranges_are_not_mistaken_for_phone_numbers():
    text = FULL_TEXT.replace("+90 555 123 45 67", "")
    assert "No phone number found." in score_cv(text, 1, 1000).issues


def test_garbled_text_fails_character_ratio_check():
    garbled = FULL_TEXT + ("|| •• ▪▪ ## ~~ " * 60)
    result = score_cv(garbled, page_count=1, size_bytes=1000)
    assert result.score == 95
    assert any("unreadable characters" in issue for issue in result.issues)


def test_status_threshold():
    assert PASS_THRESHOLD == 70
    text = FULL_TEXT.replace("EDUCATION", "-").replace("EXPERIENCE", "-").replace("SKILLS", "-")
    result = score_cv(text, page_count=1, size_bytes=1000)  # 70 exactly
    assert result.score == 70
    assert result.status == "passed"
