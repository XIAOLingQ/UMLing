"""统一 LLM 调用：默认使用 basemodel/deepseek/util.py。"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_DEEPSEEK_UTIL = _ROOT / "basemodel" / "deepseek" / "util.py"


def _load_start_one_session():
    spec = importlib.util.spec_from_file_location("deepseek_util", _DEEPSEEK_UTIL)
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载 {_DEEPSEEK_UTIL}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["deepseek_util_baseline"] = mod
    spec.loader.exec_module(mod)
    return mod.start_one_session


start_one_session = _load_start_one_session()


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
        resp = start_one_session(messages)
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
            messages.append(
                {
                    "role": "assistant",
                    "content": content,
                }
            )
            messages.append(
                {
                    "role": "user",
                    "content": "输出无法解析为 JSON，请严格只输出一个 JSON 对象，不要 Markdown 或其它文字。",
                }
            )
    raise RuntimeError(f"模型未返回合法 JSON: {content[:500]!r}") from last_err