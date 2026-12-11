# baseline_common（仅工具层）

不含任何 Baseline 业务逻辑。各模式实现在：

- `baseline2/` … `baseline5/`

此处提供：

- `llm.py` — JSON 调用（由各地 baseline 的 `util.py` 注入）
- `bind_util.py` — `runner.py` 启动时绑定本目录 `util.start_one_session`
- `metric_utils.py` — 叶子分数/ issues 工具函数
- `metric_apply.py` — 将模型 JSON 写入 metric 树
- `prompts.py` — 角色与系统提示文案
- `agent_independent.py` — 单 Agent 独立按块打分（3 路共用）
- `exp_loop.py` — 断点续跑、写快照（各 baseline 的 `runner.py` 调用）
- `level_blocks.py` — 一级块一致判定、B2/B3 块内聚合、B4/B5 块级辩论/协商与合并