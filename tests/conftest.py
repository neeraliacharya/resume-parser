"""Shared pytest fixtures for the resume-parser test suite."""

import io
import json

import fitz  # pymupdf==1.23.8
import pytest
from docx import Document  # python-docx==1.1.0

# ── Sample resume text ────────────────────────────────────────────────────────

SAMPLE_TEXT = (
    "Jane Smith\n"
    "jane@example.com | +1-555-0100 | San Francisco, CA\n\n"
    "EXPERIENCE\n"
    "Senior Software Engineer — Acme Corp (Jan 2020 – Present)\n"
    "  - Built REST APIs with FastAPI and Python\n"
    "  - Mentored a team of four junior engineers\n\n"
    "EDUCATION\n"
    "MIT — B.Sc. Computer Science, 2019\n\n"
    "SKILLS\n"
    "Python, FastAPI, Docker, PostgreSQL, Redis\n\n"
    "CERTIFICATIONS\n"
    "AWS Solutions Architect — Amazon, 2021"
)

# A JSON string that is valid against ``ResumeData``.
VALID_RESUME_JSON: str = json.dumps(
    {
        "contact": {
            "name": "Jane Smith",
            "email": "jane@example.com",
            "phone": "+1-555-0100",
            "location": "San Francisco, CA",
            "linkedin": None,
            "website": None,
        },
        "summary": "Experienced software engineer with 5 years in backend development.",
        "work_experience": [
            {
                "company": "Acme Corp",
                "role": "Senior Software Engineer",
                "start_date": "Jan 2020",
                "end_date": "Present",
                "duration": None,
                "responsibilities": [
                    "Built REST APIs using FastAPI",
                    "Mentored junior engineers",
                ],
            }
        ],
        "education": [
            {
                "institution": "MIT",
                "degree": "B.Sc.",
                "field_of_study": "Computer Science",
                "year": "2019",
            }
        ],
        "skills": ["Python", "FastAPI", "Docker", "PostgreSQL"],
        "certifications": [
            {"name": "AWS Solutions Architect", "issuer": "Amazon", "year": "2021"}
        ],
    }
)


# ── File byte fixtures ────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def sample_pdf_bytes() -> bytes:
    """Minimal single-page PDF with readable text, created via PyMuPDF."""
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((50, 72), SAMPLE_TEXT, fontsize=11)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


@pytest.fixture(scope="session")
def sample_docx_bytes() -> bytes:
    """Minimal DOCX with readable text, created via python-docx."""
    doc = Document()
    for line in SAMPLE_TEXT.splitlines():
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


@pytest.fixture(scope="session")
def empty_pdf_bytes() -> bytes:
    """A valid PDF file whose single page contains no text (blank page).

    Represents a scanned-image PDF with no embedded text layer.
    """
    doc = fitz.open()
    doc.new_page()  # no insert_text → no text layer
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes
