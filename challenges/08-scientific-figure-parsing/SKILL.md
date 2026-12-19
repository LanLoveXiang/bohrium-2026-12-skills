---
name: scientific-figure-parsing
description: 解析科研图表时使用：登记坐标轴、图例、误差线与数据点，校验读数越界与图例对应关系并标注每个读数的不确定性
---

# 科研图表解析

## 触发 / 不触发
触发：输入含科研图（折线/散点/柱状/箱线等）或其结构化读数，要求读出数据点、趋势、误差线含义，或核查一份图表读数是否可信。典型说法：读这张图的数据、图里最高点是多少、把曲线数字化。

不触发：整篇文献结构抽取（07，只登记图注）；重绘/美化图（绘图类任务）；表格数据整理（07 的表格部分）；公式本身的推导（11）。相邻区分：本包只负责「从图里读出什么、读得有多准」，不评价实验设计好坏。

## 输入盘点
逐图登记：figure_id、图型、所在页、是否有图注、坐标轴是否可读、图例条目数、是否含误差线/显著性标记、图片分辨率是否足以分辨重叠点。缺图注、轴标签被裁切、图例与曲线颜色无法对应时先记入盘点，不假设；只有低清截图时声明读数上限为估读。
盘点结果写入工作记录；材料缺失、不可读或与题目描述不符时，先登记再决定 status（partial/blocked），不假设不存在的材料。

## 执行步骤
1. 逐图盘点并写 figure_inventory.md：一图一行，含图型、面板数（a/b/c 子图分别登记）、可读性评级。
2. 登记坐标系：每轴 label、unit、scale（linear/log）、min/max 与刻度间隔；无量纲写 dimensionless 不留空；双轴图左右轴分别登记并注明每条系列归哪根轴。
3. 登记图例与系列对应：legend 列表与 series 逐一配对，颜色/线型/标记形状写进备注；配不上的系列或图例条目立即标记，不猜归属。
4. 逐点读数：每点记录 x、y、x_err/y_err（有误差线时）、method（exact_label/axis_interpolation/pixel_estimate/occluded）、reading_uncertainty（y 单位）；图上直接标注的数值用 exact_label 且不确定性为 0 或标注精度。
5. 登记误差线语义：error_bars.present/meaning（SD/SEM/95% CI/范围）/n，来源是图注还是正文，写明定位；查不到含义就写 unknown 并进 uncertainties。
6. 把读数写成 figure_reading.json，运行 `python3 scripts/check_figure_reading.py figure_reading.json --out figure_check.json`，逐条处置 issues；相对不确定性超 5% 的点在结论中必须带 ± 区间。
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
产出文件：output/figure_reading.json（结构化读数）、output/figure_check.json（脚本报告含 uncertainty_annotations）、output/figure_notes.md（趋势与读数说明）、output/result.json。
result.json 字段：case_id（原样回填，缺失填 null 并在 uncertainties 说明）、result、evidence（每条含 claim/source/locator/quote_or_value）、status（completed|partial|blocked）、uncertainties、artifacts、log（含脚本调用与规则版本）。
result = {"figures":[{"figure_id":..., "series":系列数, "points":点数, "error_bar_meaning":..., "max_relative_uncertainty":...}], "validation_errors":n}；evidence 定位到图号、系列名与点坐标。
原始输入不覆盖；中间产物与最终产物分开命名；status=partial/blocked 时 uncertainties 必须说明缺什么、已完成什么。

## 禁止事项
禁止把估读值报成精确值（不带不确定性）；禁止猜测误差线含义或把 SEM/SD/CI 互换；禁止在 log 轴上用线性插值读数而不声明；禁止漏读图例中的系列后宣称解析完成；禁止用平滑曲线拟合值冒充原始数据点；禁止编造被遮挡点的坐标。
