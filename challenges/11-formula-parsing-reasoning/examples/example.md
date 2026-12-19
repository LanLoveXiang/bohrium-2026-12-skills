# 公式解析与数学推理 — 示例

> 自造示例，非正式案例：以下材料与数据均为自造，仅演示流程与脚本用法，不代表平台案例或预制答案。

## 输入
见 `examples/input.json`（自造数据）。

## 调用
```bash
python3 scripts/check_formula.py examples/input.json
python3 scripts/check_formula.py --self-test
```

## 输出要点
Eq. (1) 结构与符号齐全；脚本对 Eq. (2) 应报 undefined_symbols（A、E_a 中的 a、R、T 未见定义，须回正文查阿伦尼乌斯公式的指前因子、活化能、气体常数与温度定义），且量纲清单标 manual：人工核 exp 宗量 E_a/(R T) 须无量纲。处置：补齐定义出处后再下结论，不凭常识猜义。

## 处置原则
先按 SKILL.md 盘点与登记，再跑脚本；报告中的 error 逐条回原始材料修正后复跑，无法修正的写入 result.json 的 uncertainties 并下调 status，不改报告本身。

迭代补充：Eq. (1) 输入含 `numeric_checks` 示例（自造数值 m=2、c=3、预期 18），脚本复算应为 pass；XML 案例先跑 `python3 /skills/weekly-skill/scripts/check_formula.py --mathml <source-formulas.xml>` 抽骨架再转写。
