# 示例：三张系列图风格检查

> 自造示例，非正式案例。图 id、令牌值均为虚构，仅演示流程。

## 输入

examples/input.json：fig1/fig3 令牌一致（Arial 9pt、palette [#1f77b4, #d62728]），fig2 第二系列色为 #e377c2、字体 Times New Roman、字号 10.5pt；fig3 标记为 s 其余两图为 o。无 target 规范，基准取众数。

## 调用

`python3 scripts/style_tokens.py examples/input.json --out-dir out`

## 输出要点

- baseline：Arial、9pt、palette [#1f77b4, #d62728]、marker o（众数推断，报告中须声明非规范）。
- deviations 含：fig2 palette[1]（#e377c2 vs #d62728，附 RGB 距离）、fig2 font_family、fig2 font_size_pt（delta +1.5）；fig3 marker。fig2 line_width_pt=1.02 与基准 1.0 差 0.02 在容差内，不报。
- 处置示例：fig2 三项改到基准；fig3 标记 s 若因图型为散点而刻意区分则保留并写理由，否则改 o。
- 产物：out/style_report.json、out/unified_tokens.json、out/unified_style.svg（可编辑样式表文本）。
