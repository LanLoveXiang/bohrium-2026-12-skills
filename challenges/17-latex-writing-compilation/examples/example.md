# 自造示例，非正式案例

输入（自造）：一段含未定义 ref、重复 label、缺失 bib 条目、未转义下划线的.tex 与.bib。
调用：`python3 scripts/latex_static_check.py --input examples/input.json`
输出要点：errors 含 undefined_ref、duplicate_label、missing_bib_entry；warnings 含 unescaped_underscore、uncited_bib_entry。处置顺序：先修重复 label 与未定义 ref，再向作者索取缺失条目，最后转义特殊字符。

## 真实编译（本轮新增）
修复后须实际编译验证（环境有 TeX 引擎时）：
```bash
python3 scripts/latex_static_check.py --tex main.tex --bib refs.bib
python3 scripts/build_latex.py --tex main.tex --outdir /app/output
python3 scripts/build_latex.py --self-test
```
产出 main.pdf（页数>0 已验证）、main.log、build_report.json（引擎/版本/命令/轮次/log 解析）；无引擎时 build_report.json 如实记 engine_unavailable，不伪造 PDF。示例为虚构，仅演示接口。
