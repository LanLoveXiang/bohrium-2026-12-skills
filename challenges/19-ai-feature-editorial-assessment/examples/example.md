# 自造示例，非正式案例

输入（自造）：特征观察两条、语言质量已核实 severity 2、一条引用待核查。
调用：`python3 scripts/editorial_assessment.py --input examples/input.json`
输出要点：verdict 为 minor_language_revision 或 insufficient_evidence（取决于待核查项处理），虚构引用未核实不计数；报告须把待核查引用列入 next_checks。示例中的 DOI 为虚构演示。
