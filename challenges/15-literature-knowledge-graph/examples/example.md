# 示例：文献知识图谱校验

> 自造示例，非正式案例。实体与文献均为虚构，仅演示流程。

## 输入

`input.json`：4 个实体、4 条关系，故意埋了三类问题——对称关系 `associated_with` 正反各抽一条、一条方向反了的 `treats`（疾病→药物，违反 domain/range 且证据句无实体提及）、一个孤立节点 Marker W。

## 调用

```bash
python3 scripts/kg_validate.py examples/input.json -o report.json --md graph_report.md
```

## 输出要点

- `duplicate_relation` 检出对称反向重复（第 2 条与第 1 条重复），处置为合并并保留两处证据定位。
- `direction_error` 检出 treats 的 subject 类型 Disease 不在 domain [Drug]、object 类型 Drug 不在 range [Disease]；同条边证据句「Patients received treatment.」找不到实体提及，另标 `evidence_weak`——方向与证据双重可疑，应回原文裁决而非简单翻转。
- 孤立节点报告含 marker-w，提示查抽取遗漏，不自动删除。
- 统计给出节点/边数、类型与谓语分布、连通分量与密度，并注明不外推为领域结论。

> 双篇平台案例另按 SKILL.md 平台协议：graph.json（sources/entities/relations/merge_decisions/queries）跑 `python3 /skills/weekly-skill/scripts/kg_query.py /app/work/graph.json --out-dir /app/output`，定位用 source_id+paragraph_id+短引，不用页码。本示例仅演示 kg_validate 的方向/重复/孤立复核，实体文献均为虚构。
