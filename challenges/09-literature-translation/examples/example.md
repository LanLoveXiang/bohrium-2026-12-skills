# 文献翻译 — 示例

> 自造示例，非正式案例：以下材料与数据均为自造，仅演示流程与脚本用法，不代表平台案例或预制答案。

## 输入
见 `examples/input.json`（自造数据）。

## 调用
```bash
python3 scripts/check_translation_fidelity.py examples/input.json
python3 scripts/check_translation_fidelity.py --self-test
```

## 输出要点
脚本应报 citation_missing（S1 丢 [12]）、term_variant_used（热处理）、term_drift（annealing 出现热处理/退火两译法）、formula_missing（S2 丢 $E_g$）。处置：S1 改「退火」并补 [12]，S2 改「带隙 $E_g$」，复跑清零。

## 处置原则
先按 SKILL.md 盘点与登记，再跑脚本；报告中的 error 逐条回原始材料修正后复跑，无法修正的写入 result.json 的 uncertainties 并下调 status，不改报告本身。
