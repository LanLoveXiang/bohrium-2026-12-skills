# 自造示例，非正式案例

输入（自造）：含重复条目、同中异英与同英异中冲突、待覆盖清单的术语集。
调用：`python3 scripts/terminology_tool.py --input examples/input.json`
输出要点：去重 1 条，冲突两类，覆盖率 2/3，未覆盖为强化学习。处置：冲突逐条裁决留痕，未覆盖补译并标来源。
