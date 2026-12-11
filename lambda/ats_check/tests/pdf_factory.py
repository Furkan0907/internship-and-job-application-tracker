"""Builds tiny but valid PDF files for tests and smoke checks, without extra libraries."""


def _escape(line: str) -> str:
    return line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(pages: list[list[str]]) -> bytes:
    """Return PDF bytes with one page per item; each item is the list of text lines on that page.

    A page with no lines has no text at all, which is how a scanned (image-only) CV looks
    to a text extractor.
    """
    objects: dict[int, str] = {
        1: "<< /Type /Catalog /Pages 2 0 R >>",
        3: "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }
    page_ids = []
    next_id = 4
    for lines in pages:
        content = "BT /F1 11 Tf 14 TL 50 750 Td\n"
        content += "".join(f"({_escape(line)}) Tj T*\n" for line in lines)
        content += "ET"
        content_id, page_id = next_id, next_id + 1
        next_id += 2
        objects[content_id] = (
            f"<< /Length {len(content.encode('latin-1'))} >>\nstream\n{content}\nendstream"
        )
        objects[page_id] = (
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>"
        )
        page_ids.append(page_id)

    kids = " ".join(f"{p} 0 R" for p in page_ids)
    objects[2] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>"

    out = bytearray(b"%PDF-1.4\n")
    offsets = {}
    for obj_id in sorted(objects):
        offsets[obj_id] = len(out)
        out += f"{obj_id} 0 obj\n{objects[obj_id]}\nendobj\n".encode("latin-1")

    xref_at = len(out)
    size = max(objects) + 1
    out += f"xref\n0 {size}\n0000000000 65535 f \n".encode()
    for obj_id in range(1, size):
        out += f"{offsets[obj_id]:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n".encode()
    return bytes(out)


SAMPLE_CV_LINES = [
    "Jane Doe",
    "jane.doe@example.com | +90 555 123 45 67 | linkedin.com/in/janedoe | Istanbul",
    "",
    "EDUCATION",
    "BSc Computer Engineering, Example University, 09/2023 - 06/2027",
    "Relevant courses: data structures, databases, operating systems, cloud computing",
    "",
    "EXPERIENCE",
    "Software Engineering Intern, Example Corp, 06/2025 - 09/2025",
    "- Built a REST API with Python and deployed it on a cloud platform.",
    "- Wrote unit tests and improved build times by thirty percent.",
    "- Presented the results to the product team every two weeks.",
    "",
    "PROJECTS",
    "Campus Events, a web application for student clubs",
    "- Designed the database and developed the sign-in and search pages.",
    "- Automated the deployment, so every merged change goes live in minutes.",
    "",
    "SKILLS",
    "Python, JavaScript, SQL, Terraform, Docker, Git, Linux",
]
