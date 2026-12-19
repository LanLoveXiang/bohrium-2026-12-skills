# 多数据库联合检索：示例

> 自造示例，非正式案例。以下数据为演示脚本行为而虚构，不对应任何真实文献或平台案例。

## 输入

见 `examples/input.json`。

## 调用

```bash
python3 scripts/dedup_sources.py examples/input.json output.json
python3 scripts/dedup_sources.py --self-test
```

## 输出要点

P1 与 W1 规范化 DOI 相同合并，sources=[PubMed, WoS]；E2 为 Embase 独有；矩阵 PubMed×WoS=1。

正式任务中把 input.json 换成真实材料，并按 SKILL.md 的质量门逐项核对后再交付。

输出还含：`field_provenance`（每条合并记录关键字段出处）、`field_completeness_by_source`（逐库关键字段完整率）、`incomplete_records`（缺题名/缺 DOI 清单）、`fuzzy_merges`（模糊合并分数，0.92–0.97 须抽查）、`within_source_duplicate_clusters`、`arithmetic_check` 与 `validation`（计数闭合/去重键唯一/来源标注/字段出处一致性，`validation.ok` 须为真，`--strict` 时不通过退出码为 1）、每条合并记录的 `dedup_key`（doi:… 或 title:…|year:…）。正式任务另按 SKILL.md 交付逐库检索式台账与去重台账。
