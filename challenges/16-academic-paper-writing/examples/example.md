# 自造示例，非正式案例

输入（自造）：一份非随机对照研究记录摘要、表1（两组复发率）、作者主张两条，其中一条无证据。
调用：`python3 scripts/paper_structure_check.py --input examples/input.json`
输出要点：missing_functions 含 discussion/conclusion/references；orphan_claims 含无证据主张；unused_evidence 含未被引用的图。处置：补讨论与结论提纲，无据主张降格为描述性陈述，图补结论句或移入补充材料。示例数据为虚构演示，不对应任何真实研究。
