# Attribution Shard: `prune_decls`

- **组件路径**：[`scripts/prune_decls.py`](../../scripts/prune_decls.py)、[`tests/test_prune_decls.py`](../../tests/test_prune_decls.py)
- **性质与许可**：独立原创（`@ElixirTradingSystem`，由 claude-opus-5-5 / Claude Code 2.1.335 生成），Apache-2.0。
- **思路来源**：社区里手工裁剪交付文件的做法，例如 `haor` 在 `L-goldbach-cut-282492990738a7ed8a8105e2` 中把切片引擎压进 2 MiB，以及本仓工作流文档中“体积紧张时删除未用定理”的建议。本脚本把这一步自动化，并在裁剪后核验结果。只用到 Lean 核心 API：`findDeclarationRanges?`、`ConstantInfo.getUsedConstantsAsSet`、`collectAxioms`。
