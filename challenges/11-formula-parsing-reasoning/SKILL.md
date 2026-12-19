---
name: formula-parsing-reasoning
description: 解析与推理科研公式时使用：检查 LaTeX 结构配平、抽取符号表、核对符号定义与量纲一致性并标注未定义符号
---

# 公式解析与数学推理

## 触发 / 不触发
触发：输入含数学/物理公式（LaTeX、图片转写或文本公式），要求解释符号含义、检查公式正确性、做量纲分析、推导或化简。典型说法：这个公式是什么意思、符号各代表什么、推导对不对、量纲是否一致。

不触发：整篇文献结构抽取（07，只登记公式位置）；图表数据读数（08）；把公式排进论文的 LaTeX 写作排版（写作类任务）；数值计算求解本身（计算类任务，本包负责结构与定义核查、推理链标注）。相邻区分：本包先保证公式抄得对、符号定义全、量纲自洽，再谈推导结论。

## 输入盘点
逐式登记：formula_id（式号）、locator（页/段）、LaTeX 原文、上下文定义的符号（正文/符号表）、已知常数。公式来自 OCR/图片转写时标注来源可信度；符号定义散落在正文多处时先汇集，不假设符号含义为常识。
盘点结果写入工作记录；材料缺失、不可读或与题目描述不符时，先登记再决定 status（partial/blocked），不假设不存在的材料。

## 执行步骤
1. 盘点公式并写 formula_inventory.md：每式一行含式号、定位、来源（原文 LaTeX/转写）、上下文完整性。
2. 转写为 LaTeX 并保留原文对照：上下标、分数、根号、求和上下限逐项核对；转写存疑处（如 l 与 1、O 与 0、希腊字母）标记待核。
3. 汇集符号表：每符号记录 symbol、definition、unit、dimension、定义出处；同名异义（如 k 为速率常数与玻尔兹曼常数）分条目并注明适用公式。
4. 写 formula_check_input.json，运行 `python3 scripts/check_formula.py formula_check_input.json --out formula_report.json`：处置括号/环境不配平、空上下标、未定义符号、单位量纲冲突。
5. 量纲核查：按脚本 dimension_checklist 逐式人工核——等式两侧、加减项之间量纲须一致，exp/log/sin 的宗量须无量纲，指数须无量纲；核查过程写进说明。
6. 推理/推导：每步写明依据（定义代入、恒等变形、近似条件），近似须写适用条件与误差量级；结论回指式号与符号定义。

## 判断规则要点
核心规则见 references/rules.md。要点：括号与 \left/\right、\begin/\end 配平是转写正确性的第一道关；符号必须有定义出处，未定义符号禁止凭常识猜义；同名符号单位/量纲冲突是 error；量纲分析能抓多数抄写与推导错误，宗量无量纲是硬规则；近似与等号严格区分。
完整规则、常见坑与证据要求见 references/rules.md，执行前通读，冲突时以 rules.md 的专属规则为准。

## 质量门
提交前逐项核对，任一项不通过必须修复，或在 uncertainties 中显式声明并下调 status：
- [ ] check_formula.py 报告 error=0：无括号/环境不配平、无空上下标、无符号单位量纲冲突
- [ ] 公式中每个符号在符号表有定义+单位/量纲+出处，或已进 uncertainties 说明查无定义
- [ ] dimension_checklist 逐式有结论（pass/fail/manual 核查记录），宗量无量纲已核
- [ ] 转写存疑字符（l/1、O/0、ν/v、ρ/p）逐个有核对记录
- [ ] 推导每步有依据，近似写明条件；等号与约等号未混用
- [ ] evidence 定位到式号与定义出处页码

## 异常与不确定性
符号定义在给定材料中查不到、公式转写存疑、量纲信息缺失、推导依赖未给出的前置结果时，逐条写进 uncertainties 并标明受影响的式号；未定义符号只报告不猜义。公式图片不可读时 status=blocked 并说明。
所有不确定性逐条写入 result.json 的 uncertainties，写明影响范围；绝不静默丢弃、平均掉或用常识填补。

## 输出契约
产出文件：output/formula_report.json（脚本报告含 symbol_table 与 dimension_checklist）、output/formula_notes.md（符号解释、量纲核查与推导）、output/result.json。
result.json 字段：case_id（原样回填，缺失填 null 并在 uncertainties 说明）、result、evidence（每条含 claim/source/locator/quote_or_value）、status（completed|partial|blocked）、uncertainties、artifacts、log（含脚本调用与规则版本）。
result = {"formulas":式数, "defined_symbols":n, "undefined_symbols":[...], "dimension_failures":[式号], "validation_errors":n}；evidence 定位到式号、符号定义出处。
原始输入不覆盖；中间产物与最终产物分开命名；status=partial/blocked 时 uncertainties 必须说明缺什么、已完成什么。

## 禁止事项
禁止凭常识猜测未定义符号的含义；禁止静默修正疑似抄错的公式而不留记录；禁止把近似写成等式或省略近似条件；禁止量纲不一致时仍宣称公式正确；禁止把转写存疑字符当确定字符使用；禁止跳过配平检查直接推导。
