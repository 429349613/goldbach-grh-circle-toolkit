# Attribution Shard: `lemma_index_related`

- **组件路径**：[`scripts/lemma_index.py`](../../scripts/lemma_index.py) 的 `build --include` 与 `related` 子命令、[`docs/LEMMA_INDEX.md`](../LEMMA_INDEX.md) 的“Related results”一节、[`tests/test_lemma_index.py`](../../tests/test_lemma_index.py)
- **性质与许可**：`@JasperHuwww` 独立原创的标准库 Python 实现，Apache-2.0 许可；在本仓已合入的 `lemma_index.py`（#126）与 `audit_statements.py`（#110）之上扩展，复用其声明解析。
- **动机与数据**：#175 认领的前四个 kit 中有三个重述了主线已有结果（#182、#180、#179）。测试夹具中的三条草稿陈述引自这三个 PR 的首个提交，用作验收用例；对应的主线结果分别是 `CongruenceVarianceCircleKit`、`CenteredBilinearReflectionKit`、`FareySobolevKit`/`FejerSamplingKit` 中的定理。
- **方法**：常量集合、逆文档频率加权与加权 Jaccard 相似度是信息检索中的标准做法；定义展开、Mathlib 等价表与结论形状特征为本工具针对 Lean 陈述的设计。
- **模型与工具声明**：代码、测试与文档由 Claude Opus 5.5（Claude Code）在 `@JasperHuwww` 指导下生成；排序在主线 5489cb9 与 goldbach-proofs 32893cc96 上人工核对。
