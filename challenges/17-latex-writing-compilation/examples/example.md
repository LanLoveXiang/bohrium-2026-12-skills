# 自造示例，非正式案例

输入（自造）：一段含未定义 ref、重复 label、缺失 bib 条目、未转义下划线的.tex 与.bib。
调用：`python3 scripts/latex_static_check.py --input examples/input.json`
输出要点：errors 含 undefined_ref、duplicate_label、missing_bib_entry；warnings 含 unescaped_underscore、uncited_bib_entry。处置顺序：先修重复 label 与未定义 ref，再向作者索取缺失条目，最后转义特殊字符。
