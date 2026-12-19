# 科研图表解析 — 示例

> 自造示例，非正式案例：以下材料与数据均为自造，仅演示流程与脚本用法，不代表平台案例或预制答案。

## 输入
见 `examples/input.json`（自造数据）。

## 调用
```bash
python3 scripts/check_figure_reading.py examples/input.json
python3 scripts/check_figure_reading.py --self-test
```

## 输出要点
脚本应报 legend_without_series（图例 B 无数据系列，整条曲线漏读）、high_reading_uncertainty（50±4 相对 8%>5%）、point_no_uncertainty（第二个点未给不确定性）。处置：补读 B 系列、给第二点补不确定性，结论中第一点写「约 50±4%」。

## 处置原则
先按 SKILL.md 盘点与登记，再跑脚本；报告中的 error 逐条回原始材料修正后复跑，无法修正的写入 result.json 的 uncertainties 并下调 status，不改报告本身。
