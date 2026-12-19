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

## 成稿示例（自造）
位图原图标签框已知时：写 spec.json（source_image/output_image/labels[{id,bbox,text,font_size}]，双语 text 用 `\n` 分行），运行 `python3 scripts/figure_text_replace.py spec.json --report label_check.json`，得到实际更新后图稿与逐标签核对（框外像素不变、是否溢出）。目标语言单语版在 input.json 设 `target_language:"en"` 并给 expected_text/final_text 逐字比对。
