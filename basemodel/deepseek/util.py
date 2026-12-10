from openai import OpenAI

client = OpenAI(
    api_key="sk-df1ff3a7585e41479e9862440972d29b",
    base_url="https://api.deepseek.com"
)


def start_one_session(messages: list[dict[str, str]]):
    response = client.chat.completions.create(
        model="deepseek-v4-pro",
        messages=messages,
        max_tokens=393216,
        temperature=0.3,
        extra_body={
            "thinking": {
                "type": "disabled"
            }
        }
    )
    return response

if __name__ == "__main__":
    prompt = [
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好"},
        {"role": "user", "content": "我上句话说了什么"}

    ]
    print(start_one_session(prompt).choices[0].message.content)