"""Generic OpenAI-compatible LLM integration for future Birdollect features."""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from app.config import get_settings


class LLMEngineError(RuntimeError):
    """Raised when the configured LLM provider cannot fulfill a request."""


@dataclass(frozen=True)
class LLMTextPart:
    """One text segment inside a multimodal LLM message."""

    text: str


@dataclass(frozen=True)
class LLMImagePart:
    """One inline image segment inside a multimodal LLM message."""

    data: bytes
    mime_type: str = "image/png"


LLMMessagePart = LLMTextPart | LLMImagePart


@dataclass(frozen=True)
class LLMMessage:
    """A chat message sent to the configured LLM backend."""

    role: Literal["system", "user", "assistant"]
    parts: list[LLMMessagePart]


@dataclass(frozen=True)
class LLMResponse:
    """Normalized text response from the configured LLM provider."""

    text: str
    raw: dict[str, Any]


def _build_data_url(data: bytes, mime_type: str) -> str:
    encoded = base64.b64encode(data).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def _serialize_message(message: LLMMessage) -> dict[str, Any]:
    text_parts = [part.text for part in message.parts if isinstance(part, LLMTextPart)]
    has_image = any(isinstance(part, LLMImagePart) for part in message.parts)
    if not has_image:
        return {
            "role": message.role,
            "content": "\n".join(part for part in text_parts if part.strip()),
        }

    content: list[dict[str, Any]] = []
    for part in message.parts:
        if isinstance(part, LLMTextPart):
            content.append({"type": "text", "text": part.text})
        else:
            content.append({
                "type": "image_url",
                "image_url": {"url": _build_data_url(part.data, part.mime_type)},
            })

    return {
        "role": message.role,
        "content": content,
    }


def _extract_text_from_content(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()

    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict):
                text = item.get("text")
                if isinstance(text, str) and text.strip():
                    parts.append(text.strip())
        return "\n".join(parts).strip()

    return ""


def _extract_response_text(payload: dict[str, Any]) -> str:
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise LLMEngineError("LLM response missing choices")

    first_choice = choices[0]
    if not isinstance(first_choice, dict):
        raise LLMEngineError("LLM response choice has unexpected shape")

    message = first_choice.get("message")
    if not isinstance(message, dict):
        raise LLMEngineError("LLM response missing message payload")

    content = message.get("content")
    text = _extract_text_from_content(content)
    if not text:
        raise LLMEngineError("LLM response did not contain text content")
    return text


def _strip_markdown_fences(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```") and stripped.endswith("```"):
        lines = stripped.splitlines()
        if len(lines) >= 3:
            return "\n".join(lines[1:-1]).strip()
    return stripped


def _resolve_chat_completions_url(url: str) -> str:
    normalized = url.strip().rstrip("/")
    if not normalized:
        raise LLMEngineError("LLM API URL is not configured")
    if normalized.endswith("/chat/completions"):
        return normalized
    return f"{normalized}/chat/completions"


async def query_llm(
    messages: list[LLMMessage],
    *,
    model: str | None = None,
    temperature: float | None = None,
    expect_json: bool = False,
) -> LLMResponse:
    """Send a request to the configured LLM backend."""
    settings = get_settings()
    if not settings.llm_enabled:
        raise LLMEngineError("LLM engine is not enabled")
    if not settings.llm_api_key:
        raise LLMEngineError("LLM API key is not configured")
    if not (model or settings.llm_model):
        raise LLMEngineError("LLM model is not configured")

    payload: dict[str, Any] = {
        "model": model or settings.llm_model,
        "messages": [_serialize_message(message) for message in messages],
    }
    if temperature is not None:
        payload["temperature"] = temperature

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {settings.llm_api_key}",
    }

    request_url = _resolve_chat_completions_url(settings.llm_api_url)

    async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as client:
        response = await client.post(
            request_url,
            json=payload,
            headers=headers,
        )

    if response.status_code != 200:
        raise LLMEngineError(
            f"LLM API returned {response.status_code}: {response.text[:300]}"
        )

    raw_payload = response.json()
    if not isinstance(raw_payload, dict):
        raise LLMEngineError("LLM response was not a JSON object")

    text = _extract_response_text(raw_payload)
    return LLMResponse(text=text, raw=raw_payload)


async def query_llm_json(
    messages: list[LLMMessage],
    *,
    model: str | None = None,
    temperature: float | None = None,
) -> dict[str, Any]:
    """Send a request and parse the result as a JSON object."""
    response = await query_llm(
        messages,
        model=model,
        temperature=temperature,
        expect_json=True,
    )
    raw_text = _strip_markdown_fences(response.text)
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise LLMEngineError(
            f"LLM response was not valid JSON: {raw_text[:200]}"
        ) from exc

    if not isinstance(parsed, dict):
        raise LLMEngineError("LLM JSON response was not an object")
    return parsed