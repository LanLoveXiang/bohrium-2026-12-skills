---
name: document-parsing-validation
description: 把论文或技术文档解析为结构化 JSON 时使用：校验标题层级、表格行列、图注与参考文献引用完整性并定位缺失字段
---

# 文献文档解析

## 触发 / 不触发
触发：输入是一篇（或多篇）论文/报告的 PDF 文本、OCR 结果或已抽取的结构化数据，要求产出标题、作者、摘要、章节树、表格、图、参考文献等结构化结果，或要求核查一份已有抽取结果是否完整可信。典型说法：解析这篇文献、抽取全文结构、把表格和参考文献整理成 JSON。

不触发：只问文献内容结论（用阅读问答，不必建结构）；只译全文（09 文献翻译）；只读一张图的数据（08 图表解析）；多篇文献观点对比（10 多文档整合）；公式推导（11）。相邻区分：本包产出的是可机读的结构与完整性报告，不对科学结论下判断。

## 输入盘点
逐项登记：case.json 的 case_id 与要求字段；materials 中每份文件的文件名、页数（能确认时）、是原生文本还是 OCR；是否已有待校验的抽取 JSON；目标字段清单（题目给了就以题目为准，没给用脚本默认必填集 title/authors/abstract/sections/tables/references）。缺页码、缺图注、扫描件无文本层等情况先记入盘点表，不假设材料齐全；文件打不开或为空直接记 blocked 原因，不跳过不提。
盘点结果写入工作记录；材料缺失、不可读或与题目描述不符时，先登记再决定 status（partial/blocked），不假设不存在的材料。

## 执行步骤
1. 盘点输入并写 inventory.md：每份材料一行，含格式、页数、文本可得性、目标字段。
2. 按页顺序抽取元数据（题名/作者/摘要/DOI）与章节树：每节记录 level、heading、page、正文；双栏排版先确认阅读顺序再拼接，页眉页脚、页码行不得混入正文。
3. 抽取表格与图：每表记录 id、caption、page、columns、rows；合并单元格展开时在单元格内注明跨行/跨列来源，跨页表合并后注明起止页；图只登记 id/caption/page，图内数据不在本包读数。
4. 抽取参考文献表与正文引用标记：每条保留 raw 原文、year、doi（原文有才填）；citations_in_text 只收正文真实出现的引用 id，不从参考文献表反推。
5. 把抽取结果写成 extraction.json，运行 `python3 scripts/validate_extraction.py extraction.json --out validation_report.json`；逐条处置 issues：能回原文修的修，修不了的保留并写入 uncertainties，禁止删 issue 蒙混过关。
6. 复跑脚本确认 error 清零或剩余 error 均有书面说明；写 result.json 与解析说明（字段覆盖率、已知丢失）。

## 判断规则要点
核心规则见 references/rules.md。要点：层级跳变（1→3）默认是漏抽中间标题而非原文如此，须回查；表格行宽不等于列数是合并单元格/跨页截断的信号，不得补空凑齐了事；正文引用与参考文献表必须双向对账；空单元格、空章节要区分原文为空与抽取丢失并标注；所有字段保留页码定位，无定位的字段视为不可核验。
完整规则、常见坑与证据要求见 references/rules.md，执行前通读，冲突时以 rules.md 的专属规则为准。

## 质量门
提交前逐项核对，任一项不通过必须修复，或在 uncertainties 中显式声明并下调 status：
- [ ] extraction.json 通过 validate_extraction.py 且 error=0，或每条剩余 error 在 uncertainties 中有定位与原因
- [ ] 章节树无未解释的层级跳变、无页码倒退；同名标题用页码可区分
- [ ] 每张表行宽=列数，表注/图注齐全或缺失已标注；空单元格逐个有处置
- [ ] citations_in_text 与 references 双向对账完成：无悬空引用，未被引用的条目已说明
- [ ] 每个字段可定位到页码；OCR 误识（如 rn/m、0/O、上下标丢失）抽查过标题与数字密集处
- [ ] result.json 的 evidence 每条含文件名+页码/字段定位

## 异常与不确定性
扫描件 OCR 置信低、公式/特殊符号被吞、双栏顺序存疑、补充材料缺失时，逐条写进 uncertainties 并标明影响范围（哪几页/哪张表），status 置 partial；整份文件无文本层且无法 OCR 时 status=blocked，说明已尝试的手段。不确定的字段宁可留空加注，不用常识补全作者、年份或 DOI。
所有不确定性逐条写入 result.json 的 uncertainties，写明影响范围；绝不静默丢弃、平均掉或用常识填补。

## 输出契约
产出文件：output/extraction.json（结构化抽取）、output/validation_report.json（脚本报告）、output/parse_notes.md（覆盖率与已知丢失）、output/result.json。
result.json 字段：case_id（原样回填，缺失填 null 并在 uncertainties 说明）、result、evidence（每条含 claim/source/locator/quote_or_value）、status（completed|partial|blocked）、uncertainties、artifacts、log（含脚本调用与规则版本）。
result = {"title":..., "sections":节数, "tables":表数, "figures":图数, "references":条数, "validation_errors":n, "validation_warnings":n, "field_coverage":"已填/应填"}；evidence 每条定位到页码或 extraction.json 字段路径。
原始输入不覆盖；中间产物与最终产物分开命名；status=partial/blocked 时 uncertainties 必须说明缺什么、已完成什么。

## 禁止事项
禁止捏造缺失的作者/年份/DOI/表注；禁止为凑齐表格行宽静默补空或删列；禁止把页眉、页脚、水印文字当正文；禁止用参考文献表反推正文引用；禁止只抽前几页就宣称全文解析完成；禁止覆盖原始输入文件。
