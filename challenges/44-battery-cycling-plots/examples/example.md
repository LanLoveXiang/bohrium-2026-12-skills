# 示例（自造示例，非正式案例）

自造示例：虚构电芯 example-cell-A，4 个循环，参考循环第 2 圈，输入见 input.json。

调用：
`python3 scripts/battery_plot.py --input examples/input.json --out-dir output`

实测输出要点（脚本实际运行结果）：
- 第 1 圈 CE = 150.0/172.0 = 87.21%（首效，属常态），保持率 98.68%（相对第 2 圈 152.0 mAh/g）。
- 第 2 圈 CE = 97.44%，保持率 100.00%；第 3 圈 CE = 97.73%，保持率 99.01%。
- 第 4 圈放电 142.0 > 充电 140.0，CE = 101.43%，被标记为异常（>100.5%），SVG 右图该点黑圈，metrics.csv 的 flags 列写明先查约定与配对；该圈未被删除。
- cycling.svg 左图含第 1、2 圈充/放电曲线（第 3、4 圈无曲线点，不虚构），右图为保持率与 CE 随循环变化。
- missing_cycle_numbers 为空；result.json 应记录参考循环 2、CE 约定 discharge_over_charge、flagged_cycles=[4]。
