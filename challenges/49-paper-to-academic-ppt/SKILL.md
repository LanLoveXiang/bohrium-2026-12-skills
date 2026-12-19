---
name: paper-to-academic-ppt
description: 把一篇论文转成学术汇报幻灯大纲时使用：按章节映射页序、每页一句主张加证据定位、按汇报时长分配并检查超时与无证据页，产出可编辑大纲JSON与HTML幻灯文本。
---

# 论文转学术 PPT（交付真实可编辑 PPTX + 预览，不是只交大纲）

## 平台执行协议（先于一切业务步骤，逐步执行不得跳步）

1. **定位材料**：先 `ls -R /input`，再读 `/input/case.json` 与 `/input/task.md`（若存在），登记 case_id、output_contract 全部字段、论文材料、**给定模板/起始 deck 文件**、固定听众/时长/页数上限。模板与起始 deck 以实际文件为准（`unzip -l <模板>` 看母版/版式/主题部件），不假设版式。
2. **骨架先落盘**：`mkdir -p /app/output /app/work`，立即写 `/app/output/result.json` 骨架（case_id 原样回填、output_contract 字段全占位、status=partial），增量覆写，先保底再完善。
3. **结构化交付表 + 证据锚定**：先产页级大纲表（页/结论式标题/要点/证据图号表号/原文定位/分钟/备注），每页主张锚定论文证据（图/表编号或章节段落+原文数值片段）；无证据页必须补证、合并或删除并记 deletion_log，不得带无证据主张进 PPTX。
4. **脚本实际运行（两段，确切命令）**：
   - 大纲检查（结构化章节后、改写主张前）：`python3 /skills/weekly-skill/scripts/outline_builder.py /app/work/outline_input.json -o /app/work/outline_check.json`
   - 生成演示（页级大纲定稿后）：`python3 /skills/weekly-skill/scripts/build_deck.py /app/work/pages.json --outdir /app/output --render`；有给定模板/起始 deck 时加 `--template /input/<模板文件名>`（保留其母版/版式/主题/页脚，只换幻灯片内容，标题正文入版式框）。
   两脚本的 stdout/manifest（slide_count、verification、render_status、evidence_coverage、warnings）纳入 result.json 的 evidence 与 log。脚本失败：记录命令与报错原文，降级为手工页级表+HTML 并在 uncertainties 声明 PPTX 未生成原因；**禁止只写大纲说明冒充演示交付，禁止声称生成了未实际生成的文件**。
5. **必交文件逐项验证**：`presentation.pptx`（存在、非空、幻灯片数=目标页数、每页标题文本可抽取核对）、`slides.html`、`evidence_map.md`+`evidence_map.csv`、`deck_manifest.json`、渲染预览 `presentation.pdf` 与 `preview/page-*.png`（页数与幻灯片数一致）、`result.json`。逐项 `ls -la` 核对，缺失当场补产；渲染不可用（无 soffice）时如实记 render_status=unavailable 并以 HTML 为预览兜底，不假装已渲染。
6. **结束前自检**：对照 output_contract 全部字段逐项核对；每页内容与论文证据对应复核（数值/单位/图号逐一比对）；最后 `ls -la /app/output` 确认并写入 log。

## 触发 / 不触发边界

触发：给一篇论文/研究材料+汇报约束（听众、时长、页数、模板），要求转成可讲、可核验、可编辑的学术 PPT。
不触发：从零写论文/综述；只做视觉美化或只套模板不处理论文主线（相邻课题）；只翻译论文；无材料却要求编造汇报——先索取材料。注意：本包交付物是**真实 PPTX 文件**（平台运行期产物可为二进制），提交包内只放文本脚本与说明，两者不冲突。

## 输入盘点

- 论文：全文/PDF/章节文本，登记文件名、章节标题、图/表编号与标题清单（缺失标注，不虚构图号）。
- 约束：听众、目的、总时长、**固定页数**（有则恰好等于该页数，备份页另计并标注）、模板/起始 deck 路径与版式清单。
- 缺失处理：无时长按每页 1.5 分钟反推并写 uncertainties；无结果章节大纲只到方法并显式声明；图表无法提取只引图号标题不描述未见趋势。

## 执行步骤

1. 盘点并结构化 `outline_input.json`（sections[]含 heading/text/figures，talk_minutes、audience、slide_count_target），运行 outline_builder 检查：页数与固定要求、主线必需部分（方法/结果/结论）、正文引用了清单外图号、无图表结果页、时长偏差。
2. 提主线而非按段落搬运：问题→缺口→方法→关键证据链→结论+局限；一页一主张，标题是含方向/数值的结论句（『结果』『研究背景』不合格），主张强度不超原文（提示≠证明，细胞系≠临床）。
3. 写 `pages.json`：每页 title_claim/bullets（短语、单页 ≤6 条）/evidence（图/表/段落）/source_locator/notes（讲解过渡、强调点、预判问题，不复述页面）/minutes。数值、单位、样本量、限定词与原文逐一比对；示意图不作实验数据，他人结果不作本文结果。
4. 运行 build_deck（命令见协议第 4 步）生成 PPTX+HTML+证据映射+PDF/PNG 预览；有模板必须走 --template 继承母版版式。
5. 看预览逐页检查：标题/要点溢出、页脚证据行、页数、备注存在；溢出则缩要点或拆页后重跑生成（不手工改 PPTX 二进制），重跑记录进 log。
6. 删减清单 deletion_log.md：删了什么、为什么（负结果与局限不得为美化而删）。

## 判断规则要点（详见 references/rules.md）

时长：结果讨论 40%–55%、背景 ≤20%、方法 15%–25%、结论展望约 10%，总偏差 ≤10%；单页 >3 分钟拆页、<0.4 分钟合并。证据优先序：原图原表编号＞原文数值段落＞方法参数出处，只写『见原文』不算绑定。模板约束：版式框、字号层级、配色、页脚不覆盖；长标题先缩主张句再考虑字号，禁止自动缩到不可读。

## 质量门

- [ ] presentation.pptx 存在非空、页数=固定页数（或目标页数）、标题逐页可抽取
- [ ] 每页主张有证据定位，无证据页=0 或已声明删除/合并
- [ ] 预览 PDF/PNG 页数=幻灯片数，或 render_status 如实记录不可用原因
- [ ] 数值/单位/图号与原文逐一一致，局限至少一页或结论页含限定
- [ ] 备注与页面不重复；删减清单完整；result.json 含脚本与渲染证据
- [ ] manifest.warnings 逐项处置（标题>30字/要点>6条或>40字/缺证据/缺定位/缺备注/数值未回溯/时长偏差>10%/页数不符），未清零项进 uncertainties
- [ ] 六张强制表齐全；strict_evidence_coverage（证据+定位+原文片段三全）已报告，partial 页逐页说明

## 异常与不确定性

PDF 加密/图表为图片/公式为图片：只引编号与可读文本，标 uncertainties，不臆测图中数据。模板版式框不足：用最接近版式并在 manifest/log 声明，未用版式与原因列明。字体缺失：记录所用字体与回退，不宣称换机不崩。页数超限：先合背景/方法细节进备注与备份页，不砍结果证据页与局限页。原文数值矛盾：保留两处原值标冲突，不自行选一。

## 输出契约

`/app/output`：`presentation.pptx`（可编辑演示，含演讲者备注）、`presentation.pdf`+`preview/page-*.png`（渲染预览）、`slides.html`（可编辑 HTML 兜底）、`evidence_map.md/csv`（页级证据映射）、`deck_manifest.json`（页数/验证/渲染状态/模板继承记录）、`deletion_log.md`、`result.json`。
result.json：case_id、result{page_count,slide_count_target,total_minutes,evidence_coverage,template_used,render_status}、evidence[]（每页 claim/source/locator/quote_or_value + 脚本 manifest 摘要）、status、uncertainties[]、artifacts[]、log[]（两段脚本命令与退出码、规则版本）。output_contract 另有字段逐项补齐。

## 强制交付表（逐表交付，缺表在 uncertainties 说明；字段不得合并省略）

1. **页级交付表**：`页 | 类型(封面/背景/方法/结果/讨论/结论/备份) | 结论式标题 | 要点数 | evidence(图/表/段落) | source_locator(章节+段落或页码) | quote_or_value(原文数值片段逐字) | figure_ref | minutes | 备注要点(过渡/强调/预判问题) | 核验状态(anchored/partial)`。pages.json 每页必须含 quote_or_value；build_deck 的 evidence_map 与 manifest.warnings 以此对账，`unverified_numbers`（页面数值不在 quote_or_value 中）逐项清零或降主张强度后重跑。
2. **图表数据回溯表**：`图/表编号 | 原图题 | 类型(实验数据/示意图/流程图/他人结果转引) | 横纵轴与单位 | 分组与 n | 统计方法 | 页面引用页 | 图注限定词`。示意图/流程图只讲结构不报数值；他人结果标注出处不作本文结果；大表只截关键行并注明截取范围，完整表进备份页。
3. **数值核对表**：`页面数值 | 原文数值 | 单位 | 样本量 | 限定词(提示/显著/趋势) | 定位 | 一致?`。标题与要点出现的每个数值一行；四舍五入须注明原值与舍入位；p 值不写成效应量，百分比注明分母。
4. **六要素覆盖表**：主线/页结构/图表引用/讲解备注/模板约束/导出渲染逐项 `覆盖方式 | 证据文件 | 缺口`，任一缺口写处置，不以「已生成 PPTX」代替六项核对。
5. **增益对照记录表**（同论文/同模板/同页数上限下与基础方案对照，平台提供对照时填实测、无对照时只填本包侧指标并声明）：`指标(无证据页数/数值不一致数/溢出页数/人工需改页数/端到端步骤数) | 本包 | 基础方案(有据才填)`，禁止编造对照数值。
6. **版本与渲染记录表**：`模板文件与版式 | 字体(标题/正文/回退) | 渲染工具与状态 | PDF/PNG 页数 | 修改轮次与每轮改动`，与 deck_manifest.json 对账。

**复核入口**：评审任选一页 → evidence_map 该行 → quote_or_value 回原文定位 → 数值核对表逐值比对 → preview/page-N.png 看溢出 → notes 看讲解与预判问题；任一环断裂即该页 partial 并在 result 声明。脚本复跑命令与规则版本写入 log，同一 pages.json 重跑应得相同页数与 warnings。

**与基础方案的边界**：通用 PPT 生成工具解决「排版成页」，手工排版解决「版式精修」；本包解决两者都不保证的三件事——主线与论文贡献一致（非段落搬运）、每页数值可回溯到原文片段、模板母版继承下仍可编辑可渲染。不做论文精读结论生成、科研绘图美化与学术润色（相邻课题），输入缺失时不以生成内容冒充论文事实。

## 禁止事项

不编造结果、数值、图号、引用；不把相关改因果；不删负结果与局限；不只交大纲/HTML 冒充 PPTX 交付；不覆盖模板母版页脚配色；不放假链接；渲染未成功不宣称已预览。
