from openai import OpenAI

client = OpenAI(
    api_key="sk-ws-H.XLIDMXH.n3zg.MEYCIQD9WmrV-_eOYqMEuX3q9ILhkM6Vs9Fox2qsAiFfbD1ppwIhAO5iAs4pJy4iGvJ9W9z4oir0IAmzFxsZRknQgWw1Ma2Z",
    base_url="https://maas.qianwenaiapi.com/compatible-mode/v1"
)


def start_one_session(messages: list[dict[str, str]]):
    response = client.chat.completions.create(
        model="qwen3.7-plus",
        messages=messages,
        max_tokens=131072,
        temperature=0.3,
        extra_body={
            "enable_thinking": False
        }
    )
    return response

if __name__ == "__main__":
    prompt = [
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好"},
        {"role": "user", "content": "我上句话说了什么"}

    ]
    # print(start_one_session(prompt).choices[0].message.content)

    response = start_one_session(prompt)

    msg = response.choices[0].message

    print("思考内容：", getattr(msg, "reasoning_content", None))
    print("最终回答：", msg.content)
    print("Token用量：", response.usage)