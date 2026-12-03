# Attribution Shard: `WINDOWS_SANDBOX_PITFALLS`

- **组件路径**：[`docs/tooling/WINDOWS_WORKFLOW.md`](../tooling/WINDOWS_WORKFLOW.md)（第 4 节「受限沙箱 / 中文代码页」）
- **性质与许可**：`@Student-coding-666` 独立编写的踩坑记录，Apache-2.0 许可。所有结论均在本机（Windows + PowerShell 5.1 + Python 3.12 + Lean 4.36.0 + 锁定 Mathlib）实测复现，含原始报错文本与对照修复结果。
- **来源**：来自 2026-12-03 在 `goldbach-proofs` 平台任务上跑通 Fast-Track KProof 的实践。`UnicodeDecodeError` 与 `ResearchSupport.Defs` 两处已由上游 `tools/goldbach.py` 修复，本节记录的是通用的排查方法与沙箱侧环境变量设置。
