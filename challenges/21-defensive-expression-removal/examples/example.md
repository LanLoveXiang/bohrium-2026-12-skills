# 自造示例，非正式案例

输入（自造）：一段含非随机设计、阴性结果、无据疑虑、否认骨架、空泛退让与伦理声明的讨论稿，附研究记录摘录。
调用：`python3 scripts/defensive_expression_scan.py --input examples/input.json`
输出要点：逐句分类 D/D/A/B/C/E/D，preserve_sentence_ids 标出必须保留句，台账骨架含每句处置建议与风险标记。执行者对照记录回填 final_disposition：A 句查记录无据则删除，B 句改正向陈述，C 句具体化或删除，D 句逐字保留。示例数据为虚构演示，不对应任何真实研究。
