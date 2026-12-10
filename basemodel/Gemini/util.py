from openai import OpenAI

client = OpenAI(
    api_key="sk-Kl6xUhymeRGhJFChgaf7AzNqe4FBQCZ5NGaprU8UfdLvQYO4",
    base_url="https://api.quickrouter.cc/v1"
)


def start_one_session(messages: list[dict[str, str]]):
    response = client.chat.completions.create(
        model="gemini-3.8-flash",
        messages=messages,
        max_tokens=131072,
        temperature=0.3,
        reasoning_effort="none"
    )
    return response

if __name__ == "__main__":
    prompt = [
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好"},
        {"role": "user", "content": "我上句话说了什么"}

    ]
    print(start_one_session(prompt))