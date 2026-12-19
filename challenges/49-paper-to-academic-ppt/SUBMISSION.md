# 论文转学术PPT 提交说明

## 好任务
好任务：一篇真实论文加明确汇报约束（时长、听众、目的），要求转成能直接讲的学术幻灯。任务的难点不在排版，而在压缩取舍：哪些结果值得一页、主张句怎么写、证据怎么绑、时长怎么分。给出章节文本与图表清单的任务最能检验忠实度与取舍判断。

## 好作品
好作品：大纲JSON逐页给出结论式标题、证据定位、来源章节与分钟数；HTML幻灯文本可直接打开放映且逐页可编辑；附删减清单说明删了什么为什么。脚本outline_builder.py做章节映射、时长分配与无证据页检查，使取舍可复核而非凭感觉。

## 好效果
好效果：汇报者拿到即可按时长讲完不超时，听众每页只记一个主张且能追溯到原图原表；评审追问时能定位原文。相比让模型自由发挥生成幻灯，本包用一页一主张、证据绑定、时长预算三道硬约束减少空话页与超时。

### 本轮迭代记录（首轮 65.33 后）

- 错位纠正：首轮包明文「不生成二进制 PPTX、只交大纲+HTML」，与题面「可编辑演示文件、给定模板母版/版式、起始 deck、固定听众/时长/页数、PDF/PNG 渲染预览」实质错位。本轮改为真实生成 PPTX 为主交付，大纲与 HTML 降为中间产物与兜底。
- 新增 scripts/build_deck.py（标准库 OpenXML）：由 pages.json 生成含演讲者备注的 presentation.pptx、slides.html、evidence_map.md/csv、deck_manifest.json；--template 时保留模板 theme/slideMaster/slideLayout 只换幻灯片内容；--render 时用 LibreOffice 渲染 PDF 并出 preview/page-*.png，无 soffice 如实记 render_status=unavailable。生成后自验证：zip 完整性、幻灯片数、备注数、每页标题文本抽取。
- outline_builder.py 扩展：固定页数核对、主线必需部分缺失警告、正文引用清单外图号检测、evidence_coverage。
- SKILL.md 新增平台执行协议（定位材料含模板盘点、骨架先落盘、页级表+证据锚定、两段确切脚本命令、必交文件逐项验证含 PPTX 页数与预览页数、output_contract 自检）；rules.md 新增交付形态/模板适配硬规则、版面阈值、异常处置表、停止规则。
- 验证（真实运行）：`python3 scripts/build_deck.py --self-test` 通过——3 页 PPTX 生成、LibreOffice 渲染 ok、预览 PNG 3 页、模板模式继承母版且换页后仍 3 页；outline_builder 自检通过。未编造平台分数。
