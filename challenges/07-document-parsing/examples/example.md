# 文献文档解析 — 示例

> 自造示例，非正式案例：以下材料与数据均为自造，仅演示流程与脚本用法，不代表平台案例或预制答案。

## 输入
见 `examples/input.json`（自造数据）。

## 调用
```bash
python3 scripts/validate_extraction.py examples/input.json
python3 scripts/validate_extraction.py --self-test
```

## 输出要点
脚本应报 level_jump（1→3 疑漏抽二级标题）、table_row_width（第二行只有 1 个单元格）、missing_caption（Fig. 1 无图注）、citation_without_reference（正文引 [2] 而表里没有）。处置方式：回原文核查后修正 extraction.json 再复跑，而不是改报告。

## 处置原则
先按 SKILL.md 盘点与登记，再跑脚本；报告中的 error 逐条回原始材料修正后复跑，无法修正的写入 result.json 的 uncertainties 并下调 status，不改报告本身。
