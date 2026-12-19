---
name: multi-database-search
description: 合并多个数据库的检索结果、按 DOI 与题名去重并产出来源覆盖与重叠矩阵时使用
---

# 多数据库联合检索

## 1. 触发 / 不触发边界

**触发**：同一主题在多个数据库（PubMed、WoS、Embase、CNKI 等）分别检索后需合并、去重、统计每来源独有贡献时触发；也适用于多份导出清单合并成一份干净清单。

**不触发**：单来源清单做纳排（转文献筛选与智能排序）；评估是否漏检已知文献（转检索覆盖率与遗漏分析，需独立参考集）；追踪新增文献（转最新文献发现与追踪）。

## 2. 输入盘点

先清点收到的材料并写入盘点记录，再开始处理；不假设不存在的材料。盘点至少包括：

- 各来源记录：每条带 source，尽量含 DOI、题名、作者、年份
- 每来源检索式与检索日期；缺失时声明不可复现
- 合并口径：预印本与正式版是否同一文献，未确认按默认同题不同 DOI 不合并并报告
- 缺失处理：无 DOI 靠题名匹配并标注依据；无题名单独列出不静默丢弃

盘点结果（总数、字段完整度、缺失项）必须出现在最终报告中，并与产出计数对账。

## 3. 执行步骤

1. **盘点各来源**：逐来源计数、DOI 缺失率、字段完整度作对账基线。产出：见本步说明与输出契约。
2. **统一字段**：映射为 id/source/doi/title/authors/year/abstract，保留原始 id，映射表随报告交付。产出：见本步说明与输出契约。
3. **运行去重脚本**：python3 scripts/dedup_sources.py input.json output.json，产出去重清单、合并簇、重叠矩阵、独有贡献。产出：见本步说明与输出契约。
4. **裁定冲突**：doi_conflicts 逐条裁定预印本/正式版/勘误/不同文献，记录结论不回改默认规则。产出：见本步说明与输出契约。
5. **报告来源价值**：以重叠矩阵与独有贡献说明来源不可替代性，不擅自建议删除既定来源。产出：见本步说明与输出契约。

脚本仅用 Python 标准库、不联网；运行前可用 `--self-test` 验证脚本完好。脚本输出是判定依据，人工复核只处理脚本标记的不确定与冲突项，复核结论留痕。

## 4. 判断规则要点

DOI 规范化相同即合并；无 DOI 靠规范化题名+年份/作者或模糊题名≥0.92；同题不同 DOI 绝不自动合并列冲突待裁定；合并保留最完整记录补缺失字段，来源与成员 id 全保留。细则见 references/rules.md。

完整规则、常见坑与证据要求见 `references/rules.md`，执行前通读，冲突时以 rules.md 的细则为准并在报告中注明所用规则版本。

## 5. 质量门

提交前逐项核对，任一不通过必须修复或在 uncertainties 中显式声明：

- [ ] 输入总数 = 去重后数 + duplicates_removed
- [ ] 合并簇有依据与成员 id
- [ ] doi_conflicts 已裁定或声明未裁定
- [ ] 矩阵对角线与独有贡献可复算
- [ ] 残缺记录单独列出未丢弃
- [ ] 去重记录保留 sources 与 member_ids 可回溯

## 6. 异常与不确定性

检索式/日期缺失声明不可复现；模糊合并 0.92–0.97 列出抽查；同题不同 DOI 未裁定保留两条并说明计数影响；source 缺失归 unknown 并报数。

通用原则：缺数据、冲突、无法核验一律显式标注，绝不静默处理；status 为 partial 或 blocked 时在 uncertainties 中写明缺什么、已完成什么。

## 7. 输出契约

输出文件清单：

- deduped_records.json（去重清单、合并簇、矩阵、独有贡献、冲突）
- report.md（盘点、字段映射、冲突裁定、来源价值）
- result.json

`result.json` 字段：`case_id`（来自 case.json 原样回填，缺失填 null 并在 uncertainties 说明）、`result`、`evidence`（每条含 claim/source/locator/quote_or_value）、`status`（completed/partial/blocked）、`uncertainties`、`artifacts`、`log`（关键步骤与脚本调用记录，含规则版本）。

本题 result 结构：result 含 input_count、deduped_count、per_source_counts、overlap_matrix、unique_contribution；evidence 引用合并簇与冲突；uncertainties 列未裁定冲突。

无定位的结论不得写成事实；原始输入不覆盖，中间产物与最终产物分开命名。

## 8. 禁止事项

- 不凭题名相似合并 DOI 不同的记录
- 不丢弃合并簇成员信息
- 不把独有贡献低表述为来源无价值
- 不捏造检索式、日期、来源名
- 不用去重后数量冒充覆盖率
- 不捏造引用、数据、来源或检索记录；无法核验的内容进入 uncertainties。
