"""FastAPI application — entry point, lifespan, routes, and exception handlers.

Every error path returns the same ``ErrorResponse`` shape; no mix of FastAPI's
default ``{"detail": [...]}`` and our own envelope.
"""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from loguru import logger

from app.config import settings
from app.models import ErrorResponse, Status, UploadResponse
from app.services.llm_service import LLMExtractionError, extract_resume
from app.services.parser import EmptyDocumentError, UnsupportedFileTypeError, extract_text
from app.storage import get_resume, init_db, save_resume
from app.utils.logger import setup_logger


# ── Web-layer exception ───────────────────────────────────────────────────────

class ResumeNotFoundError(KeyError):
    """Raised when ``storage.get_resume()`` returns ``None`` for a document_id.

    Defined here as a web-layer concern (it only arises in route handlers).
    Can be moved to ``app/errors.py`` if centralising all custom exceptions.
    """

    def __init__(self, document_id: str) -> None:
        super().__init__(f"No resume found with document_id='{document_id}'.")
        self.document_id = document_id


# ── Lifespan ──────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):  # noqa: ARG001
    """Configure logging, storage directories, and the SQLite schema on startup."""
    setup_logger()
    os.makedirs(settings.upload_dir, exist_ok=True)
    init_db()
    logger.info(
        "Resume Parser API started | provider={provider} db={db}",
        provider=settings.llm_provider,
        db=settings.db_path,
    )
    yield
    logger.info("Resume Parser API shutting down")


# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Resume Parser API",
    description=(
        "Upload PDF or DOCX resumes and get back structured JSON "
        "extracted by an LLM. Interactive docs at **/docs**."
    ),
    version="0.1.0",
    lifespan=lifespan,
)


# ── Shared helper ─────────────────────────────────────────────────────────────

def _error_response(status_code: int, detail: str) -> JSONResponse:
    """Build a ``JSONResponse`` whose body is always an ``ErrorResponse``."""
    return JSONResponse(
        status_code=status_code,
        content=ErrorResponse(detail=detail, status_code=status_code).model_dump(),
    )


# ── Exception handlers ────────────────────────────────────────────────────────

@app.exception_handler(UnsupportedFileTypeError)
async def handle_unsupported_file_type(
    request: Request, exc: UnsupportedFileTypeError
) -> JSONResponse:
    """Map ``UnsupportedFileTypeError`` → HTTP 415."""
    logger.warning("415 UnsupportedFileType: {msg}", msg=str(exc))
    return _error_response(415, str(exc))


@app.exception_handler(EmptyDocumentError)
async def handle_empty_document(
    request: Request, exc: EmptyDocumentError
) -> JSONResponse:
    """Map ``EmptyDocumentError`` → HTTP 422."""
    logger.warning("422 EmptyDocument: {msg}", msg=str(exc))
    return _error_response(422, str(exc))


@app.exception_handler(LLMExtractionError)
async def handle_llm_error(
    request: Request, exc: LLMExtractionError
) -> JSONResponse:
    """Map ``LLMExtractionError`` → HTTP 502."""
    logger.error("502 LLMExtractionError: {msg}", msg=str(exc))
    return _error_response(502, str(exc))


@app.exception_handler(ResumeNotFoundError)
async def handle_not_found(
    request: Request, exc: ResumeNotFoundError
) -> JSONResponse:
    """Map ``ResumeNotFoundError`` → HTTP 404."""
    logger.info("404 ResumeNotFound: {msg}", msg=str(exc))
    return _error_response(404, str(exc))


@app.exception_handler(HTTPException)
async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
    """Wrap all ``HTTPException`` (including 413) in the uniform ``ErrorResponse`` shape."""
    logger.warning("{code} HTTPException: {msg}", code=exc.status_code, msg=exc.detail)
    return _error_response(exc.status_code, str(exc.detail))


@app.exception_handler(RequestValidationError)
async def handle_request_validation(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Override FastAPI's default ``{"detail": [...]}`` shape for 422 errors.

    Collapses the list of validation errors into a single human-readable string
    so the client always sees an ``ErrorResponse``.
    """
    detail = "; ".join(
        f"{'.'.join(str(loc) for loc in err['loc'])}: {err['msg']}"
        for err in exc.errors()
    )
    logger.warning("422 RequestValidationError: {detail}", detail=detail)
    return _error_response(422, f"Request validation failed: {detail}")


@app.exception_handler(Exception)
async def handle_unexpected(request: Request, exc: Exception) -> Response:
    """Catch-all handler — logs the full traceback but never exposes it to clients."""
    logger.exception(
        "500 Unexpected error on {method} {url}: {exc}",
        method=request.method,
        url=str(request.url),
        exc=repr(exc),
    )
    return _error_response(500, "An unexpected error occurred. Please try again.")


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get(
    "/health",
    tags=["Health"],
    summary="Liveness check",
    response_description="Service is running",
)
async def health() -> dict[str, str]:
    """Return ``{"status": "ok"}`` when the service is accepting requests."""
    return {"status": "ok"}


@app.post(
    "/api/upload",
    response_model=UploadResponse,
    status_code=200,
    tags=["Resume"],
    summary="Upload and parse a resume",
    responses={
        413: {"model": ErrorResponse, "description": "File exceeds size limit"},
        415: {"model": ErrorResponse, "description": "Unsupported file type (.pdf and .docx only)"},
        422: {"model": ErrorResponse, "description": "No extractable text found in document"},
        502: {"model": ErrorResponse, "description": "LLM extraction failed after repair retry"},
        500: {"model": ErrorResponse, "description": "Unexpected server error"},
    },
)
async def upload_resume(file: UploadFile = File(...)) -> UploadResponse:
    """Accept a PDF or DOCX resume, extract structured data via LLM, and store it.

    **Processing flow**:
    1. Validate file extension (.pdf / .docx).
    2. Read file bytes.
    3. Enforce the configured size limit.
    4. Generate a unique ``document_id`` (UUID4).
    5. Persist the raw file to ``upload_dir/{document_id}{ext}`` **before**
       extraction so the original artifact always exists on disk.
    6. Extract plain text (PyMuPDF for PDF, python-docx for DOCX).
    7. Send text to the configured LLM provider; validate response against
       ``ResumeData``; retry once on failure.
    8. Save result to SQLite and return ``UploadResponse``.
    """
    filename: str = file.filename or "upload"

    # ── 1. Validate extension before reading bytes ────────────────────────────
    # Uses the same UnsupportedFileTypeError the parser raises, so one handler
    # covers both the route guard and any parser-level type check.
    ext: str = Path(filename).suffix.lower()  # includes the dot, e.g. ".pdf"
    if ext not in (".pdf", ".docx"):
        raise UnsupportedFileTypeError(ext.lstrip("."))

    # ── 2. Read bytes once ────────────────────────────────────────────────────
    file_bytes: bytes = await file.read()

    # ── 3. Enforce size limit ─────────────────────────────────────────────────
    size_limit: int = settings.max_file_size_mb * 1024 * 1024
    if len(file_bytes) > size_limit:
        raise HTTPException(
            status_code=413,
            detail=(
                f"File '{filename}' is {len(file_bytes) / 1_048_576:.1f} MB "
                f"which exceeds the {settings.max_file_size_mb} MB limit."
            ),
        )

    # ── 4. Allocate document_id; bind to all log records for this request ─────
    document_id: str = str(uuid4())

    with logger.contextualize(document_id=document_id):
        logger.info(
            "Upload received filename={fn} size={size}B ext={ext}",
            fn=filename,
            size=len(file_bytes),
            ext=ext,
        )

        # ── 5. Persist raw file before extraction ─────────────────────────────
        upload_path: Path = settings.upload_dir / f"{document_id}{ext}"
        upload_path.write_bytes(file_bytes)
        logger.info("Raw file saved path={path}", path=upload_path)

        # ── 6-7. Extract text → LLM (blocking; production: offload to threadpool/worker)
        try:
            text: str = extract_text(file_bytes, filename)
            resume_data = extract_resume(text, document_id)
        except (EmptyDocumentError, LLMExtractionError) as exc:
            save_resume(document_id, filename, Status.FAILED)
            logger.warning(
                "Extraction failed, saved status=FAILED reason={exc}", exc=repr(exc)
            )
            raise
        except Exception as exc:
            save_resume(document_id, filename, Status.FAILED)
            logger.exception("Unexpected extraction error: {exc}", exc=repr(exc))
            raise

        # ── 8. Persist and return ─────────────────────────────────────────────
        save_resume(document_id, filename, Status.COMPLETED, resume_data)
        logger.info("Extraction complete status=COMPLETED")

        return UploadResponse(
            document_id=document_id,
            filename=filename,
            status=Status.COMPLETED,
            data=resume_data,
        )


@app.get(
    "/api/resume/{document_id}",
    response_model=UploadResponse,
    tags=["Resume"],
    summary="Retrieve a previously parsed resume",
    responses={
        404: {"model": ErrorResponse, "description": "Document not found"},
    },
)
async def get_resume_by_id(document_id: str) -> UploadResponse:
    """Return the extracted resume data for a previously uploaded document.

    Raises ``ResumeNotFoundError`` (→ HTTP 404) when the ``document_id`` has
    no matching record in the database.
    """
    with logger.contextualize(document_id=document_id):
        logger.info("Lookup for document_id={doc_id}", doc_id=document_id)

        record = get_resume(document_id)
        if record is None:
            raise ResumeNotFoundError(document_id)

        filename, status, resume_data = record
        logger.info("Returning stored record status={status}", status=status.value)

        return UploadResponse(
            document_id=document_id,
            filename=filename,
            status=status,
            data=resume_data,
        )
