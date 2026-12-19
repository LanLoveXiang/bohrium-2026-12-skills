# 示例（自造示例，非正式案例）

输入：`examples/input.json`，虚构知识库 1 篇文档（现行 v3，含旧版 v2 登记）与 3 句待校验答案。

调用：`python3 scripts/check_citations.py --input examples/input.json --output /tmp/check.json`

输出要点（自造数据）：第 1 句引用 v3 段落且摘录、数字均落地，判 ok；第 2 句引用旧版 v2，判 stale_version 被拦截；第 3 句无引用，判 missing_citation 被拦截。整体 status=blocked，须修复后重跑至 pass 才能交付。
