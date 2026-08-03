"""Unit tests for the Google AI provider layer."""

import pytest
from app.llm.google import (
    LLMUsage,
    StructuredLLM,
    TransientLLMError,
    _is_retryable,
    _message_text,
    extract_usage,
    get_chat_model,
    render_schema_hint,
    reset_model_cache,
)
from app.utils.exceptions import InvalidOutputError, LLMError
from langchain_core.messages import AIMessage
from pydantic import BaseModel, Field


class Sample(BaseModel):
    """Small schema used to exercise the structured-output wrapper."""

    name: str = Field(description="A name")
    score: float = Field(description="0.0-1.0", ge=0.0, le=1.0)
    optional_note: str | None = Field(default=None, description="Anything else")


class TestLLMUsage:
    """Token accounting."""

    def test_total_sums_all_components(self):
        usage = LLMUsage(input_tokens=100, output_tokens=50, reasoning_tokens=25)
        assert usage.total_tokens == 175

    def test_merge_accumulates_and_keeps_model(self):
        merged = LLMUsage(input_tokens=10, output_tokens=5, model="gemini", calls=1).merge(
            LLMUsage(input_tokens=20, output_tokens=10, model="other", calls=1)
        )
        assert merged.input_tokens == 30
        assert merged.output_tokens == 15
        assert merged.calls == 2
        assert merged.model == "gemini"

    def test_merge_onto_empty_adopts_model(self):
        merged = LLMUsage().merge(LLMUsage(input_tokens=7, model="gemini", calls=1))
        assert merged.model == "gemini"
        assert merged.total_tokens == 7


class TestExtractUsage:
    """Reading token counts off a provider response.

    The previous implementation used a LangChain callback that never fired for
    this provider, so every stored token count was 0.
    """

    def test_reads_usage_metadata(self):
        message = AIMessage(content="{}")
        message.usage_metadata = {
            "input_tokens": 120,
            "output_tokens": 40,
            "total_tokens": 160,
        }
        usage = extract_usage(message, "gemini-2.5-flash")
        assert usage.input_tokens == 120
        assert usage.output_tokens == 40
        assert usage.model == "gemini-2.5-flash"
        assert usage.calls == 1

    def test_reads_reasoning_tokens(self):
        message = AIMessage(content="{}")
        message.usage_metadata = {
            "input_tokens": 10,
            "output_tokens": 5,
            "output_token_details": {"reasoning": 200},
        }
        assert extract_usage(message, "m").reasoning_tokens == 200

    def test_falls_back_to_response_metadata(self):
        message = AIMessage(
            content="{}",
            response_metadata={
                "usage_metadata": {
                    "prompt_token_count": 33,
                    "candidates_token_count": 7,
                }
            },
        )
        usage = extract_usage(message, "m")
        assert usage.input_tokens == 33
        assert usage.output_tokens == 7

    def test_missing_usage_is_zero_not_an_error(self):
        assert extract_usage(AIMessage(content="{}"), "m").total_tokens == 0


class TestRetryClassification:
    """Which provider errors are worth retrying."""

    @pytest.mark.parametrize(
        "message",
        [
            "429 Too Many Requests",
            "503 Service Unavailable",
            "Resource exhausted",
            "Deadline exceeded",
            "connection reset by peer",
        ],
    )
    def test_transient_errors_retry(self, message):
        assert _is_retryable(Exception(message)) is True

    @pytest.mark.parametrize(
        "message",
        ["400 Invalid argument", "API key not valid", "model not found"],
    )
    def test_permanent_errors_do_not_retry(self, message):
        assert _is_retryable(Exception(message)) is False

    def test_explicit_transient_type_retries(self):
        assert _is_retryable(TransientLLMError("anything")) is True


class TestSchemaHint:
    """The JSON contract injected into the system prompt."""

    def test_lists_every_field(self):
        hint = render_schema_hint(Sample)
        assert '"name"' in hint
        assert '"score"' in hint
        assert '"optional_note"' in hint

    def test_marks_required_and_optional(self):
        hint = render_schema_hint(Sample)
        assert "required" in hint
        assert "optional" in hint

    def test_includes_enum_values(self):
        from app.agents.chains import ClassificationOutput

        hint = render_schema_hint(ClassificationOutput)
        assert "fraud_scam" in hint
        assert "csam_child_safety" in hint


class TestGetChatModel:
    """Model factory behaviour."""

    def teardown_method(self):
        reset_model_cache()

    def test_missing_key_raises_a_clear_error(self, monkeypatch):
        from app.config import settings

        monkeypatch.setattr(settings, "GOOGLE_API_KEY", None)
        with pytest.raises(LLMError, match="GOOGLE_API_KEY"):
            get_chat_model("gemini-2.5-flash")


class TestStructuredLLMParsing:
    """JSON parsing and schema validation."""

    @pytest.fixture
    def llm(self):
        return StructuredLLM(
            output_model=Sample,
            system_prompt="You classify things.",
            human_template="Input: {value}",
        )

    def test_parses_clean_json(self, llm):
        result = llm._parse('{"name": "alpha", "score": 0.5}')
        assert result.name == "alpha"
        assert result.score == 0.5

    def test_strips_markdown_fences(self, llm):
        result = llm._parse('```json\n{"name": "alpha", "score": 0.5}\n```')
        assert result.name == "alpha"

    def test_empty_response_raises(self, llm):
        with pytest.raises(InvalidOutputError, match="empty"):
            llm._parse("")

    def test_malformed_json_raises(self, llm):
        with pytest.raises(InvalidOutputError, match="not valid JSON"):
            llm._parse("{name: alpha")

    def test_non_object_json_raises(self, llm):
        with pytest.raises(InvalidOutputError, match="JSON object"):
            llm._parse('["a", "b"]')

    def test_schema_violation_reports_the_field(self, llm):
        with pytest.raises(InvalidOutputError) as exc:
            llm._parse('{"name": "alpha", "score": 5.0}')
        assert any("score" in e for e in exc.value.validation_errors)

    def test_system_prompt_carries_the_contract(self, llm):
        system = llm.system_template
        assert "OUTPUT FORMAT" in system
        assert "You classify things." in system
        assert '"name"' in system


class TestStructuredLLMInvocation:
    """The invoke path, including the single repair attempt."""

    @pytest.fixture
    def llm(self):
        return StructuredLLM(
            output_model=Sample,
            system_prompt="You classify things.",
            human_template="Input: {value}",
            model_name="fake-model",
        )

    async def test_returns_output_and_usage(self, llm, monkeypatch):
        message = AIMessage(content='{"name": "alpha", "score": 0.75}')
        message.usage_metadata = {"input_tokens": 50, "output_tokens": 10}

        async def _call(messages, model_name):
            return message

        monkeypatch.setattr(llm, "_call_model", _call)

        output, usage = await llm.ainvoke({"value": "x"})
        assert output.name == "alpha"
        assert usage.total_tokens == 60
        assert usage.calls == 1

    async def test_repairs_a_schema_violation_once(self, llm, monkeypatch):
        """A bad first response is retried with the validation error attached."""
        responses = [
            AIMessage(content='{"name": "alpha", "score": "not-a-number"}'),
            AIMessage(content='{"name": "alpha", "score": 0.9}'),
        ]
        for m in responses:
            m.usage_metadata = {"input_tokens": 10, "output_tokens": 5}

        seen_messages = []

        async def _call(messages, model_name):
            seen_messages.append(messages)
            return responses[len(seen_messages) - 1]

        monkeypatch.setattr(llm, "_call_model", _call)

        output, usage = await llm.ainvoke({"value": "x"})
        assert output.score == 0.9
        # Both calls are billed.
        assert usage.calls == 2
        assert usage.total_tokens == 30
        # The repair prompt must contain the validator's complaint.
        assert "rejected by the schema validator" in seen_messages[1][-1].content

    async def test_gives_up_after_one_repair(self, llm, monkeypatch):
        bad = AIMessage(content='{"name": "alpha"}')
        bad.usage_metadata = {"input_tokens": 1, "output_tokens": 1}

        async def _call(messages, model_name):
            return bad

        monkeypatch.setattr(llm, "_call_model", _call)

        with pytest.raises(InvalidOutputError):
            await llm.ainvoke({"value": "x"})


class TestMessageText:
    """Flattening LangChain message content."""

    def test_plain_string(self):
        assert _message_text(AIMessage(content="hello")) == "hello"

    def test_content_blocks(self):
        message = AIMessage(content=[{"type": "text", "text": "a"}, {"type": "text", "text": "b"}])
        assert _message_text(message) == "ab"

    def test_ignores_non_text_blocks(self):
        message = AIMessage(content=[{"type": "image"}, {"type": "text", "text": "ok"}])
        assert _message_text(message) == "ok"
