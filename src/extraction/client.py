"""Provider-Independent LLM Extraction Clients (Google Gemini + DeepSeek + Mock) & Cache.

Supports:
- Google Gemini REST API (v1beta, pure-stdlib urllib, zero extra SDK dependencies;
  supports responseMimeType="application/json", responseJsonSchema adapter,
  non-thinking mode on 2.5+ models, token usageMetadata, modelVersion, and GET /models).
- OpenAI-compatible DeepSeek client (retained as optional secondary provider).
- Injectable mock transports for deterministic offline testing.
- Provider-isolated append-only cache keyed by SHA-256(provider, provision_id, version_id,
  source_text_hash, model_name, prompt_version, schema_version, context_hash, temperature).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import time
from typing import Any, Optional, Protocol
import urllib.error
import urllib.request

NON_RETRYABLE_HTTP_CODES = frozenset({400, 401, 402, 403, 404, 429})
GEMINI_DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
DEEPSEEK_DEFAULT_BASE_URL = "https://api.deepseek.com"


class LLMClientError(RuntimeError):
    """Raised when the external LLM API fails (auth, quota, model, timeout, or retry exhaustion)."""

    def __init__(
        self,
        message: str,
        *,
        status_code: Optional[int] = None,
        error_code: Optional[str] = None,
        retryable: bool = True,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.retryable = retryable


@dataclass(frozen=True)
class LLMCompletionResult:
    content: str
    provider: str
    requested_model: str
    actual_model: str
    response_id: Optional[str]
    prompt_tokens: Optional[int]
    completion_tokens: Optional[int]
    total_tokens: Optional[int]
    attempts: int
    retries: int


class ExtractionLLMProtocol(Protocol):
    provider: str
    model_name: str
    temperature: float

    def extract_raw(self, system_prompt: str, user_prompt: str) -> str:
        ...


@dataclass(frozen=True)
class ExtractionClientConfig:
    provider: str = ""  # Empty -> resolves from LLM_PROVIDER env var, else "gemini"
    model_name: str = ""  # Empty -> resolves from GEMINI_MODEL / DEEPSEEK_MODEL env var
    base_url: str = ""  # Empty -> provider default
    api_key_env: str = ""  # Empty -> GEMINI_API_KEY / DEEPSEEK_API_KEY
    temperature: float = 0.0
    max_tokens: int = 2048
    timeout_seconds: float = 60.0
    max_retries: int = 2
    retry_backoff_seconds: float = 1.0
    max_total_calls: Optional[int] = None
    disable_thinking: bool = True

    def resolved_provider(self) -> str:
        val = (self.provider or os.getenv("LLM_PROVIDER", "")).strip().lower()
        return val or "gemini"

    def resolved_model_name(self) -> str:
        if self.model_name:
            return self.model_name
        prov = self.resolved_provider()
        if prov == "gemini":
            return os.getenv("GEMINI_MODEL", "").strip() or "gemini-2.5-flash"
        return os.getenv("DEEPSEEK_MODEL", "").strip() or "deepseek-flash"

    def resolved_base_url(self) -> str:
        if self.base_url:
            return self.base_url
        return GEMINI_DEFAULT_BASE_URL if self.resolved_provider() == "gemini" else DEEPSEEK_DEFAULT_BASE_URL

    def resolved_api_key_env(self) -> str:
        if self.api_key_env:
            return self.api_key_env
        return "GEMINI_API_KEY" if self.resolved_provider() == "gemini" else "DEEPSEEK_API_KEY"


def compute_cache_key(
    *,
    provider: str = "gemini",
    provision_id: str,
    version_id: str,
    source_text_hash: str,
    model_name: str,
    prompt_version: str,
    schema_version: str,
    context_text: Optional[str] = None,
    temperature: float = 0.0,
) -> str:
    """Compute provider- and model-isolated SHA-256 cache key."""
    context_hash = (
        hashlib.sha256(context_text.encode("utf-8")).hexdigest().lower()
        if context_text
        else ""
    )
    payload = {
        "provider": provider.strip().lower(),
        "provision_id": provision_id,
        "version_id": version_id,
        "source_text_hash": source_text_hash,
        "model_name": model_name,
        "prompt_version": prompt_version,
        "schema_version": schema_version,
        "context_hash": context_hash,
        "temperature": temperature,
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest().lower()


def adapt_schema_for_gemini(schema: dict[str, Any]) -> dict[str, Any]:
    """Adapt JSON Schema for Gemini `generationConfig.responseJsonSchema` without weakening local validation.

    Strips top-level `$schema` and `title` metadata keys while preserving all structural
    constraints (`type`, `properties`, `required`, `items`, `enum`, `additionalProperties`).
    """
    def _clean(node: Any) -> Any:
        if isinstance(node, dict):
            return {
                k: _clean(v)
                for k, v in node.items()
                if k not in {"$schema", "title"}
            }
        if isinstance(node, list):
            return [_clean(item) for item in node]
        return node

    return _clean(schema)


class ExtractionCache:
    """Append-only file-per-key JSON cache (never overwrites existing cached entries)."""

    def __init__(self, cache_dir: Path | str) -> None:
        self.cache_dir = Path(cache_dir)

    def _entry_path(self, cache_key: str) -> Path:
        return self.cache_dir / f"{cache_key}.json"

    def get(self, cache_key: str) -> Optional[dict[str, Any]]:
        path = self._entry_path(cache_key)
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def put(self, cache_key: str, entry: dict[str, Any]) -> Path:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        path = self._entry_path(cache_key)
        if not path.exists():
            record = {
                "cache_key": cache_key,
                "cached_utc": datetime.now(timezone.utc).isoformat(),
                **entry,
            }
            path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        return path


def _extract_http_status(exc: Exception) -> Optional[int]:
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code
    code = getattr(exc, "status_code", None)
    return int(code) if isinstance(code, int) else None


def _classify_non_retryable_code(status_code: int) -> str:
    if status_code in (401, 403):
        return "AUTH_ERROR"
    if status_code == 402:
        return "INSUFFICIENT_BALANCE"
    if status_code == 429:
        return "QUOTA_EXCEEDED"
    if status_code == 404:
        return "MODEL_NOT_FOUND"
    return "BAD_REQUEST"


# ---------------------------------------------------------------------------
# Google Gemini REST Client (Primary CCES Provider)
# ---------------------------------------------------------------------------

class _StdlibGeminiRestTransport:
    """Pure-stdlib HTTP transport for Google Gemini REST API v1beta (key passed in header)."""

    def __init__(self, *, api_key: str, base_url: str) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")

    def list_models(self, timeout: float = 30.0) -> list[dict[str, Any]]:
        req = urllib.request.Request(
            f"{self._base_url}/models",
            headers={"x-goog-api-key": self._api_key},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        return payload.get("models", [])

    def generate_content(self, *, model: str, body: dict[str, Any], timeout: float = 60.0) -> dict[str, Any]:
        model_id = model.removeprefix("models/")
        req = urllib.request.Request(
            f"{self._base_url}/models/{model_id}:generateContent",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": self._api_key,
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))


class GeminiExtractionClient:
    """Google Gemini API client using pure-stdlib REST transport (or injectable mock transport)."""

    def __init__(
        self,
        config: Optional[ExtractionClientConfig] = None,
        *,
        api_key: Optional[str] = None,
        transport: Any = None,
        env_file: Optional[Path | str] = None,
    ) -> None:
        self.config = config or ExtractionClientConfig(provider="gemini")
        self._env_file = Path(env_file) if env_file else None
        self.provider = "gemini"
        self.model_name = self.config.resolved_model_name()
        self.temperature = self.config.temperature
        self._explicit_api_key = api_key
        self._transport = transport
        self.total_api_calls = 0
        self.total_retries = 0
        self.model_list_calls = 0

    def _resolve_api_key(self) -> str:
        from dotenv import load_dotenv

        if self._env_file is not None:
            load_dotenv(self._env_file)
        else:
            load_dotenv()
        env_var = self.config.resolved_api_key_env()
        key = self._explicit_api_key or os.getenv(env_var)
        if not key:
            raise LLMClientError(
                f"Missing Gemini API key in environment variable {env_var}",
                status_code=401,
                error_code="AUTH_ERROR",
                retryable=False,
            )
        return key

    def _get_transport(self):
        if self._transport is not None:
            return self._transport
        key = self._resolve_api_key()
        self._transport = _StdlibGeminiRestTransport(
            api_key=key,
            base_url=self.config.resolved_base_url(),
        )
        return self._transport

    def build_request_body(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        response_schema: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        gen_cfg: dict[str, Any] = {
            "temperature": self.config.temperature,
            "maxOutputTokens": self.config.max_tokens,
            "responseMimeType": "application/json",
        }
        if response_schema is not None:
            gen_cfg["responseJsonSchema"] = adapt_schema_for_gemini(response_schema)
        if self.config.disable_thinking:
            if "2.5" in self.model_name:
                gen_cfg["thinkingConfig"] = {"thinkingBudget": 0}
            elif any(prefix in self.model_name for prefix in ("gemini-3", "gemini-4")):
                gen_cfg["thinkingConfig"] = {"thinkingLevel": "minimal"}
        return {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": gen_cfg,
        }

    def list_available_models(self) -> list[str]:
        """List models supporting generateContent (tracked separately from generation calls)."""
        transport = self._get_transport()
        self.model_list_calls += 1
        try:
            models = transport.list_models(timeout=self.config.timeout_seconds)
        except Exception as exc:
            status_code = _extract_http_status(exc)
            err_code = _classify_non_retryable_code(status_code) if status_code else "MODEL_LIST_ERROR"
            raise LLMClientError(
                f"Failed to list Gemini models: {type(exc).__name__}: {exc}",
                status_code=status_code,
                error_code=err_code,
                retryable=False,
            ) from exc

        supported: list[str] = []
        for item in models:
            if isinstance(item, str):
                supported.append(item.removeprefix("models/"))
            elif isinstance(item, dict):
                methods = item.get("supportedGenerationMethods") or []
                if not methods or "generateContent" in methods:
                    name = str(item.get("name", "")).removeprefix("models/")
                    if name:
                        supported.append(name)
        return sorted(set(supported))

    def parse_response_payload(
        self,
        payload: dict[str, Any],
        *,
        attempts: int,
    ) -> LLMCompletionResult:
        candidates = payload.get("candidates") or []
        if not candidates:
            block_reason = (payload.get("promptFeedback") or {}).get("blockReason")
            raise LLMClientError(
                f"Gemini returned no candidates (blockReason={block_reason!r})",
                error_code="EMPTY_CANDIDATES",
                retryable=False,
            )
        parts = (candidates[0].get("content") or {}).get("parts") or []
        text_parts = [p["text"] for p in parts if isinstance(p, dict) and isinstance(p.get("text"), str)]
        content = "".join(text_parts).strip()
        if not content:
            raise LLMClientError("Gemini returned empty text content", error_code="EMPTY_CONTENT")

        usage = payload.get("usageMetadata") or {}
        return LLMCompletionResult(
            content=content,
            provider=self.provider,
            requested_model=self.model_name,
            actual_model=payload.get("modelVersion") or self.model_name,
            response_id=payload.get("responseId"),
            prompt_tokens=usage.get("promptTokenCount"),
            completion_tokens=usage.get("candidatesTokenCount"),
            total_tokens=usage.get("totalTokenCount"),
            attempts=attempts,
            retries=attempts - 1,
        )

    def extract_with_metadata(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        response_schema: Optional[dict[str, Any]] = None,
    ) -> LLMCompletionResult:
        transport = self._get_transport()
        body = self.build_request_body(
            system_prompt, user_prompt, response_schema=response_schema
        )
        max_attempts = self.config.max_retries + 1
        last_exc: Optional[Exception] = None
        attempts_made = 0

        for attempt in range(max_attempts):
            if (
                self.config.max_total_calls is not None
                and self.total_api_calls >= self.config.max_total_calls
            ):
                raise LLMClientError(
                    f"API call budget exhausted (max_total_calls={self.config.max_total_calls})",
                    error_code="BUDGET_EXHAUSTED",
                    retryable=False,
                )
            self.total_api_calls += 1
            attempts_made += 1
            if attempt > 0:
                self.total_retries += 1
            try:
                payload = transport.generate_content(
                    model=self.model_name,
                    body=body,
                    timeout=self.config.timeout_seconds,
                )
                return self.parse_response_payload(payload, attempts=attempts_made)
            except Exception as exc:
                last_exc = exc
                status_code = _extract_http_status(exc)
                if status_code in NON_RETRYABLE_HTTP_CODES:
                    err_code = _classify_non_retryable_code(status_code)
                    raise LLMClientError(
                        f"Non-retryable Gemini API error [{err_code}] (HTTP {status_code}): {exc}",
                        status_code=status_code,
                        error_code=err_code,
                        retryable=False,
                    ) from exc
                if isinstance(exc, LLMClientError) and not exc.retryable:
                    raise
                if attempt < max_attempts - 1:
                    sleep_s = self.config.retry_backoff_seconds * (2 ** attempt)
                    if sleep_s > 0:
                        time.sleep(sleep_s)

        raise LLMClientError(
            f"Gemini API failed after {attempts_made} attempt(s): {type(last_exc).__name__}: {last_exc}",
            error_code="RETRY_EXHAUSTED",
        ) from last_exc

    def extract_raw(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        response_schema: Optional[dict[str, Any]] = None,
    ) -> str:
        return self.extract_with_metadata(
            system_prompt, user_prompt, response_schema=response_schema
        ).content


# ---------------------------------------------------------------------------
# OpenAI-Compatible Client (DeepSeek Optional Secondary Provider)
# ---------------------------------------------------------------------------

class _StdlibChoice:
    def __init__(self, content: Optional[str]) -> None:
        self.message = type("Msg", (), {"content": content})()


class _StdlibUsage:
    def __init__(self, raw: dict[str, Any]) -> None:
        self.prompt_tokens = raw.get("prompt_tokens")
        self.completion_tokens = raw.get("completion_tokens")
        self.total_tokens = raw.get("total_tokens")


class _StdlibCompletionResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        content = payload["choices"][0]["message"]["content"]
        self.choices = [_StdlibChoice(content)]
        self.model = payload.get("model")
        self.id = payload.get("id")
        self.usage = _StdlibUsage(payload.get("usage") or {})


class _StdlibOpenAICompatTransport:
    """Pure-stdlib OpenAI-compatible HTTP transport fallback when openai SDK is absent."""

    def __init__(self, *, api_key: str, base_url: str) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._endpoint = self._base_url + "/chat/completions"
        self.chat = self
        self.completions = self

    def list_models(self, timeout: float = 30.0) -> list[str]:
        req = urllib.request.Request(
            self._base_url + "/models",
            headers={"Authorization": f"Bearer {self._api_key}"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        return [item["id"] for item in payload.get("data", []) if "id" in item]

    def create(
        self,
        *,
        model,
        messages,
        temperature=0.0,
        max_tokens=2048,
        response_format=None,
        timeout=60.0,
    ):
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format is not None:
            body["response_format"] = response_format
        req = urllib.request.Request(
            self._endpoint,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        return _StdlibCompletionResponse(payload)


class OpenAICompatibleExtractionClient:
    """Optional DeepSeek / OpenAI-compatible client (retained for provider independence)."""

    def __init__(
        self,
        config: Optional[ExtractionClientConfig] = None,
        *,
        api_key: Optional[str] = None,
        transport: Any = None,
        env_file: Optional[Path | str] = None,
    ) -> None:
        self.config = config or ExtractionClientConfig(provider="deepseek")
        self._env_file = Path(env_file) if env_file else None
        self.provider = self.config.resolved_provider()
        self.model_name = self.config.resolved_model_name()
        self.temperature = self.config.temperature
        self._explicit_api_key = api_key
        self._transport = transport
        self.total_api_calls = 0
        self.total_retries = 0
        self.model_list_calls = 0

    def _resolve_api_key(self) -> str:
        from dotenv import load_dotenv

        if self._env_file is not None:
            load_dotenv(self._env_file)
        else:
            load_dotenv()
        env_var = self.config.resolved_api_key_env()
        key = self._explicit_api_key or os.getenv(env_var)
        if not key:
            raise LLMClientError(
                f"Missing API key in environment variable {env_var}",
                status_code=401,
                error_code="AUTH_ERROR",
                retryable=False,
            )
        return key

    def _get_transport(self):
        if self._transport is not None:
            return self._transport
        key = self._resolve_api_key()
        base_url = self.config.resolved_base_url()
        try:
            from openai import OpenAI

            self._transport = OpenAI(
                api_key=key,
                base_url=base_url,
                timeout=self.config.timeout_seconds,
                max_retries=0,
            )
            return self._transport
        except ImportError:
            self._transport = _StdlibOpenAICompatTransport(api_key=key, base_url=base_url)
            return self._transport

    def list_available_models(self) -> list[str]:
        transport = self._get_transport()
        self.model_list_calls += 1
        if hasattr(transport, "list_models"):
            return transport.list_models(timeout=self.config.timeout_seconds)
        if hasattr(transport, "models") and hasattr(transport.models, "list"):
            return [m.id for m in transport.models.list().data]
        raise LLMClientError("Configured transport does not support model listing", retryable=False)

    def extract_with_metadata(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        response_schema: Optional[dict[str, Any]] = None,
    ) -> LLMCompletionResult:
        transport = self._get_transport()
        max_attempts = self.config.max_retries + 1
        last_exc: Optional[Exception] = None
        attempts_made = 0

        for attempt in range(max_attempts):
            if (
                self.config.max_total_calls is not None
                and self.total_api_calls >= self.config.max_total_calls
            ):
                raise LLMClientError(
                    f"API call budget exhausted (max_total_calls={self.config.max_total_calls})",
                    error_code="BUDGET_EXHAUSTED",
                    retryable=False,
                )
            self.total_api_calls += 1
            attempts_made += 1
            if attempt > 0:
                self.total_retries += 1
            try:
                response = transport.chat.completions.create(
                    model=self.model_name,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    temperature=self.config.temperature,
                    max_tokens=self.config.max_tokens,
                    response_format={"type": "json_object"},
                    timeout=self.config.timeout_seconds,
                )
                content = response.choices[0].message.content
                if content is None:
                    raise LLMClientError("Empty content returned by LLM API")
                usage = getattr(response, "usage", None)
                return LLMCompletionResult(
                    content=content.strip(),
                    provider=self.provider,
                    requested_model=self.model_name,
                    actual_model=getattr(response, "model", None) or self.model_name,
                    response_id=getattr(response, "id", None),
                    prompt_tokens=getattr(usage, "prompt_tokens", None) if usage else None,
                    completion_tokens=getattr(usage, "completion_tokens", None) if usage else None,
                    total_tokens=getattr(usage, "total_tokens", None) if usage else None,
                    attempts=attempts_made,
                    retries=attempts_made - 1,
                )
            except Exception as exc:
                last_exc = exc
                status_code = _extract_http_status(exc)
                if status_code in NON_RETRYABLE_HTTP_CODES:
                    err_code = _classify_non_retryable_code(status_code)
                    raise LLMClientError(
                        f"Non-retryable API error [{err_code}] (HTTP {status_code}): {exc}",
                        status_code=status_code,
                        error_code=err_code,
                        retryable=False,
                    ) from exc
                if isinstance(exc, LLMClientError) and not exc.retryable:
                    raise
                if attempt < max_attempts - 1:
                    sleep_s = self.config.retry_backoff_seconds * (2 ** attempt)
                    if sleep_s > 0:
                        time.sleep(sleep_s)

        raise LLMClientError(
            f"LLM API failed after {attempts_made} attempt(s): {type(last_exc).__name__}: {last_exc}",
            error_code="RETRY_EXHAUSTED",
        ) from last_exc

    def extract_raw(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        response_schema: Optional[dict[str, Any]] = None,
    ) -> str:
        return self.extract_with_metadata(
            system_prompt, user_prompt, response_schema=response_schema
        ).content


def create_extraction_client(
    config: Optional[ExtractionClientConfig] = None,
    *,
    api_key: Optional[str] = None,
    transport: Any = None,
    env_file: Optional[Path | str] = None,
):
    """Factory returning the configured provider client (gemini default, deepseek optional)."""
    cfg = config or ExtractionClientConfig()
    if env_file is not None:
        from dotenv import load_dotenv
        load_dotenv(Path(env_file))
    prov = cfg.resolved_provider()
    if prov == "gemini":
        return GeminiExtractionClient(cfg, api_key=api_key, transport=transport, env_file=env_file)
    if prov == "deepseek":
        return OpenAICompatibleExtractionClient(cfg, api_key=api_key, transport=transport, env_file=env_file)
    raise ValueError(f"Unsupported LLM_PROVIDER: {prov!r} (expected 'gemini' or 'deepseek')")
