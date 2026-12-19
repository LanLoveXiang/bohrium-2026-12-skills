---
name: literature-translation-fidelity
description: 翻译科研论文/文献（英译中或中译英、全文或指定段落区间）或核查已有译文时使用：术语表锁定、段落级双语对照、数字/单位/引用/公式/图表标注逐段对账、否定与限定保真、未译与歧义登记，防止漏译、改数与术语漂移
---

# 文献翻译

触发：翻译文献全文/指定段落，或核查已有译文保真度。不触发：只抽结构不译、建维护术语库（本包只消费术语表）、润色母语写作。完整判断规则、异常表与正反例见 `references/rules.md`，执行前通读；与下文冲突时以 rules.md 专属规则为准。

## 平台执行协议（最先执行，唯一流程，下文不再重复）

1. **先读输入**：读 `/input/case.json`（`case_id`、`output_contract` 全部字段、翻译范围与方向）与 `/input/materials/` 材料清单（文件名、页数、文本层、图表/公式数）；材料与任务描述不一致以实际材料为准并记 `log`。登记原文/目标语言、引用制式、专名保留策略。PDF 无文本层/扫描件先登记不可读页码，不假设内容；缺页/乱码段先登记，不跳段。
2. **骨架先落盘**：翻译前把 `result.json` 骨架写到 `/app/output/result.json`（`case_id` + `output_contract` 全部字段，`status="partial"`，段落台账填总数与各段 `未译`），每译完一批立即回写，禁止攒到最后。
3. **段落台账（防漏段）**：全部译段编号 S1、S2…，标题、摘要、正文、图注、表注、表头、脚注分别成段，参考文献单列（默认保留原文并声明）。`result.coverage` 必须对账：`total_segments = translated + retained_original + unreadable`，不等不许交付 completed。跨页/跨栏切断的段落合并为一段并注明页码范围，不重复、不错位；页眉页脚登记已排除。
4. **术语先锁定后翻译**：有给定术语表以给定为准；没有时把原文存文件，跑脚本 `--extract-terms source.txt --out term_candidates.json` 抽候选（缩略语+展开式、大写短语、连字符术语），逐条人工定 `approved` 唯一译法与 `variants`（禁用漂移译法），候选不得直接当术语表。同步登记专名/缩略语（人名、机构、软件、试剂商品名、基因符号保留原文；缩略语首次全称+缩写，其后只用缩写；原文未展开的不猜全称，进 uncertainties）。标题、摘要、正文、图注、结论全程只用 approved；译后按 `term_usage` 回填，漂移段改回。
5. **逐段翻译、句级对齐**：段内按句推进，长句可拆但每句命题（主语/否定/限定/条件从句）不得丢；数字（含 p 值、CI、±、范围、倍数）保留阿拉伯数字与有效位不译成汉字数字；单位、引用标记（数字制与著者-年制）、DOI、公式、图表/公式标注（Fig. 2a→图 2a，子图字母不变）原样保留；限定词不强化不弱化（suggest≠证明、未达显著≠无差异、相关≠导致），否定/双重否定与 only/at least/up to 的辖域逐句核对，指代与比较方向（higher/lower+than 基准）整组核对。表格逐行逐列译（表头层级、脚注、显著性标记全译，行列数一致，数值格只搬运不重算，空格/—/n.d. 照原样）；图注译全要素（子图 a/b、误差线 SD/SEM/CI、样本量 n、统计标记），不只译标题行。
6. **强制双语对照表**：每段含 `segment_id`、原文定位（页码/章节/段号）、原文、译文、术语命中、译注（意译/换算/原文疑误，无则空）。指不回原文具体段落的段落视为未完成。
7. **脚本实跑（先定位，再实跑）**：运行时 Skill 在 `/skills/weekly-skill`、工作目录 `/app/work`，相对路径通常不存在——先定位复制再跑，不要因找不到脚本跳过校验：
   `SCRIPT=$(find /skills . -name check_translation_fidelity.py 2>/dev/null | head -1); cp "$SCRIPT" /app/work/ && python3 /app/work/check_translation_fidelity.py --self-test`
   初译完成后把原文段/译文段/术语表写成 `/app/work/translation_check.json`（每段必含 `id/locator/source/target/status`；保留原文标 `status="retained_original"`、不可读标 `"unreadable"`，否则判未译），运行 `python3 /app/work/check_translation_fidelity.py /app/work/translation_check.json --out /app/output/fidelity_report.json --strict`。error（数字/单位/引用/DOI/公式/标注丢失、术语漂移与禁用 variant、著者-年引用丢失、未译、缺 locator、非法 status、异源同译）逐条改译文后复跑至 error=0；warning（否定/限定/关系哨兵、缩略语、句数、长度比、多出项等）逐条回原文处置或书面解释，不批量放行。报告原样存 `/app/output/`，`metrics`（coverage、invariant_preservation_rate、term_consistency_rate）与 `term_usage` 摘要写入 `result` 与 `evidence`，一致率只引脚本数值。脚本没跑成在 `log` 写命令与报错，status 不得 completed。
8. **回译抽检**：抽最高风险段（结论强度、否定、数字比较、因果；至少覆盖摘要与结论全部此类句），把译文回译源语逐命题比对（主语/否定/限定/数字/比较方向/条件从句），不一致改译文并在 `log` 记抽检段号与结论；发现系统性问题（如限定普遍升格）全篇排查同类句。
9. **人工确认清单**：`result.human_confirm` 逐条列段号、原文句、所选译法、存疑原因（歧义/无通行译法/原文疑误/公式表格为图片/指代不明）、影响范围；为空也显式写空数组。译不准明确标注，不含混带过；原文数字自相矛盾照译加译注，不擅自修正。
10. **译文全文进 result.json（最易丢分）**：只写段数/错误数等于没交译文。无论 `output_contract` 主字段叫什么（translation/answer/result/segments…），把**完整双语对照**填进去：每段 `segment_id/locator/source/target/status/terms_used/notes` 全文照录，另附 `glossary_used`、`coverage`、`metrics`、`human_confirm`。合同字段逐字段映射，合同没要求的字段可附加、要求的字段一个不缺且不留 null/空串占位。`translation.md` 为同一内容阅读版，两处段数与译文一致（生成后抽查首/中/末段）。
11. **预算与分批**：预算约 64 次请求/900 秒。按章节分批、每批 5–10 段连续翻译并立即回写，不逐段单独请求、不先花大量轮次打磨术语表。译不完时优先级：标题→摘要→结果→结论→图表题注→方法→引言/讨论其余；未译段台账标 `未译` 并下调 status，绝不用大意/改写冒充逐段译文，不为赶进度跳过脚本校验。
12. **必交文件逐项验证补产**：实际执行 `ls -l /app/output/`，确认 `result.json`、`translation.md`、`fidelity_report.json`、`glossary_used.json` 存在非空；缺哪项当场补产（由 result.json segments 生成 translation.md、由实际术语表生成 glossary_used.json），补不出在 `uncertainties` 说明并下调 status。`artifacts` 只列 ls 证实存在的文件。最后 `python3 -m json.tool /app/output/result.json` 校验可解析，并逐项对照：output_contract 字段齐全、台账对账、fidelity error=0、每段有定位、图表/公式编号与引用一一对应、status 与实际完成度一致、uncertainties 列全未译/不可读/存疑段。

## 索引（细节只在协议与 rules.md，不重复正文）

- 输入盘点：协议 1、3、4 步。
- 执行步骤：协议 1–12 步即完整步骤。
- 质量门：协议 7（error=0、warning 逐条处置）、8（回译抽检）、12（必交文件与 output_contract 自检）。
- 不确定性：协议 9 步 + rules.md 异常处置表；所有不确定性逐条进 `uncertainties` 写明影响范围，绝不静默丢弃或用常识填补。

## 输出契约

产出：`/app/output/translation.md`、`fidelity_report.json`、`glossary_used.json`、`result.json`。result.json 字段：`case_id`（原样回填，缺失填 null 并在 uncertainties 说明）、`output_contract` 全部字段（逐字段映射）、`evidence`（每条 claim/source/locator/quote_or_value，定位到段号并摘录原文/译文对应句）、`status`（completed|partial|blocked）、`uncertainties`、`human_confirm`、`artifacts`、`log`（脚本定位与运行命令、回译抽检记录、规则版本）。主内容 = `{"segments":[…全文双语对照…], "glossary_used":[…], "coverage":{total_segments,translated,retained_original,unreadable}, "metrics":{invariant_preservation_rate,term_consistency_rate}, "fidelity_errors":n, "fidelity_warnings":n, "term_drift_terms":[…]}`。原始输入不覆盖；partial/blocked 时 uncertainties 说明缺什么、已完成什么。

## 禁止事项

禁止改动或四舍五入原文数字；丢弃引用标记、DOI、公式与单位；同一术语多译法混用；把推测性结论译成确定性结论（或反之）；漏译图注/表注/脚注；整段未译以原文充数；增译原文没有的数据与结论；被动译主动时擅自添加施事者。
