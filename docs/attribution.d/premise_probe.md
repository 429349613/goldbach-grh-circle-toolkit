# Attribution Shard: `premise_probe`

- **组件路径**：[`scripts/premise_probe.py`](../../scripts/premise_probe.py)、[`tests/test_premise_probe.py`](../../tests/test_premise_probe.py)
- **性质与许可**：独立编写的纯标准库 Python 脚本（离线、只读、无网络），Apache-2.0 许可。
- **功能**：领取前离线还原研究台可领任务的冻结 Lean 命题 —— 从已合并切题证明 `lean/Conjectures/Cuts/Cut*.lean` 中解析 `-- child N zh:` 摘要与括号配平的前提假设，按摘要对齐 `tools/goldbach.py tasks` 快照，显式标注摘要歧义与未匹配项；`--probe` 可把还原出的命题批量交给 `omega / linarith / norm_num / simp` 战术组，配合 `-DmaxErrors` 与行号区间归因，判定哪些前提可被平凡证出。
- **数据边界**：仅使用研究台公开的前提文本，不读取、不缓存、不输出任何证明体；不访问任何任务 API。
- **上游依赖**：前提与摘要格式读自 [`CGandGameEngineLearner/goldbach-proofs`](https://github.com/CGandGameEngineLearner/goldbach-proofs) 的 `Conjectures.Cuts` 目录约定。
- **生成环境**：Model: deepseek v4.1 flash / harness: trae
