"""Unit tests for app/services/llm_service.py.

All LLM provider interactions are mocked — no real API calls are made.
Tests cover: JSON fence stripping, parse+validate, extract_resume happy path,
retry-on-failure, and double-failure escalation.
"""

import json
from unittest.mock import MagicMock

import pytest

from app.models import ResumeData
from app.services.llm_service import (
    LLMExtractionError,
    _build_extraction_prompt,
    _parse_and_validate,
    _strip_json_fences,
    extract_resume,
)
from tests.conftest import VALID_RESUME_JSON


# ── _strip_json_fences ────────────────────────────────────────────────────────

class TestStripJsonFences:
    def test_removes_json_fenced_block(self) -> None:
        raw = '```json\n{"key": "value"}\n```'
        assert _strip_json_fences(raw) == '{"key": "value"}'

    def test_removes_plain_backtick_block(self) -> None:
        raw = '```\n{"key": "value"}\n```'
        assert _strip_json_fences(raw) == '{"key": "value"}'

    def test_passthrough_when_no_fences(self) -> None:
        raw = '{"key": "value"}'
        assert _strip_json_fences(raw) == '{"key": "value"}'

    def test_strips_surrounding_whitespace(self) -> None:
        raw = '  {"key": "value"}  '
        assert _strip_json_fences(raw) == '{"key": "value"}'

    def test_multiline_fenced_json(self) -> None:
        raw = '```json\n{\n  "contact": null\n}\n```'
        result = _strip_json_fences(raw)
        assert result.startswith("{")
        assert result.endswith("}")


# ── _parse_and_validate ───────────────────────────────────────────────────────

class TestParseAndValidate:
    def test_valid_json_returns_resume_data(self) -> None:
        result = _parse_and_validate(VALID_RESUME_JSON)
        assert isinstance(result, ResumeData)

    def test_contact_fields_populated(self) -> None:
        result = _parse_and_validate(VALID_RESUME_JSON)
        assert result.contact is not None
        assert result.contact.name == "Jane Smith"
        assert result.contact.email == "jane@example.com"

    def test_work_experience_populated(self) -> None:
        result = _parse_and_validate(VALID_RESUME_JSON)
        assert len(result.work_experience) == 1
        assert result.work_experience[0].company == "Acme Corp"

    def test_skills_populated(self) -> None:
        result = _parse_and_validate(VALID_RESUME_JSON)
        assert "Python" in result.skills

    def test_empty_json_object_succeeds(self) -> None:
        """An empty object must succeed because every field is Optional."""
        result = _parse_and_validate("{}")
        assert isinstance(result, ResumeData)
        assert result.contact is None
        assert result.work_experience == []
        assert result.skills == []

    def test_invalid_json_raises(self) -> None:
        with pytest.raises(json.JSONDecodeError):
            _parse_and_validate("not json at all {{")

    def test_fenced_json_is_parsed(self) -> None:
        fenced = f"```json\n{VALID_RESUME_JSON}\n```"
        result = _parse_and_validate(fenced)
        assert isinstance(result, ResumeData)


# ── _build_extraction_prompt ──────────────────────────────────────────────────

class TestBuildExtractionPrompt:
    def test_contains_resume_text(self) -> None:
        prompt = _build_extraction_prompt("John Doe engineer")
        assert "John Doe engineer" in prompt

    def test_contains_schema_fields(self) -> None:
        prompt = _build_extraction_prompt("any text")
        # Key model fields must appear in the embedded schema.
        for field in ("contact", "work_experience", "education", "skills"):
            assert field in prompt

    def test_truncates_very_long_text(self) -> None:
        long_text = "x" * 20_000
        prompt = _build_extraction_prompt(long_text)
        assert "truncated" in prompt

    def test_short_text_not_truncated(self) -> None:
        short_text = "Jane Doe"
        prompt = _build_extraction_prompt(short_text)
        assert "truncated" not in prompt


# ── extract_resume (with mocked provider) ────────────────────────────────────

def _make_mock_provider(responses: list[str]) -> MagicMock:
    """Return a MagicMock LLM provider whose ``complete`` yields *responses* in order."""
    provider = MagicMock()
    provider.complete.side_effect = responses
    return provider


class TestExtractResume:
    def test_success_on_first_attempt(self, monkeypatch: pytest.MonkeyPatch) -> None:
        mock = _make_mock_provider([VALID_RESUME_JSON])
        monkeypatch.setattr("app.services.llm_service.get_provider", lambda: mock)

        result = extract_resume("sample resume text", "doc-001")

        assert isinstance(result, ResumeData)
        assert result.contact is not None
        assert result.contact.name == "Jane Smith"
        assert mock.complete.call_count == 1

    def test_provider_called_with_non_empty_prompt(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        mock = _make_mock_provider([VALID_RESUME_JSON])
        monkeypatch.setattr("app.services.llm_service.get_provider", lambda: mock)

        extract_resume("some text", "doc-002")

        prompt_sent = mock.complete.call_args[0][0]
        assert len(prompt_sent) > 0
        assert "some text" in prompt_sent

    def test_success_on_repair_retry(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """First response is invalid JSON; second (repair) response is valid."""
        mock = _make_mock_provider(["not valid json {{{{", VALID_RESUME_JSON])
        monkeypatch.setattr("app.services.llm_service.get_provider", lambda: mock)

        result = extract_resume("resume text", "doc-003")

        assert isinstance(result, ResumeData)
        assert mock.complete.call_count == 2  # initial + repair

    def test_raises_after_both_failures(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Both initial and repair responses are invalid → LLMExtractionError."""
        mock = _make_mock_provider(["bad json {{", "still bad json {{"])
        monkeypatch.setattr("app.services.llm_service.get_provider", lambda: mock)

        with pytest.raises(LLMExtractionError):
            extract_resume("resume text", "doc-004")

        assert mock.complete.call_count == 2

    def test_fenced_response_parsed_correctly(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """LLM wraps response in ```json fences — must still succeed."""
        fenced = f"```json\n{VALID_RESUME_JSON}\n```"
        mock = _make_mock_provider([fenced])
        monkeypatch.setattr("app.services.llm_service.get_provider", lambda: mock)

        result = extract_resume("resume text", "doc-005")

        assert isinstance(result, ResumeData)
        assert mock.complete.call_count == 1

    def test_works_without_document_id(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """document_id is optional; omitting it must not raise."""
        mock = _make_mock_provider([VALID_RESUME_JSON])
        monkeypatch.setattr("app.services.llm_service.get_provider", lambda: mock)

        result = extract_resume("resume text")  # no document_id

        assert isinstance(result, ResumeData)

    def test_empty_resume_text_still_calls_llm(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """extract_resume does not guard against empty text — that is parser's job."""
        mock = _make_mock_provider([VALID_RESUME_JSON])
        monkeypatch.setattr("app.services.llm_service.get_provider", lambda: mock)

        result = extract_resume("", "doc-006")

        assert isinstance(result, ResumeData)
        assert mock.complete.call_count == 1

    def test_llm_extraction_error_message_contains_both_errors(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        mock = _make_mock_provider(["bad {{", "also bad {{"])
        monkeypatch.setattr("app.services.llm_service.get_provider", lambda: mock)

        with pytest.raises(LLMExtractionError) as exc_info:
            extract_resume("text", "doc-007")

        assert "Initial error" in str(exc_info.value)
        assert "Repair error" in str(exc_info.value)
