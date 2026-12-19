# 示例：只改一行标签的版本保护

> 自造示例，非正式案例。文件与内容均为虚构，场景参数见 examples/input.json。

## 输入

保护目录含 fig1.svg、fig2.svg、data.csv；允许修改仅 fig1.svg 第 2 行（标签文字 old label 改 new label）。

## 调用

改前留底：`python3 scripts/version_guard.py manifest --root work --out before.json`
改后验收：`python3 scripts/version_guard.py manifest --root work --out after.json`
`python3 scripts/version_guard.py compare --before before.json --after after.json --allowed fig1.svg --out compare.json`
`python3 scripts/version_guard.py region-check --before-file baseline/fig1.svg --after-file work/fig1.svg --allowed-ranges 2-2`

## 输出要点

- 正常情形：compare 的 changed 只有 fig1.svg，protected_ok=true；region-check 变更行仅第 2 行，未改区域（第 1、3 行文本段）逐字完整。
- 若 fig2.svg 被顺带改动：compare 报 violation（changed_outside_allowed），退出码 2，须定位成因后处置，不许改 allowed 参数掩盖。
- 若第 3 行被改：region-check 的 changed_outside_allowed 含 3，protected_ok=false。

> 平台绘图案例另按 SKILL.md 平台协议真改图：位图用 `python3 /skills/weekly-skill/scripts/local_edit.py edit spec.json --report edit_report.json`（bbox 内改色/填充/形状/贴素材，框外逐像素验不变+版本台账），SVG 用 `svg-edit` 子命令，对照图用 `contact-sheet`。本示例仅演示 version_guard 的文本保护验收。
