---
name: multi-document-synthesis
description: 整合多篇文献时使用：建立主张对齐矩阵，逐篇登记支持反对立场与数值条件，检测立场冲突与数值分歧并呈现分歧
---

# 多文档比较与整合

评分核心：对得齐（同一套字段定义）、填得准（每格取值来自标注的那篇，单位/数据集/指标口径随值记录）、说得清（冲突归因到样本/方法/条件/指标）、查得回（每格回原文位置）。单篇摘要拼接不算多文档比较。本包保持轻量：不新增流程，只靠字段字典冻结、单元格五段、可比性门与脚本机检保证一致性。细则见 `references/rules.md`，执行前通读，冲突时以其为准。

触发：两篇以上文献需比较异同、整合结论或回答「这几篇到底一致不一致」。不触发：单篇解析、单图读数、检索筛选、只翻译多篇、完整系统综述。本包不找新文献，只对已给文档逐主张对齐。

## 平台执行协议

1. **先盘点**：读 `/input/case.json`、`/input/comparison-workorder.json`（如有）与全部语料，逐篇登记 source_document_id、题名、年份、类型（原始研究/综述/预印本）、内容可得性（全文/摘要/抽取 JSON）、核心条件；只有摘要的标注并降级立场强度；疑似同一数据集重复发表/综述转引先登记存疑，不当独立证据计数。材料缺失、不可读或与题面不符先登记再定 status，不假设不存在的材料。
2. **Save early**：盘点后立即写 `/app/output/result.json` 骨架（case_id、result、evidence、status、uncertainties、artifacts、log，及 output_contract 全部字段），矩阵逐格增量填入。
3. **先定字段字典再抽取**：按 rules.md 字段字典（对象、数据、方法、条件、指标、结论、局限）冻结定义后逐篇抽取，抽取中不改定义；确需改则全表按新定义复核并记录。字段字典随输入写入 alignment_input.json 的 `field_dictionary`，主张以 `field` 引用，供脚本机检（引用字典外字段为 error，字典字段无行须补行或进未报告/不可比清单）。主张 statement 写成可支持/可反对的命题，一条只含一个可判定点。
4. **单元格五段**：每格固定 `值+单位｜条件｜source_document_id｜paragraph_id｜原文片段`。**paragraph_id 不存在/材料未给时不得编造**：第四段改填页码/表/图定位，并在 uncertainties 写明「无 paragraph_id，以页/表定位+原文片段回溯」；原文片段缺失同样进 uncertainties。未报告显式写「未报告」/not_addressed，禁止留空、禁止用其他篇的值填补、禁止把未涉及写成默认同意。
5. **可比性门（定量合成前必过）**：逐项核对任务、指标、单位、材料、污染物/对象、预算等条件；不可比的篇目/数值只并列呈现并列入不可比清单，禁止跨数据集、跨口径合并平均；可比子集内才排序/汇总并声明子集范围。
6. **脚本实跑**：数据整理为 alignment_input.json（documents、field_dictionary、claims 含 claim_id/topic/field/statement/positions，position 含 doc_id/stance/value/unit/conditions/定位/quote）后运行 `python3 /skills/weekly-skill/scripts/build_alignment_matrix.py alignment_input.json --out alignment_report.json --md alignment_matrix.md`（路径不存在时在 Skill 目录内定位）。报告 `error` 与 `validation` 失败（字段字典不一致、单元格来源错位、已述格缺定位）逐条回原文修正后复跑；警告（缺单位/缺条件/mixed 缺条件/not_addressed 带数值/字典字段无行）逐条处置或进 uncertainties；冲突清单逐条处置并纳入 evidence。脚本失败记录原因并手工建矩阵，不得跳过冲突处置。
7. **处置与整合**：stance_conflict 先比条件/样本/方法/年份再判真冲突还是条件不同，禁止多数票裁决；numeric_divergence 先核单位与口径（相对差默认超 5% 进清单，阈值在报告声明），unit_mismatch 换算并注明换算式；结论分共识/分歧/缺口三部分，少数意见与反例不省略，每条回指矩阵行与各篇 locator。
8. **结束前一页式核对**（逐项打勾写入 synthesis.md 末尾，任一不通过修复或进 uncertainties 并下调 status）：
   - [ ] 全部文档在矩阵列中（排除篇目有理由记录，不静默消失）；全部字段组与 workorder 全部维度都落入矩阵行/未报告/不可比清单，无遗漏
   - [ ] 矩阵无空白格；每格五段齐全；脚本 `validation.ok=true`（或失败项已逐条交代）、error=0、警告已处置
   - [ ] 数值带单位与条件、换算写明公式；冲突逐条有归因；不可比清单齐全且未跨口径合并
   - [ ] 重复发表/转引已识别未重复计数；结论分共识/分歧/缺口且回指矩阵行；result.json 可解析

## 判断规则要点

四值立场 support/oppose/mixed/not_addressed；mixed 专用于有条件支持且必须写 conditions，拿不准回原文或进 uncertainties。脚本对缺失格补 not_addressed 并标 inferred_missing，须逐个确认真未涉及还是漏登记，显式写明再复跑。非 not_addressed 立场必须有定位与 quote，无定位不进结论。立场以正文数据为准，摘要与正文不一致登记为发现。条件不明时数值分歧只报告不裁决；文档不足两篇或主张无法判定时 status=partial/blocked。

## 输出契约与禁止事项

强制交付物：字段字典、比较矩阵（行=字段/主张、列=文档）、方法/条件对齐表、冲突清单与归因、不可比清单、整合报告（共识/分歧/缺口）、`/app/output/result.json`；文件为 alignment_matrix.md、alignment_report.json（脚本报告含 coverage 与 validation）、synthesis.md、result.json。result.json 字段：case_id（原样回填，缺失填 null 并在 uncertainties 说明）、result（documents 篇数、claims 主张数、conflicts 含 claim_id/type/resolution、consensus_claims、disputed_claims）、evidence（每条含 claim/source/locator/quote_or_value，定位到 doc_id+页/表+quote）、status（completed/partial/blocked）、uncertainties、artifacts、log（含脚本调用与规则版本）；output_contract 另有字段时全部镜像。原始输入不覆盖，中间与最终产物分开命名；status=partial/blocked 时 uncertainties 写明缺什么、已完成什么。

禁止：多数票掩盖立场冲突；未涉及留空或写成默认同意；跨单位/跨口径直接比较数值；综述转引与原始研究重复计数；无 locator 立场进结论；只摘支持预设结论的篇目省略反例；编造 paragraph_id 或用常识填补缺失。

## 输入盘点 / 执行步骤 / 质量门 / 不确定性（索引）

- 输入盘点：按平台执行协议第 1 步逐项盘点并记录，缺失项写入 uncertainties。
- 执行步骤：按平台执行协议逐步执行，脚本实跑输出纳入 evidence。
- 质量门：结束前按协议自检清单逐项核对，不通过必须修复或显式声明。
- 不确定性：异常与不确定性如实写入 result.json 的 uncertainties 与 status，不编造。
