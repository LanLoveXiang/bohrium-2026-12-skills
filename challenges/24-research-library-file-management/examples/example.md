# 示例（自造示例，非正式案例）

输入：`examples/input.json`，6 个虚构文件，含一组哈希相同的重复、一组 final 含糊命名、一组版本链。

调用：
`python3 scripts/audit_library.py --input examples/input.json --output /tmp/audit.json --markdown /tmp/audit.md`

输出要点（自造数据，仅演示结构）：
- 重复组 1 组（两个哈希相同的 PDF），保留候选为正式目录下命名合规者，另一个标归档候选，预计释放空间按冗余字节计算。
- `论文终稿final.docx` 标 ambiguous_token + missing_date + missing_version，建议名补日期与版本号并注明为推定。
- v01/v02 两版成版本链，v02 为疑似最新版且双依据（版本号+时间）一致。
- 处置计数之和 = 6，与输入行数闭合；全程未删改任何文件。
