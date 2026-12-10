# Baseline 2

业务代码在本目录：

| 文件 | 作用 |
|------|------|
| `config.py` | 常量、题目、输出路径 |
| `pipeline.py` | 独立评价 → 均值 → issues 并集 → 汇总 Agent |
| `summary_agent.py` | 汇总 Agent 提示与调用 |
| `runner.py` | `ScoreJobConfig` + `run_job` |
| `util.py` | **本 baseline 专用** API / 模型 / temperature |
| `deepseek-*.py` | 入口（对齐 `basemodel/deepseek/deepseek-class.py`） |

```bash
cd e:\UMLing\baseline2
python deepseek-class.py
```