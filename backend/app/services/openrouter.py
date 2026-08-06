"""OpenRouter chat-completions client with tool-calling support.

The API key is passed per call and held only in the local frame. It is never
stored on the instance longer than a request, never logged, and every error
message is scrubbed before it leaves this module.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Awaitable, Callable

import httpx

from ..config import settings
from ..errors import (
    InvalidCredentialsError,
    MalformedModelOutputError,
    OpenRouterError,
    OpenRouterTimeoutError,
    redact,
)

logger = logging.getLogger(__name__)

ToolHandler = Callable[[str, dict[str, Any]], Awaitable[str]]

_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)
# `{"a": 1,}` and `[1, 2, ]` — common enough in model output to be worth fixing.
_TRAILING_COMMA = re.compile(r",\s*([}\]])")


def _close_truncated(text: str) -> str | None:
    """Best-effort repair of a response that was cut off mid-object.

    Walks the text tracking string state and bracket depth, drops any dangling
    partial token, and closes what is still open. Returns None if there is
    nothing sensible to close.
    """
    depth: list[str] = []
    in_string = False
    escaped = False
    # Last index at which the value was structurally complete.
    safe_end = -1

    for index, char in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
                safe_end = index
            continue

        if char == '"':
            in_string = True
        elif char in "{[":
            depth.append("}" if char == "{" else "]")
        elif char in "}]":
            if not depth:
                return None
            depth.pop()
            safe_end = index
        elif char in "0123456789truefalsn." or char in ", :\n\r\t":
            if char not in ", :\n\r\t":
                safe_end = index

    if not depth:
        return None

    head = text[: safe_end + 1]
    # Drop a dangling key or comma left over from the truncated fragment.
    head = re.sub(r',\s*"[^"]*"\s*:?\s*$', "", head)
    head = re.sub(r",\s*$", "", head)
    return head + "".join(reversed(depth))


def extract_json(raw: str, truncated: bool = False) -> dict[str, Any]:
    """Parse a model response that should be a single JSON object.

    Tolerates code fences, surrounding prose, trailing commas and — when the
    provider reported the response was cut short — a truncated tail.
    """
    if not raw or not raw.strip():
        raise MalformedModelOutputError(
            "The model returned an empty response. Try generating again."
        )

    text = _FENCE.sub("", raw.strip())
    start = text.find("{")
    end = text.rfind("}")
    candidates = [text]
    if start != -1 and end > start:
        candidates.append(text[start : end + 1])
    if start != -1:
        # Truncated output has no closing brace to anchor on.
        candidates.append(text[start:])

    last_error: json.JSONDecodeError | None = None
    for candidate in candidates:
        for attempt in (candidate, _TRAILING_COMMA.sub(r"\1", candidate)):
            try:
                parsed = json.loads(attempt)
            except json.JSONDecodeError as exc:
                last_error = exc
                continue
            if isinstance(parsed, dict):
                return parsed

        repaired = _close_truncated(_TRAILING_COMMA.sub(r"\1", candidate))
        if repaired:
            try:
                parsed = json.loads(repaired)
            except json.JSONDecodeError:
                pass
            else:
                if isinstance(parsed, dict):
                    logger.info("Recovered a truncated JSON response from the model.")
                    return parsed

    if truncated:
        raise MalformedModelOutputError(
            "The model's response was cut off before it finished. Try again, or "
            "shorten the transcript.",
            detail="finish_reason=length",
        )
    raise MalformedModelOutputError(
        "The model did not return valid JSON. Try generating again.",
        detail=(f"{last_error.msg} at position {last_error.pos}" if last_error else None),
    )


class OpenRouterClient:
    def __init__(self, api_key: str, model: str | None = None) -> None:
        if not api_key or not api_key.strip():
            raise InvalidCredentialsError("An OpenRouter API key is required.")
        self._api_key = api_key.strip()
        self.model = (model or settings.openrouter_model).strip()

    # -- internals ------------------------------------------------------

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": settings.app_referer,
            "X-Title": settings.app_title,
        }

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        if response.status_code < 400:
            return
        try:
            body = response.json()
            message = str(body.get("error", {}).get("message") or body.get("message") or "")
        except Exception:  # noqa: BLE001 - body may not be JSON
            message = response.text[:300]

        safe = redact(message)
        if response.status_code in (401, 403):
            raise InvalidCredentialsError(
                "OpenRouter rejected the API key. Check the key and try again.",
                detail=safe,
            )
        if response.status_code == 402:
            raise OpenRouterError(
                "The OpenRouter account has insufficient credits for this request.",
                detail=safe,
            )
        if response.status_code == 404:
            raise OpenRouterError(
                f"OpenRouter does not recognise the model '{settings.openrouter_model}'. "
                "Set the OPENROUTER_MODEL environment variable to a valid slug.",
                detail=safe,
            )
        if response.status_code == 429:
            raise OpenRouterError(
                "OpenRouter is rate-limiting this key. Wait a moment and try again.",
                detail=safe,
            )
        raise OpenRouterError(
            f"OpenRouter returned an error (HTTP {response.status_code}).",
            detail=safe,
        )

    async def _post(self, client: httpx.AsyncClient, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            response = await client.post(
                f"{settings.openrouter_base_url.rstrip('/')}/chat/completions",
                headers=self._headers(),
                json=payload,
            )
        except httpx.TimeoutException as exc:
            raise OpenRouterTimeoutError(
                "OpenRouter timed out. Your transcript and settings have been kept — "
                "try again, or shorten the transcript.",
                detail=type(exc).__name__,
            ) from None
        except httpx.HTTPError as exc:
            raise OpenRouterError(
                "Could not reach OpenRouter. Check your connection and try again.",
                detail=type(exc).__name__,
            ) from None

        self._raise_for_status(response)
        try:
            return response.json()
        except ValueError:
            raise OpenRouterError("OpenRouter returned a non-JSON response.") from None

    # -- public ---------------------------------------------------------

    async def validate(self) -> str:
        """Cheap credential check against the auth endpoint."""
        url = f"{settings.openrouter_base_url.rstrip('/')}/key"
        async with httpx.AsyncClient(timeout=20.0) as client:
            try:
                response = await client.get(url, headers=self._headers())
            except httpx.TimeoutException:
                raise OpenRouterTimeoutError("OpenRouter timed out while validating the key.") from None
            except httpx.HTTPError as exc:
                raise OpenRouterError(
                    "Could not reach OpenRouter.", detail=type(exc).__name__
                ) from None

        if response.status_code in (401, 403):
            raise InvalidCredentialsError("OpenRouter rejected this API key.")
        self._raise_for_status(response)

        try:
            data = response.json().get("data", {})
            label = data.get("label") or "OpenRouter key"
        except Exception:  # noqa: BLE001
            label = "OpenRouter key"
        return str(label)

    async def complete_json(
        self,
        system: str,
        user: str,
        *,
        tools: list[dict[str, Any]] | None = None,
        tool_handler: ToolHandler | None = None,
        max_tool_rounds: int = 4,
        temperature: float | None = None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Run a completion that must end in a JSON object.

        Returns `(parsed_json, tool_calls_made)` where each entry of
        `tool_calls_made` is `{"name", "arguments", "result"}`.
        """
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        tool_log: list[dict[str, Any]] = []

        # One corrective retry is allowed if the model produces unparseable JSON.
        retries_left = 1

        async with httpx.AsyncClient(timeout=settings.openrouter_timeout) as client:
            for _ in range(max_tool_rounds + retries_left + 2):
                payload: dict[str, Any] = {
                    "model": self.model,
                    "messages": messages,
                    "temperature": (
                        settings.openrouter_temperature if temperature is None else temperature
                    ),
                    "max_tokens": settings.openrouter_max_tokens,
                }
                if tools:
                    payload["tools"] = tools
                    payload["tool_choice"] = "auto"
                else:
                    # JSON mode materially reduces malformed output. It is not
                    # combined with tools, where providers disagree on support.
                    payload["response_format"] = {"type": "json_object"}

                data = await self._post(client, payload)
                choices = data.get("choices") or []
                if not choices:
                    raise MalformedModelOutputError("OpenRouter returned no choices.")

                choice = choices[0]
                message = choice.get("message") or {}
                tool_calls = message.get("tool_calls") or []
                truncated = choice.get("finish_reason") == "length"

                if tool_calls and tool_handler is not None:
                    messages.append(
                        {
                            "role": "assistant",
                            "content": message.get("content") or "",
                            "tool_calls": tool_calls,
                        }
                    )
                    for call in tool_calls:
                        fn = call.get("function") or {}
                        name = fn.get("name", "")
                        try:
                            args = json.loads(fn.get("arguments") or "{}")
                        except json.JSONDecodeError:
                            args = {}
                        result = await tool_handler(name, args)
                        tool_log.append({"name": name, "arguments": args, "result": result})
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": call.get("id", ""),
                                "name": name,
                                "content": result,
                            }
                        )
                    continue

                content = message.get("content") or ""
                if isinstance(content, list):  # some providers return content parts
                    content = "".join(
                        part.get("text", "") for part in content if isinstance(part, dict)
                    )

                try:
                    return extract_json(content, truncated=truncated), tool_log
                except MalformedModelOutputError:
                    if retries_left <= 0:
                        raise
                    retries_left -= 1
                    logger.info("Model returned unparseable JSON; retrying once.")
                    messages.append({"role": "assistant", "content": content[:4000]})
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                "That response was not valid JSON"
                                + (" and was cut off before it finished." if truncated else ".")
                                + " Return the same result again as a single, complete, valid "
                                "JSON object. No markdown fences, no commentary, no trailing "
                                "commas. Keep every string short enough that the whole object "
                                "finishes."
                            ),
                        }
                    )
                    continue

        raise OpenRouterError(
            "The model kept calling tools without producing a final answer. Try again."
        )
