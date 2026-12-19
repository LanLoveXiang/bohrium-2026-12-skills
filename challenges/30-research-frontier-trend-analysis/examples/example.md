# 示例（自造示例，非正式案例）

输入：`examples/input.json`，虚构 2019–2025 年逐年总数与 4 个主题计数：一个份额升温、一个随大盘量升份额平、一个新兴、一个小基数噪声；2025 年标为不完整。

调用：`python3 scripts/trend_analysis.py --input examples/input.json --output /tmp/out.json --markdown /tmp/out.md`

输出要点（自造数据）：脚本剔除不完整末年后计算份额、斜率与分级；小基数主题判 insufficient 而非爆发增长；量升份额平主题判 stable 并注明随大盘。
