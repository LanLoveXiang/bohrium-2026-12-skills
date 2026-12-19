# 自造示例，非正式案例

输入（自造）：expected_ids 六项、summary 三数，candidates 六行（应修改/应保留各 3），覆盖空泛强调、适用范围限定、强调语后跟证据边界、观察性推处方、编号式纳入标准、无标准程度排序六类陷阱（见 references/rules.md §12），六字段齐全、evidence 含定位+逐字摘录+回查范围。
调用：
- `python3 scripts/editorial_assessment.py --input examples/input.json --output /tmp/19_coverage.json`
- `python3 scripts/editorial_assessment.py --result <result.json> --expected-ids X-1,X-2,X-3,X-4,X-5,X-6`（核对 output_contract 外层字段）
- `python3 scripts/editorial_assessment.py --self-test`
输出要点：ok=true、errors/warnings 均为空、total=6、verdict_counts 各 3、退出码 0；summary 计数改错的负例 ok=false 且退出码 1。脚本只校验覆盖、字段、证据锚定形式与计数一致，语境判断由 Skill 按 references/rules.md 三问法+F/L/P/O 矩阵完成；示例不含改写稿。
