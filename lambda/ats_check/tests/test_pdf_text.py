import pytest

from pdf_factory import SAMPLE_CV_LINES, make_pdf
from pdf_text import UnreadablePdf, extract_text


def test_extracts_text_and_page_count():
    text, pages = extract_text(make_pdf([SAMPLE_CV_LINES, ["Page two"]]))
    assert pages == 2
    assert "EXPERIENCE" in text
    assert "Page two" in text


def test_image_only_pdf_has_no_text():
    text, pages = extract_text(make_pdf([[]]))
    assert pages == 1
    assert text.strip() == ""


def test_broken_pdf_raises_unreadable():
    with pytest.raises(UnreadablePdf):
        extract_text(b"%PDF-1.4\nthis is not really a pdf")
