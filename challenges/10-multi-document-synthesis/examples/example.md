# 多文档比较与整合 — 示例

> 自造示例，非正式案例：以下材料与数据均为自造，仅演示流程与脚本用法，不代表平台案例或预制答案。

## 输入
见 `examples/input.json`（自造数据）。

## 调用
```bash
python3 scripts/build_alignment_matrix.py examples/input.json
python3 scripts/build_alignment_matrix.py --self-test
```

## 输出要点
脚本生成矩阵并报 stance_conflict 与 numeric_divergence（87.5 与 61 相对差约 30%>5%）。输入含 `field_dictionary` 且主张以 `field` 引用，脚本机检字典一致性与单元格来源定位，报告含 `validation` 与 `summary`（本例 C1 为 disputed），Markdown 含字段列与整合概览。处置：比较 conditions 后结论条件化为「450 °C 时超过 85%，300 °C 时仅 61%，分歧源于温度而非结论矛盾」，而非投票裁决。

## 处置原则
先按 SKILL.md 盘点与登记，再跑脚本；报告中的 error 逐条回原始材料修正后复跑，无法修正的写入 result.json 的 uncertainties 并下调 status，不改报告本身。
