# 自造示例，非正式案例

合成两段演示编号段保真改写：E01 已清楚原样保留并说明理由；E02 删套话但保留数值、
比较方向、图表引用、否定结论与引文落点（注意：示例不新增任何原文没有的数值）。
调用：
`python3 scripts/fidelity_audit.py --input examples/input.json`
`python3 scripts/ai_feature_scan.py --self-test`
预期：fidelity_audit 无 critical/major 标记，段齐全性 complete=true。
