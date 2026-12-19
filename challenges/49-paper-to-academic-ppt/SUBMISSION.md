# 论文转学术PPT 提交说明

## 好任务
好任务：一篇真实论文加明确汇报约束（时长、听众、目的），要求转成能直接讲的学术幻灯。任务的难点不在排版，而在压缩取舍：哪些结果值得一页、主张句怎么写、证据怎么绑、时长怎么分。给出章节文本与图表清单的任务最能检验忠实度与取舍判断。

## 好作品
好作品：大纲JSON逐页给出结论式标题、证据定位、来源章节与分钟数；HTML幻灯文本可直接打开放映且逐页可编辑；附删减清单说明删了什么为什么。脚本outline_builder.py做章节映射、时长分配与无证据页检查，使取舍可复核而非凭感觉。

## 好效果
好效果（真实迭代数据）：平台终分首轮 65.33 → 第二轮 72.67（已交 2 次），涨分来自把「只交大纲+HTML」纠正为真实生成可编辑 PPTX 并继承给定模板母版、附渲染预览与页级证据映射。本轮针对剩余短板继续补强（见下），目标 ≥75，未提交前不宣称新分数。汇报者拿到即可按时长讲完不超时，听众每页只记一个主张且能追溯到原图原表；评审追问时能定位原文。相比让模型自由发挥生成幻灯，本包用一页一主张、证据绑定、时长预算三道硬约束减少空话页与超时。

### 本轮迭代记录（首轮 65.33 后）

- 错位纠正：首轮包明文「不生成二进制 PPTX、只交大纲+HTML」，与题面「可编辑演示文件、给定模板母版/版式、起始 deck、固定听众/时长/页数、PDF/PNG 渲染预览」实质错位。本轮改为真实生成 PPTX 为主交付，大纲与 HTML 降为中间产物与兜底。
- 新增 scripts/build_deck.py（标准库 OpenXML）：由 pages.json 生成含演讲者备注的 presentation.pptx、slides.html、evidence_map.md/csv、deck_manifest.json；--template 时保留模板 theme/slideMaster/slideLayout 只换幻灯片内容；--render 时用 LibreOffice 渲染 PDF 并出 preview/page-*.png，无 soffice 如实记 render_status=unavailable。生成后自验证：zip 完整性、幻灯片数、备注数、每页标题文本抽取。
- outline_builder.py 扩展：固定页数核对、主线必需部分缺失警告、正文引用清单外图号检测、evidence_coverage。
- SKILL.md 新增平台执行协议（定位材料含模板盘点、骨架先落盘、页级表+证据锚定、两段确切脚本命令、必交文件逐项验证含 PPTX 页数与预览页数、output_contract 自检）；rules.md 新增交付形态/模板适配硬规则、版面阈值、异常处置表、停止规则。
- 验证（真实运行）：`python3 scripts/build_deck.py --self-test` 通过——3 页 PPTX 生成、LibreOffice 渲染 ok、预览 PNG 3 页、模板模式继承母版且换页后仍 3 页；outline_builder 自检通过。未编造平台分数。

### 本轮迭代记录（72.67 后，第三轮补强）

- 证据锚定粒度：pages.json 每页新增 quote_or_value（原文数值片段逐字）；build_deck.py 新增 validate_pages 硬校验并写入 manifest.warnings——标题>30字、要点>6条/单条>40字、缺证据/缺定位/缺备注、备注复述要点、分钟合计偏差>10%、主页面数与固定页数不符（备份页另计）、页面数值未在 quote_or_value 中出现（unverified_numbers）、figure_ref 与 evidence 不一致；evidence_map 增 quote_or_value/figure_ref/backup/verification_status 列，manifest 增 strict_evidence_coverage、partial 页清单、主/备份页数、总分钟。
- outline_builder.py 增 figure_inventory（图号→章节→页）、numeric_inventory（逐节数值 token）、空章节/结果节无数值/图号重复警告，pages 带 numeric_tokens 供主张改写时逐值核对。
- SKILL.md 新增六张强制交付表（页级/图表数据回溯/数值核对/六要素覆盖/增益对照/版本渲染）、复核入口与与基础方案边界；rules.md 新增三级锚定粒度、图表分类纪律（示意图不报数值、他人结果标注）、主张—证据一致性、溢出与大表处置、增益记录口径。
- 验证（真实运行）：outline_builder 与 build_deck 的 --self-test 均通过（build_deck 渲染 ok、预览 3 页，新增校验断言覆盖坏输入检出与数值回溯通过）。未改 frontmatter 与 GITHUB_URL.txt，包内仍只含文本文件。

### 本轮迭代记录（第三轮 68.33 后，精简与确定性）

第三轮终分 68.33（最佳 72.67，已用 3/5）。判断：上一轮补强把 SKILL.md 堆到约 11KB，协议/步骤/质量门三处重复同一要求，指令越密执行越易漏项、轮次波动越大。本轮做减法：SKILL.md 合并重复段落（协议即步骤、质量门并入输出契约），保留已验证有效的六张强制交付表、两段脚本命令与全部必交文件要求，压缩约四分之一，不新增流程。脚本侧把一致性从「靠 Agent 自查」改为硬校验：build_deck 验证 PPTX 每页要点/证据页脚/备注文本确实抽取得到，manifest 新增 output_consistency（HTML 页数与标题、evidence_map 行与 pages.json 逐页对账），validate_pages 新增通用标题、页面图号未锚定、引用源论文清单外图号三类警告，并新增 `--check-result` 收尾门校验 result.json 字段齐全且页数/覆盖率/渲染状态/artifacts 与实际产物一致，不一致非零退出。未改 frontmatter 与 GITHUB_URL.txt，包内仍只含文本文件；本轮分数待平台复测，不预估。
- 本轮验证：统一收尾运行 shared/validate.py --run-scripts，57 包 0 错误 0 警告，本包脚本自测通过。
