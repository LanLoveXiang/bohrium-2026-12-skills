---
name: document-parsing-validation
description: 把论文或技术文档解析为结构化 JSON 时使用：校验标题层级、表格行列、图注与参考文献引用完整性并定位缺失字段
---

## 平台执行协议（强制，先于一切解析执行）

本题实际输入形态：**真实 PDF 原文，没有预提取的答案/文本层可依赖**（Harbor 约定明示）。禁止假设已有 extraction.json 或 OCR 结果等你校验——必须亲自把 PDF 解析成结构化结果；只交校验报告、只交「看起来像全文」的一坨文本、只抽前几页，都算未完成。若 case.json 另有具体问题/目标字段，先答问题、再以全文结构化解析作证据底座，两者都要交。

1. 先盘点：`ls -R /input`，完整读 `/input/case.json` 与同目录 `task.md`，登记每份 PDF 的文件名、case_id、output_contract 全部字段、题目指定的问题/字段。材料与标签冲突以实际文件为准并记 log。
2. 先落骨架：`mkdir -p /app/work /app/output`，立即写 `/app/output/result.json` 骨架（case_id 原样回填、output_contract 全部字段、status="partial"、uncertainties 写明待解析项），增量覆写，防截断丢交付。
3. 探工具（记录实际可用者，禁止假装用过不存在的工具）：依次检查 `pdfinfo`、`pdftotext`、`pdftoppm`、`ocrmypdf`/`tesseract`，及 Python 库 PyMuPDF(fitz)/pdfplumber/pypdf 是否可导入。把探查命令与结果写入 log。优先序：原生文本层抽取（带版面/坐标）→ 页面渲染图核对版面 → 无文本层页才 OCR（逐页判定，不整册盲 OCR）。
4. 逐页解析并落中间产物到 /app/work：每页文本（保留页码）、版面判定（单/双/多栏、跨栏图表）、页眉页脚/页码行分离、脚注及锚点。双栏先左后右，跨页段落/表格续接并注明起止页；渲染图与文本层不一致时以渲染版面为准并记录差异。
5. 按下文「强制结构化交付表」组装 extraction.json 与 document.md：每段、每表、每公式、每条参考文献都带页码（能得坐标/区块时一并记录）；读不出的部分如实标注「未可靠提取+原因」，禁止靠猜补齐、禁止用常识补作者/年份/DOI。
6. 脚本实跑（确切命令）：`python3 /skills/weekly-skill/scripts/validate_extraction.py /app/output/extraction.json --out /app/output/validation_report.json`。逐条处置 issues：能回 PDF 原页修的修后复跑，修不了的保留并写入 uncertainties（定位+原因+影响范围），禁止删 issue 蒙混。脚本失败记录确切报错并降级为手工对账清单写入 parse_notes.md。
7. 必交文件逐一验证存在（见输出契约），缺失补产；对照 output_contract 逐字段自检 result.json；覆盖率自检：已解析页数/总页数、章节/表/图/公式/参考文献计数与原文编号序列对账（缺号逐个说明）。
8. 最后 `ls -la /app/output` 确认交付齐全、result.json 与 extraction.json 可被 `python3 -m json.tool` 解析、status 与实际完成度一致，然后才结束。

# 文献文档解析

## 触发 / 不触发
触发：输入为论文/报告 PDF（原生或扫描），要求解析为结构化结果（正文、章节、表格、公式、图表位置、参考文献），或在解析基础上回答指定问题/抽取指定字段。
不触发：只译全文、只读一张图的数据点、多篇观点对比综述、公式推导求解。图表与公式按结构元素识别与保真转录，不解释其科学含义。

## 输入盘点
逐项登记：case_id 与 output_contract；每份 PDF 文件名、页数（pdfinfo 或等效手段确认）、加密与否、文本层有无（逐页抽样判定）、语言、版式（单/双栏）；题目指定问题/字段清单。文件打不开/加密/为空直接记 blocked 原因与已尝试手段，不跳过不提。

## 强制结构化交付表（每行必答，无则写「原文无/未可靠提取+原因」）
| # | 交付项 | 必须产出 | 定位要求 |
|---|---|---|---|
| 1 | 文献元数据 | 题名、作者、单位/通讯作者（原文有时）、摘要、关键词、DOI（原文有时）、期刊/年份（原文有时） | 页码+原文片段 |
| 2 | 章节树 | 每节 level/heading/page/正文全文（阅读顺序正确，页眉页脚已剔除并单独登记） | 起止页 |
| 3 | 正文完整性 | 逐页覆盖声明：总页数、已解析页、空页/图片页/OCR 页清单、已知漏行漏段 | 页码逐页 |
| 4 | 表格 | 每表 id/caption/page/columns/rows 结构化 + Markdown 版；合并单元格展开注明跨行跨列来源；跨页表合并注明起止页；表注/脚注（单位、样本量、显著性说明）随表保留 | 页码+表号 |
| 5 | 图 | 每图 id/caption/page/所在章节；图内文字仅在可可靠读取时转录并标注 | 页码+图号 |
| 6 | 公式与特殊字符 | 每条展示公式：编号、页码、LaTeX 或保真转写、上下标/希腊字母核对结果；行内符号塌陷处标注 | 页码+公式号 |
| 7 | 脚注/边注 | 全文脚注清单及正文锚点；页眉页脚原文单独登记（不混入正文） | 页码 |
| 8 | 参考文献 | 每条 raw 原文 + 解析出的 year/doi（原文有才填）+ 页码；与正文引用标记双向对账结果 | 页码+条目号 |
| 9 | 指定问题/字段（如有） | 逐问答案，每答锚定原文片段+页码/段落/图表定位；未报告写「未报告」不猜 | 原文片段 |
| 10 | 校验与覆盖报告 | validation_report.json + 覆盖率（字段已填/应填、页覆盖、编号序列缺号清单）+ 已知丢失清单 | 脚本输出 |
| 11 | 异常处置 | 加密、无文本层、图片型表格、乱码字体、页码错乱：逐项识别、处置、残留影响 | 页码范围 |

## 执行步骤
1. 盘点 + 工具探查 + result.json 骨架（见平台协议）。
2. 逐页抽文本层并判定版面；无文本层页渲染后 OCR，OCR 页在 parse_notes 逐页登记并抽查标题/数字密集处（rn/m、0/O、上下标）。
3. 组装元数据、章节树、正文（document.md 按阅读顺序，标题层级用 Markdown 层级，表格用 Markdown 表，公式用 LaTeX 块并保留编号）。
4. 表/图/公式/脚注/参考文献逐项登记进 extraction.json；引用标记（[1]、[1-3]、著者-年制）展开后与参考文献双向对账。
5. 实跑校验脚本，处置 issues 后复跑至 error 清零或剩余 error 逐条有书面说明。
6. 写 parse_notes.md 与 result.json，做覆盖率与编号序列自检后定 status。

## 判断规则要点
层级跳变默认漏抽须回查；表格行宽≠列数是合并/跨页信号不得补空凑齐；空单元格分原文空与抽取丢失；引用双向对账；无页码定位的字段视为不可核验；乱码/公式符号不猜补。详见 references/rules.md，执行前通读。

## 质量门
- [ ] 页覆盖完整：已解析页=总页数，或缺页逐页说明
- [ ] 章节/表/图/公式/参考文献编号序列无未解释缺号，层级无未解释跳变、页码无倒退
- [ ] 每表行宽=列数或合并展开已注明；caption 齐全或缺失已标注
- [ ] 引用双向对账完成：无悬空引用，未被引条目已说明
- [ ] 公式上下标/希腊字母与特殊字符抽查过原文渲染页
- [ ] 页眉页脚未混入正文，脚注保留且有锚点
- [ ] validation error=0 或逐条有定位与原因；result.json evidence 每条含文件名+页码

## 异常与不确定性
加密 PDF、无文本层扫描件、图片型表格、乱码字体、页码错乱、补充材料缺失：逐条写 uncertainties 并标影响范围（哪几页/哪张表），status 置 partial；整份不可读且手段用尽才 blocked 并列已尝试手段。不确定字段留空加注，不补全。

## 输出契约
必交文件（/app/output/）：
- `result.json`：case_id、output_contract 全部字段；result 含交付表结构化摘要（元数据、章节/表/图/公式/参考文献计数、页覆盖、校验 error/warning 数、指定问题答案如有）、evidence（每条 claim/source/locator 页码或字段路径/quote_or_value 原文片段）、status、uncertainties、artifacts、log（含工具探查与脚本确切命令、退出码）。
- `extraction.json`：完整结构化解析（title/authors/affiliations/abstract/keywords/doi/sections/tables/figures/equations/footnotes/references/citations_in_text/total_pages/pages_covered）。
- `document.md`：阅读顺序正确的全文 Markdown（章节层级、表格、公式编号、图注、脚注、参考文献）。
- `validation_report.json`：脚本报告原样保留。
- `parse_notes.md`：版面判定、OCR 页清单、合并单元格展开、修正记录（原抽取值→修正值→依据页码）、已知丢失。
output_contract 与上表冲突时以契约为准并额外保留上表文件。

## 禁止事项
- 禁止假设预提取文本层/已有抽取 JSON；禁止只交校验报告冒充解析
- 禁止捏造作者/年份/DOI/表注/公式；禁止补空凑表格行宽、删列
- 禁止页眉页脚水印混入正文；禁止用参考文献表反推正文引用
- 禁止只抽前几页宣称全文完成；禁止覆盖原始 PDF
