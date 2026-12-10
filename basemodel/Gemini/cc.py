import os
import requests

headers = {"Authorization": "Bearer " + "sk-Kl6xUhymeRGhJFChgaf7AzNqe4FBQCZ5NGaprU8UfdLvQYO4"}
payload = {'contents': [{'parts': [{'text': '1+2+3+4+5+....+999?'}], 'role': 'user'}],
 'systemInstruction': {'parts': [{'text': 'hi'}], 'role': 'user'},
 'generationConfig': {'temperature': 0.3,
                      'thinkingConfig': {'includeThoughts': False,
                                         'thinkingLevel': 'medium'}}}
response = requests.post('https://api.quickrouter.ai/v1beta/models/gemini-3.8-flash:streamGenerateContent?alt=sse', headers=headers, json=payload, timeout=120, stream=True)
response.raise_for_status()
response.encoding = "utf-8"
for line in response.iter_lines(decode_unicode=True):
    print(line, flush=True)