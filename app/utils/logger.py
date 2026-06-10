"""Loguru-based structured logger for the resume-parser service."""

import sys
from contextvars import ContextVar
from typing import Optional

from loguru import logger

# ── Context variable for per-request document_id binding ─────────────────────
_document_id_ctx: ContextVar[Optional[str]] = ContextVar(
    "_document_id_ctx", default=None
)


def _document_id_patcher(record: dict) -> None:  # type: ignore[type-arg]
    """Inject the current document_id from context into every log record."""
    record["extra"].setdefault("document_id", _document_id_ctx.get() or "-")


def setup_logger() -> None:
    """Configure loguru with structured JSON-friendly output.

    Call once at application startup (main.py lifespan).
    """
    logger.remove()
    logger.add(
        sys.stdout,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
            "doc={extra[document_id]} | "
            "<level>{message}</level>"
        ),
        level="INFO",
        colorize=True,
        backtrace=True,
        diagnose=True,
    )
    logger.configure(patcher=_document_id_patcher)  # type: ignore[arg-type]


def bind_document_id(document_id: str):
    """Return a context-bound logger that tags every message with document_id.

    Usage::

        doc_logger = bind_document_id("abc-123")
        doc_logger.info("Processing started")
    """
    return logger.bind(document_id=document_id)


def set_document_context(document_id: str) -> None:
    """Set the document_id for the current async context (e.g. in middleware)."""
    _document_id_ctx.set(document_id)


# Re-export the configured logger so callers can do:
#   from app.utils.logger import logger
__all__ = ["logger", "setup_logger", "bind_document_id", "set_document_context"]
