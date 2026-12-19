# 文献文档解析 — 提交说明

## 好任务
好任务：一篇真实版式（双栏、跨页表、合并单元格、数字制引用）的论文，要求结构化抽取并自证完整。难点不在读懂内容，而在不漏、不串、不补——正好用确定性校验把「看起来抽完了」变成可对账的计数。

## 好作品
好作品：extraction.json 字段齐全且每项带页码；validation_report.json 中 error 清零、warning 逐条有处置；parse_notes.md 写清覆盖率、合并单元格展开方式、已知丢失位置。评审打开报告即可复核，无需重读原文逐页比对。

## 好效果
好效果：下游（翻译、整合、知识库）拿到的是可机读、带定位、缺失显式标注的结构，而不是一坨文本；A/B 对照中增益来自引用双向对账与表格行宽校验拦截的静默丢失，这类错误无脚本时几乎必然漏检。

### 本轮迭代记录（首轮终分 62，目标 ≥75）
发现的错位：首版定位为「校验已有抽取 JSON」（触发条件含 OCR 结果/已抽取结构化数据，脚本只做校验，result 只报计数），与题面实际输入不符——平台给真实 PDF 原文且无预提取答案层，要求亲自解析出正文/章节/表格/公式/图表位置。首版缺公式与特殊字符、单位/关键词/脚注/页眉页脚、页覆盖对账、工具探查与 OCR 逐页降级路径，交付物无全文 Markdown，脚本相对路径调用。
改动：SKILL.md 新增平台执行协议（盘点 /input、result.json 骨架先行、工具探查优先序、逐页解析与版面核对、确切校验脚本命令、覆盖率自检）与 11 行强制结构化交付表；触发/输入/步骤/输出契约按真 PDF 解析重写，必交 extraction.json + document.md + validation_report.json + parse_notes.md + result.json；references/rules.md 新增真 PDF 解析规程表与完整性分级；scripts/validate_extraction.py 扩展 equations/footnotes/affiliations/keywords 覆盖检查、页覆盖对账（pages_not_covered 为 error）、乱码检测与计数。
本地验证：`validate_extraction.py --self-test` 通过（含新增页覆盖与空公式断言）；用 examples/input.json 实跑，仍正确报出原有 level_jump/table_row_width/missing_caption/citation_without_reference 并新增覆盖类 warning。未提交 Bohrium、未做平台复跑，新分数未知。
