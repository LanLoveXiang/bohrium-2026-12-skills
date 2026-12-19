---
name: academic-paper-writing
description: 撰写或重构学术论文时使用：按章节功能搭结构、建立主张-证据对应表、检查摘要要素与论证完整性，产出可核验的论文稿与结构报告。
---

## 平台执行协议（Harbor 固定案例，最高优先级，先于下文一切通用流程）

本题不是"自由写一篇论文"：每个案例在 `/input/case.json` 与 task.md 中指定了**动作类型**（生成/改写/校对/引用与格式处理/双语/结构化写作之一或组合）、体裁、受众、字数与格式约束。先按案例指定动作交付，再谈结构完整；不得把改写题写成新论文、不得把双语题只交单语、不得只交提纲或写作建议。

1. **盘点输入**：`ls -R /input`，逐个打开实际文件（docx/pdf/csv/图片/文本），读 `/input/case.json`（取 `case_id` 与 `output_contract` 全部字段名）与 task.md。材料清单写入 `/app/work/material_index.md`：每份材料编号 M1、M2…，记文件名、类型、页/行范围、支撑正文哪一部分。case.json 字段与下文输出契约不一致时以 case.json 的 output_contract 为准，字段一个不少。
2. **先落骨架**：立即写 `/app/output/result.json` 骨架——`case_id` 原样回填、output_contract 全部字段占位、`status:"partial"`、uncertainties 写"执行中"。随后每完成一块就回填，任何中断都留有诚实的部分交付。
3. **强制交付表**（逐项产出到 `/app/output/`，缺一不可，案例另有指定文件名时用指定名并在 artifacts 中对应）：
   | 文件 | 内容硬要求 |
   |---|---|
   | `paper.md`（或案例指定体裁文件） | 可直接编辑的成稿：保留章节层级、图注/表题编号、引用格式；指定字数/语言/体裁逐项满足；材料未给的数值、样本量、声明写 `[待补：材料未提供]`，绝不补造 |
   | `claim_evidence_table.md` | 每条核心/支撑主张一行：主张原文、证据材料编号、定位（页/段/图/表/行）、原文片段或数值、措辞强度判定 |
   | `citation_check.md` | 每条引用一行：正文论断句、引用条目、作者/年份/期刊/卷期/DOI 逐项与材料核对结果（一致/不一致/材料未给）、是否真支撑该论断、处置（保留/修正/删除/待核） |
   | `material_index.md` | 材料→正文映射、冗余与冲突材料处置、缺失材料清单 |
   | `structure_report.json` | 脚本实跑输出（见第 5 步），含章节缺失、孤儿主张、摘要独有数值、引用对账、图表对账、声明字段检出 |
   | `change_log.md` | 改写/校对题逐条差异（原文→改后→理由→来源）；生成题记取舍与降格记录；人工确认项单列 |
   | `result.json` | 见第 7 步 |
   案例要求 docx 时另交同名 `.docx` 并渲染 PDF/PNG 预览放 `/app/output/`；只要求 Markdown 时不硬造 Office 文件。
4. **证据锚定**：正文每个数值、单位、样本量、显著性、图注结论、引用条目都必须能在 claim_evidence_table / citation_check 中指回材料编号+定位+原文片段。指不回的句子要么删除、要么降格并标 `[待核]`，不得以"常识"或模型记忆填补。术语与缩写首次出现给全称，全稿统一（术语表附在 paper.md 末尾或 change_log）。
5. **脚本实跑**：把成稿章节/主张/证据项整理为 `/app/work/structure_input.json` 后实际运行
   `python3 /skills/weekly-skill/scripts/paper_structure_check.py --input /app/work/structure_input.json > /app/output/structure_report.json`
   （纯 Markdown 稿也可用 `--text /app/output/paper.md` 复核）。逐条处置 risks：missing_functions、orphan_claims、abstract_only_numbers、cited_without_entry、entry_never_cited、图表无图注、声明字段未检出——能修的回稿修正后复跑，不能修的写进 uncertainties 并说明是材料缺口还是期刊合并格式。脚本输出摘要（risks 条数与处置）纳入 result.json 的 evidence；脚本失败时记录命令、报错原文，降级为人工逐项核对并在 log 中声明，不得假装跑过。
6. **声明与完整性**：数据可得性、伦理批准、利益冲突、作者贡献、基金五类声明逐项交代：材料给了就按材料写，材料没给就写"材料未提供，待作者确认"，禁止编造批准号/基金号/DOI。章节、图表、参考文献、声明四类齐备性在 result.json 中逐项报 present/missing。
7. **自检收尾**：对照 output_contract 逐字段核对 result.json（含 case_id、status、evidence、uncertainties、artifacts、log，及案例特有字段）；status 仅当交付表全齐、脚本 risks 已处置或已声明时才写 completed，否则 partial 并写明缺什么。最后 `ls -la /app/output` 逐一确认必交文件存在且非空，缺失立即补产，确认后才结束。

# 学术论文写作

把研究材料组织成论证完整的论文：先定主张与证据，再写章节；结构检查脚本定位缺口，作者判断决定取舍。核心纪律是每个主张可追溯到证据、每个数值可追溯到记录。

## 1. 触发 / 不触发边界

**触发（使用本 Skill）：**
- 用户给出研究记录、数据、图表或提纲，要求写成论文/章节/摘要
- 已有初稿但结构松散，要求重构章节、补论证链、核对主张与证据是否对应
- 投稿前做结构完整性自检（章节功能、摘要要素、孤儿主张）

**不触发（不要使用本 Skill）：**
- 平台案例指定的改写/校对/格式/引用/双语动作**属于本 Skill**，按平台执行协议交付改稿+change_log，不得以"只是润色/翻译"为由拒绝或只给建议；双语题逐段对应、术语统一，改写题保留原意与数值
- 与写作无关的纯排版（页眉页码目录）且案例未要求成稿时不触发
- 数据分析本身未完成、结论未定——先完成分析，写作不能替数据下结论

## 2. 输入盘点

动手前先逐项盘点并记录在案，缺失项写入 uncertainties，不得假设不存在的材料存在：
- 研究记录/实验日志：设计、样本、方法细节、原始结果——缺失则只能写提纲并标注待补，不得编造方法细节
- 图表与数据表清单：编号、标题、关键数值——主张-证据表的证据侧来源
- 目标期刊/会议要求：篇幅、结构、摘要格式——缺失时按 IMRaD 通用结构并声明假设
- 参考文献清单：作者已确认的引用——不得新增未经核实的引用
- 作者的核心主张清单（如有）：与证据逐条对照，冲突时以数据为准并报告

## 3. 执行步骤

1. 盘点输入，列出材料清单与缺口，写入工作记录（产出：输入盘点表）
2. 提取核心主张：从记录中提炼 3–7 条可检验主张，每条标注证据来源（图/表/记录段落）（产出：主张清单）
3. 运行 `python3 /skills/weekly-skill/scripts/paper_structure_check.py --input /app/work/structure_input.json`（sections+claims+evidence_items），得到章节功能覆盖、孤儿主张、无支撑证据、摘要缺要素（产出：结构检查 JSON）
4. 按检查结果搭/修结构：缺失章节补写提纲，孤儿主张补证据引用或降格措辞，冗余证据决定删或补结论（产出：章节提纲+处置记录）
5. 逐章写作：引言走漏斗（背景→缺口→本研究问题），方法可复现，结果只报告不解释，讨论解释+与文献对话+局限具体化（产出：完整初稿）
6. 回填主张-证据对应表并复跑脚本，确认孤儿主张为零、强措辞均有支撑（产出：对应表+复检 JSON）
7. 过质量门，写 result.json 与改动/取舍说明（产出：终稿+result.json）

## 4. 判断规则要点

完整规则见 `references/rules.md`，执行时必须打开对照。核心摘要：
- 主张强度与证据强度匹配：相关性数据不写因果，单中心不写普适，p 值不显著不写趋势性结论
- 结果与讨论分离：结果章出现解释性语句即移至讨论；讨论不得引入结果章没有的新数值
- 摘要四要素齐全（问题/方法/带数值结果/意义），且每个数值与正文一致
- 方法可复现标准：读者凭方法章+引用能重做；关键参数（样本量、阈值、软件版本）不得缺失或含糊
- 引用只用作者提供或已核实的条目；不确定的引用标待核，不写进终稿冒充已核

## 5. 质量门（提交前逐项核对，不通过必须修复或显式声明）

- 脚本复检：missing_functions 为空（或已声明期刊合并格式）、orphan_claims 为空、dangling_refs 为空
- 摘要数值与正文/图表逐一核对一致，无摘要独有数值
- 每条核心主张在对应表中有证据定位；每张图表在正文中被引用且有结论句
- 强措辞（首次/证明/显著优于）逐条有直接证据，否则已降格
- 局限段落具体化：指明局限、影响的结论、影响方向，无空泛退让
- result.json 的 evidence 覆盖全部核心主张，uncertainties 如实列缺口

## 6. 异常与不确定性

- 研究记录缺关键方法细节：正文相应处标，status=partial，不编造参数
- 数据与作者主张冲突：以数据为准写结果，主张降格或删除，冲突写入 uncertainties 并在说明中报告
- 图表数值与记录不一致：停笔核对，无法判定哪方正确时两处都标注并报告，不擅自选一
- 目标期刊格式不明：按通用 IMRaD 写，声明假设，不臆造期刊要求

## 7. 输出契约

产出文件（全部在 /app/output/，见平台执行协议强制交付表）：paper.md、claim_evidence_table.md、citation_check.md、material_index.md、structure_report.json、change_log.md、result.json；案例指定 docx/双语/其他体裁时按指定形态增交

`result.json` 字段：`case_id`（原样回填，缺失填 null 并在 uncertainties 说明）、`result`（core_claims、sections_present、orphan_claims_resolved、abstract_elements）、`evidence`（每条关键结论至少一条定位：claim/source/locator/quote_or_value）、`status`（completed/partial/blocked）、`uncertainties`（逐条列出，无则空数组）、`artifacts`（产出文件相对路径）、`log`（关键步骤与脚本调用记录，含规则版本）。原始输入不覆盖；中间产物与最终产物分开命名。

## 8. 禁止事项

- 不捏造数据、样本量、统计结果与参考文献
- 不把相关性写成因果、不把阴性结果写成阳性趋势
- 不删除或弱化真实局限以美化结论
- 不新增作者未确认的引用；不确定的引用不得伪装成已核实
- 不覆盖原始输入文件
