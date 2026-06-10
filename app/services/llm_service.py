"""LLM provider interface and extract_resume orchestration.

Provider versions (from take-home PDF):
  openai==1.3.0
  anthropic==0.7.0
  ollama (unpinned)

``LLMExtractionError`` is defined here so that ``main.py`` imports and handles
it from the same module that raises it.
"""

import json
import re
from typing import Protocol, runtime_checkable

from app.config import settings
from app.models import ResumeData
from app.utils.logger import bind_document_id, logger

# Maximum characters of resume text sent to the LLM.
# ~15 000 chars ≈ 3 750 tokens — leaves room for schema + instructions.
_MAX_TEXT_CHARS: int = 15_000

# JSON schema derived once at module load; embedded in every prompt.
_RESUME_SCHEMA: str = json.dumps(ResumeData.model_json_schema(), indent=2)

_SYSTEM_MESSAGE: str = (
    "You are an expert resume parser. "
    "You return ONLY a valid JSON object — no prose, no markdown fences. "
    "Use null for absent optional fields and [] for absent arrays."
)


# ── Custom exception ──────────────────────────────────────────────────────────

class LLMExtractionError(RuntimeError):
    """Raised when the LLM fails to return valid JSON after the repair retry."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"LLM extraction failed: {reason}")
        self.reason = reason


# ── Provider Protocol ─────────────────────────────────────────────────────────

@runtime_checkable
class LLMProvider(Protocol):
    """Structural interface that every LLM backend must satisfy."""

    def complete(self, prompt: str) -> str:
        """Send *prompt* to the model and return its raw text response.

        Args:
            prompt: Full formatted prompt string (schema + resume text).

        Returns:
            Raw string response from the model (may include JSON fences).
        """
        ...


# ── Concrete providers ────────────────────────────────────────────────────────

class GroqProvider:
    """LLM provider backed by Groq (OpenAI-compatible API, fast inference).

    Uses the existing ``openai`` package pointed at Groq's base URL.
    JSON mode is enforced via ``response_format={"type": "json_object"}``.
    """

    _BASE_URL = "https://api.groq.com/openai/v1"

    def __init__(self) -> None:
        from openai import OpenAI  # reuse openai==1.3.0 — no extra dependency

        if not settings.groq_api_key:
            raise ValueError("GROQ_API_KEY is not set. Add it to your .env file.")
        self._client = OpenAI(api_key=settings.groq_api_key, base_url=self._BASE_URL)
        self._model = settings.groq_model

    def complete(self, prompt: str) -> str:
        """Call Groq chat completions and return the assistant content."""
        response = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": _SYSTEM_MESSAGE},
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0,
        )
        return response.choices[0].message.content or ""


class GeminiProvider:
    """LLM provider backed by Google Gemini (OpenAI-compatible endpoint).

    Uses the existing ``openai`` package pointed at Gemini's REST base URL.
    """

    _BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"

    def __init__(self) -> None:
        from openai import OpenAI  # reuse openai==1.3.0 — no extra dependency

        if not settings.gemini_api_key:
            raise ValueError("GEMINI_API_KEY is not set. Add it to your .env file.")
        self._client = OpenAI(api_key=settings.gemini_api_key, base_url=self._BASE_URL)
        self._model = settings.gemini_model

    def complete(self, prompt: str) -> str:
        """Call Gemini chat completions and return the assistant content."""
        response = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": _SYSTEM_MESSAGE},
                {"role": "user", "content": prompt},
            ],
            temperature=0,
        )
        return response.choices[0].message.content or ""


class OpenAIProvider:
    """LLM provider backed by OpenAI chat completions (openai==1.3.0).

    Uses ``response_format={"type": "json_object"}`` to enforce JSON output
    and ``temperature=0`` for deterministic extraction.
    """

    def __init__(self) -> None:
        from openai import OpenAI  # openai==1.3.0

        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY is not set. Add it to your .env file.")
        self._client = OpenAI(api_key=settings.openai_api_key)
        self._model = settings.openai_model

    def complete(self, prompt: str) -> str:
        """Call OpenAI chat completions and return the assistant content."""
        response = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": _SYSTEM_MESSAGE},
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0,
        )
        return response.choices[0].message.content or ""


class AnthropicProvider:
    """LLM provider backed by Anthropic Messages API (anthropic==0.7.0)."""

    def __init__(self) -> None:
        from anthropic import Anthropic  # anthropic==0.7.0

        if not settings.anthropic_api_key:
            raise ValueError("ANTHROPIC_API_KEY is not set. Add it to your .env file.")
        self._client = Anthropic(api_key=settings.anthropic_api_key)
        self._model = settings.anthropic_model

    def complete(self, prompt: str) -> str:
        """Call Anthropic Messages and return the assistant text block."""
        response = self._client.messages.create(
            model=self._model,
            max_tokens=4096,
            system=_SYSTEM_MESSAGE,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.content[0].text


class OllamaProvider:
    """LLM provider backed by a local Ollama server (ollama, unpinned).

    Passes ``format='json'`` so the model is constrained to JSON output.
    """

    def __init__(self) -> None:
        import ollama as _ollama  # noqa: F401 — validate import at init time

        self._model = settings.ollama_model

    def complete(self, prompt: str) -> str:
        """Chat with the local Ollama model and return the assistant content."""
        import ollama

        response = ollama.chat(
            model=self._model,
            messages=[
                {"role": "system", "content": _SYSTEM_MESSAGE},
                {"role": "user", "content": prompt},
            ],
            format="json",
        )
        # ollama returns a dict; content lives at response["message"]["content"]
        return response["message"]["content"]


# ── Factory ───────────────────────────────────────────────────────────────────

def get_provider() -> LLMProvider:
    """Return the configured LLM provider instance.

    Provider is selected by ``settings.llm_provider`` (openai | anthropic | ollama).

    Raises:
        ValueError: If the configured provider name is unknown.
    """
    provider_name = settings.llm_provider.lower()
    providers: dict[str, type] = {
        "groq": GroqProvider,
        "gemini": GeminiProvider,
        "openai": OpenAIProvider,
        "anthropic": AnthropicProvider,
        "ollama": OllamaProvider,
    }
    if provider_name not in providers:
        raise ValueError(
            f"Unknown LLM provider '{provider_name}'. "
            f"Must be one of: {', '.join(providers)}"
        )
    logger.info("Initialising LLM provider: {name}", name=provider_name)
    return providers[provider_name]()


# ── URL pre-extraction ────────────────────────────────────────────────────────

# Matches http/https URLs and common bare-domain patterns (linkedin.com/in/...,
# github.com/..., www.xxx.yyy/..., etc.).
_URL_RE = re.compile(
    r"""(?:https?://[^\s<>"'\)]+|(?:www|linkedin|github|medium|kaggle|twitter|x)\.[-a-z0-9.]{2,}/[^\s<>"'\)]*)""",
    re.IGNORECASE,
)


def _extract_urls(text: str) -> list[str]:
    """Return every unique URL found in *text*, order-preserved.

    Uses a broad regex so no URL is missed.  The LLM is then asked only to
    *categorise* these pre-discovered URLs rather than search for them itself.
    """
    seen: set[str] = set()
    result: list[str] = []
    for match in _URL_RE.finditer(text):
        url = match.group(0).rstrip(".,;:)")  # strip trailing punctuation
        if url not in seen:
            seen.add(url)
            result.append(url)
    return result


# ── Prompt helpers ────────────────────────────────────────────────────────────

def _build_extraction_prompt(resume_text: str) -> str:
    """Build the structured extraction prompt embedding the ResumeData schema.

    URLs are pre-extracted with regex and injected as an explicit list so the
    LLM only has to categorise them, not discover them.
    """
    truncated = resume_text[:_MAX_TEXT_CHARS]
    if len(resume_text) > _MAX_TEXT_CHARS:
        truncated += "\n[... text truncated ...]"

    # Pre-extract all URLs from the full (un-truncated) text.
    all_urls = _extract_urls(resume_text)
    if all_urls:
        url_hint = (
            "GUARANTEED URLS — every URL found in this document (assign each to "
            "the correct field; put unrecognised ones in contact.other_links):\n"
            + "\n".join(f"  - {u}" for u in all_urls)
        )
    else:
        url_hint = ""

    return (
        "Extract ALL resume information from the text below and return a single "
        "JSON object that strictly matches this schema:\n\n"
        f"{_RESUME_SCHEMA}\n\n"
        "Critical rules — read carefully before extracting:\n\n"
        "NO HALLUCINATION — only extract what is explicitly written:\n"
        "- NEVER invent, infer, or guess entries that are not literally present "
        "in the resume text. If a job title, company, or project is not written "
        "in the document, do not add it.\n"
        "- A work_experience entry must have its own explicit job title AND its "
        "own date range written in the resume. If you see one job title with one "
        "date range at a company, output exactly ONE work_experience entry — no "
        "more, even if the company appears elsewhere in the document.\n\n"
        "COMPLETENESS — never merge or drop real entries:\n"
        "- Every job/role that IS explicitly listed with its own title and dates "
        "must appear as its own object in 'work_experience'. Do NOT merge two "
        "different listed roles into one.\n"
        "- Every project that IS explicitly listed must appear as its own object "
        "in 'projects'. Do NOT drop or merge any.\n"
        "- Count the distinct entries in the resume text before writing JSON and "
        "make the counts match exactly.\n\n"
        "PROJECT NAMES within work experience:\n"
        "- For each work_experience entry, look for a project name in: an explicit "
        "'Project:' or 'Project Name:' label, a bolded title at the start of the "
        "role section, or the first sentence of the role description that names "
        "what was built (e.g. 'Built a RAG semantic search platform …' → "
        "'RAG Semantic Search Platform'). Set project_name to that name.\n"
        "- If multiple projects are listed under one role, use the primary or most "
        "prominent one as project_name; the rest go in responsibilities.\n"
        "- Never leave project_name null when a project name is clearly present.\n\n"
        "SKILLS — exhaustive extraction:\n"
        "- Scan the entire document: skills section, job bullets, project "
        "descriptions, certifications, education — everywhere.\n"
        "- List every programming language, framework, library, tool, platform, "
        "cloud service, methodology, and soft skill as its own string.\n"
        "- Do NOT summarise or cap the list. If the resume lists 40 skills, "
        "output all 40.\n\n"
        + (f"{url_hint}\n\n" if url_hint else "")
        + "FORMAT:\n"
        "- Return ONLY the JSON object, nothing else.\n"
        "- Use null for missing optional fields, [] for missing arrays.\n"
        "- Do not add fields that are not in the schema.\n\n"
        "Resume text:\n"
        "---\n"
        f"{truncated}\n"
        "---"
    )


def _build_repair_prompt(bad_response: str, error: str) -> str:
    """Build a repair prompt when the first attempt returned invalid JSON."""
    return (
        "Your previous response was not valid JSON or did not match the required schema.\n"
        f"Error: {error}\n\n"
        "Previous response:\n"
        f"{bad_response[:2000]}\n\n"
        "Return ONLY the corrected JSON object matching the schema. "
        "No explanation, no markdown fences."
    )


def _strip_json_fences(text: str) -> str:
    """Remove ```json ... ``` or ``` ... ``` code fences if present."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _parse_and_validate(raw: str) -> ResumeData:
    """Strip fences, parse JSON, and validate against ResumeData.

    Raises:
        ValueError: On JSON decode error or Pydantic validation failure.
    """
    cleaned = _strip_json_fences(raw)
    payload = json.loads(cleaned)
    return ResumeData.model_validate(payload)


# ── Main extraction entry point ───────────────────────────────────────────────

def extract_resume(text: str, document_id: str = "") -> ResumeData:
    """Extract structured resume data from plain text using the configured LLM.

    Steps:
      1. Build extraction prompt (schema + truncated text).
      2. Call the LLM provider.
      3. Strip markdown fences, JSON-parse, and validate against ResumeData.
      4. On failure, retry ONCE with a repair prompt.
      5. If the repair also fails, raise LLMExtractionError.

    Args:
        text:        Plain resume text produced by parser.extract_text().
        document_id: Used to bind per-document context to log records.

    Returns:
        Validated ResumeData instance.

    Raises:
        LLMExtractionError: If both the initial and repair attempts fail.
    """
    log = bind_document_id(document_id) if document_id else logger

    provider = get_provider()
    prompt = _build_extraction_prompt(text)

    # ── Attempt 1 ─────────────────────────────────────────────────────────────
    log.info(
        "Sending extraction prompt to provider={provider} chars={chars}",
        provider=settings.llm_provider,
        chars=len(prompt),
    )
    raw_response = provider.complete(prompt)
    log.debug("Raw LLM response (first attempt): {resp}", resp=raw_response[:500])

    # Save error message before the except-block exits; Python 3 deletes the
    # exception variable itself when the block ends.
    first_error_msg: str = ""
    try:
        result = _parse_and_validate(raw_response)
        log.info("Extraction succeeded on first attempt")
        return result
    except (json.JSONDecodeError, ValueError) as exc:
        first_error_msg = str(exc)
        log.warning(
            "First extraction attempt failed: {err} — retrying with repair prompt",
            err=first_error_msg,
        )

    # ── Repair attempt ────────────────────────────────────────────────────────
    repair_prompt = _build_repair_prompt(raw_response, first_error_msg)
    log.info("Sending repair prompt to provider={provider}", provider=settings.llm_provider)
    repaired_response = provider.complete(repair_prompt)
    log.debug("Raw LLM response (repair attempt): {resp}", resp=repaired_response[:500])

    second_error_msg: str = ""
    try:
        result = _parse_and_validate(repaired_response)
        log.info("Extraction succeeded after repair")
        return result
    except (json.JSONDecodeError, ValueError) as exc:
        second_error_msg = str(exc)
        log.error("Repair attempt also failed: {err}", err=second_error_msg)
        raise LLMExtractionError(
            f"Both extraction attempts failed. "
            f"Initial error: {first_error_msg}. "
            f"Repair error: {second_error_msg}."
        ) from exc
