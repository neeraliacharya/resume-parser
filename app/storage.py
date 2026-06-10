"""SQLite storage layer for parsed resume data."""

import sqlite3
from contextlib import contextmanager
from typing import Generator, Optional

from app.config import settings
from app.models import ResumeData, Status
from app.utils.logger import logger


# ── Connection helper ─────────────────────────────────────────────────────────

@contextmanager
def _get_connection() -> Generator[sqlite3.Connection, None, None]:
    """Yield a SQLite connection with row_factory and WAL mode enabled."""
    conn = sqlite3.connect(str(settings.db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ── Schema ────────────────────────────────────────────────────────────────────

def init_db() -> None:
    """Create the resumes table if it does not already exist.

    Safe to call multiple times (idempotent).
    """
    with _get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS resumes (
                document_id TEXT PRIMARY KEY,
                filename    TEXT NOT NULL,
                status      TEXT NOT NULL,
                data_json   TEXT,
                created_at  TEXT DEFAULT (datetime('now'))
            )
            """
        )
    logger.info("Database initialised at {path}", path=settings.db_path)


# ── Write ─────────────────────────────────────────────────────────────────────

def save_resume(
    document_id: str,
    filename: str,
    status: Status,
    data: Optional[ResumeData] = None,
) -> None:
    """Persist a parsed resume record to SQLite.

    Args:
        document_id: UUID string that uniquely identifies the upload.
        filename:    Original filename supplied by the client.
        status:      Current processing status.
        data:        Structured extraction result; None when status is failed.
    """
    data_json: Optional[str] = data.model_dump_json() if data is not None else None

    with _get_connection() as conn:
        conn.execute(
            """
            INSERT INTO resumes (document_id, filename, status, data_json)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(document_id) DO UPDATE SET
                status   = excluded.status,
                data_json = excluded.data_json
            """,
            (document_id, filename, status.value, data_json),
        )

    logger.info(
        "Saved resume document_id={doc_id} status={status}",
        doc_id=document_id,
        status=status.value,
    )


# ── Read ──────────────────────────────────────────────────────────────────────

def get_resume(document_id: str) -> Optional[tuple[str, Status, Optional[ResumeData]]]:
    """Retrieve a stored resume record by document_id.

    Returns:
        A tuple of (filename, status, ResumeData | None), or None if not found.
    """
    with _get_connection() as conn:
        row = conn.execute(
            "SELECT filename, status, data_json FROM resumes WHERE document_id = ?",
            (document_id,),
        ).fetchone()

    if row is None:
        return None

    filename: str = row["filename"]
    status = Status(row["status"])
    data: Optional[ResumeData] = None

    if row["data_json"]:
        data = ResumeData.model_validate_json(row["data_json"])

    return filename, status, data
