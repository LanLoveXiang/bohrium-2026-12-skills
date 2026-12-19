# 示例（自造示例，非正式案例）

自造示例：三组虚构的每视野阳性细胞计数，purpose=inferential，输入见 input.json。

调用：
`python3 scripts/counting_stats.py --input examples/input.json --out-dir output`

实测输出要点（脚本实际运行结果）：
- Control：n=5，均值 13.0，SD 1.581，SEM 0.707，95%CI [11.04, 14.96]。
- Low dose：n=4，均值 19.0，SD 1.826，SEM 0.913，95%CI [16.10, 21.90]。
- High dose：n=6，均值 26.17，SD 2.639，SEM 1.078，95%CI [23.40, 28.94]；数值 31 被 IQR 法标记，警告明确写保留不删除。
- purpose 为 inferential，误差线自动选 95%CI（t 临界值，如 n=5 时 df=4、t=2.776），理由写入 stats.json 与 SVG 脚注。
- counts.svg 柱从 0 起，全部个体点叠加，逐组标注 n=5/4/6，标题写明 mean ± 95% CI。
