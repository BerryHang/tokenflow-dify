"""The only network boundary. Credentials never control the destination."""

from collections.abc import Mapping
from contextlib import contextmanager

import httpx
from dify_plugin.errors.model import (
    CredentialsValidateFailedError,
    InvokeAuthorizationError,
    InvokeBadRequestError,
    InvokeConnectionError,
    InvokeError,
    InvokeRateLimitError,
    InvokeServerUnavailableError,
)

OPENAI = "https://api.oneailab.cn/v1"
ANTHROPIC = "https://api.oneailab.cn/anthropic/v1"
INVALID_RESPONSE = "TokenFlow returned an invalid or incomplete response."


def protocol_for(model: str, credentials: Mapping) -> str:
    default = "anthropic" if model.lower().startswith("claude-") else "openai"
    protocol = credentials.get("protocol", default)
    if protocol not in ("openai", "anthropic"):
        raise InvokeBadRequestError("Select OpenAI or Anthropic as the API protocol.")
    if model == "auto" and protocol != "openai":
        raise InvokeBadRequestError("TokenFlow Auto requires OpenAI Chat Completions.")
    return protocol


def _headers(credentials: Mapping, protocol: str) -> dict:
    raw = credentials.get("api_key")
    key = raw.strip() if isinstance(raw, str) else ""
    if not key or not key.isascii() or not key.isprintable() or " " in key:
        raise InvokeAuthorizationError("Enter a valid TokenFlow API key without spaces.")
    if protocol == "anthropic":
        return {"x-api-key": key, "anthropic-version": "2023-06-01"}
    return {"Authorization": "Bearer " + key}


def check_status(status: int) -> None:
    if 200 <= status < 300:
        return
    if status in (401, 403):
        raise InvokeAuthorizationError("Check your TokenFlow API key and model permissions.")
    if status == 402:
        raise InvokeRateLimitError("Check your TokenFlow balance and key quota.")
    if status == 429:
        raise InvokeRateLimitError("TokenFlow rate limit reached. Retry later or check your quota.")
    if status in (408, 504):
        raise InvokeConnectionError("TokenFlow timed out. Please try again.")
    if status == 404:
        raise InvokeBadRequestError("Check the model ID and the selected API protocol.")
    if 400 <= status < 500:
        raise InvokeBadRequestError(
            f"TokenFlow rejected the model, input or parameters (HTTP {status})."
        )
    raise InvokeServerUnavailableError(f"TokenFlow is unavailable (HTTP {status}).")


@contextmanager
def request(credentials: Mapping, protocol: str, body: dict | None = None):
    """GET model lists for validation or POST a chat request. Never replay a generation."""
    base = ANTHROPIC if protocol == "anthropic" else OPENAI
    headers = _headers(credentials, protocol)
    if body is None:
        method, path = "GET", "/models"
    else:
        method, path = "POST", "/messages" if protocol == "anthropic" else "/chat/completions"
    timeout = httpx.Timeout(15 if body is None else 120, connect=10)
    try:
        with (
            httpx.Client(timeout=timeout, follow_redirects=False) as client,
            client.stream(method, base + path, headers=headers, json=body) as response,
        ):
            check_status(response.status_code)
            yield response
    except httpx.TimeoutException:
        raise InvokeConnectionError("TokenFlow timed out. Please try again.") from None
    except httpx.HTTPError:
        raise InvokeConnectionError("Could not reach TokenFlow. Check HTTPS connectivity.") from None
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError):
        # A gateway error or deserialization exception may contain private request data.
        raise InvokeServerUnavailableError(INVALID_RESPONSE) from None


def validate_key(credentials: Mapping, model: str | None = None) -> None:
    try:
        protocol = protocol_for(model or "", credentials)
        with request(credentials, protocol) as response:
            response.read()
            data = response.json()["data"]
            if not isinstance(data, list) or any(
                not isinstance(item, dict) or not item.get("id") for item in data
            ):
                raise InvokeServerUnavailableError(INVALID_RESPONSE)
            if model and model != "auto" and not any(item["id"] == model for item in data):
                raise InvokeBadRequestError(
                    "Model unavailable for this key. Check the exact model ID and protocol."
                )
    except InvokeError as exc:
        raise CredentialsValidateFailedError(str(exc)) from None
