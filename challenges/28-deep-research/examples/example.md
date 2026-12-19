# 示例（自造示例，非正式案例）

输入：`examples/input.json`，虚构议题台账：2 个子问题、3 个来源（A/B/D 各一）、3 条结论，其中一条只有 D 级证据却标高确定性、一条无证据。

调用：`python3 scripts/research_ledger.py --input examples/input.json --output /tmp/check.json --markdown /tmp/ledger.md`

输出要点（自造数据）：脚本报 unsupported_claim 1 条、certainty_exceeds_evidence 1 条、子问题覆盖完整、独立来源数按 origin 去重。修复方式：无据结论删或补证，强结论降级为“有说法称”，重跑至无 error。
