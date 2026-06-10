"""Application configuration loaded from environment / .env file."""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central config for the resume-parser service.

    All values are read from environment variables or a `.env` file in the
    working directory.  API keys are never hardcoded here.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── LLM provider ─────────────────────────────────────────────────────────
    llm_provider: str = Field(
        default="groq",
        description="Active LLM backend. One of: groq | gemini | openai | anthropic | ollama",
    )

    # Groq (OpenAI-compatible, fast inference)
    groq_api_key: str = Field(default="", description="Groq API key")
    groq_model: str = Field(
        default="llama-3.3-70b-versatile",
        description="Groq model name",
    )

    # Gemini (Google, OpenAI-compatible endpoint)
    gemini_api_key: str = Field(default="", description="Google Gemini API key")
    gemini_model: str = Field(
        default="gemini-2.0-flash",
        description="Gemini model name",
    )

    # OpenAI
    openai_api_key: str = Field(default="", description="OpenAI secret key")
    openai_model: str = Field(default="gpt-4o-mini", description="OpenAI model name")

    # Anthropic
    anthropic_api_key: str = Field(default="", description="Anthropic secret key")
    anthropic_model: str = Field(
        default="claude-3-haiku-20240307",
        description="Anthropic model name",
    )

    # Ollama
    ollama_host: str = Field(
        default="http://localhost:11434",
        description="Base URL for the Ollama server",
    )
    ollama_model: str = Field(default="llama2", description="Ollama model name")

    # ── Storage ───────────────────────────────────────────────────────────────
    upload_dir: Path = Field(
        default=Path("data/uploads"),
        description="Directory where raw uploaded files are persisted",
    )
    db_path: Path = Field(
        default=Path("data/resumes.db"),
        description="Path to the SQLite database file",
    )

    # ── Validation ────────────────────────────────────────────────────────────
    max_file_size_mb: int = Field(
        default=10,
        description="Maximum accepted upload size in megabytes",
    )

    @property
    def max_file_size_bytes(self) -> int:
        """Return max file size converted to bytes."""
        return self.max_file_size_mb * 1024 * 1024


# Module-level singleton — import this everywhere.
settings = Settings()

# Ensure storage directories exist at import time.
settings.upload_dir.mkdir(parents=True, exist_ok=True)
settings.db_path.parent.mkdir(parents=True, exist_ok=True)
