# LaTeX 写作与编译 — 判断规则

## 1. 错误分级
errors（必须清零）：环境未闭合/错配、花括号不配平、重复 label、未定义 ref、cite 无 bib 条目、bib 键重复。warnings（逐条处置）：未被引用的 label/bib 条目、正文未转义特殊字符、$$ 展示公式、过时宏包、无 documentclass（子文件情形）。分级依据是“是否导致编译失败或输出错误”，不是美观偏好。

## 2. 编译日志读法
只看第一处错误：LaTeX 错误级联，后续报错多为第一处的连锁反应。修复一处后重新编译/复检再看下一处。Undefined reference/citation 是警告不是错误，但输出为??/[?]，投稿稿必须清零，且需编译两遍（或 bibtex 后再两遍）才稳定——静态检查提前发现可省一轮。

## 3. 引用纪律
label 命名带类型前缀（fig:/tab:/sec:/eq:）；label 紧跟 caption 之后（放 caption 前会引用到章节号）；cite 键用作者年份可读形式且全库唯一。新增图表先写 label 再在正文引用；删除图表时同步删除或改写引用句，脚本复检兜底。

## 4. 特殊字符与模式
正文模式：% & _ # $ 必须转义，~ 表示不换行空格（图~\ref{}）。数学模式：_ ^ 为上下标不转义，文本片段用 \text{}。URL/文件名含下划线用 \url{} 或 \path{}，不逐字转义。中文稿件确认引擎（XeLaTeX+ctex）与字体设置，不在 pdfLaTeX 下硬塞中文。

## 5. 环境与括号
begin/end 同名配对且嵌套不交叉；表格列数与 & 个数一致（n 列 n-1 个 &）；浮动体 [htbp] 位置参数不保证落点，引用靠 label 不靠“下图”式位置描述。花括号不配平时用二分法定位：注释掉一半内容看错误是否消失。

## 6. bib 规则
条目类型与字段匹配（article 需 journal，inproceedings 需 booktitle）；键名不含空格与特殊字符；同一文献只保留一条；作者索取不到的条目在报告中列为待补，源码中保留 cite 并标注，绝不编造元数据。未引用条目投稿前删除或确认保留（部分期刊要求只列被引文献）。

## 7. 常见坑
在 caption 前放 label；用 \ref 引用未编号的 section*；图片文件名含空格/中文导致路径错误；宏包加载顺序冲突（如 hyperref 应靠后）；复制粘贴带来的不可见字符与智能引号；% 注释误删正文百分号。

## 编译验证闭环（题面：编译得通/复现得了）
静态检查（latex_static_check.py）只做编译前定位；终版必须用 build_latex.py 真实编译：探测 xelatex/pdflatex/lualatex/tectonic（中文/ctex 优先 xelatex），-interaction=nonstopmode -halt-on-error -file-line-error 多遍运行，首遍后按需跑 bibtex（传统）/biber（biblatex），直到 log 不再要求 rerun 且未定义 ref/cite 清零。验证标准：退出码 0、log 无 "!" 错误、PDF 存在且页数>0（build_report.json 的 pdf.valid）。复现记录：引擎名与版本首行、每遍确切命令、bib 工具、宏包清单（导言区 \usepackage 列表）、模板类文件版本——全部进 build_report.json/result.json log，他人按此可重建。

## 公式/表格/模板必填项（题面：改得对/完整性）
公式：多行对齐用 align，编号与 \eqref 对应，符号上下标与正文叙述一致，单位用 \si/\unit 或正体，变量斜体、函数名/微分 d 正体，定理/证明环境编号连续。表格：列数与 & 个数一致，宽表用 tabularx/longtable 跨页而非 \resizebox 缩放掩盖，三线表 booktabs，表注在上、图注在下（以模板为准），数值与底稿逐字核对。模板必填项逐项销账：标题/作者/单位/摘要/关键词/基金/致谢/声明等以模板与任务清单为准，缺项标待补不编造。改动点覆盖率：任务清单每项在改动表中有一行（已改/无需改/无法改+理由）。

## 异常处置表（题面：可靠体验·异常处理）
| 异常 | 识别 | 处置 | 记录 |
|---|---|---|---|
| 缺宏包 | log "File `x.sty' not found" | 找等价宏包替代并说明差异，或标注所需宏包待装 | build_report missing 列表+uncertainties |
| 缺字体 | fontspec Error / Font not loadable | 换可用字体并声明，或标注字体名待补 | uncertainties 写明替换 |
| 报错级联 | log 多处 "!" | 只修第一处，复编译再看下一处 | log 记录每轮首错与修复 |
| 模板类文件缺失 | .cls not found | 不臆造类文件；用最接近标准类编译验证内容并声明版式未验 | status=partial 说明 |
| 无 TeX 引擎 | build_latex 返回 engine_unavailable | 交源码+静态报告+build_report，声明未编译验证 | 不伪造 PDF/页数 |
| 权限/路径问题 | 图片路径、空格中文文件名 | 改相对路径、文件名去空格中文并同步引用 | 改动表记录 |
| 参考文献不收敛 | 多遍后仍 undefined citation | 查 .bib 键名/bibtex 报错（.blg），不编造条目 | 未解决项逐条列出 |

## 复核入口（题面：可核验性）
他人复核路径：改动表逐项对照文件:行与底稿→latex_check_report.json 查分级清零→build_report.json 查引擎/命令/轮次/PDF 页数→主文件 .log 查无 "!" 与未定义引用→按记录命令在 /app/work 副本重跑 build_latex.py 应得到同页数 PDF。result.json evidence 含两脚本输出摘要与每个关键改动的原文锚定。
