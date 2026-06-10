"""Resume text extraction from PDF and DOCX files.

Uses:
  pymupdf==1.23.8  (import fitz)  — PDF text extraction
  python-docx==1.1.0              — DOCX text extraction

Custom exceptions are defined here so that ``main.py`` can import and handle
them from the same module that raises them (one exception, one handler).
"""

import io
from pathlib import Path

import fitz  # pymupdf==1.23.8
from docx import Document  # python-docx==1.1.0

from app.utils.logger import logger


# ── Custom exceptions ─────────────────────────────────────────────────────────

class UnsupportedFileTypeError(ValueError):
    """Raised when an uploaded file's extension is not .pdf or .docx.

    Raised both by the route (early extension guard) and by ``extract_text``
    so that a single ``@app.exception_handler`` covers both paths.
    """

    def __init__(self, extension: str) -> None:
        super().__init__(
            f"Unsupported file type '.{extension}'. Only PDF and DOCX are accepted."
        )
        self.extension = extension


class EmptyDocumentError(ValueError):
    """Raised when text extraction yields no usable content.

    Typical cause: a scanned image PDF with no embedded text layer.
    """

    def __init__(self, filename: str) -> None:
        super().__init__(
            f"No text could be extracted from '{filename}'. "
            "The file may be a scanned image without a text layer."
        )
        self.filename = filename


# ── Internal extraction helpers ───────────────────────────────────────────────

# Accepted extensions mapped to their handler names (for log clarity).
_SUPPORTED: dict[str, str] = {
    "pdf": "PyMuPDF",
    "docx": "python-docx",
}


def _extract_from_pdf(file_bytes: bytes) -> str:
    """Extract plain text from a PDF using PyMuPDF (fitz).

    Args:
        file_bytes: Raw bytes of the PDF file.

    Returns:
        Concatenated text from every page, newline-separated.
    """
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    pages: list[str] = []
    for page in doc:
        pages.append(page.get_text())
    doc.close()
    return "\n".join(pages)


def _extract_from_docx(file_bytes: bytes) -> str:
    """Extract plain text from a DOCX file using python-docx.

    Preserves paragraph breaks; table cells are joined with pipes.

    Args:
        file_bytes: Raw bytes of the DOCX file.

    Returns:
        Concatenated text from all paragraphs and table cells.
    """
    doc = Document(io.BytesIO(file_bytes))
    parts: list[str] = []

    for para in doc.paragraphs:
        if para.text.strip():
            parts.append(para.text)

    for table in doc.tables:
        for row in table.rows:
            row_text = " | ".join(
                cell.text.strip() for cell in row.cells if cell.text.strip()
            )
            if row_text:
                parts.append(row_text)

    return "\n".join(parts)


# ── Public API ────────────────────────────────────────────────────────────────

def extract_text(file_bytes: bytes, filename: str) -> str:
    """Dispatch text extraction based on the file extension.

    Args:
        file_bytes: Raw bytes of the uploaded file.
        filename:   Original filename used solely for extension detection and
                    error messages.

    Returns:
        Non-empty extracted text string.

    Raises:
        UnsupportedFileTypeError: If the extension is not .pdf or .docx.
        EmptyDocumentError:       If extraction succeeds but yields no text
                                  (e.g. a scanned image PDF).
    """
    ext = Path(filename).suffix.lstrip(".").lower()

    if ext not in _SUPPORTED:
        logger.warning(
            "Rejected unsupported file type ext={ext} filename={filename}",
            ext=ext,
            filename=filename,
        )
        raise UnsupportedFileTypeError(ext)

    logger.info(
        "Extracting text via {lib} from '{filename}'",
        lib=_SUPPORTED[ext],
        filename=filename,
    )

    text = _extract_from_pdf(file_bytes) if ext == "pdf" else _extract_from_docx(file_bytes)

    if not text.strip():
        logger.warning("Empty extraction result for '{filename}'", filename=filename)
        raise EmptyDocumentError(filename)

    logger.info(
        "Extracted {chars} characters from '{filename}'",
        chars=len(text),
        filename=filename,
    )
    return text
