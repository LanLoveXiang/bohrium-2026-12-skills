---
name: research-data-visualization
description: 科研数据可视化:按变量类型选图表并生成可编辑SVG柱状/折线/散点图,含误差线与图注规范
---

# 科研数据可视化

## 执行协议（先读本节，优先级最高）

评分核心：**真的把科研数据做成可用图件**——读数据、算统计、生成真实图文件（SVG+PNG），同时交付绘图代码、绘图数据与图注。只写选型建议不产图、或图上数值与源数据对不上，都是失败。案例通常给原始表/SQLite（行级数据），统计量须自己从原始行算，不得假设已聚合或编造。

1. **盘点**：`ls -R /input`，读 `/input/case.json`（output_contract 逐字段抄下，不得改写省略）与任务说明。数据文件登记格式与行列数；SQLite 用 sqlite3 列出表名、schema、行数；读数据字典确认语义、单位、类别编码。以实际文件为准，不按数据集名称猜字段。
2. **骨架先落盘**：`mkdir -p /app/output/figures /app/work`，立即写 `/app/output/result.json` 骨架（case_id 原样、contract 全字段、无 contract 时用 result/evidence/status/uncertainties/artifacts/log、status=partial），增量填充。
3. **画像先于绘图**：写 `/app/work/profile.py`（标准库）实际计算并保存 `/app/output/data_profile.json`：每列类型、缺失数、类别计数、数值列 min/四分位/均值/SD/max、重复行数、异常值（IQR 标记不删除）。清洗口径写成规则表，原始值保留、不静默修改；画像数字纳入 result evidence。
4. **选型与统计**：按表 B/C 定图型、编码与统计口径，理由与被否决方案逐项写明；聚合与推断量从原始行实际计算，代码存 reproduce_plot.py。图的数量与案例问题对应，不堆无关 EDA 图。
5. **脚本出图（写死路径与命令）**：绘图规格（含算出的真实数值）写 `/app/work/chart_input.json`，运行：
   `python3 /skills/weekly-skill/scripts/chart_svg.py --input /app/work/chart_input.json --svg-out /app/output/figures/figure_1.svg --plot-data-out /app/output/plot_data.csv`
   支持 bar/line/scatter（series 分组+图例）/histogram/box/heatmap；多图依次 figure_2…，每图一份 chart_input，plot_data 依次 plot_data.csv、plot_data_figure_2.csv…，逐条记录命令。轴标签含单位；有误差线须写 error_definition（SD/SE/95%CI）；系列 label 互不重复。stdout（warnings、verification、data_checksum、svg_chars）纳入 result evidence 与 log。**PNG 同步生成**：优先 matplotlib 按同一 plot_data 重绘 figure_1.png（≥1800px 宽）；无则依次试 cairosvg/rsvg-convert/inkscape；全失败记录报错、SVG 为主交付，contract 要求 PNG 时 status 降 partial。脚本失败改自写代码（存 reproduce_plot.py）实际出图，不得只交文字建议。
6. **图-数据一致性核对**：按表 E 逐图核要素完整性（不适用写原因，不得留空），结果写表 D：图文件存在非空（`ls -la /app/output/figures`）；脚本 verification 逐项为真（SVG 含标题/轴标签/图例或类别标签/数值标签）；plot_data.csv 由脚本从 chart_input 逐点写出并回读校验，data_checksum 与表 F 对账；图中每个数值与源数据复算值逐一相等（容差见 rules.md）；n 与缺失剔除数与画像一致；误差定义与图注一致。任一项对不上先修图再交付，不改核对表迁就图。
7. **收尾自检**：逐项确认必交文件存在非空、缺失当场补产；对照 output_contract 全部字段核对，artifacts 与实际文件一致；统计表述（r/p/CI/效应量）与计算一致、无过度推断；最后 `ls -la /app/output /app/output/figures` 确认。

### 强制交付表（列名固定，写入 figure_caption.md 或报告文件）

表 A 数据与清洗口径：| 字段 | 类型/单位 | 缺失数 | 类别/范围 | 清洗规则（保留/剔除/变换+理由） | 影响行数 |
表 B 选型与编码：| 图号 | 要回答的问题 | 变量类型 | 选定图型+编码（位置/长度/颜色/形状/分面） | 否决的图型+理由 | 轴/刻度/色标设置 |
表 C 统计口径：| 图中量 | 计算方法（聚合/检验/相关，含公式或函数） | n（总/分组） | 误差定义（SD/SE/95%CI） | 缺失与异常处置 | 结果值 |
表 D 图-数据一致性核对：| 核对项 | 图中值/状态 | 源数据复算值 | 是否一致 | 处置 |
表 E 图件要素完整性（每图一份，逐项「有/不适用+原因」禁留空）：| 图号 | 标题 | 轴标目与刻度 | 单位 | 图例（系列↔颜色/形状） | 误差线及定义 | 显著性标记及检验 | 色标范围与单位 | 图注（自包含） | 面板编号 | 比例尺 | 导出格式/分辨率/尺寸 |
不适用示例：无连续颜色编码→无色标；单图→无面板编号；非空间/显微图→无比例尺；未做检验→无显著性标记（同时禁止标星号）。有误差线/显著性/色标却未定义即不合格。
表 F 证据锚定（每个图中元素一行）：| 图号-元素（如 Fig1-A组柱/Fig2-系列X/Fig3-色标） | 源文件或表 | 字段 | 筛选条件 | 实际 n | 聚合/计算公式 | plot_data.csv 行号或键 | 复算值 | 图中显示值 |
显示值与复算值差异仅允许四舍五入末位；色标行锚定 vmin/vmax 来源，误差线行锚定公式与 n，显著性行锚定检验名、精确 p 与校正。data_checksum 记入表 F 末行供逐点对账。

图注（每图一段，自包含）：图号+标题、数据来源与 n、变量与单位、误差线/色标定义、清洗与变换、统计方法与关键结果、读图要点。脱离正文可读。

### 复核入口（figure_caption.md 末尾必写）
源数据标识（文件名/表名/行列数）｜数据画像（data_profile.json+关键缺失/异常计数）｜表 A–F 位置｜绘图输入（chart_input.json/plot_data.csv 路径、行数与 data_checksum）｜出图命令逐条原文（含 PNG 命令或失败记录）｜脚本版本（chart_svg.py rules_version 与 reproduce_plot.py）｜随机种子（无随机过程写明）｜输出清单（每图 SVG/PNG 路径、格式、像素尺寸、文件大小）。他人按此重跑应得到同一组数值与图，不一致在 uncertainties 说明。

## 触发边界与判断规则

触发：给数据（原始表/数据库/统计结果）要求选图、算统计并产出图件与图注。不触发：机制/示意图绘制、纯美术排版；不做实验设计与统计方法创新。
选型：分布→直方/箱线；组间比较→箱线/柱+误差+原始点；关系→分组散点；多变量相关→热图；趋势→折线。核心规则（详见 references/rules.md）：柱状图纵轴从 0 起；误差线三选一并声明；小样本叠原始点或用箱线；类别>6 禁饼图；相关热图色标固定对称范围；图中数值禁止手改，必须由代码从源数据生成；变换（对数/标准化）在轴与图注声明；类别过多、点过密、量纲悬殊按 rules.md 阈值处置（分面/横向/透明度/对数并声明）。相关注明 Pearson/Spearman 理由与 n；显著性只报实际算出的检验与精确 p，星号不能代替效应量。

## 异常与不确定性

缺失、异常、重复、样本量不足、类别过多、常量列/零方差、全缺失列、负值柱图、对数轴非正值、日期解析失败、重复列名、超大样本、异常点被轴裁掉、强偏态、导出/字体失败、SQLite 查询失败：按 rules.md 异常处置表登记处置，脚本报错/警告原文纳入 log，不得静默截断或丢点；无法解释的结果如实说明。误差定义或 n 不明时图注声明并进 uncertainties。

## 输出契约与质量门

必交（/app/output）：`result.json`、`figures/figure_*.svg`、`figures/figure_*.png`（或失败记录）、`figure_caption.md`（表 A–F+自包含图注+复核入口）、`plot_data.csv`（脚本逐点写出）、`data_profile.json`、`reproduce_plot.py`（可复跑）；contract 要求其他文件以 contract 为准并同样验证。
result.json：case_id 原样、contract 全部字段、result（图清单/图型/关键统计/n）、evidence（画像、脚本命令与输出含 verification 与 data_checksum、一致性核对）、status、uncertainties、artifacts（与实际文件一致）、log（规则版本与全部命令）。无真实图文件时 status 不得为 completed；verification 任一项为假或 warnings 未处置时不得宣称 completed。
质量门：表 A–F 齐全无留空；轴标签含单位、图例/色标/误差定义齐全；n/缺失/剔除/异常在图注与表 A/C 声明；reproduce_plot.py+plot_data.csv 可复跑出同一图，随机过程固定种子并声明。

## 禁止事项

不截断柱状图纵轴夸大差异；不混用 SD/SE/CI 不声明；不用饼图呈现多类别；不手改图中数值脱离源数据；不静默删异常点/缺失行；不只交绘图建议不产图；不编造统计量、单位或字段含义。

## 输入盘点 / 执行步骤 / 质量门 / 不确定性（索引）

- 输入盘点：按平台执行协议第 1 步逐项盘点并记录，缺失项写入 uncertainties。
- 执行步骤：按平台执行协议逐步执行，脚本实跑输出纳入 evidence。
- 质量门：结束前按协议自检清单逐项核对，不通过必须修复或显式声明。
- 不确定性：异常与不确定性如实写入 result.json 的 uncertainties 与 status，不编造。
