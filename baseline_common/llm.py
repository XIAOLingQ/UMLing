"""JSON 对话封装；实际模型由 `configure_llm` / 各 baseline 的 util.py 注入。"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

_start_one_session: Callable[[list[dict[str, str]]], Any] | None = None


def configure_llm(start_one_session: Callable[[list[dict[str, str]]], Any]) -> None:
    """由 baselineN/runner.py 在 import pipeline 之前调用。"""
    global _start_one_session
    _start_one_session = start_one_session


def _session(messages: list[dict[str, str]]):
    if _start_one_session is None:
        raise RuntimeError(
            "尚未绑定 LLM：请在对应 baseline 目录的 runner.py 中调用 configure_llm(util.start_one_session)"
        )
    return _start_one_session(messages)


def extract_json_object(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{[\s\S]*\}", text)
        if not m:
            raise
        return json.loads(m.group())


def call_json(
    *,
    system_prompt: str,
    user_content: str,
    extra_messages: list[dict[str, str]] | None = None,
    max_attempts: int = 3,
) -> tuple[dict[str, Any], dict[str, int]]:
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "api_calls": 0}
    messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    if extra_messages:
        messages.extend(extra_messages)
    messages.append({"role": "user", "content": user_content})
    content = ""
    last_err: Exception | None = None
    for _ in range(max_attempts):
        resp = _session(messages)
        usage["api_calls"] += 1
        raw_usage = getattr(resp, "usage", None)
        if raw_usage:
            usage["prompt_tokens"] += int(getattr(raw_usage, "prompt_tokens", 0) or 0)
            usage["completion_tokens"] += int(getattr(raw_usage, "completion_tokens", 0) or 0)
            usage["total_tokens"] += int(getattr(raw_usage, "total_tokens", 0) or 0)
        content = resp.choices[0].message.content or ""
        try:
            parsed = extract_json_object(content)
            return parsed, usage
        except (json.JSONDecodeError, ValueError) as e:
            last_err = e
            messages.append({"role": "assistant", "content": content})
            messages.append(
                {
                    "role": "user",
                    "content": "输出无法解析为 JSON，请严格只输出一个 JSON 对象，不要 Markdown 或其它文字。",
                }
            )
    raise RuntimeError(f"模型未返回合法 JSON: {content[:500]!r}") from last_err