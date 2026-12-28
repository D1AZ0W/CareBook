import json
import re
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, ValidationError

from app.models import OllamaStatus

_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
_JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)


class OllamaUnavailableError(Exception):
    """Raised when local Ollama is unreachable, disallowed, timed out, or returned an HTTP error."""


class OllamaFormatError(OllamaUnavailableError):
    """Raised when Ollama responded, but output failed JSON or schema validation."""


def _ensure_local_url(base_url: str) -> str:
    parsed = urlparse(base_url)
    if parsed.scheme not in {"http", "https"} or parsed.hostname not in _LOCAL_HOSTS:
        raise OllamaUnavailableError("Only local Ollama URLs (127.0.0.1 / localhost) are allowed.")
    return base_url.rstrip("/")


def _model_matches(installed_name: str, target_model: str) -> bool:
    if installed_name == target_model:
        return True
    if ":" not in target_model:
        return (
            installed_name == f"{target_model}:latest"
            or installed_name.split(":")[0] == target_model
        )
    return False


def _strip_json_fences(raw: str) -> str:
    stripped = raw.strip()
    match = _JSON_FENCE_RE.match(stripped)
    return match.group(1).strip() if match else stripped


async def probe_ollama(base_url: str, model: str, timeout: float = 1.0) -> OllamaStatus:
    try:
        clean_url = _ensure_local_url(base_url)
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(f"{clean_url}/api/tags")
        if resp.status_code == 200:
            payload = resp.json()
            models = [str(m.get("name", "")) for m in payload.get("models", [])]
            available = any(_model_matches(name, model) for name in models)
            return OllamaStatus(
                reachable=True,
                base_url=clean_url,
                model=model,
                model_available=available,
            )
    except (OllamaUnavailableError, httpx.HTTPError, ValueError):
        pass
    return OllamaStatus(
        reachable=False,
        base_url=base_url,
        model=model,
        model_available=False,
    )


async def chat_json[T: BaseModel](
    base_url: str,
    model: str,
    *,
    system: str,
    user: str,
    schema_model: type[T],
    timeout: float = 90.0,
    num_ctx: int = 1536,
    num_predict: int = 180,
) -> T:
    clean_url = _ensure_local_url(base_url)
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    client_timeout = httpx.Timeout(timeout, connect=3.0)

    async with httpx.AsyncClient(timeout=client_timeout) as client:
        for attempt in range(2):
            body = {
                "model": model,
                "stream": False,
                "format": "json",
                "keep_alive": "10m",
                "options": {
                    "temperature": 0.2,
                    "num_ctx": num_ctx,
                    "num_predict": num_predict,
                },
                "messages": messages,
            }
            try:
                resp = await client.post(f"{clean_url}/api/chat", json=body)
                resp.raise_for_status()
                data = resp.json()
            except (httpx.HTTPError, ValueError) as exc:
                raise OllamaUnavailableError(f"Ollama request failed: {exc}") from exc

            content = str((data.get("message") or {}).get("content") or "").strip()
            if not content:
                if attempt == 1:
                    raise OllamaFormatError("Ollama returned empty content.")
                messages.append(
                    {
                        "role": "user",
                        "content": "Return strictly valid JSON matching only the requested keys.",
                    }
                )
                continue

            cleaned = _strip_json_fences(content)
            try:
                parsed = json.loads(cleaned)
                return schema_model.model_validate(parsed)
            except (json.JSONDecodeError, ValidationError) as exc:
                if attempt == 1:
                    raise OllamaFormatError(
                        f"Ollama returned invalid structured JSON: {exc}"
                    ) from exc
                messages.append({"role": "assistant", "content": content})
                messages.append(
                    {
                        "role": "user",
                        "content": "Return strictly valid JSON matching only the requested keys.",
                    }
                )

    raise OllamaFormatError("Ollama failed to produce valid JSON.")
