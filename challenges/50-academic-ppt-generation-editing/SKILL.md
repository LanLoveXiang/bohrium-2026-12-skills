---
name: academic-ppt-generation-editing
description: 生成或编辑学术幻灯时使用：把逐页标题、要点、备注渲染成可编辑HTML幻灯文本（主题样式、页码、演讲者备注），并做内容密度检查拦截字数超限页。
---

# 学术 PPT 生成与编辑

把固定论文/研究材料组织成**可打开、可编辑、可播放**的学术演示稿：真实 PPTX（母版/版式/主题）+ 渲染预览（PDF/PNG）+ 页级证据映射 + 演讲备注 + 版本/编辑记录。HTML 只是预览兜底，**不是**交付本体；不得以"平台只收文本"为由拒绝生成 PPTX——提交包只收文本，但运行时产物（/app/output）可以且必须含二进制演示文件。

## 平台执行协议（每个案例强制，按序执行）

1. **盘点**：`ls -R /input`，读 `/input/case.json` 与 task.md 全文；逐个打开材料（论文 PDF/文本、模板 PPTX、起始 deck、数据表、图片），记录文件名、页数/条目数、受众、时长、目标页数、模板与编辑指令。材料以实际文件为准，不按标签猜内容。
2. **骨架先落盘**：`mkdir -p /app/work /app/output`，立即写 `/app/output/result.json` 骨架：`case_id`（原样回填）+ case.json 中 `output_contract` 的**全部字段**（逐字照抄字段名，缺失值先填 null/空）+ `status:"partial"` + `uncertainties:[]`。之后每完成一步就回填更新，宁可交诚实的部分结果也不交空。
3. **强制结构化交付表**：先在 /app/work 写页级规划表（页码｜叙事角色｜主张标题｜要点｜图表引用｜证据定位（章节/图/表/页码+原文片段）｜备注要点｜分钟），每条判断必须有证据锚定：原文片段、位置或数据来源；无锚定的数字/结论不许上页。页数、受众、时长以题面/案例固定值为准。
4. **脚本实跑**：把规划表转成 pages.json，实跑（见下「生成命令」），把脚本 stdout 的 manifest（verification/density/render）纳入 result.json 的 evidence/log；脚本报错先修输入再重跑，不绕过。
5. **必交文件逐项验证、缺失补产**：对照下「输出契约」逐项 `ls -la /app/output` 核对；缺 PPTX 就生成、缺预览就渲染、缺证据映射就补；渲染失败如实记录 render_status，不假装已渲染。
6. **output_contract 自检**：逐字段核对 result.json 与 case.json 的 output_contract 一致（字段齐全、类型合理、case_id 一致），status 据实填 completed/partial/blocked。
7. **收尾确认**：`ls -la /app/output` 确认全部产物在位，result.json 的 artifacts 与实际文件一一对应。失败如实记录、不编造：缺图、缺数据、模板槽位不足、字体缺失都写进 uncertainties 并说明处置。

## 触发 / 不触发边界

触发：给论文/研究材料要求生成学术汇报 PPT；给模板要求按母版成稿；给已有起始 deck 要求按指令编辑/适配（压缩、换受众、换语言、增删页、插图表）；要求检查导出渲染（溢出、裁切、字体替换）。
不触发：纯论文精读/文献综述（无演示产物）；科研绘图算法本身；PPT 软件开发。只要演示产物，哪怕只改一页，也走本 Skill 的编辑模式。

## 输入盘点（三种任务形态，先判定再动手）

- **生成**：论文/材料 + 受众 + 时长 + 目标页数（+可选模板）。提取研究问题→方法→结果→限制主线。
- **按模板生成**：另有 master/layout 模板 PPTX。必须继承其母版、版式、配色、页脚、字号层级，只填槽位，不覆盖模板风格。
- **编辑/适配**：另有起始 deck + 修改指令逐条登记。未点名页面与母版默认**原样保留**（脚本编辑模式保证未改页字节级不变）；改一页不得改坏母版和其余页。
- 图表：能取数的重绘并标注数据来源；只能引用原图的插入原图并写图号/图注；位图无法取数时引用原图或占位说明，**不绘制假数据曲线**。
- 缺失处理：无模板用脚本内置 16:9 学术母版并声明；缺图/缺数据标注待补，不编造。

## 执行步骤

1. 按平台执行协议盘点并落骨架；判定任务形态（生成/模板/编辑）。
2. 读材料提取主线：研究问题、方法、关键结果（数字逐字核对原文，不按印象取整）、限制；每个候选上页数字记录原文片段与位置。
3. 页级规划表：每页一个主张（标题即结论句）、叙事角色（背景/问题/方法/结果/讨论/结论等）、图表引用与讲解顺序、分钟分配合计≈总时长、页数=目标页数。
4. 写 pages.json（字段：paper_title/audience/talk_minutes/slide_count_target/pages[{title_claim,bullets,evidence,source_locator,notes,minutes,role}]；也接受 slides[{title,bullets,notes,figure_caption,source_locator}]）。
5. 实跑生成/编辑脚本（命令见下），带 `--render` 产出 PDF+PNG 预览。
6. 查 manifest：verification（zip_ok/页数/标题在位）、density（超密/缺备注/缺证据页逐页处置：拆页、移备注或说明保留理由）、render（ok/failed/unavailable 如实记录）。打开预览 PNG 逐页看溢出、裁切、字体替换；有问题改 pages.json 重跑。
7. 编辑任务另查 edit_log.md 与 verification.unedited_slides_byte_identical；逐页 diff 写进 result.json 的 log/evidence。
8. 回填 result.json 全部字段，`ls -la /app/output` 收尾。

## 生成 / 编辑命令（确切命令，实跑并留痕）

```bash
# 生成（无模板 / 有模板继承母版版式）+ 渲染预览
python3 /skills/weekly-skill/scripts/build_deck.py /app/work/pages.json --outdir /app/output --render
python3 /skills/weekly-skill/scripts/build_deck.py /app/work/pages.json --outdir /app/output --template /input/<模板>.pptx --render
# 编辑已有起始 deck：只改点名页标题/要点/备注，其余页与母版字节级保留，产出 edit_log.md
python3 /skills/weekly-skill/scripts/build_deck.py --edit /input/<起始deck>.pptx --edits /app/work/edits.json --outdir /app/output --render
# 密度复查（HTML 路径的独立检查，可选）
python3 /skills/weekly-skill/scripts/html_slides.py --check /app/work/slides_input.json
```

脚本为纯标准库（zip+xml 写 OpenXML，不依赖 python-pptx）；--render 在有 soffice 时用 LibreOffice 渲染 PDF 并 pdftoppm 出逐页 PNG，无 soffice 时 manifest 如实记 render_status=unavailable，slides.html 作预览兜底。edits.json 格式：`{"edits":[{"page":2,"title":"…","bullets":["…"],"notes":"…","reason":"…"}]}`，只写要改的字段。

## 判断规则要点

- 一页一主张，标题结论句≤30 字；正文页要点≤6 条、单条≤45 字、可见字数≤220（图表页≤120），超限拆页或移入备注，不缩小字号硬塞。
- 数字纪律：页面数字、单位、样本量、误差与原文逐字一致；图注含图号与来源；引用编号与原文一致。不确定就标 uncertainties，不取整、不补造。
- 备注与页面分工：页面给听众结论+证据，备注给讲者讲稿、过渡、预判问答，不复述页面；每页必须有备注。
- 模板约束：继承母版/版式/配色/页脚；槽位不足时拆页或降级为证据页脚注并记录，不覆盖母版。
- 编辑保留规则：只改指令点名页与为密度必须动的页；统一风格类指令可全局执行但须在 edit_log 写明范围；发现原稿数值疑似错误只标注不擅改。版本记录：每轮改了什么、为什么、如何回退（保留上一版 pages.json/edits.json 与 manifest）。
- 详见 references/rules.md（版式、异常处置表、复核入口），执行时逐条对照。

## 质量门（提交前逐项核对，不通过必须修复或显式声明）

- presentation.pptx 可解包、页数与规划表一致，每页标题/要点/备注齐全，证据页脚可回溯原文定位
- 渲染预览已产出（PDF+逐页PNG）或 render_status 如实记录 unavailable，不冒充已预览
- evidence_map 覆盖每一页，density_report 无超密页未处置；编辑模式未点名页与母版字节级保留、edit_log 完整
- result.json 含 case_id 与 output_contract 全部字段且 JSON 可解析，status/uncertainties 如实

## 输出契约（/app/output，逐项必交）

- `presentation.pptx`：可编辑演示文件（页级结构/主张/图表引用/备注/模板结果），能打开、播放、编辑。
- `presentation.pdf` + `preview/page-*.png`：真实渲染预览（渲染不可用时在 result.json 如实声明并以 slides.html 兜底）。
- `slides.html`：离线可打开的预览兜底（含备注）。
- `evidence_map.md` + `evidence_map.csv`：页级证据映射，每页主张↔论文图/表/章节/数据定位。
- `density_report.json`、`deck_manifest.json`：密度与验证/渲染记录（源文件、导出件、字体/模板、版本信息）。
- `edit_log.md`：编辑任务必交（逐处改前/改后/理由）；生成任务可省略并说明。
- `result.json`：case_id + output_contract 全部字段 + status/uncertainties/evidence/artifacts/log；evidence 每条含 claim/source/locator/quote_or_value，脚本 manifest 摘要纳入 evidence。

## 异常与不确定性（处置表见 rules.md）

缺图/位图无法取数→引用原图或占位+标注；模板槽位不足→拆页/降级并记录；字体缺失→预览核对替换情况并声明；页数超限→按叙事角色合并次要页并记录取舍；导出/渲染失败→保留 PPTX+HTML 并如实记录失败原因。材料缺失、无法判断、运行失败分别说明，不混为一谈。

## 禁止事项

- 不编造要点、数值、图表数据、引用来填满页面；不放假链接。
- 不静默删除/改动未点名页面；删改必须进 edit_log 并给理由。
- 不声称已生成/已渲染而实际没有；manifest 与 result.json 只写真实跑出的结果。
- 不覆盖模板母版风格；不把整段论文文字塞进文本框。
