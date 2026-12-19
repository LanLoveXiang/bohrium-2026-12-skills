---
name: literature-translation-fidelity
description: 翻译科研论文/文献（英译中或中译英、全文或指定段落区间）或核查已有译文时使用：术语表锁定、段落级双语对照、数字/单位/引用/公式/图表标注逐段对账、否定与限定保真、未译与歧义登记，防止漏译、改数与术语漂移
---

## 平台执行协议（最先执行，优先于下文一般步骤）

1. **先读输入**：先读 `/input/case.json`（取 `case_id`、`output_contract` 全部字段、翻译范围与方向）与 `/input/materials/` 材料清单（登记文件名、页数、是否有文本层、图表/公式数量）；材料与任务描述不一致时以实际材料为准并记入 `log`。PDF 无文本层/扫描件先登记不可读页码范围，不假设内容。
2. **骨架先落盘（save early）**：翻译前先把 `result.json` 骨架写到 `/app/output/result.json`：含 `case_id` 与 `output_contract` 全部字段，`status="partial"`，段落台账先填总数与各段 `未译`。每译完一批段落就回写，禁止攒到最后。
3. **段落台账（防漏段）**：先切分并编号全部译段 S1、S2…，标题、摘要、正文、图注、表注、表头、脚注分别成段，参考文献条目单列一类（默认保留原文并声明）。`result.coverage` 必须对账：`total_segments = translated + retained_original + unreadable`，三项之和不等于总数时不许交付 completed。跨页/跨栏被切断的段落合并为一段并在台账注明页码范围，不重复译、不错位。
4. **强制双语对照表**：译文交付为段号对照表，每段含 `segment_id`、原文定位（页码/章节/段号）、原文、译文、术语命中（本段用到的术语表条目）、译注（意译/换算/原文疑误，无则空）。每段译文必须能指回原文具体段落；指不回的段落视为未完成。
5. **术语先锁定后翻译**：翻译正文前先建/确认术语表（source_term/approved/variants），标题、摘要、正文、图注、结论全程只用 approved 译法；译完全篇后按 `term_usage` 回填核查，漂移段逐段改回批准译法。
6. **脚本实际运行（先定位，再实跑）**：运行时 Skill 装在 `/skills/weekly-skill`、工作目录在 `/app/work`，相对路径 `scripts/...` 通常不存在——先定位并复制到工作区再跑，不要因找不到脚本就跳过校验：
   `SCRIPT=$(find /skills . -name check_translation_fidelity.py 2>/dev/null | head -1); cp "$SCRIPT" /app/work/ && python3 /app/work/check_translation_fidelity.py --self-test`
   全部段落初译完成后、交付前，把原文段/译文段/术语表写成 `/app/work/translation_check.json`（每段必含 `id/locator/source/target/status`，参考文献等按声明保留原文的段标 `status="retained_original"`、不可读标 `"unreadable"`，否则会被判未译），实际运行 `python3 /app/work/check_translation_fidelity.py /app/work/translation_check.json --out /app/output/fidelity_report.json --strict`；error 逐条改译文后复跑直至 error=0，warning（否定/限定/关系哨兵、缩略语、句数、长度比等）逐条回原文处置或书面解释，不批量放行；报告原样存 `/app/output/`，`metrics`（coverage 台账、invariant_preservation_rate、term_consistency_rate）与 `term_usage` 摘要写入 `result` 与 `evidence`，一致率只引脚本数值、不凭印象声称。脚本没跑成时在 `log` 写明命令与报错且 status 不得为 completed。
7. **人工确认清单**：`result.human_confirm` 逐条列需人工确认项：段号、原文句、所选译法、存疑原因（歧义/无通行译法/原文疑误/公式为图片）、影响范围；译不准的明确标注，不含混带过。
8. **结束前自检**：逐项对照——`output_contract` 字段齐全；台账对账成立；fidelity error=0；每段有原文定位；图表编号/公式编号/引用标记一一对应；`status` 与实际完成度一致；`uncertainties` 列全未译/不可读/存疑段。最后用 `python3 -m json.tool /app/output/result.json` 校验 JSON 可解析。
9. **译文全文进 result.json（最易丢分）**：`result` 里只写段数/错误数等计数等于没交译文。无论 `output_contract` 的主字段叫什么（translation/answer/result/segments…），都把**完整双语对照**填进去：每段 `segment_id/locator/source/target/status/terms_used/notes` 全文照录，另附 `glossary_used`、`coverage` 台账、`metrics`、`human_confirm`。合同字段与下文示例字段不一致时以合同为准逐字段映射，合同没要求的字段可附加、合同要求的字段一个不缺且不留 null/空串占位；`translation.md` 是同一内容的阅读版，两处段数与译文必须一致（生成后抽查首/中/末段）。
10. **预算与分批（防长文烂尾）**：执行预算有限（约 64 次请求/900 秒）。按章节分批、每批 5–10 段连续翻译并立即回写 result.json，不逐段单独请求、不先花大量轮次打磨术语表。全文太长译不完时优先级：标题→摘要→结果→结论→图表题注→方法→引言/讨论其余部分；未译段在台账标 `未译` 并下调 status，绝不用大意/改写冒充逐段译文，也不得为赶进度跳过脚本校验。
11. **回译抽检（交付前）**：抽最高风险段——含结论强度（may/suggest/显著性）、否定、数字比较、因果的段落，至少覆盖摘要与结论全部此类句——把译文在心里回译成源语，与原文逐命题比对（主语/否定/限定/数字/比较方向），不一致即改译文并在 `log` 记录抽检段号与结论；抽检发现系统性问题（如限定普遍升格）须全篇排查同类句。
12. **必交文件逐项验证补产**：结束前实际执行 `ls -l /app/output/`，逐项确认 `result.json`、`translation.md`、`fidelity_report.json`、`glossary_used.json` 存在且非空；缺哪项当场补产（由 result.json 的 segments 生成 translation.md、由实际术语表生成 glossary_used.json），补不出则在 `uncertainties` 说明并下调 status。`artifacts` 只列 ls 证实存在的文件，不列计划文件。

# 文献翻译

## 触发 / 不触发
触发：输入是外文（或中文）文献全文/段落，要求译成目标语言并保持学术准确性；或已有一份译文要求核查保真度。典型说法：翻译这篇论文、把摘要和方法部分译成中文、检查译文有没有错。

不触发：只抽结构不译（07）；双语术语库的建立维护（术语库类任务，本包只消费术语表）；润色母语写作（写作类任务）；图表内文字排版（图类任务）。相邻区分：本包交付译文+保真校验报告，术语表是输入约束而非产出目标。

## 输入盘点
登记：原文语言与目标语言、段落切分方式与段数、是否附术语表（glossary）及其条数、引用制式（数字制/著者-年制）、公式与图表编号清单、专有名词保留策略。无术语表时先从原文高频术语自建工作术语表并声明；原文有缺页/乱码段落先登记，不跳段翻译。
盘点结果写入工作记录；材料缺失、不可读或与题目描述不符时，先登记再决定 status（partial/blocked），不假设不存在的材料。

## 执行步骤
1. 盘点原文并切分译段：每段编号 S1、S2…，标题、摘要、正文、图注、表注、参考文献分别成段；参考文献条目原则上不译（保留原文），题目另有要求时注明。
2. 建立/确认术语表：有给定术语表以给定为准；没有时先把原文文本存为文件，运行 `python3 /app/work/check_translation_fidelity.py --extract-terms source.txt --out term_candidates.json` 抽候选（缩略语+展开式、大写短语、连字符术语），再逐条人工定 approved 唯一译法与 variants（禁用漂移译法），候选不得直接当术语表。同步建专名/缩略语登记表（人名、机构、软件、试剂商品名保留原文拼写；缩略语首次全称+缩写，其后只用缩写）。
3. 逐段翻译、句级对齐：段内按句推进，长句可拆但每句命题（主语/否定/限定/条件从句）不得丢；数字（含 p 值、置信区间、±、范围、倍数）保留阿拉伯数字不译成汉字数字，单位、引用标记（数字制与著者-年制）、DOI、公式、图表/公式标注（Fig. 2a→图 2a，子图字母不变）原样保留；限定词不得强化或弱化，否定与双重否定、only/at least/up to 的辖域逐句核对。表格逐行逐列译（表头、脚注、显著性标记说明全译，行列数与原文一致，数值格不改）；图注译全要素（子图 a/b、误差线含义、样本量 n、统计标记），不只译标题行。
4. 把原文段、译文段、术语表写成 translation_check.json，按协议第 6 条定位脚本后实际运行。
5. 逐条处置报告：error（数字/引用/DOI/公式/标注丢失、术语漂移、未译）必须改译文；warning 哨兵（negation/hedge/relation/acronym/句数/长度比）逐条回原文核对，改译或书面解释；改后复跑直至 error 清零。随后做回译抽检（协议第 11 条）。
6. 交付双语对照全文（result.json 内嵌 + translation.md 阅读版）+ 保真报告 + 术语表；意译、换算、原文疑误、歧义所选译法逐条译注并进 human_confirm。

## 判断规则要点
核心规则见 references/rules.md。要点：数字/单位/引用/公式是不可变项，逐段多重集对账，少一个就是 error；术语全篇一词一译，漂移由脚本按段统计抓出；限定词与否定决定结论强度，翻译时不许升格（suggest 不得译成证明）；增译必须有原文依据，脚本对多出的数字/引用会警告。
完整规则、常见坑与证据要求见 references/rules.md，执行前通读，冲突时以 rules.md 的专属规则为准。

## 质量门
提交前逐项核对，任一项不通过必须修复，或在 uncertainties 中显式声明并下调 status：
- [ ] check_translation_fidelity.py 报告 error=0：无数字/引用/DOI/公式/图表标注丢失，无术语漂移，无未译段；metrics 台账平衡
- [ ] 术语表覆盖原文高频术语，每条术语全篇译法唯一（term_usage/term_consistency_rate 可查）；专名与缩略语登记全篇一致
- [ ] 限定词与否定抽查：may/suggest/not significant 等强度未被改动；回译抽检段号与结论已记 log
- [ ] 图表编号、公式编号、引用标记（数字制+著者-年制）与原文一一对应；表头/图注要素齐全；参考文献处理方式已声明
- [ ] warning 逐条有处置记录；意译/歧义/未译段有译注并进 human_confirm（为空也显式写空数组）
- [ ] 译文全文在 result.json 主字段内（非仅计数），段号与原文一一对照，evidence 定位到段号并摘录原文/译文对应句
- [ ] `ls -l /app/output/` 证实四件必交文件存在非空，artifacts 与之一致

## 异常与不确定性
原文歧义（一词多义、指代不明）、术语无通行译法、原文疑似笔误（数字前后矛盾）时，逐条写进 uncertainties 并给出所选译法与理由；原文数字自相矛盾时照译并加译注，不擅自修正。整段原文不可读时 status=partial 并标明段号范围。
所有不确定性逐条写入 result.json 的 uncertainties，写明影响范围；绝不静默丢弃、平均掉或用常识填补。

## 输出契约
产出文件：/app/output/translation.md（段号对照译文阅读版）、/app/output/fidelity_report.json（脚本报告含 metrics 与 term_usage）、/app/output/glossary_used.json（实际使用的术语表）、/app/output/result.json。
result.json 字段：case_id（原样回填，缺失填 null 并在 uncertainties 说明）、output_contract 全部字段（逐字段映射填写）、evidence（每条含 claim/source/locator/quote_or_value）、status（completed|partial|blocked）、uncertainties、human_confirm、artifacts、log（含脚本定位与运行命令、回译抽检记录、规则版本）。
result 主内容 = {"segments":[{"segment_id","locator","source","target","status","terms_used","notes"}…全文双语对照…], "glossary_used":[…], "coverage":{total_segments,translated,retained_original,unreadable}, "metrics":{invariant_preservation_rate,term_consistency_rate}, "fidelity_errors":n, "fidelity_warnings":n, "term_drift_terms":[…]}。计数只是摘要，segments 全文缺失即未交付译文；evidence 定位到段号，摘录原文与译文对应句。
原始输入不覆盖；中间产物与最终产物分开命名；status=partial/blocked 时 uncertainties 必须说明缺什么、已完成什么。

## 禁止事项
禁止改动或四舍五入原文数字；禁止丢弃引用标记、DOI、公式与单位；禁止同一术语多译法混用；禁止把推测性结论译成确定性结论（或反之）；禁止漏译图注/表注/脚注；禁止整段未译以原文充数；禁止增译原文没有的数据与结论。
