# 自造示例，非正式案例

输入（自造）：expected_ids 两项，candidates 两行，一行应修改、一行应保留，六字段齐全。
调用：`python3 scripts/editorial_assessment.py --input examples/input.json`
输出要点：ok=true，total=2，verdict_counts 各 1。脚本只校验覆盖与字段，语境判断由 Skill 按 references/rules.md 三问法完成；示例不含改写稿。
