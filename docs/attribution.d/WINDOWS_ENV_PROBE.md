# Attribution Shard: `WINDOWS_ENV_PROBE`

- **组件路径**：[`scripts/windows_env_probe.py`](../../scripts/windows_env_probe.py)、[`tests/test_windows_env_probe.py`](../../tests/test_windows_env_probe.py)、[`docs/tool_catalog.json`](../../docs/tool_catalog.json)（`windows_env_probe` 条目）
- **性质与许可**：`@Student-coding-666` 独立编写的只读环境探测脚本与测试，Apache-2.0 许可。仅用 Python 标准库，不联网、不写仓库外路径；六条断言均在默认进程环境与本机夹具下验证。
- **来源**：来自 2026-12-03 在 Windows + 受限沙箱里跑通 Lean 4.36.0 Fast-Track 的实践（`docs/tooling/WINDOWS_WORKFLOW.md` 第 4 节记录了对应的报错与修法）。
