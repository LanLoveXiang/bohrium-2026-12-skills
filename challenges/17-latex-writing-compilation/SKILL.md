---
name: latex-writing-compilation
description: 撰写、修改或排查 LaTeX 论文源文件时使用：静态检查环境配平、label/ref、cite 与 bib 条目、特殊字符，定位编译错误根源并修复。
---

# LaTeX 写作与编译

交付标准四条：**编译得通**（在指定模板/引擎下真实编译出 PDF，报错定位到文件、行号、根因）、**改得对**（公式符号与编号、表格数值与列宽、交叉引用与参考文献、模板必填项符合原文意图与模板要求）、**交得可用**（结构清楚、可继续编辑维护的 .tex 源码 + .bib，不是 PDF/截图/无法编译的片段）、**复现得了**（记录引擎与版本、宏包、编译命令与轮次，他人可重建同一产物）。静态检查只是编译前的快速定位，**不能替代真实编译**；环境有 LaTeX 编译器时必须实际编译并验证 PDF。

## 平台执行协议（每个案例强制，按序执行）

1. **盘点**：`ls -R /input`，读 `/input/case.json` 与 task.md 全文；逐个打开材料（主 .tex、子文件、.bib、模板类/样式、图片、事实底稿、格式约束），记录工程结构：主文件、\input/\include 关系、documentclass、宏包、目标引擎/模板必填项、任务要求的改动点逐项清单。材料以实际文件为准，不按标签猜。
2. **骨架先落盘**：`mkdir -p /app/work /app/output`，立即写 `/app/output/result.json` 骨架：`case_id`（原样回填）+ case.json 中 `output_contract` 的**全部字段**（逐字照抄字段名）+ `status:"partial"` + `uncertainties:[]`。之后增量回填，诚实的部分结果优于空白。
3. **强制结构化交付表**：在 /app/work 写改动/核查表（改动点｜位置（文件:行）｜改前原文片段｜改后｜依据（底稿/模板条款/日志行）），每个事实、数字、引用判断必须有证据锚定：底稿原文片段、模板要求或编译日志定位；材料外事实不新增，缺失/冲突标注待人工确认。
4. **脚本实跑**：先静态检查、再真实编译（确切命令见下），把两个脚本的 JSON 输出纳入 result.json 的 evidence/log；编译报错按 log 第一处错误定位修复，每次只改一处、复跑验证。
5. **必交文件逐项验证、缺失补产**：对照下「输出契约」逐项 `ls -la /app/output` 核对；缺 PDF 就编译、缺 log/报告就补产；编译失败交 .tex 源 + .log + build_report.json 并如实记录，**不编造编译成功、不伪造 PDF**。
6. **output_contract 自检**：逐字段核对 result.json 与 case.json 的 output_contract 一致，status 据实填 completed/partial/blocked。
7. **收尾确认**：`ls -la /app/output` 确认产物在位、artifacts 与实际文件一一对应。失败如实记录、不编造。

## 触发 / 不触发边界

触发：给 .tex 工程要求写作/改写/校对/模板适配/公式表格引用修复/编译排错；从事实底稿生成指定体裁、受众、格式的 LaTeX 稿件；投稿前核查交叉引用与参考文献并编译验证。
不触发：纯内容写作且明确不要 LaTeX 产物；Word 文档处理。只要产物是 .tex/PDF 且涉及源码正确性，就走本 Skill。

## 输入盘点

- 工程：主 .tex 与全部子文件、.bib、.cls/.sty 模板、图片路径；只给主文件时声明子文件未核。
- 约束：目标期刊/会议/学位模板、文档类、引擎（中文稿 XeLaTeX+ctex）、必填项（标题/作者/摘要/关键词/致谢/声明等以模板为准）、体裁与受众。
- 底稿与改动清单：事实、数字、引用来源；任务要求的每个改动点逐项登记，交付时逐项销账。
- 缺失处理：无 .bib 则 cite 只能列键无法核验；模板缺失不臆造宏定义冒充；缺口写入 uncertainties。

## 执行步骤

1. 盘点 + 骨架 + 改动/核查表（见平台执行协议）。在 /app/work 复制工程副本再改，不覆盖 /input 原始输入。
2. 静态检查定位结构问题：`python3 /skills/weekly-skill/scripts/latex_static_check.py --tex /app/work/main.tex --bib /app/work/refs.bib`，得 errors/warnings 分级清单（行号+原文摘录）。
3. 写作/修改：按改动表逐项落地——公式（对齐、编号、符号上下标、单位与变量正斜体、定理环境）、表格（列宽、合并、三线表、宽表跨页，不靠缩放掩盖溢出）、引用（先 label 后 ref、先 bib 条目后 cite、键名唯一）、模板必填项逐项填。事实与数字只来自底稿并保留来源映射。
4. 真实编译：`python3 /skills/weekly-skill/scripts/build_latex.py --tex /app/work/main.tex --outdir /app/output`。脚本自动探测 xelatex/pdflatex/lualatex/tectonic（中文优先 xelatex）、跑多遍处理交叉引用、首遍后跑 bibtex/biber、解析 log（首错定位、未定义 ref/cite、缺宏包/字体、overfull 数）、验证 PDF 存在且页数>0，产出 build_report.json 并复制 PDF+.log 到 /app/output。
5. 编译-修复闭环：以 log 第一处错误为准（级联错误不逐条修），定位文件:行与根因→只改一处→复跑静态检查+编译，直到 errors 清零、未定义 ref/cite 清零（输出无 ??/[?]）、PDF 页数>0。每轮记录进 log。
6. 终检：warnings 逐条处置或声明保留理由；diff 核对未改变正文事实（数值、结论句）；模板必填项逐项销账；记录引擎版本、编译命令与轮次、宏包清单（复现信息）。
7. 回填 result.json，`ls -la /app/output` 收尾。

## 编译失败 / 无引擎时降级（如实记录）

- 编译报错修不完：交付当前 .tex 源 + .log + build_report.json（status=compile_failed、首错定位），result.json status=partial，uncertainties 写明未解决的错误与已尝试的修复；不声称编译通过。
- 环境无任何 TeX 引擎：build_latex.py 返回 engine_unavailable（退出码 3）且不生成 PDF；交付静态检查通过的源码 + latex_check_report.json + build_report.json，明确声明"未经实际编译验证"及所需引擎/宏包/字体。
- 缺宏包/缺字体/模板类缺失：log_parse.missing_files_or_packages 逐项列出，能用等价宏包替代的说明差异，不能替代的标注待补，不删除功能假装通过。

## 判断规则要点

- errors 必须清零；warnings 逐条处置或声明保留，不静默忽略。未定义 ref 三选一（补 label/改键名/删引用句）并记录；缺失 bib 条目向作者索取或标待补，绝不编造作者/年份/标题。
- label 带类型前缀（fig:/tab:/sec:/eq:）且紧跟 caption 之后；不用 $$…$$，用 equation/\[ \]；正文特殊字符转义（\% \& \_ \#），URL 用 \url{}，数学模式内不转义下标。
- 不擅自更换 documentclass 或删除作者宏包；宏包加载顺序注意 hyperref 靠后；中文确认引擎与字体，不在 pdfLaTeX 下硬塞中文。
- 详见 references/rules.md（错误分级、日志读法、异常处置表、复核入口），执行时逐条对照。

## 质量门（提交前逐项核对，不通过必须修复或显式声明）

- PDF 存在、%PDF 头正确、页数>0，build_report.json 记录引擎/版本/命令轮次可复现；无引擎或编译失败时如实记录降级，不伪造 PDF
- 编译 log 首错已定位处置，未定义 ref/cite、缺宏包/字体逐项销账，模板必填项与改动点覆盖表齐全
- result.json 含 case_id 与 output_contract 全部字段且 JSON 可解析

## 异常与不确定性

- 缺宏包/缺字体/类文件缺失：按 rules.md 异常处置表降级并记录，不删改内容冒充通过
- 文献不收敛、交叉引用未定：多跑一轮并记录轮次；仍不收敛写入 uncertainties 并声明限制
- 材料缺失或模板要求不明：写入 uncertainties，不假设不存在的文件存在

## 输出契约（/app/output，逐项必交，以案例 output_contract 为准）

- 目标产物：可编辑 .tex 源码（主文件+修改的子文件）与 .bib，满足指定体裁/受众/格式与模板必填项。
- `main.pdf`（或主文件名.pdf）：真实编译产物，页数>0 已验证；编译失败/无引擎时缺此项必须在 result.json 如实声明原因。
- `build_report.json` + 主文件 `.log`：引擎/版本/命令/轮次/log 解析/PDF 验证（复现与复核入口）。
- `latex_check_report.json`：静态检查分级结果（修复前后各一份或终版+log 记录）。
- 事实与来源映射 + 版本与边界：改动表/diff、数字与引用来源、人工确认项、材料缺口，写入 result.json 的 evidence/uncertainties/log（或独立 change_log.md 并在 artifacts 列明）。
- `result.json`：case_id + output_contract 全部字段 + status/uncertainties/evidence/artifacts/log；evidence 每条含 claim/source/locator/quote_or_value，两脚本输出摘要纳入 evidence。

## 禁止事项

- 不编造参考文献条目、事实、数字填充缺失；不删除正文内容来消除报错（删引用句须记录说明）。
- 不把静态检查通过说成编译通过；不伪造 PDF、页数、引擎版本或编译轮次。
- 不覆盖 /input 原始文件；中间产物与最终产物分开命名。
