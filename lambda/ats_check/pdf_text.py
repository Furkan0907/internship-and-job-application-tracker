"""Text extraction from PDF bytes."""

import io
import logging

from pypdf import PdfReader

# pypdf logs every recoverable problem in a malformed file; keep Lambda logs readable.
logging.getLogger("pypdf").setLevel(logging.ERROR)


class UnreadablePdf(Exception):
    """The file starts like a PDF but cannot be parsed."""


def extract_text(pdf_bytes: bytes) -> tuple[str, int]:
    """Return (text, page_count)."""
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        pages = reader.pages
        text = "\n".join((page.extract_text() or "") for page in pages)
        return text, len(pages)
    except Exception as exc:  # pypdf raises many different error types
        raise UnreadablePdf(str(exc)) from exc
