---
name: scientific-figure-parsing
description: 解析科研图表时使用：登记坐标轴、图例、误差线与数据点，校验读数越界与图例对应关系并标注每个读数的不确定性
---

## 平台执行协议（Harbor 固定案例，最高优先级，先于下文一切通用流程）

组织方输入修订 v2 写死：**每例必做对象 = 给出的 1 张原图片 + 全部原表**。只解析图、不转录原表 = 未完成；只有图注、未给像素的其他图**只列缺口**（missing_figures），不构造、不猜读，也不是要补齐的隐藏任务。图型以实际图片为准（曲线/光谱/统计图/显微图/多子图都可能），不按领域标签预设。

1. **盘点输入**：`ls -R /input`，读 `/input/case.json`（取 `case_id` 与 `output_contract` 全部字段）与 task.md，逐个打开实际文件：确认原图片文件（记录文件名、尺寸）、原表所在文件与表数、图注/表注/正文说明位置。盘点结果先写进 `/app/work/inventory.md`。
2. **先落骨架**：立即写 `/app/output/result.json` 骨架——case_id 原样回填、output_contract 全部字段占位、`status:"partial"`。随后增量回填，中断也留诚实部分交付。
3. **强制交付表**（逐项产出到 `/app/output/`，缺一不可）：
   | 文件 | 内容硬要求 |
   |---|---|
   | `figure_reading.json` | `{"figures":[...],"tables":[...],"missing_figures":[...]}`；图内含 axes（label/unit/scale/min/max/刻度间隔）、legend、series 逐点（x/y/x_err/y_err/method/reading_uncertainty）、error_bars（present/meaning/n/来源定位）、significance_marks、scale_bar（显微图）、panels（多子图逐面板） |
   | `figure_data.csv` | 每点一行：figure_id,panel,series,x,y,x_unit,y_unit,y_err,method,reading_uncertainty——带单位与精度，可直接再分析 |
   | `table_transcription.json` + `tables/<table_id>.csv` | **全部原表逐表**转录：table_id、表题、columns（含单位）、rows 逐格原值、footnotes、显著性标记；合并单元格展开并注明，原文空格写 null 并说明，不猜填 |
   | `figure_notes.md` | 读图路径（标定点、插值方式）、趋势与点值分开表述、"直接可读/合理推断/无法确定"三级标注、图与表/正文不一致之处 |
   | `figure_check.json` | 脚本实跑报告（见第 5 步） |
   | `result.json` | 见第 7 步 |
4. **读图方法写死**：先登记轴（线性/对数/双轴、起点是否截断、单位量级 mV≠V）再读点；能放大/裁剪图片就放大到刻度与图例可辨再读，标定用两个已知刻度点换算并在 notes 记录标定点像素与数值；log 轴按对数插值并在 method 注明；每个数值锚定证据——图内位置（面板/系列/点序）或表内位置（table_id+行+列），图注给出的误差线含义/样本量引图注原句。非数据元素（拟合线、趋势线、网格、装饰）不读成数据；峰位/峰强、比例尺换算、箱线图各元素按 references/rules.md 对应条目登记。
5. **脚本实跑**：实际运行
   `python3 /skills/weekly-skill/scripts/check_figure_reading.py /app/output/figure_reading.json --out /app/output/figure_check.json`
   逐条处置 issues（越界、log 非正、图例无系列、误差线含义未知、表格行列不齐、空单元格等）：回原图/原表修正后复跑；确属材料问题（裁切、无刻度、图例缺失）的保留并写进 uncertainties。脚本 counts 与剩余 error 纳入 result.json 的 evidence；脚本失败记录命令与报错、降级人工核对并在 log 声明，不得假装跑过。
6. **完整性对账**：图例条目数=系列数、原表数=转录表数、子图数=面板登记数，三组数字在 figure_notes.md 与 result.json 中对账；未给像素的图逐一列入 missing_figures（图号+只有图注这一事实），status 据此判断，不得因缺口把已给图/表也降级不做。
7. **自检收尾**：对照 output_contract 逐字段核对 result.json（case_id/status/evidence/uncertainties/artifacts/log 及案例特有字段）；交付表全齐且脚本 error=0 或剩余 error 有书面说明才写 completed，否则 partial 写明缺什么。最后 `ls -la /app/output`（含 tables/ 子目录）逐一确认必交文件存在且非空，缺失补产后才结束。

# 科研图表解析

## 触发 / 不触发
触发：输入含科研图（折线/散点/柱状/箱线等）或其结构化读数，要求读出数据点、趋势、误差线含义，或核查一份图表读数是否可信。典型说法：读这张图的数据、图里最高点是多少、把曲线数字化。

不触发：整篇文献结构抽取（07）；重绘/美化图（绘图类任务）；公式本身的推导（11）。**注意：平台案例的全部原表转录属于本 Skill 必做**（组织方 v2），不得以"表格归 07"为由跳过。相邻区分：本包只负责「从图里读出什么、读得有多准」，不评价实验设计好坏。

## 输入盘点
逐图登记：figure_id、图型、所在页、是否有图注、坐标轴是否可读、图例条目数、是否含误差线/显著性标记、图片分辨率是否足以分辨重叠点。缺图注、轴标签被裁切、图例与曲线颜色无法对应时先记入盘点，不假设；只有低清截图时声明读数上限为估读。
盘点结果写入工作记录；材料缺失、不可读或与题目描述不符时，先登记再决定 status（partial/blocked），不假设不存在的材料。

## 执行步骤
1. 逐图盘点并写 figure_inventory.md：一图一行，含图型、面板数（a/b/c 子图分别登记）、可读性评级。
2. 登记坐标系：每轴 label、unit、scale（linear/log）、min/max 与刻度间隔；无量纲写 dimensionless 不留空；双轴图左右轴分别登记并注明每条系列归哪根轴。
3. 登记图例与系列对应：legend 列表与 series 逐一配对，颜色/线型/标记形状写进备注；配不上的系列或图例条目立即标记，不猜归属。
4. 逐点读数：每点记录 x、y、x_err/y_err（有误差线时）、method（exact_label/axis_interpolation/pixel_estimate/occluded）、reading_uncertainty（y 单位）；图上直接标注的数值用 exact_label 且不确定性为 0 或标注精度。
5. 登记误差线语义：error_bars.present/meaning（SD/SEM/95% CI/范围）/n，来源是图注还是正文，写明定位；查不到含义就写 unknown 并进 uncertainties。
6. 把读数写成 figure_reading.json，运行 `python3 /skills/weekly-skill/scripts/check_figure_reading.py /app/output/figure_reading.json --out /app/output/figure_check.json`，逐条处置 issues；相对不确定性超 5% 的点在结论中必须带 ± 区间。
7. 写解析说明与 result.json：趋势描述与点值分开，估读值一律带不确定性标注。

## 判断规则要点
核心规则见 references/rules.md。要点：读数必须带 method 与 reading_uncertainty，无标注的估读会被下游当精确值；log 轴上线性插值是系统性错误；误差线含义（SD/SEM/CI）不可互换、查不到就声明未知；图例与系列双向对账，漏一条曲线比读错一个点更严重；越界点（超出轴范围）默认是刻度读错或单位换算错，先查再报。
完整规则、常见坑与证据要求见 references/rules.md，执行前通读，冲突时以 rules.md 的专属规则为准。

## 质量门
提交前逐项核对，任一项不通过必须修复，或在 uncertainties 中显式声明并下调 status：
- [ ] 每图 axes 的 label/unit/scale/范围齐全，无量纲已显式注明
- [ ] legend 与 series 双向对账完成，无悬空图例、无无主系列
- [ ] 每点有 method，非 exact_label 点有 reading_uncertainty；相对不确定性>5% 的点在结论中带 ± 区间
- [ ] error_bars 含义与 n 已登记或显式声明未知，未把 SEM 当 SD 报告
- [ ] check_figure_reading.py 报告 error=0 或剩余 error 有书面说明；无越界点、无 log 轴非正值
- [ ] 趋势结论与点值结论分开表述，evidence 定位到 figure_id+系列+点

## 异常与不确定性
点重叠/被遮挡（occluded）、曲线交叉处归属不明、轴刻度被裁切、图注缺失导致误差线含义未知时，逐条写进 uncertainties 并标明受影响的系列与点；无法分辨的点宁可登记为 occluded 并给区间，不编造精确坐标。整图不可读时 status=blocked 并说明分辨率/裁切问题。
所有不确定性逐条写入 result.json 的 uncertainties，写明影响范围；绝不静默丢弃、平均掉或用常识填补。

## 输出契约
产出文件（全部在 /app/output/，见平台执行协议强制交付表）：figure_reading.json、figure_data.csv、table_transcription.json、tables/<table_id>.csv、figure_notes.md、figure_check.json、result.json。
result.json 字段：case_id（原样回填，缺失填 null 并在 uncertainties 说明）、result、evidence（每条含 claim/source/locator/quote_or_value）、status（completed|partial|blocked）、uncertainties、artifacts、log（含脚本调用与规则版本）。
result = {"figures":[{"figure_id":..., "series":系列数, "points":点数, "error_bar_meaning":..., "max_relative_uncertainty":...}], "validation_errors":n}；evidence 定位到图号、系列名与点坐标。
原始输入不覆盖；中间产物与最终产物分开命名；status=partial/blocked 时 uncertainties 必须说明缺什么、已完成什么。

## 禁止事项
禁止把估读值报成精确值（不带不确定性）；禁止猜测误差线含义或把 SEM/SD/CI 互换；禁止在 log 轴上用线性插值读数而不声明；禁止漏读图例中的系列后宣称解析完成；禁止用平滑曲线拟合值冒充原始数据点；禁止编造被遮挡点的坐标。
