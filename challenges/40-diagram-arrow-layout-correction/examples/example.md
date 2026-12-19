# 示例：流程图箭头反向与重叠检查

> 自造示例，非正式案例。节点、边均为虚构。

## 输入

examples/input.json：节点 A 原料、B 反应（与 A 坐标重叠）、C 产物、D 备注框（无边）；边 e1 为 B→A、e2 为 B→C；语义要求 required_edges 为 A→B、B→C。

## 调用

`python3 scripts/diagram_check.py examples/input.json --out-dir out`

## 输出要点

- issues 含 arrow_reversed（应 A→B 实 B→A）、node_overlap（A/B）、isolated_node（D）。
- 处置示例：e1 依语义依据改向为 A→B 并记录；D 确认为备注框保留并注明非关系节点；重叠由重排消除。
- diagram_relayout.svg 为可编辑文本，节点边集与输入一致（改向处置需同步改边表后重跑），仅坐标变化；direction_checked=true 因提供了 required_edges。
