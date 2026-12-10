# Baseline 5

| 文件 | 作用 |
|------|------|
| `consensus.py` | 多轮协商更新 |
| `vote_fallback.py` | 未一致时多数投票 |
| `pipeline.py` | 初评 → 协商至一致或达上限 → 可选投票 |
| `runner.py` / `deepseek-*.py` | 实验入口 |


严格分数一致为共识；超时则 B3 式投票兜底。