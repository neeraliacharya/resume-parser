"""Unit tests for app/services/parser.py.

Tests cover the public ``extract_text`` function and both custom exceptions.
No LLM calls or network access.
"""

import pytest

from app.services.parser import (
    EmptyDocumentError,
    UnsupportedFileTypeError,
    extract_text,
)


class TestExtractTextPDF:
    def test_returns_non_empty_string(self, sample_pdf_bytes: bytes) -> None:
        text = extract_text(sample_pdf_bytes, "resume.pdf")
        assert isinstance(text, str)
        assert text.strip()

    def test_contains_expected_content(self, sample_pdf_bytes: bytes) -> None:
        text = extract_text(sample_pdf_bytes, "resume.pdf")
        assert "Jane Smith" in text

    def test_case_insensitive_extension(self, sample_pdf_bytes: bytes) -> None:
        """Extension matching must be case-insensitive (.PDF == .pdf)."""
        text = extract_text(sample_pdf_bytes, "RESUME.PDF")
        assert text.strip()

    def test_mixed_case_filename(self, sample_pdf_bytes: bytes) -> None:
        text = extract_text(sample_pdf_bytes, "My_Resume.Pdf")
        assert text.strip()


class TestExtractTextDOCX:
    def test_returns_non_empty_string(self, sample_docx_bytes: bytes) -> None:
        text = extract_text(sample_docx_bytes, "resume.docx")
        assert isinstance(text, str)
        assert text.strip()

    def test_contains_expected_content(self, sample_docx_bytes: bytes) -> None:
        text = extract_text(sample_docx_bytes, "resume.docx")
        assert "Jane Smith" in text

    def test_case_insensitive_extension(self, sample_docx_bytes: bytes) -> None:
        text = extract_text(sample_docx_bytes, "RESUME.DOCX")
        assert text.strip()


class TestUnsupportedFileType:
    def test_txt_raises(self, sample_pdf_bytes: bytes) -> None:
        with pytest.raises(UnsupportedFileTypeError) as exc_info:
            extract_text(sample_pdf_bytes, "resume.txt")
        assert exc_info.value.extension == "txt"

    def test_png_raises(self, sample_pdf_bytes: bytes) -> None:
        with pytest.raises(UnsupportedFileTypeError) as exc_info:
            extract_text(sample_pdf_bytes, "scan.png")
        assert exc_info.value.extension == "png"

    def test_no_extension_raises(self, sample_pdf_bytes: bytes) -> None:
        """A file with no extension should raise UnsupportedFileTypeError."""
        with pytest.raises(UnsupportedFileTypeError):
            extract_text(sample_pdf_bytes, "resume")

    def test_error_message_includes_extension(self, sample_pdf_bytes: bytes) -> None:
        with pytest.raises(UnsupportedFileTypeError) as exc_info:
            extract_text(sample_pdf_bytes, "cv.odt")
        assert "odt" in str(exc_info.value)


class TestEmptyDocument:
    def test_blank_pdf_raises(self, empty_pdf_bytes: bytes) -> None:
        """A PDF with a blank page (no text layer) must raise EmptyDocumentError."""
        with pytest.raises(EmptyDocumentError) as exc_info:
            extract_text(empty_pdf_bytes, "blank.pdf")
        assert exc_info.value.filename == "blank.pdf"

    def test_error_message_includes_filename(self, empty_pdf_bytes: bytes) -> None:
        with pytest.raises(EmptyDocumentError) as exc_info:
            extract_text(empty_pdf_bytes, "scanned_cv.pdf")
        assert "scanned_cv.pdf" in str(exc_info.value)
