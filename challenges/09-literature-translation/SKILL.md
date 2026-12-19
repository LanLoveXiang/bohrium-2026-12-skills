---
name: literature-translation-fidelity
description: 翻译科研文献时使用：逐段核对数字、单位、引用标记、公式与术语译法一致性，防止漏译、改数与术语漂移
---

## 平台执行协议（最先执行，优先于下文一般步骤）

1. **先读输入**：先读 `/input/case.json`（取 `case_id`、`output_contract` 全部字段、翻译范围与方向）与 `/input/materials/` 材料清单（登记文件名、页数、是否有文本层、图表/公式数量）；材料与任务描述不一致时以实际材料为准并记入 `log`。PDF 无文本层/扫描件先登记不可读页码范围，不假设内容。
2. **骨架先落盘（save early）**：翻译前先把 `result.json` 骨架写到 `/app/output/result.json`：含 `case_id` 与 `output_contract` 全部字段，`status="partial"`，段落台账先填总数与各段 `未译`。每译完一批段落就回写，禁止攒到最后。
3. **段落台账（防漏段）**：先切分并编号全部译段 S1、S2…，标题、摘要、正文、图注、表注、表头、脚注分别成段，参考文献条目单列一类（默认保留原文并声明）。`result.coverage` 必须对账：`total_segments = translated + retained_original + unreadable`，三项之和不等于总数时不许交付 completed。跨页/跨栏被切断的段落合并为一段并在台账注明页码范围，不重复译、不错位。
4. **强制双语对照表**：译文交付为段号对照表，每段含 `segment_id`、原文定位（页码/章节/段号）、原文、译文、术语命中（本段用到的术语表条目）、译注（意译/换算/原文疑误，无则空）。每段译文必须能指回原文具体段落；指不回的段落视为未完成。
5. **术语先锁定后翻译**：翻译正文前先建/确认术语表（source_term/approved/variants），标题、摘要、正文、图注、结论全程只用 approved 译法；译完全篇后按 `term_usage` 回填核查，漂移段逐段改回批准译法。
6. **脚本实际运行**：全部段落初译完成后、交付前，把原文段/译文段/术语表写成 `translation_check.json` 并实际运行 `python3 scripts/check_translation_fidelity.py translation_check.json --out fidelity_report.json`；error 逐条改译文后复跑直至 error=0，warning 逐条处置或书面解释；报告原样存 `/app/output/`，`fidelity_errors/fidelity_warnings/term_usage` 摘要写入 `result` 与 `evidence`。脚本没跑成时在 `log` 写明原因且 status 不得为 completed。
7. **人工确认清单**：`result.human_confirm` 逐条列需人工确认项：段号、原文句、所选译法、存疑原因（歧义/无通行译法/原文疑误/公式为图片）、影响范围；译不准的明确标注，不含混带过。
8. **结束前自检**：逐项对照——`output_contract` 字段齐全；台账对账成立；fidelity error=0；每段有原文定位；图表编号/公式编号/引用标记一一对应；`status` 与实际完成度一致；`uncertainties` 列全未译/不可读/存疑段。最后用 `python3 -m json.tool /app/output/result.json` 校验 JSON 可解析。

# 文献翻译

## 触发 / 不触发
触发：输入是外文（或中文）文献全文/段落，要求译成目标语言并保持学术准确性；或已有一份译文要求核查保真度。典型说法：翻译这篇论文、把摘要和方法部分译成中文、检查译文有没有错。

不触发：只抽结构不译（07）；双语术语库的建立维护（术语库类任务，本包只消费术语表）；润色母语写作（写作类任务）；图表内文字排版（图类任务）。相邻区分：本包交付译文+保真校验报告，术语表是输入约束而非产出目标。

## 输入盘点
登记：原文语言与目标语言、段落切分方式与段数、是否附术语表（glossary）及其条数、引用制式（数字制/著者-年制）、公式与图表编号清单、专有名词保留策略。无术语表时先从原文高频术语自建工作术语表并声明；原文有缺页/乱码段落先登记，不跳段翻译。
盘点结果写入工作记录；材料缺失、不可读或与题目描述不符时，先登记再决定 status（partial/blocked），不假设不存在的材料。

## 执行步骤
1. 盘点原文并切分译段：每段编号 S1、S2…，标题、摘要、正文、图注、表注、参考文献分别成段；参考文献条目原则上不译（保留原文），题目另有要求时注明。
2. 建立/确认术语表：每条含 source_term、approved 译法、已知 variants（禁用漂移译法）；同一术语全篇只用一种批准译法，缩略语首次出现给出全称+缩写。
3. 逐段翻译：数字、单位、引用标记、DOI、行内公式、图表编号原样保留；限定词（may/suggest/approximately/未显著）不得强化或弱化；否定与双重否定逐句核对。
4. 把原文段、译文段、术语表写成 translation_check.json，运行 `python3 scripts/check_translation_fidelity.py translation_check.json --out fidelity_report.json`。
5. 逐条处置报告：数字/引用/公式丢失（error）必须改译文；术语漂移（term_drift）统一为批准译法；长度比异常段回查漏句；改后复跑直至 error 清零。
6. 交付译文（与原文段号对照）+ 保真报告 + result.json；意译幅度大的段落在译注中说明。

## 判断规则要点
核心规则见 references/rules.md。要点：数字/单位/引用/公式是不可变项，逐段多重集对账，少一个就是 error；术语全篇一词一译，漂移由脚本按段统计抓出；限定词与否定决定结论强度，翻译时不许升格（suggest 不得译成证明）；增译必须有原文依据，脚本对多出的数字/引用会警告。
完整规则、常见坑与证据要求见 references/rules.md，执行前通读，冲突时以 rules.md 的专属规则为准。

## 质量门
提交前逐项核对，任一项不通过必须修复，或在 uncertainties 中显式声明并下调 status：
- [ ] check_translation_fidelity.py 报告 error=0：无数字/引用/DOI/公式丢失，无术语漂移，无未译段
- [ ] 术语表覆盖原文高频术语，每条术语全篇译法唯一（term_usage 可查）
- [ ] 限定词与否定抽查：may/suggest/not significant 等强度未被改动
- [ ] 图表编号、公式编号、引用标记与原文一一对应，参考文献处理方式已声明
- [ ] 长度比异常段逐段有处置记录；意译段有译注
- [ ] 译文段号与原文段号可对照回溯，evidence 定位到段号

## 异常与不确定性
原文歧义（一词多义、指代不明）、术语无通行译法、原文疑似笔误（数字前后矛盾）时，逐条写进 uncertainties 并给出所选译法与理由；原文数字自相矛盾时照译并加译注，不擅自修正。整段原文不可读时 status=partial 并标明段号范围。
所有不确定性逐条写入 result.json 的 uncertainties，写明影响范围；绝不静默丢弃、平均掉或用常识填补。

## 输出契约
产出文件：output/translation.md（段号对照译文）、output/fidelity_report.json（脚本报告含 term_usage）、output/glossary_used.json（实际使用的术语表）、output/result.json。
result.json 字段：case_id（原样回填，缺失填 null 并在 uncertainties 说明）、result、evidence（每条含 claim/source/locator/quote_or_value）、status（completed|partial|blocked）、uncertainties、artifacts、log（含脚本调用与规则版本）。
result = {"segments":段数, "glossary_terms":术语数, "fidelity_errors":n, "fidelity_warnings":n, "term_drift_terms":[漂移术语]}；evidence 定位到段号，摘录原文与译文对应句。
原始输入不覆盖；中间产物与最终产物分开命名；status=partial/blocked 时 uncertainties 必须说明缺什么、已完成什么。

## 禁止事项
禁止改动或四舍五入原文数字；禁止丢弃引用标记、DOI、公式与单位；禁止同一术语多译法混用；禁止把推测性结论译成确定性结论（或反之）；禁止漏译图注/表注/脚注；禁止整段未译以原文充数；禁止增译原文没有的数据与结论。
