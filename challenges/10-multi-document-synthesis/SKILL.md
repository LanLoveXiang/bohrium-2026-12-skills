---
name: multi-document-synthesis
description: 整合多篇文献时使用：建立主张对齐矩阵，逐篇登记支持反对立场与数值条件，检测立场冲突与数值分歧并呈现分歧
---

# 多文档比较与整合

## 平台执行协议（先读本节）

评分核心：对得齐（同一套字段定义）、填得准（每格取值来自标注的那篇，单位/数据集/指标口径随值记录）、说得清（冲突归因到样本/方法/条件/指标）、查得回（每格回原文位置）。单篇摘要拼接不算多文档比较。

1. **先盘点材料**：读 `/input/case.json`、`/input/comparison-workorder.json`（如有）与全部语料文档，逐篇登记 source_document_id、题名、年份、类型、内容可得性；只有摘要的篇目标注并降级其立场强度。
2. **Save early**：盘点后立即写 `/app/output/result.json` 骨架（case_id、result、evidence、status、uncertainties），比较矩阵逐格增量填入。
3. **先定字段字典再抽取**：按 rules.md 字段字典（对象、数据、方法、条件、指标、结论、局限）冻结定义后逐篇抽取（抽取中不改定义；确需改则全表按新定义复核并记录）；每格固定五段：`值+单位｜条件｜source_document_id｜paragraph_id｜原文片段`。**paragraph_id 不存在/材料未给时不得编造**：第四段改填页码/表/图定位，并在 uncertainties 写明「无 paragraph_id，以页/表定位+原文片段回溯」；原文片段缺失同样进 uncertainties。未报告显式写「未报告」，禁止留空、禁止用其他篇的值填补。
4. **可比性门（定量合成前必过）**：逐项核对任务、指标、单位、材料、污染物/对象、预算等条件是否可比；不可比的篇目/数值只并列呈现并列入不可比清单，禁止跨数据集、跨口径合并平均。
5. **脚本调用**：主张对齐数据整理为 alignment_input.json 后运行 `python3 /skills/weekly-skill/scripts/build_alignment_matrix.py alignment_input.json --out alignment_report.json --md alignment_matrix.md`（路径不存在时在 Skill 目录内定位），冲突清单逐条处置并纳入 evidence。脚本失败时记录原因并手工建矩阵，不得跳过冲突处置。
6. **结束前自检（一页式完整性核对，逐项打勾写入 synthesis.md 末尾）**：
   - [ ] 全部文档：盘点清单每篇都出现在矩阵列中（排除的篇目有排除理由记录，不静默消失）
   - [ ] 全部字段组：对象/数据/方法/条件/指标/结论/局限每组都有矩阵行，或显式列入未报告/不可比清单并写原因
   - [ ] workorder 全部维度：comparison-workorder（如有）指定的每个比较维度都落入矩阵行/未报告/不可比清单，无遗漏维度
   - [ ] 矩阵无空白格（未报告已显式标注）；每格五段齐全（值+单位｜条件｜source_document_id｜paragraph_id 或页/表定位｜原文片段）
   - [ ] 数值带单位与条件、换算写明公式；脚本警告（缺单位/缺条件/mixed 缺条件/not_addressed 带数值）逐条处置或进 uncertainties
   - [ ] 冲突逐条有归因（真冲突/条件不同/口径不同）；不可比清单齐全且未跨口径合并
   - [ ] 结论分共识/分歧/缺口且回指矩阵行；result.json 可解析

### 强制交付物与单元格模板
比较矩阵行=字段/主张、列=文档；每格内容固定为：`值（单位）｜条件｜source_document_id｜paragraph_id/定位｜原文片段`。交付物：字段字典、比较矩阵、方法/条件对齐表、冲突清单与归因、不可比清单、整合报告（共识/分歧/缺口）、`/app/output/result.json`。

## 触发 / 不触发
触发：输入是两篇以上文献（或其抽取结果），要求比较异同、整合结论、做证据综述或回答「这几篇到底一致不一致」。典型说法：对比这几篇的结论、综合文献给出判断、哪些说法互相矛盾。

不触发：单篇解析（07）或单图读数（08）；文献检索筛选（检索类任务）；只翻译多篇（09 逐篇译）；系统综述的完整流程含检索式与偏倚评估（综述类任务，本包只做已给文档的主张对齐）。相邻区分：本包不找新文献，只对已给文档逐主张对齐并呈现分歧。

## 输入盘点
逐篇登记：doc_id、题名、年份、类型（原始研究/综述/预印本）、可得内容（全文/摘要/抽取 JSON）、关键条件（样本、方法、口径）。只有摘要的文档明确标注，其立场强度降级；文档间疑似同一数据集重复发表时先登记存疑，不当独立证据计数。
盘点结果写入工作记录；材料缺失、不可读或与题目描述不符时，先登记再决定 status（partial/blocked），不假设不存在的材料。

## 执行步骤
1. 盘点文档并写 documents.md：每篇一行含 doc_id、年份、类型、内容可得性、核心条件。
2. 抽取主张清单：把待比较的问题拆成可判定的 claim（claim_id、topic、statement），statement 写成可支持/可反对的命题，不写模糊主题词。
3. 逐篇逐主张登记立场：stance（support/oppose/mixed/not_addressed）、value+unit（有数值时）、locator（页/表/图）、quote 原文摘录、conditions（温度/样本/口径等适用条件）；未涉及必须显式标 not_addressed，禁止留空。
4. 写 alignment_input.json，运行 `python3 scripts/build_alignment_matrix.py alignment_input.json --out alignment_report.json --md alignment_matrix.md`。
5. 处置冲突清单：stance_conflict 比较各方条件与方法后判断是真冲突还是条件不同；numeric_divergence 先核单位与口径再比较；unit_mismatch 换算并注明换算式。
6. 写整合结论：共识、分歧、证据缺口三部分分开；每条结论回指矩阵行与各篇 locator；少数意见与反例不得省略。

## 判断规则要点
核心规则见 references/rules.md。要点：矩阵空白等于未判定，必须显式 not_addressed；立场冲突不得用多数票裁决，先比条件与方法；数值比较先统一单位与口径，相对差超阈值（默认 5%）进冲突清单；每条立场带 locator+quote，无定位的立场不进结论；综述转引原始研究时不重复计数。
完整规则、常见坑与证据要求见 references/rules.md，执行前通读，冲突时以 rules.md 的专属规则为准。

## 质量门
提交前逐项核对，任一项不通过必须修复，或在 uncertainties 中显式声明并下调 status：
- [ ] alignment_matrix.md 行=主张、列=文档、无空白单元格（未涉及已显式标注）
- [ ] 每条非 not_addressed 立场有 locator 与 quote，抽查可回原文
- [ ] build_alignment_matrix.py 报告 error=0；conflicts 逐条有处置（真冲突/条件不同/单位口径问题）
- [ ] 整合结论分共识/分歧/缺口三部分，分歧部分呈现各方条件而非只报多数
- [ ] 数值比较已统一单位与口径，换算式写明；相对差阈值在报告中声明
- [ ] 重复发表/转引已识别，未把同一证据重复计数

## 异常与不确定性
某篇只有摘要、条件信息缺失、数值口径不明、两篇疑似同一数据集时，逐条写进 uncertainties 并标明受影响的主张行；条件不明时数值分歧只报告不裁决。文档数不足两篇或主张无法判定时 status=partial/blocked 并说明。
所有不确定性逐条写入 result.json 的 uncertainties，写明影响范围；绝不静默丢弃、平均掉或用常识填补。

## 输出契约
产出文件：output/alignment_matrix.md（对齐矩阵+冲突清单）、output/alignment_report.json（脚本报告含 coverage）、output/synthesis.md（共识/分歧/缺口）、output/result.json。
result.json 字段：case_id（原样回填，缺失填 null 并在 uncertainties 说明）、result、evidence（每条含 claim/source/locator/quote_or_value）、status（completed|partial|blocked）、uncertainties、artifacts、log（含脚本调用与规则版本）。
result = {"documents":篇数, "claims":主张数, "conflicts":[{"claim_id":..., "type":..., "resolution":...}], "consensus_claims":[...], "disputed_claims":[...]}；evidence 每条定位到 doc_id+页/表+quote。
原始输入不覆盖；中间产物与最终产物分开命名；status=partial/blocked 时 uncertainties 必须说明缺什么、已完成什么。

## 禁止事项
禁止用多数票掩盖立场冲突；禁止把未涉及写成默认同意或留空；禁止跨单位/跨口径直接比较数值；禁止把综述转引与原始研究重复计数为独立证据；禁止无 locator 的立场进入结论；禁止只摘支持预设结论的篇目而省略反例。
