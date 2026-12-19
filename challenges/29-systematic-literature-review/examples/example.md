# 示例（自造示例，非正式案例）

输入：`examples/input.json`，虚构流程计数：命中 120，去重 20，筛选排除 70，寻求全文 30，不可得 2，全文评估 28，排除理由合计 18，纳入报告 10、研究 9；另附记录清单抽样核对字段说明。

调用：`python3 scripts/prisma_flow.py --input examples/input.json --output /tmp/check.json --markdown /tmp/flow.md`

输出要点（自造数据）：四条等式差额均为 0，status=pass，流程表逐阶段列示。把任一数字改动 1，脚本即报对应阶段差额并 blocked，演示“查账不改账”。
