# 示例（自造示例，非正式案例）

输入：`examples/input.json`，虚构 4 条文献与 3 个类目（机器学习方法、临床研究、材料表征）。

调用：`python3 scripts/classify.py --input examples/input.json --output /tmp/out.json --markdown /tmp/out.md`

输出要点（自造数据）：条目 A 题名+关键词双命中机器学习得高置信单标签；条目 B 同时命中机器学习与临床研究且双高分，得多标签；条目 C 仅摘要弱命中，进待人工队列并标 low_score；条目 D 零命中进队列标 no_hit。每个标签附命中词与字段，汇总计数与 4 条总数闭合。
