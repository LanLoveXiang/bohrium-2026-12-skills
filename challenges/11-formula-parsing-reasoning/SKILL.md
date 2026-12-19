---
name: formula-parsing-reasoning
description: 解析与推理科研公式时使用：检查 LaTeX 结构配平、抽取符号表、核对符号定义与量纲一致性并标注未定义符号
---

# 公式解析与数学推理

## 平台执行协议（先读本节）

评分核心是四件事：**认得准**（结构/上下标/希腊字母/单位无歧义还原）、**讲得清**（每符号有可指回原文的定义、范围、单位）、**推得顺**（推导拆成可检查步骤并标假设/近似/边界）、**算得回**（可计算公式代入复算并能发现符号/单位/数量级错误）。只贴一段 LaTeX 不算完成；变量表、推导说明、边界条件、核验结论四样必须齐。

1. **先盘点材料**：`ls -R /input`，读 `/input/case.json` 与 task.md，逐文件登记材料类型。先判分支再动手：
   - **XML 分支**：存在 `artifacts/publisher-source.xml` 与 `artifacts/source-formulas.xml` 时，公式以 MathML 节点为准（保留分式/上下标结构与来源 ID）；公式目录只是节点子集，不是线性化答案，更不是推导，不得把目录文本当结论抄。
   - **缺失分支**：材料没有公式表示、逐条预测或可复算原始数据时，只核对材料明确给出的指标与条件；需要缺失对象的推导/复算一律报 `partial` / `insufficient_evidence`，**不得反推公式、不得把未知填 0**。
   - **PDF/文本分支**：公式来自 PDF 片段或转写时标注来源可信度，存疑字符逐个待核。
2. **Save early**：盘点后立即在 `/app/output/result.json` 落骨架（case_id 原样回填、result、evidence、status、uncertainties、artifacts、log），后续增量填充；中断时也有诚实的部分结果。
3. **强制结构化交付表**：逐式建表（模板见下），每条判断锚定证据——原文片段 + 位置（式号/来源 ID/页/段）。无锚定的判断写「无法判断」，不写成事实。
4. **脚本实跑（确切命令）**：
   - XML 分支先抽骨架：`python3 /skills/weekly-skill/scripts/check_formula.py --mathml /input/artifacts/source-formulas.xml --out /app/work/formula_skeleton.json`（路径以盘点结果为准；脚本不存在时在 Skill 目录内定位）。骨架只给来源 ID、扁平文本与结构计数，LaTeX 须对照 MathML 的 mfrac/msup/msub 层级逐项转写，并核对转写后分式/上下标计数与 `structure_counts` 一致。
   - 转写与符号表整理为 `/app/work/formula_check_input.json` 后运行：`python3 /skills/weekly-skill/scripts/check_formula.py /app/work/formula_check_input.json --out /app/output/formula_report.json`。把报告的 counts、issues、numeric_results 纳入 result.json 的 evidence 与 log；error 逐条回原文修正后复跑，不得改报告本身。
   - 可计算公式在输入中加 `numeric_checks`（expression/values/expected/tolerance_rel，代入值注明出处），由脚本安全复算；`cannot_compute`（缺值/无解）如实报告，不填 0。脚本失败时记录原因并按 references/rules.md 手工核查，不得跳过配平与复算。
5. **必交文件清单逐项验证**：`result.json`、`formula_notes.md`（变量表+推导+边界+核验结论）、`formula_report.json`（脚本原样报告）。逐项 `ls /app/output` 核对，缺失立即补产；缺失分支下 formula_report.json 可为仅含已核指标的报告，但须在 uncertainties 说明缺什么。
6. **结束前自检**：①对照输出契约逐字段核 result.json；②JSON 可解析（`python3 -m json.tool /app/output/result.json`）；③每式有变量表行、推导/边界说明或明确的无法判断；④每条 evidence 有 claim/source/locator/quote_or_value；⑤status 与实际完成度一致（缺公式/缺数据不报 completed）。

### 强制交付表模板（逐式一行，写入 formula_notes.md）

| 式号/来源ID | 位置 | LaTeX 转写 | 结构核对（分式/上下标计数） | 推导步骤与假设/近似/边界 | 数值复算（代入→结果 vs 预期） | 核验结论 |
|---|---|---|---|---|---|---|

变量表（全案例一张）：

| 符号 | 定义 | 单位 | 量纲 | 取值范围 | 来源类型（原文定义/上下文推断/常识补充） | 定义位置（原文片段） |
|---|---|---|---|---|---|---|

来源类型必须三分类：常识补充不得混进原文定义（脚本对 `source_type=common_knowledge` 发 warning）；上下文推断写明推断依据。

## 触发 / 不触发
触发：输入含数学/物理公式（LaTeX、MathML/XML、图片转写或文本公式），要求解释符号含义、检查公式正确性、做量纲分析、推导或数值复算。典型说法：这个公式是什么意思、符号各代表什么、推导对不对、量纲是否一致、代入算一遍。

不触发：整篇文献结构抽取（只登记公式位置）；图表数据读数；把公式排进论文的 LaTeX 写作排版。相邻区分：本包先保证公式抄得对、符号定义全、量纲自洽、算得回，再谈推导结论。

## 输入盘点
逐式登记：formula_id（式号/来源 ID）、locator（页/段/XML 节点）、LaTeX 原文或 MathML 结构、上下文定义的符号（正文/符号表）、已知常数与可代入数值（注明出处）。符号定义散落在正文多处时先汇集，不假设符号含义为常识。盘点结果写入工作记录；材料缺失、不可读或与题目描述不符时，先登记再决定 status（partial/blocked），不假设不存在的材料。

## 执行步骤
1. 按平台执行协议判分支、盘点、落 result.json 骨架；XML 分支先跑 `--mathml` 抽骨架。
2. 转写为 LaTeX 并保留原文对照：上下标、分数、根号、求和上下限、矩阵/分段函数、公式编号逐项核对；转写存疑处（l 与 1、O 与 0、希腊字母、ν/v、ρ/p）标记待核并留核对记录。
3. 汇集变量表：每符号记录 symbol、definition、unit、dimension、取值范围、source_type、定义出处；同名异义（如 k 为速率常数与玻尔兹曼常数）分条目并注明适用公式。
4. 写 formula_check_input.json（含 numeric_checks），按协议命令实跑脚本：处置括号/环境不配平、空上下标、未定义符号、单位量纲冲突、数值复算超差。
5. 量纲核查：按脚本 dimension_checklist 逐式人工核——等式两侧、加减项之间量纲须一致，exp/log/sin 的宗量与指数须无量纲；核查过程写进 formula_notes.md。
6. 推导说明：关键推导拆成编号步骤，每步写明依据（定义代入、恒等变形、近似条件）与跨公式引用依赖；近似写适用条件与误差量级，约等号与等号严格区分；结论回指式号与符号定义。材料未给推导链时只说明公式间可确认的依赖，不编造中间步。
7. 数值核验：有代入值与预期结果的公式全部进 numeric_checks 复算，报告中间值、相对误差与成立范围；符号/单位/数量级错误用复算+量纲双路定位。无可复算数据时明确写 insufficient_evidence 及缺什么。

## 判断规则要点
核心规则见 references/rules.md。要点：括号与 \left/\right、\begin/\end 配平是转写正确性的第一道关；符号必须有定义出处与来源类型，未定义符号禁止凭常识猜义；同名符号单位/量纲冲突是 error；量纲分析能抓多数抄写与推导错误，宗量无量纲是硬规则；近似与等号严格区分；复算超差先查符号/单位/数量级再怀疑原文。
完整规则、判定阈值、异常处置表与证据要求见 references/rules.md，执行前通读，冲突时以 rules.md 的专属规则为准。

## 质量门
提交前逐项核对，任一项不通过必须修复，或在 uncertainties 中显式声明并下调 status：
- [ ] check_formula.py 已实跑且报告在 /app/output，error=0 或每条 error 有处置记录
- [ ] 每式在强制交付表有一行：转写、结构核对、推导/边界、复算或无法判断、核验结论
- [ ] 公式中每个符号在变量表有定义+单位/量纲+来源类型+出处，或已进 uncertainties 说明查无定义
- [ ] dimension_checklist 逐式有结论（pass/fail/manual 核查记录），宗量无量纲已核
- [ ] 可计算公式 numeric_checks 已复算并报告相对误差；不可算的写明缺什么，未填 0
- [ ] 转写存疑字符逐个有核对记录；XML 分支转写计数与 structure_counts 对账
- [ ] evidence 定位到式号/来源 ID 与定义出处，含原文片段
- [ ] 必交文件清单逐项存在，result.json 字段齐且可解析

## 异常与不确定性
符号定义查不到、公式转写存疑、量纲信息缺失、推导依赖未给出的前置结果、代入无解、公式截断/图像模糊、单位缺失时，逐条写进 uncertainties 并标明受影响的式号与人工接管位置；未定义符号只报告不猜义。无公式表示的案例按缺失分支报 partial/insufficient_evidence。公式图片不可读且无其他表示时 status=blocked 并说明。处置细则见 rules.md 异常处置表。
所有不确定性逐条写入 result.json 的 uncertainties，写明影响范围；绝不静默丢弃、平均掉或用常识填补。

## 输出契约
产出文件：/app/output/result.json、/app/output/formula_notes.md（强制交付表+变量表+推导+量纲核查+复算结论）、/app/output/formula_report.json（脚本报告含 symbol_table、dimension_checklist、numeric_results）。
result.json 字段：case_id（原样回填，缺失填 null 并在 uncertainties 说明）、result、evidence（每条含 claim/source/locator/quote_or_value）、status（completed|partial|blocked）、uncertainties、artifacts、log（含脚本确切命令与规则版本）。
result = {"branch":"xml|pdf_text|missing_formula", "formulas":式数, "formula_table":[{id, source_id, locator, latex, structure_check, derivation_summary, boundary_conditions, numeric_check, verdict}], "variable_table":[{symbol, definition, unit, dimension, range, source_type, locator}], "undefined_symbols":[...], "dimension_failures":[式号], "numeric_pass":n, "numeric_fail":n, "validation_errors":n}；evidence 定位到式号/来源 ID、符号定义出处与脚本报告。
原始输入不覆盖；中间产物与最终产物分开命名；status=partial/blocked 时 uncertainties 必须说明缺什么、已完成什么。

## 禁止事项
禁止凭常识猜测未定义符号的含义或把常识补充冒充原文定义；禁止静默修正疑似抄错的公式而不留记录；禁止把近似写成等式或省略近似条件；禁止量纲不一致时仍宣称公式正确；禁止把转写存疑字符当确定字符使用；禁止跳过配平检查直接推导；禁止在缺失分支反推公式或把未知填 0；禁止把公式目录/骨架文本当推导或结论交付。
