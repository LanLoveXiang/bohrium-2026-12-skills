---
name: bio-sample-counting-error-bars
description: 生物实验样本计数统计与误差线作图：由逐重复原始计数计算均值、样本 SD、SEM 与 t 分布 95%CI，按描述/推断目的选择误差线类型，产出带个体点与 n 标注的可编辑 SVG 柱状图及统计表。
---

# 生物实验样本计数与误差线

## 触发 / 不触发
- 触发：细胞计数、菌落数、阳性率、每视野计数等重复测量数据，要求算均值与误差、选误差线（SD/SEM/CI）、画带误差线与样本量的图、写图注统计说明。
- 不触发：显著性检验本身（t 检验/ANOVA 的模型选择与多重比较校正）、生存分析、剂量-反应拟合；本包给出描述与区间估计，检验结论需另行设计，不从误差线重叠与否直接下显著性结论。
- 相邻区分：只有均值和误差、没有逐重复原始值时，只能转述并标注无法复核，不反推原始数据。

## 输入盘点
逐组列：组名、逐重复原始值（不是均值）、单位、重复性质（生物学重复还是技术重复）、计数口径（每视野/每孔/每只动物）、用途（描述分布还是推断组间差异）。
- 重复性质不明：写入 uncertainties；技术重复当生物学重复会虚增 n，是最常见的统计误报。
- 只有汇总值（mean±某误差）且误差类型不明：明确标注无法判断是 SD 还是 SEM，不猜。
- n=1 的组：只画点不画误差线，并说明。

## 执行步骤
1. 把原始值整理为脚本输入 JSON（字段见 scripts/counting_stats.py 头部注释），purpose 按用途填 descriptive 或 inferential。
2. 运行 `python3 scripts/counting_stats.py --input <input.json> --out-dir output`，得到 stats.json 与 counts.svg。
3. 复核警告：n<3、IQR 标记值、CV>100%、计数出现负值，逐条处置并记录；标记值保留不删。
4. 检查 SVG：柱从 0 起、个体点全画、每组标 n、误差线类型写在标题与脚注。
5. 图注写清：中心量、误差线类型、n 的含义（生物学/技术重复）、每组 n 数。

## 官方运行时脚本约定（平台测试）

平台测试时先运行随包脚本，不要临时另写：`python3 scripts/make_plot.py <raw.csv> <design.json> <输出目录>`。脚本按 design.json 执行：技术重复先聚合到独立个体（n 只数独立个体）、配对设计缺任一条件的个体整体剔除并列明、线性口径算术均值、对数口径在 log10 尺度聚合统计后换回原单位（几何均值+非对称误差）、误差线类型 SD/SEM/95%CI 服从设计，不额外做显著性检验。输出：figure.svg（个体点+中心值+误差线+逐组 n，文字可编辑）、figure.png（600 dpi，matplotlib 可用时）、caption.txt（英文图注，写明中心量/误差线/n 含义/配对处理）、result.json（逐组 n/中心/误差上下限/个体值）。运行后核对图、caption.txt、result.json 三处 n 与统计口径完全一致。

## 判断规则要点
详见 references/rules.md。核心：描述分布用 SD，推断均值精度用 95%CI，SEM 单独使用须说明理由且不得冒充 SD；小样本 CI 用 t 临界值而非 1.96；误差线不重叠不等于显著、重叠不等于不显著。

## 质量门
- [ ] 每组 mean/SD/SEM/CI 可由 stats.json 原始值复算
- [ ] 误差线类型与用途匹配，理由写进图注与 result.json
- [ ] 个体点全部呈现，n 逐组标注
- [ ] IQR 标记值保留并有处置说明
- [ ] 柱状图纵轴从 0 起（或改用点图并声明）
- [ ] 重复性质（生物/技术）已声明或记入 uncertainties

## 异常与不确定性
原始值缺失、误差类型不明、重复性质不明、计数口径不一致（有的每视野有的每孔）时写入 uncertainties，status=partial；口径不一致的组不直接同图比较，先换算并声明换算方式。

## 输出契约
输出到 output/：counts.svg（可编辑）、stats.json、result.json。
result.json 字段：case_id、result（逐组 n/mean/SD/SEM/CI、error_bar_kind 与理由、警告）、evidence（逐组原始值定位到输入文件字段）、status、uncertainties、artifacts、log（含脚本调用与规则版本 counting-stats-rules-1.0）。

## 禁止事项
- 禁止删除离群值后不声明；标记可以，静默删除不行。
- 禁止把 SEM 画成 SD 的样子或在图注含糊写「误差线」不指明类型。
- 禁止技术重复冒充生物学重复虚增 n。
- 禁止截断纵轴夸大组间差异。
- 禁止由误差线重叠与否直接宣称显著/不显著。
