# 示例（自造示例，非正式案例）

输入：`examples/input.json`，虚构 3 个候选题：A 均衡高分、B 创新自评高但重叠无差异触发封顶与否决、C 清单未查全标暂定。

调用：`python3 scripts/topic_assessment.py --input examples/input.json --output /tmp/out.json --markdown /tmp/out.md`

输出要点（自造数据）：加权总分与名次、 B 被 veto 并写解除条件、C 标 provisional 及缺项、敏感性显示 A 与 C 在 ±1 分内可能翻转。分数均为演示，不代表真实选题判断。

迭代补充：选题 A 输入已补四项交付字段（问题定义/检索协议/创新陈述/冲突/可行性前提/综合结论/研究空白），脚本完整性应为 6/6；B、C 未补，完整性低且如实标缺。
