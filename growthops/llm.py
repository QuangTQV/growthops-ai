"""LLM gateway: thử lần lượt các provider trong LLM_CHAIN; hết thì trả None để dùng mẫu offline.
SDK của nhà cung cấp chỉ được import trong file này."""

import logging
import re

import httpx

from . import config

log = logging.getLogger("growthops.llm")


def _anthropic(system: str, user: str) -> str | None:
    if not config.get("ANTHROPIC_API_KEY"):
        return None
    import anthropic

    client = anthropic.Anthropic()
    response = client.beta.messages.create(
        model=config.get("ANTHROPIC_MODEL", "claude-opus-5-6"),
        max_tokens=16000,
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    if response.stop_reason == "refusal":
        return None
    return "".join(b.text for b in response.content if b.type == "text")


def _local(system: str, user: str) -> str | None:
    base, model = config.get("LOCAL_BASE_URL"), config.get("LOCAL_MODEL")
    if not base or not model:
        return None
    key = config.get("LOCAL_API_KEY")
    response = httpx.post(
        f"{base.rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {key}"} if key else {},
        json={"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
        timeout=120,
    )
    response.raise_for_status()
    text = response.json()["choices"][0]["message"]["content"]
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S)


PROVIDERS = {"anthropic": _anthropic, "local": _local}


def complete(system: str, user: str) -> tuple[str, str] | None:
    """Trả (nội dung, tên provider) hoặc None."""
    for name in config.get("LLM_CHAIN", "anthropic,local").split(","):
        provider = PROVIDERS.get(name.strip())
        if not provider:
            continue
        try:
            text = provider(system, user)
        except Exception as error:  # lỗi một provider không được làm hỏng quy trình tự động
            log.warning("LLM %s lỗi: %s", name, type(error).__name__)
            continue
        if text and text.strip():
            return text.strip(), name.strip()
    return None
