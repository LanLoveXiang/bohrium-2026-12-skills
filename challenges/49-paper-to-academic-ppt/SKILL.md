---
name: paper-to-academic-ppt
description: 把一篇论文转成学术汇报幻灯大纲时使用：按章节映射页序、每页一句主张加证据定位、按汇报时长分配并检查超时与无证据页，产出可编辑大纲JSON与HTML幻灯文本。
---

# 论文转学术 PPT（交付真实可编辑 PPTX + 预览，不是只交大纲）

## 执行协议（逐步执行，不得跳步）

1. **盘点**：`ls -R /input`，读 `/input/case.json`、`/input/task.md`（若存在），登记 case_id、output_contract 全部字段、论文、模板/起始 deck、听众/时长/固定页数。模板以实际文件为准（`unzip -l` 看母版/版式），登记章节与图/表编号清单，缺失标注不虚构。
2. **骨架先落盘**：`mkdir -p /app/output /app/work`，立即写 `/app/output/result.json` 骨架（case_id 原样、contract 字段全占位、status=partial），增量覆写，先保底再完善。
3. **大纲检查**：结构化 `/app/work/outline_input.json`（sections[] 含 heading/text/figures，talk_minutes、audience、slide_count_target），运行 `python3 /skills/weekly-skill/scripts/outline_builder.py /app/work/outline_input.json -o /app/work/outline_check.json`。处理其警告：页数不符、主线缺方法/结果/结论、正文引用清单外图号、无图表结果页、时长偏差。
4. **提主线写 pages.json**（顶层带 known_figures 源论文图表清单，供脚本核图号）：问题→缺口→方法→关键证据链→结论+局限，不按段落搬运。一页一主张，标题是含方向/数值的结论句（『结果』『研究背景』不合格），强度不超原文（提示≠证明，细胞系≠临床）。每页含 title_claim、bullets（短语 ≤6 条、每条 ≤40 字）、evidence、figure_ref、source_locator、quote_or_value（原文数值片段逐字）、notes（过渡/强调/预判问题，不复述页面）、minutes、backup（备份页标 true）。数值/单位/样本量/限定词与原文逐一比对；示意图不作实验数据，他人结果不作本文结果；无证据页补证、合并或删除并记 deletion_log，不得带无证据主张进 PPTX。
5. **生成演示**：`python3 /skills/weekly-skill/scripts/build_deck.py /app/work/pages.json --outdir /app/output --render`；有模板/起始 deck 加 `--template /input/<模板文件名>`（保留母版/版式/主题/页脚，只换内容）。stdout/manifest（slide_count、verification、output_consistency、render_status、evidence_coverage、warnings）纳入 result evidence 与 log。脚本失败：记录命令与报错，降级页级表+HTML 并在 uncertainties 声明 PPTX 未生成原因；禁止只写大纲/HTML 冒充演示或声称生成了未生成的文件。
6. **看预览修正**：逐页查标题/要点溢出、证据页脚、页数、备注；溢出先缩要点/主张句或拆页后重跑生成，不手工改 PPTX 二进制；重跑记录进 log。无 soffice 时如实记 render_status=unavailable、HTML 为预览兜底，不假装已渲染。
7. **收尾硬校验**：result.json 定稿后运行 `python3 /skills/weekly-skill/scripts/build_deck.py /app/work/pages.json --outdir /app/output --check-result /app/output/result.json`，非零退出即按其 errors 逐项修正后重跑，直至通过；再 `ls -la /app/output` 对照 contract 与必交清单逐项核对。

## 触发边界与缺失处理

触发：给论文/材料+汇报约束，要求可讲、可核验、可编辑的学术 PPT。不触发：从零写论文、只美化/套模板、只翻译、无材料要求编造（先索取材料）。
缺失：无时长按每页 1.5 分钟反推并写 uncertainties；无结果章节大纲只到方法并声明；图表无法提取只引图号标题不描述未见趋势；固定页数有则主页面恰好等于该数，备份页另计。

## 判断规则（详见 references/rules.md）

时长：结果讨论 40%–55%、背景 ≤20%、方法 15%–25%、结论展望约 10%，总偏差 ≤10%；单页 >3 分钟拆页、<0.4 分钟合并。证据优先序：原图原表编号＞原文数值段落＞方法参数出处，只写『见原文』不算绑定。模板版式框/字号层级/配色/页脚不覆盖；长标题先缩主张句，禁止自动缩到不可读。结论页主张须能在前面结果页找到对应证据页；负结果与局限不得为美化而删。

## 强制交付表（逐表交付，缺表在 uncertainties 说明；字段不得合并省略）

1. **页级交付表**：`页 | 类型(封面/背景/方法/结果/讨论/结论/备份) | 结论式标题 | 要点数 | evidence | source_locator | quote_or_value | figure_ref | minutes | 备注要点 | 核验状态(anchored/partial)`。build_deck 的 warnings 逐项处置：标题>30字/要点超限/缺证据/缺定位/缺备注/备注复述/数值未回溯(unverified_numbers)/图号引用未锚定或不在已知清单/通用标题/时长偏差/页数不符；未清零项进 uncertainties。strict_evidence_coverage（证据+定位+原文片段三全）必须报告，partial 页逐页说明。
2. **图表数据回溯表**：`图/表编号 | 原图题 | 类型(实验数据/示意图/流程图/他人结果转引) | 横纵轴与单位 | 分组与 n | 统计方法 | 页面引用页 | 图注限定词`。示意图只讲结构不报数值；他人结果标出处；大表只截关键行注明范围，完整表进备份页。
3. **数值核对表**：`页面数值 | 原文数值 | 单位 | 样本量 | 限定词 | 定位 | 一致?`，标题与要点每个数值一行；四舍五入注明原值与舍入位；p 值不写成效应量，百分比注明分母。
4. **六要素覆盖表**：主线/页结构/图表引用/讲解备注/模板约束/导出渲染逐项 `覆盖方式 | 证据文件 | 缺口`，缺口写处置。
5. **增益对照记录表**：`指标(无证据页数/数值不一致数/溢出页数/人工需改页数/端到端步骤数) | 本包 | 基础方案(平台提供对照才填)`，禁止编造对照数值。
6. **版本与渲染记录表**：`模板文件与版式 | 字体(标题/正文/回退) | 渲染工具与状态 | PDF/PNG 页数 | 修改轮次与改动`，与 deck_manifest.json 对账。

**复核入口**：任选一页 → evidence_map 该行 → quote_or_value 回原文 → 数值核对表逐值比对 → preview 看溢出 → notes 看讲解；任一环断裂即该页 partial 并在 result 声明。复跑命令与规则版本写入 log，同一 pages.json 重跑应得相同页数与 warnings。
**边界**：通用工具解决排版、手工排版解决精修；本包保证主线与论文贡献一致、数值可回溯原文片段、模板继承下可编辑可渲染。不做精读结论生成、绘图美化与润色。

## 异常与不确定性

PDF 加密/图表或公式为图片：只引编号与可读文本，标 uncertainties，不臆测图中数据。模板版式不足：用最接近版式并在 manifest/log 声明。字体缺失：记录字体与回退，不宣称换机不崩。页数超限：先合背景/方法细节进备注与备份页，不砍结果证据页与局限页。原文数值矛盾：两处原值并列标冲突，主张降强度。

## 输出契约与质量门

`/app/output` 必交：`presentation.pptx`（可编辑、含备注）、`presentation.pdf`+`preview/page-*.png`（渲染预览，页数=幻灯片数或如实记不可用）、`slides.html`、`evidence_map.md/csv`、`deck_manifest.json`、`deletion_log.md`、`result.json`，逐项存在非空核对。
result.json：case_id、result{page_count,slide_count_target,total_minutes,evidence_coverage,template_used,render_status}、evidence[]（每页 claim/source/locator/quote_or_value+脚本 manifest 摘要）、status、uncertainties[]、artifacts[]（与实际文件一致）、log[]（脚本命令与退出码、规则版本）；output_contract 另有字段逐项补齐。--check-result 校验 result 与 manifest/PPTX/HTML/evidence_map 的页数、标题、图号、覆盖率、渲染状态一致，不一致不得宣称 completed。

## 禁止事项

不编造结果、数值、图号、引用；不把相关改因果；不删负结果与局限；不只交大纲/HTML 冒充 PPTX；不覆盖模板母版页脚配色；不放假链接；渲染未成功不宣称已预览。

## 输入盘点 / 执行步骤 / 质量门 / 不确定性（索引）

- 输入盘点：按平台执行协议第 1 步逐项盘点并记录，缺失项写入 uncertainties。
- 执行步骤：按平台执行协议逐步执行，脚本实跑输出纳入 evidence。
- 质量门：结束前按协议自检清单逐项核对，不通过必须修复或显式声明。
- 不确定性：异常与不确定性如实写入 result.json 的 uncertainties 与 status，不编造。
