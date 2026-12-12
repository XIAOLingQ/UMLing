"""Baseline 4 专用模型配置（辩论 / Judge 可在此换模型或参数）。"""

from openai import OpenAI

client = OpenAI(
    api_key="sk-df1ff3a7585e41479e9862440972d29b",
    base_url="https://api.deepseek.com",
)


def start_one_session(messages: list[dict[str, str]]):
    return client.chat.completions.create(
        model="deepseek-flash",
        messages=messages,
        max_tokens=393216,
        temperature=0.3,
        extra_body={"thinking": {"type": "disabled"}},
    )