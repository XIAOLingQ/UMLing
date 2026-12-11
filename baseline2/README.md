# Baseline 2

| 文件 | 作用 |
|------|------|
| `util.py` | **本 baseline 专用** API / 模型 / temperature |
| `pipeline.py` | 独立初评 → **逐一级块**均值+issues 并集 → 块级汇总 Agent → **合并** |
| `summary_agent.py` | 汇总 Agent |
| `runner.py` / `deepseek-*.py` | 实验入口 |

所有一级指标（CC1、CC2…）处理完毕后拼成一份最终 `metric`。

```bash
cd e:\UMLing\baseline2
python deepseek-class.py
```