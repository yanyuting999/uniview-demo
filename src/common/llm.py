"""大模型调用与输出解析。

- 文本生成：Ollama 优先，失败回退 DeepSeek（`LLM_PROVIDER` 可强制指定）
- 向量化：仅走 Ollama（DeepSeek 无 embedding 接口）
- 输出解析：把模型返回的文本稳健地解析成 JSON，并归一判定字段

业务层只调用这里的 `generate` / `embed` / `model_name`，
结构化输出统一用 `extract_json_object` + `normalize_decision`，不要在别处重复实现。
"""
import json
import logging
import re

import requests

from src.core.config import settings

logger = logging.getLogger(__name__)


class LLMOutputError(ValueError):
    """An incomplete/invalid reply, without including the model's source text."""


def _check_output(content, finish_reason, *, strict=False, structured=False):
    if finish_reason == "length":
        logger.warning("LLM output truncated (finish_reason=length)")
        if strict:
            raise LLMOutputError("LLM output truncated (finish_reason=length)")
    if strict and (not isinstance(content, str) or not content.strip()):
        raise LLMOutputError("LLM returned empty content")
    if structured:
        try:
            json.loads(content)
        except (ValueError, TypeError) as exc:
            raise LLMOutputError("LLM returned invalid JSON") from exc
    return content


def _ollama_generate(
    prompt: str, temperature: float, format_json: bool,
    max_tokens: int | None = None, timeout: float | None = None, *,
    messages: list[dict] | None = None, json_schema: dict | None = None,
    think: bool | None = None, context_length: int | None = None,
) -> str:
    payload = {
        "model": settings.ollama_model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": temperature},
    }
    url = settings.ollama_api_url
    if messages is not None:
        # Keep roles intact. Legacy prompt calls still use their configured endpoint.
        url = url.rsplit("/api/", 1)[0] + "/api/chat"
        payload.pop("prompt")
        payload["messages"] = messages
    if json_schema is not None or format_json:
        payload["format"] = json_schema if json_schema is not None else "json"
    if max_tokens is not None:
        payload["options"]["num_predict"] = max_tokens
    if context_length is not None:
        payload["options"]["num_ctx"] = context_length
    if think is not None:
        payload["think"] = think
    resp = requests.post(url, json=payload, timeout=timeout if timeout is not None else settings.ollama_timeout)
    resp.raise_for_status()
    data = resp.json()
    content = data.get("message", {}).get("content") if messages is not None else data["response"]
    structured = format_json or json_schema is not None
    return _check_output(content, data.get("done_reason"),
                         strict=messages is not None or structured, structured=structured)


def _deepseek_generate(
    prompt: str,
    temperature: float,
    max_tokens: int | None = None,
    timeout: float | None = None,
    *, messages: list[dict] | None = None, format_json: bool = False,
    json_schema: dict | None = None, think: bool | None = None,
) -> str:
    if not settings.deepseek_api_key:
        raise RuntimeError("DEEPSEEK_API_KEY is not configured")
    from openai import OpenAI

    client = OpenAI(api_key=settings.deepseek_api_key, base_url=settings.deepseek_base_url)
    structured = format_json or json_schema is not None
    strict = messages is not None or structured
    messages = [dict(message) for message in messages] if messages is not None else [
        {"role": "system", "content": "You are a helpful assistant"},
        {"role": "user", "content": prompt},
    ]
    if structured:
        # DeepSeek JSON mode guarantees JSON syntax, not our business schema.
        # Keep schema validation in the caller, even when it is included here.
        instruction = "Return only valid JSON, without Markdown or explanation."
        if json_schema is not None:
            instruction += " Follow this JSON Schema: " + json.dumps(json_schema, ensure_ascii=False)
        if messages and messages[0]["role"] == "system":
            messages[0]["content"] += "\n\n" + instruction
        else:
            messages.insert(0, {"role": "system", "content": instruction})
    # First use the caller's output budget.  For a structured proposal, a
    # length stop is not a valid response even when it contains a prefix of
    # JSON, so retry once without that cap rather than discarding the entire
    # extraction run.
    for attempt in (1, 2):
        kwargs: dict = {}
        if max_tokens and attempt == 1:
            kwargs["max_tokens"] = max_tokens
        if timeout:
            kwargs["timeout"] = timeout
        if structured:
            kwargs["response_format"] = {"type": "json_object"}
        if think is not None:
            kwargs["extra_body"] = {"thinking": {"type": "enabled" if think else "disabled"}}
        resp = client.chat.completions.create(
            model=settings.deepseek_model,
            messages=messages,
            stream=False,
            temperature=temperature,
            **kwargs,
        )
        content = resp.choices[0].message.content or ""
        finish_reason = resp.choices[0].finish_reason
        if structured and finish_reason == "length" and attempt == 1:
            logger.warning("deepseek structured output hit max_tokens; retrying without max_tokens")
            continue
        if content.strip():
            return _check_output(content, finish_reason, strict=strict, structured=structured)
        if strict:
            # Structured requests must keep their caller's output budget on retry.
            return _check_output(content, finish_reason, strict=True, structured=structured)
        logger.warning("deepseek returned empty content (attempt %s), retrying without max_tokens", attempt)
    return ""


def _provider_order() -> list[str]:
    if settings.llm_provider == "auto":
        return ["ollama", "deepseek"]
    if settings.llm_provider in {"ollama", "deepseek"}:
        return [settings.llm_provider]
    raise ValueError(f"unknown llm_provider: {settings.llm_provider}")


def generate(
    prompt: str = "",
    temperature: float = 0.2,
    format_json: bool = False,
    provider: str | None = None,
    max_tokens: int | None = None,
    timeout: float | None = None,
    *,
    messages: list[dict] | None = None,
    json_schema: dict | None = None,
    think: bool | None = None,
    context_length: int | None = None,
) -> tuple[str, str]:
    """生成文本，返回 (content, provider)。provider ∈ {"ollama", "deepseek"}。

    回显模型商：调用方可将 provider 写入 FileRecord.model_provider 或日志。

    provider 显式传入时强制使用该提供商（不做回退），例如 AI 审核固定走 deepseek。

    messages 保留角色，提供时取代 prompt；新增参数均为可选，返回值保持兼容。
    json_schema 由业务调用方定义：Ollama 使用约束生成，DeepSeek 使用 JSON
    模式并将 schema 加入提示词，业务字段仍必须由调用方校验。
    messages/JSON 调用拒绝空回复与截断回复；旧的普通文本调用保留原行为。
    """
    if provider is not None and provider not in {"ollama", "deepseek"}:
        raise ValueError(f"unknown llm_provider: {provider}")
    if messages is not None and (not messages or any(
        not isinstance(m, dict) or m.get("role") not in {"system", "user", "assistant"}
        or not isinstance(m.get("content"), str) for m in messages
    )):
        raise ValueError("messages must contain text messages with valid roles")
    if json_schema is not None and (not isinstance(json_schema, dict) or json_schema.get("type") != "object"):
        raise ValueError("json_schema must describe a JSON object")
    for name, value in (("max_tokens", max_tokens), ("context_length", context_length)):
        if value is not None and (type(value) is not int or value <= 0):
            raise ValueError(f"{name} must be a positive integer")
    last_error: Exception | None = None
    for current in ([provider] if provider else _provider_order()):
        try:
            if current == "ollama":
                content = _ollama_generate(prompt, temperature, format_json, max_tokens, timeout,
                    messages=messages, json_schema=json_schema, think=think, context_length=context_length)
                model = settings.ollama_model
            else:
                content = _deepseek_generate(prompt, temperature, max_tokens=max_tokens, timeout=timeout,
                    messages=messages, format_json=format_json, json_schema=json_schema, think=think)
                model = settings.deepseek_model
            logger.info("LLM generate provider=%s model=%s", current, model)
            return content, current
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            logger.warning("LLM provider=%s failed: %s", current, exc)
    raise RuntimeError(f"all LLM providers failed: {last_error}") from last_error


def model_name(provider: str) -> str:
    """返回指定提供商当前配置的模型名，用于前端展示。"""
    return settings.deepseek_model if provider == "deepseek" else settings.ollama_model


def _embedding_model() -> str:
    return settings.embedding_model or settings.ollama_embedding_model


def _ollama_embed(text: str) -> list[float]:
    base = settings.ollama_api_url.rsplit("/api/", 1)[0]
    url = f"{base}/api/embeddings"
    resp = requests.post(
        url,
        json={"model": _embedding_model(), "prompt": text},
        timeout=settings.ollama_timeout,
    )
    resp.raise_for_status()
    return resp.json()["embedding"]


def _openai_embed(text: str) -> list[float]:
    """走 OpenAI 兼容的 /v1/embeddings（vLLM、Xinference、云端 API 等）。"""
    base = (settings.embedding_base_url or "").rstrip("/")
    if not base:
        raise RuntimeError("EMBEDDING_BASE_URL is required when EMBEDDING_PROVIDER=openai")
    headers = {"Content-Type": "application/json"}
    if settings.embedding_api_key:
        headers["Authorization"] = f"Bearer {settings.embedding_api_key}"
    resp = requests.post(
        f"{base}/embeddings",
        json={"model": _embedding_model(), "input": text},
        headers=headers,
        timeout=settings.ollama_timeout,
    )
    resp.raise_for_status()
    return resp.json()["data"][0]["embedding"]


def embed(text: str) -> list[float]:
    """文本向量化。

    提供商由 `EMBEDDING_PROVIDER` 决定：

    - `ollama`（默认）：调 Ollama 的 `/api/embeddings`
    - `openai`：调任意 OpenAI 兼容服务的 `/v1/embeddings`
      （vLLM、Xinference、云端嵌入 API 等），需要配 `EMBEDDING_BASE_URL`

    DeepSeek 没有 embedding 接口，所以它不在这条链路上。
    """
    provider = (settings.embedding_provider or "ollama").strip().lower()
    if provider == "openai":
        return _openai_embed(text)
    if provider == "ollama":
        return _ollama_embed(text)
    raise ValueError(f"unknown embedding_provider: {settings.embedding_provider}")


# ------------------------- 结构化输出解析 -------------------------


def extract_json_object(text: str) -> dict:
    """从模型输出中取出 JSON 对象，容忍 markdown 代码块与前后多余文字。"""
    if not text:
        raise ValueError("empty model output")
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(.+?)```", cleaned, re.S)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start != -1 and end > start:
        return json.loads(cleaned[start : end + 1])
    raise ValueError(f"model output is not valid JSON: {text[:200]}")


def normalize_decision(value) -> str | None:
    """把模型返回的判定归一到 approve / reject。"""
    decision = str(value or "").strip().lower()
    if decision in {"approve", "accept", "accepted", "yes", "通过"}:
        return "approve"
    if decision in {"reject", "rejected", "no", "驳回"}:
        return "reject"
    return None


__all__ = [
    "embed",
    "extract_json_object",
    "generate",
    "model_name",
    "normalize_decision",
]
