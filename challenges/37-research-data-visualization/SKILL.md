---
name: research-data-visualization
description: 科研数据可视化:按变量类型选图表并生成可编辑SVG柱状/折线/散点图,含误差线与图注规范
---

# 科研数据可视化

## 平台执行协议（先读本节，优先级最高）

评分核心：**真的把一份科研数据做成可用图件**——实际读数据、算统计、生成真实图文件（SVG 矢量 + PNG 预览），同时交付绘图代码、绘图数据与图注。只写「建议使用柱状图」类文字、只给选型理由不产图、或图上数值与源数据对不上，都是失败。案例通常给原始数据表/SQLite 数据库（完整行级数据），不是现成均值——统计量必须自己从原始行算，不得假设已聚合、不得编造数值。

1. **先盘点材料与数据**：运行 `输入盘点：ls -R /input`，读 `/input/case.json`（含 `output_contract` 时逐字段抄下，字段名不得改写、不得省略）与任务说明。数据文件逐个登记：格式（CSV/TSV/SQLite/其他）、行列数；SQLite 用 `python3 -c` + sqlite3 标准库列出表名、每表 schema 与行数；读数据字典/字段说明确认变量语义、单位、类别编码。列名、单位、类别以实际文件为准，不依据数据集名称猜字段。
2. **result.json 骨架先落盘**：盘点后立即建目录 `mkdir -p /app/output/figures /app/work` 并写 `/app/output/result.json` 骨架——`case_id` 原样回填、output_contract 全部字段（无 contract 时用 `result/evidence/status/uncertainties/artifacts/log`）、`status: "partial"`，随后增量填充。
3. **数据画像先于绘图**：写脚本（放 `/app/work/profile.py`，标准库 csv/sqlite3/statistics 即可）实际计算并保存 `/app/output/data_profile.json`：每列类型、缺失数、唯一值/类别计数、数值列 min/四分位/均值/SD/max、重复行数、异常值（IQR 法标记，只标记不删除）。画像数字纳入 result.json evidence；清洗口径（缺失如何处理、是否剔除、变换）写成规则表，原始值保留、不静默修改。
4. **强制结构化交付表 + 证据锚定**：下方表 A–F 写入 `figure_caption.md` 或报告文件；每个图中元素（每根柱/每条系列/每个面板/色标/误差线/显著性标记）必须在表 F 逐项回链到「源文件或表+字段+筛选条件+实际 n+聚合公式+plot_data.csv 行+复算值」，不只锚定关键数值。选型、编码、统计方法逐项写理由与被否决方案。
5. **脚本实际出图（写死路径、命令与时机）**：画像与选型完成后，把绘图规格（含从原始数据算出的真实数值）写为 `/app/work/chart_input.json`，运行：
   `python3 /skills/weekly-skill/scripts/chart_svg.py --input /app/work/chart_input.json --svg-out /app/output/figures/figure_1.svg`
   脚本支持 bar/line/scatter（含 series 分组+图例）/histogram/box/heatmap；多图时依次 figure_2、figure_3…，每图一份 chart_input 并记录命令。脚本 stdout（选型、warnings、svg_chars）纳入 result.json evidence 与 log。**PNG 同步生成**：优先用 matplotlib 按同一 plot_data 重绘为 `/app/output/figures/figure_1.png`（≥1800px 宽）；无 matplotlib 时依次尝试 cairosvg / rsvg-convert / inkscape 转 SVG；全部失败则记录尝试与报错、SVG 为主交付，contract 要求 PNG 时 status 降 partial。脚本失败时记录命令与报错，改用自写绘图代码（存 `/app/output/reproduce_plot.py`）实际出图并说明——不得只交文字建议。
6. **图-数据一致性核对（出图后必做）**：先按表 E 逐图核对图件要素完整性（不适用项写明原因，不得留空跳过），再逐项验证并把结果写进表 D：图文件存在且非空（`ls -la /app/output/figures`）；SVG 文本含标题、轴标签（含单位）、图例/类别标签（grep 核对）；PNG 文件头与尺寸（file/identify 或读 IHDR）；图中每个数值与 plot_data.csv、与源数据复算值逐一相等（容差见 rules.md）；n 与缺失剔除数与画像一致；误差线定义与图注一致。任一项对不上先修图再交付。
7. **必交文件逐项验证**：结束前逐项确认存在且非空，缺失当场补产：`/app/output/result.json`、`/app/output/figures/figure_1.svg`、`/app/output/figures/figure_1.png`（或失败记录）、`/app/output/figure_caption.md`（含表 A–D 与自包含图注）、`/app/output/plot_data.csv`（图中确切数据）、`/app/output/data_profile.json`、`/app/output/reproduce_plot.py`（实际用过的绘图/聚合代码，可复跑）。output_contract 要求其他文件时以 contract 为准并同样验证。
8. **结束前自检**：对照 output_contract 全部字段逐项核对；artifacts 与实际文件一致；统计表述（r/p/CI/效应量）与计算一致、无过度推断；最后运行 `ls -la /app/output /app/output/figures` 确认。

### 强制交付表（列名固定）

表 A 数据与清洗口径：| 字段 | 类型/单位 | 缺失数 | 类别/范围 | 清洗规则（保留/剔除/变换+理由） | 影响行数 |
表 B 选型与编码：| 图号 | 要回答的问题 | 变量类型 | 选定图型+编码（位置/长度/颜色/形状/分面） | 否决的图型+理由 | 轴/刻度/色标设置 |
表 C 统计口径：| 图中量 | 计算方法（聚合/检验/相关，含公式或函数） | n（总/分组） | 误差定义（SD/SE/95%CI） | 缺失与异常处置 | 结果值 |
表 D 图-数据一致性核对：| 核对项 | 图中值/状态 | 源数据复算值 | 是否一致 | 处置 |

表 E 图件要素完整性核对（每图一份，逐项填「有/不适用+原因」，禁止留空）：| 图号 | 标题 | 轴标目与刻度 | 单位 | 图例（系列↔颜色/形状） | 误差线及定义 | 显著性标记及检验 | 色标范围与单位 | 图注（自包含） | 面板编号 | 比例尺 | 导出格式/分辨率/尺寸 |
不适用示例写法：散点图无色标→「不适用：无连续颜色编码」；单面板→「不适用：单图」；非空间/显微图→「不适用：非空间数据，无比例尺」；无推断→「不适用：未做显著性检验，未标星号」。有误差线/显著性/色标却未定义即不合格，先补定义再交付。

表 F 证据锚定（每个图中元素一行）：| 图号-元素（如 Fig1-A组柱/Fig2-系列X/Fig3-色标） | 源文件或表 | 字段 | 筛选条件 | 实际 n | 聚合/计算公式 | plot_data.csv 行号或键 | 复算值 | 图中显示值 |
图中显示值与复算值差异仅允许四舍五入末位；对不上先修图。色标行锚定 vmin/vmax 来源（数据范围或固定 -1..1 并写理由）；误差线行锚定 SD/SE/95%CI 的公式与 n；显著性行锚定检验名、精确 p 与校正。

图注（每图一段，自包含）：图号+标题、数据来源与 n、变量与单位、误差线/色标定义、清洗与变换、统计方法与关键结果、读图要点。脱离正文可读。

### 复核入口（figure_caption.md 末尾必写，缺一不可）
源数据标识（文件名/表名/行列数，如可得加校验和或文件大小）｜数据画像（data_profile.json 路径+关键缺失/异常计数）｜表 A–F 位置｜绘图输入（每图 chart_input.json / plot_data.csv 路径与行数）｜出图命令（逐条原文，含 PNG 生成命令或失败记录）｜脚本版本（chart_svg.py 的 rules_version 与 reproduce_plot.py）｜随机种子（抖动/抽样/拟合所用种子；无随机过程写「无随机过程」）｜输出清单（每图 SVG/PNG 路径、格式、像素尺寸/分辨率、文件大小）。他人按此入口重跑应得到同一组数值与图；重跑不一致即在 uncertainties 说明差异来源。

## 触发 / 不触发
- 触发：给数据（原始表/数据库/统计结果）要求选图、算统计并产出图件与图注。
- 不触发：机制/示意图绘制、纯美术排版。本包管数据图从原始数据到成图全链，不做实验设计与统计方法创新。

## 执行步骤
1. 盘点+骨架（协议 1–2）；明确案例要回答的问题与 output_contract，图的数量与问题对应，不堆无关 EDA 图。
2. 数据画像与清洗口径（协议 3、表 A）：宽/长表、中文列名、类型混杂、日期字段逐项确认；缺失/重复/异常只标记并定口径，剔除必须留计数与理由。
3. 选型与编码（表 B）：按变量类型×分析目的选图（分布→直方/箱线；组间比较→箱线/柱+误差+原始点；关系→分组散点；多变量相关→热图；趋势→折线），写否决理由。类别过多、点过密、量纲悬殊时按 rules.md 阈值处置（分面/横向/透明度/对数并声明）。
4. 统计计算（表 C）：从原始行实际计算聚合与推断量，代码存 reproduce_plot.py；相关系数注明 Pearson/Spearman 选择理由与 n；显著性只报实际算出的检验与精确 p，星号不能代替效应量。
5. 出图（协议 5）：SVG 主交付+PNG 预览，轴标签含单位、图例齐全、色盲友好配色、字号可读、面板编号（如多图）。
6. 一致性核对（协议 6、表 D）后写图注与 result.json；result 含每图文件、图型、关键统计值、n；evidence 含画像、脚本输出、核对表。

## 判断规则要点
见 references/rules.md。核心：柱状图纵轴从 0 起；误差线三选一并声明；小样本叠原始点或用箱线；类别>6 禁饼图；相关热图色标固定对称范围；图中数值禁止手改，必须由代码从源数据生成；变换（对数/标准化）在轴与图注声明。

## 质量门
- [ ] 真实图文件已生成（SVG 非空、PNG 已生成或失败已记录），路径与 artifacts 一致。
- [ ] 表 A–F 齐全：表 E 每图要素逐项「有/不适用+原因」无留空，表 F 每个图中元素可回链源数据与 plot_data.csv 行；图中数值与源数据复算逐一核对一致。
- [ ] 复核入口齐全（源数据标识/画像/表 A–F/绘图输入/命令/脚本版本/随机种子/输出清单）。
- [ ] 轴标签含单位、图例/色标/误差定义齐全，图注自包含。
- [ ] n、缺失、剔除、异常处置在图注与表 A/C 声明，无静默修改。
- [ ] reproduce_plot.py + plot_data.csv 可复跑出同一图；随机过程（抖动/抽样）固定种子并声明。
- [ ] 统计表述与计算一致（r/p/CI/效应量），无因果过度推断。

## 异常与不确定性
缺失值、异常值、重复记录、样本量不足、类别过多、常量列/零方差、全缺失列、负值柱图、对数轴非正值、日期解析失败、重复列名、超大样本、异常点被轴范围裁掉、强偏态、导出/字体失败、SQLite 查询失败时按 rules.md 异常处置表登记并处置（脚本报错/警告原文纳入 log，不得静默截断或丢点）；无法解释的结果如实说明，不掩盖。误差定义或 n 不明时图注声明并进 uncertainties。

## 输出契约
必交：`result.json`、`figures/figure_*.svg`、`figures/figure_*.png`、`figure_caption.md`、`plot_data.csv`、`data_profile.json`、`reproduce_plot.py`（均在 /app/output）。result.json：case_id 原样回填、output_contract 全部字段、result（图清单/图型/关键统计/n）、evidence（画像、脚本命令与输出、一致性核对）、status、uncertainties、artifacts、log（含规则版本与全部命令）。无真实图文件时 status 不得为 completed。

## 禁止事项
不截断柱状图纵轴夸大差异；不混用 SD/SE/CI 不声明；不用饼图呈现多类别；不手改图中数值脱离源数据；不静默删异常点/缺失行；不只交绘图建议不产图；不编造统计量、单位或字段含义。
