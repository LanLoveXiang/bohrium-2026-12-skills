# 自造示例，非正式案例

## 示例一：预警扫描（处置对象是草稿句式）

输入（自造，examples/input.json）：含必要限定与三类防御性句式的草稿段，附 design=observational、边界清单与字数范围。
调用：`python3 scripts/defensive_prevention_scan.py --input examples/input.json`
实跑结果（2026-12-19 本地验证）：warnings_by_category = {unfounded_doubt: 1, strong_claim_then_denial: 1, vague_concession: 3}，preserved_qualifications 标出非随机设计与阴性结果 2 处应保留，boundary_missing 为空，word_count_est=76 且在 [50,200] 内，verdict=revise（有预警待处置，符合预期）。
处置：删无据疑虑（不能排除…）、否认句改正向陈述（这并不意味着…→直接写差异数值与 p 值）、空泛退让具体化或删（仍存在不足/有待进一步研究→写具体局限与下一步设计）。

## 示例二：起草全流程走查（提纲→分诊→正文→扫描）

自造材料：研究记录（非随机对照、纳入 86 例、随访 12 周、主要终点改善干预组 2.3 个百分点 vs 对照组 4.1 个百分点、p=0.21、单中心）；提纲条目含「会不会基线病情也有影响？」（待核实问题）与「下一步多中心随机对照」（未来建议）。
分诊：记录条目=已确立事实，写成发现；基线病情疑问=待核实，默认不写成缺陷，正文写为「基线病情严重程度未纳入测量，其与终点的关系待后续记录完整的数据回答」；多中心建议=未来建议，写成具体下一步。边界清单：非随机/86例/未达到统计学显著/单中心/随访12周。
成稿两段（段首正向主张、阴性结果带数值、边界具体化、无公式展望）后实跑：
`python3 scripts/defensive_prevention_scan.py --text <成稿.txt> --design observational --checklist <boundaries.txt> --word-range 100-400`
实跑结果（2026-12-19 本地验证）：warnings 为空，boundary_missing=[]，word_count_est=175 在范围内，preserved_qualifications 4 处，verdict=pass。

## 脚本自检

`python3 scripts/defensive_prevention_scan.py --self-test` 覆盖：三类预警命中、必要限定保留、干净文本零预警、含锚点句降为 exempted_candidates、限定叠加与段首退让、观察性设计因果越界（随机设计不触发）、边界清单缺项与字数范围判定、硬预警（空稿/未填标记/重复段/正文附表）与清单空格归一。实跑通过（v2）。
