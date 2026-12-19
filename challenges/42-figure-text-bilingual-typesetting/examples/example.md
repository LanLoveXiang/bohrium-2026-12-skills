# 示例：双语轴标签检查

> 自造示例，非正式案例。标签内容均为虚构。

## 输入

examples/input.json：axis_x 中英齐全但可用宽度仅 60pt；axis_y 英文缺失；note 中文 120 °C 英文误写 12 °C；附术语表两条。

## 调用

`python3 scripts/bilingual_check.py examples/input.json --out-dir out`

## 输出要点

- issues 含 axis_x 的 text_overflow（英文估宽远超 60pt，给出 suggested_lines 与 max_font_size_pt）、axis_y 的 missing_en、note 的 number_mismatch（[120] vs [12]）。
- 处置示例：axis_x 英文换两行或加宽至 min_box_width_pt；axis_y 按术语表补 Conversion (%)；note 回原图确认 120 后改英文。
- bilingual_labels.svg 为可编辑排版稿（每标签中文行在上、英文行在下）；修正后更新 input.json 重跑至 issues 清零。
