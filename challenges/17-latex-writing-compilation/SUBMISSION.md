# LaTeX 写作与编译 — 提交说明

## 好任务

作者有 LaTeX 源码但编译报错、引用显示问号或投稿前想系统核查交叉引用与参考文献完整性。

## 好作品

修复后的源码 + 分级检查报告：每处错误定位到行号与根源，warnings 逐条有处置，缺失 bib 条目显式列出待作者补充而非编造。

## 好效果

避免逐条试错式排错；引用与标签的完整性在提交前被确定性核验，?? 与 [?] 不进投稿稿。

## 本轮迭代记录（第七批，低分段修复）
首轮终分 59。复盘发现首版与题面实质错位：只做静态检查、明确"编译器不可用则不编译"，与题面"编译得通、复现得了、交付可并入稿件的 .tex+编译产物"相悖；无 PDF 验证、无编译命令/轮次/版本记录、模板必填项与改动点销账缺失。本轮真实改动：新增 scripts/build_latex.py（纯标准库）——探测 xelatex/pdflatex/lualatex/tectonic（中文优先 xelatex）、多遍编译处理交叉引用、首遍后跑 bibtex/biber、解析 log（首错文件:行定位、未定义 ref/cite、缺宏包/字体、overfull 数）、验证 PDF 存在且页数>0（pdfinfo 或 /Type /Page 计数），产出 build_report.json 并复制 PDF+.log；无引擎时返回 engine_unavailable 且不伪造 PDF。SKILL.md 新增平台执行协议（盘点→result.json 骨架→改动/核查表证据锚定→静态检查+真实编译实跑→必交逐项验证→output_contract 自检→ls 确认）与编译失败降级规则（交 .tex+log+报告如实记录）；rules.md 补编译验证闭环、公式/表格/模板必填项、异常处置表与复核入口。真实验证：本机无 TeX 引擎，build_latex.py --self-test 通过其降级路径（合成日志解析、引擎选择、合成 PDF 页数验证逻辑断言通过；真实编译路径如实报告 engine_unavailable、未生成 PDF）；latex_static_check.py --self-test 通过。未做正式案例运行，不声称分数变化；平台环境含 latex-compiler 时脚本将走真实编译路径。
