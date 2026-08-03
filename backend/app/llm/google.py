"""Google AI (Gemini) chat model factory and structured-output helper.

Design notes
------------
* Gemini is asked for ``application/json`` responses natively, so we never have
  to strip markdown fences or guess where the JSON starts.
* The expected JSON shape is rendered from the Pydantic model and injected into
  the system prompt, which keeps the contract in one place (the schema) instead
  of being duplicated in prose.
* Token usage is read from ``AIMessage.usage_metadata`` — the previous
  implementation used a LangChain callback that silently reported 0 for every
  call, so every stored ``total_tokens_used`` was wrong.
* Transient API failures (429/503/timeouts) are retried with exponential
  backoff. Schema violations are retried once with the validation error fed
  back to the model before giving up.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, ValidationError
from tenacity import (
    RetryError,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.config import settings
from app.utils.exceptions import InvalidOutputError, LLMError
from app.utils.logging import get_logger
from app.utils.retry import parse_retry_delay, wait_from_retry_info

logger = get_logger(__name__)

TOutput = TypeVar("TOutput", bound=BaseModel)

# Errors worth retrying: rate limits, transient server errors, network blips.
# google-genai raises google.api_core / google.genai errors; we match on the
# message so we do not have to import the SDK's private exception tree.
_RETRYABLE_MARKERS = (
    "429",
    "500",
    "502",
    "503",
    "504",
    "rate limit",
    "resource exhausted",
    "quota",
    "deadline",
    "timeout",
    "timed out",
    "unavailable",
    "internal error",
    "connection",
)


class TransientLLMError(LLMError):
    """A model call failed in a way that is worth retrying."""


@dataclass
class LLMUsage:
    """Token accounting for one or more model calls."""

    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""
    calls: int = 0
    # Gemini bills "thinking" tokens separately from visible output tokens.
    reasoning_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens + self.reasoning_tokens

    def merge(self, other: LLMUsage) -> LLMUsage:
        """Combine two usage records (model name of the receiver wins)."""
        return LLMUsage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            reasoning_tokens=self.reasoning_tokens + other.reasoning_tokens,
            model=self.model or other.model,
            calls=self.calls + other.calls,
        )


def _is_retryable(exc: BaseException) -> bool:
    """Heuristic: does this exception look like a transient API failure?"""
    if isinstance(exc, TransientLLMError):
        return True
    message = str(exc).lower()
    return any(marker in message for marker in _RETRYABLE_MARKERS)


def extract_usage(message: BaseMessage, model: str) -> LLMUsage:
    """Pull token counts off a LangChain message, tolerating provider drift."""
    usage = LLMUsage(model=model, calls=1)

    raw: dict[str, Any] | None = getattr(message, "usage_metadata", None)
    if raw:
        usage.input_tokens = int(raw.get("input_tokens") or 0)
        usage.output_tokens = int(raw.get("output_tokens") or 0)
        details = raw.get("output_token_details") or {}
        usage.reasoning_tokens = int(details.get("reasoning") or 0)
        return usage

    # Fallback: some versions only populate response_metadata.
    meta = getattr(message, "response_metadata", None) or {}
    counts = meta.get("usage_metadata") or meta.get("token_usage") or {}
    usage.input_tokens = int(counts.get("input_tokens") or counts.get("prompt_token_count") or 0)
    usage.output_tokens = int(
        counts.get("output_tokens") or counts.get("candidates_token_count") or 0
    )
    usage.reasoning_tokens = int(counts.get("thoughts_token_count") or 0)
    return usage


# ----------------------------------------------------------------------------
# Model factory
# ----------------------------------------------------------------------------

_model_cache: dict[tuple, Any] = {}


def reset_model_cache() -> None:
    """Drop cached model clients (used by tests and after config reloads)."""
    _model_cache.clear()


def get_chat_model(
    model_name: str | None = None,
    *,
    temperature: float | None = None,
    max_output_tokens: int = 2048,
    json_mode: bool = True,
):
    """Build (and cache) a Gemini chat model.

    Args:
        model_name: Gemini model id. Defaults to ``settings.PRIMARY_MODEL``.
        temperature: Sampling temperature. Defaults to ``settings.LLM_TEMPERATURE``.
        max_output_tokens: Response cap.
        json_mode: Ask Gemini for ``application/json`` responses.

    Raises:
        LLMError: if ``GOOGLE_API_KEY`` is not configured.
    """
    model_name = model_name or settings.PRIMARY_MODEL
    temperature = settings.LLM_TEMPERATURE if temperature is None else temperature

    if not settings.GOOGLE_API_KEY:
        raise LLMError(
            "GOOGLE_API_KEY is not configured — set it in .env or the deployment "
            "environment to enable the triage pipeline."
        )

    cache_key = (model_name, temperature, max_output_tokens, json_mode)
    cached = _model_cache.get(cache_key)
    if cached is not None:
        return cached

    # Imported lazily so that importing app.llm does not require the optional
    # provider package (keeps unit tests and the guardrails-only path light).
    from langchain_google_genai import ChatGoogleGenerativeAI

    kwargs: dict[str, Any] = {
        "model": model_name,
        "temperature": temperature,
        "max_output_tokens": max_output_tokens,
        "google_api_key": settings.GOOGLE_API_KEY,
        "timeout": settings.LLM_TIMEOUT_SECONDS,
        # Retries are handled by our own tenacity policy so that we control
        # backoff and can log each attempt.
        "max_retries": 0,
    }
    if json_mode:
        kwargs["response_mime_type"] = "application/json"
    if settings.THINKING_BUDGET is not None:
        kwargs["thinking_budget"] = settings.THINKING_BUDGET

    model = ChatGoogleGenerativeAI(**kwargs)
    _model_cache[cache_key] = model
    logger.info(
        "Gemini model initialised",
        model=model_name,
        temperature=temperature,
        json_mode=json_mode,
    )
    return model


# ----------------------------------------------------------------------------
# Structured output wrapper
# ----------------------------------------------------------------------------


# Only identifier-shaped braces are treated as template placeholders. This is
# what lets prompts embed literal JSON examples: `{"primary_category": ...}` is
# left alone, while `{report_text}` is substituted. LangChain's own formatter
# treats *every* brace as a placeholder, which raised KeyError on the severity
# and action system prompts before they ever reached the model.
_PLACEHOLDER = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")


def render_template(template: str, values: dict[str, Any]) -> tuple[str, set[str]]:
    """Substitute ``{name}`` placeholders, leaving literal JSON untouched.

    Returns:
        (rendered_text, names_that_were_not_supplied)
    """
    missing: set[str] = set()

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key in values:
            return str(values[key])
        missing.add(key)
        return match.group(0)

    return _PLACEHOLDER.sub(_replace, template), missing


def _resolve(prop: dict[str, Any], defs: dict[str, Any]) -> dict[str, Any]:
    """Follow ``$ref`` and unwrap ``anyOf`` so enums are visible in the hint."""
    if "$ref" in prop:
        name = prop["$ref"].rsplit("/", 1)[-1]
        return {**defs.get(name, {}), **{k: v for k, v in prop.items() if k != "$ref"}}
    if "anyOf" in prop:
        for option in prop["anyOf"]:
            if option.get("type") == "null":
                continue
            resolved = _resolve(option, defs)
            return {**resolved, **{k: v for k, v in prop.items() if k != "anyOf"}}
    return prop


def render_schema_hint(output_model: type[BaseModel]) -> str:
    """Render a compact, model-readable description of the expected JSON."""
    schema = output_model.model_json_schema()
    defs = schema.get("$defs", {})
    required = set(schema.get("required", []))

    lines = []
    for name, raw_prop in schema.get("properties", {}).items():
        prop = _resolve(raw_prop, defs)
        parts = []
        if "enum" in prop:
            parts.append("one of " + " | ".join(json.dumps(v) for v in prop["enum"]))
        elif prop.get("type"):
            parts.append(str(prop["type"]))
        if prop.get("description"):
            parts.append(prop["description"])
        marker = "required" if name in required else "optional, may be null"
        lines.append(f'  "{name}": <{"; ".join(parts) or "value"}>  // {marker}')

    return "{\n" + "\n".join(lines) + "\n}"


@dataclass
class StructuredLLM(Generic[TOutput]):
    """Prompt + Gemini + strict Pydantic parsing, with usage accounting.

    This replaces LangChain's ``JsonOutputParser`` chain. The parser returned a
    bare dict with no validation feedback loop, so a single malformed field took
    down the whole triage call.
    """

    output_model: type[TOutput]
    system_prompt: str
    human_template: str
    model_name: str | None = None
    max_output_tokens: int = 2048
    temperature: float | None = None
    system_template: str = field(init=False, repr=False, default="")

    def __post_init__(self) -> None:
        schema_hint = render_schema_hint(self.output_model)
        self.system_template = (
            f"{self.system_prompt}\n\n"
            "## OUTPUT FORMAT\n"
            "Respond with a single JSON object and nothing else. "
            "Do not wrap it in markdown fences. Use exactly these keys:\n"
            f"{schema_hint}"
        )

    @property
    def resolved_model(self) -> str:
        return self.model_name or settings.PRIMARY_MODEL

    def build_messages(self, inputs: dict[str, Any]) -> list[BaseMessage]:
        """Render the system and human prompts for one call."""
        system, system_missing = render_template(self.system_template, inputs)
        human, human_missing = render_template(self.human_template, inputs)

        missing = system_missing | human_missing
        if missing:
            # A silently unrendered `{report_text}` would send the model a
            # literal placeholder, so surface it loudly instead.
            raise LLMError(f"Prompt is missing values for: {', '.join(sorted(missing))}")

        return [SystemMessage(content=system), HumanMessage(content=human)]

    async def _call_model(self, messages: list[BaseMessage], model_name: str) -> AIMessage:
        model = get_chat_model(
            model_name,
            temperature=self.temperature,
            max_output_tokens=self.max_output_tokens,
        )

        @retry(
            stop=stop_after_attempt(max(1, settings.LLM_MAX_RETRIES)),
            # Quota rejections carry the exact wait; honour it instead of
            # guessing. See app.utils.retry.
            wait=wait_from_retry_info(wait_exponential(multiplier=1, min=1, max=20)),
            retry=retry_if_exception_type(TransientLLMError),
            reraise=True,
        )
        async def _attempt() -> AIMessage:
            try:
                return await model.ainvoke(messages)
            except Exception as exc:
                if _is_retryable(exc):
                    logger.warning(
                        "Transient Gemini error, retrying",
                        model=model_name,
                        error=str(exc)[:160],
                        retry_after=parse_retry_delay(exc),
                    )
                    raise TransientLLMError(str(exc)) from exc
                raise LLMError(f"Gemini call failed: {exc}") from exc

        return await _attempt()

    def _parse(self, raw: str) -> TOutput:
        """Parse and validate the model's JSON response."""
        text = (raw or "").strip()
        if not text:
            raise InvalidOutputError("Model returned an empty response", raw_output=raw)

        # Defensive: strip fences if a future model version adds them anyway.
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
            text = text.strip()

        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise InvalidOutputError(
                f"Model response was not valid JSON: {exc}",
                raw_output=raw[:2000],
            ) from exc

        if not isinstance(data, dict):
            raise InvalidOutputError(
                f"Expected a JSON object, got {type(data).__name__}",
                raw_output=raw[:2000],
            )

        try:
            return self.output_model.model_validate(data)
        except ValidationError as exc:
            raise InvalidOutputError(
                "Model response did not match the expected schema",
                raw_output=raw[:2000],
                validation_errors=[
                    f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in exc.errors()
                ],
            ) from exc

    async def ainvoke(
        self,
        inputs: dict[str, Any],
        model_name: str | None = None,
    ) -> tuple[TOutput, LLMUsage]:
        """Run the prompt and return the validated output plus token usage.

        On a schema violation the model gets exactly one repair attempt with the
        validation errors appended, which recovers the common "returned a string
        where a float was expected" case without doubling cost on every call.
        """
        model_name = model_name or self.resolved_model
        messages = self.build_messages(inputs)
        usage = LLMUsage(model=model_name)

        try:
            response = await self._call_model(messages, model_name)
        except RetryError as exc:  # pragma: no cover - tenacity reraise=True
            raise LLMError(f"Gemini call failed after retries: {exc}") from exc

        usage = usage.merge(extract_usage(response, model_name))
        raw = _message_text(response)

        try:
            return self._parse(raw), usage
        except InvalidOutputError as exc:
            # Python unbinds the `except` name at block exit, so keep a copy.
            first_error = exc
            logger.warning(
                "Structured output validation failed, attempting one repair",
                model=model_name,
                errors=first_error.validation_errors[:5],
            )

        repair_messages = [
            *messages,
            AIMessage(content=raw),
            HumanMessage(
                content=(
                    "That response was rejected by the schema validator:\n"
                    + "\n".join(f"- {e}" for e in _last_errors(first_error))
                    + "\n\nReturn the corrected JSON object only."
                )
            ),
        ]
        repair_response = await self._call_model(repair_messages, model_name)
        usage = usage.merge(extract_usage(repair_response, model_name))
        return self._parse(_message_text(repair_response)), usage


def _last_errors(error: InvalidOutputError) -> list[str]:
    return error.validation_errors or [error.message]


def _message_text(message: BaseMessage) -> str:
    """Flatten LangChain content (str or content blocks) into text."""
    content = message.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        return "".join(parts)
    return str(content)


__all__ = [
    "LLMUsage",
    "StructuredLLM",
    "SystemMessage",
    "TransientLLMError",
    "extract_usage",
    "get_chat_model",
    "render_schema_hint",
    "reset_model_cache",
]
