# Attribution Shard: `minify_lean`

- **组件路径**：[`scripts/minify_lean.py`](../../scripts/minify_lean.py)、[`tests/test_minify_lean.py`](../../tests/test_minify_lean.py)
- **性质与许可**：独立原创（`@ElixirTradingSystem`，由 claude-opus-5-5 / Claude Code 2.1.335 生成），Apache-2.0。
- **思路来源**：`cediric` 的已验收文件 `Conjectures.Goldbach.MoebiusShiftedPrimesLargeShift`（2,074,827 字节），其中有 42 行手写的 `open … renaming` 短别名，自有引理也用了 2–3 个字符的名字。本脚本把这一手法自动化，并加上根定理源码逐字节保留、重编后核对两项保护。
