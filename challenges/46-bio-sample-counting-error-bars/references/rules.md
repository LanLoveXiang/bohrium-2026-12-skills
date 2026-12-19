# 计数统计与误差线专属规则（counting-stats-rules-1.0）

## 四个量不要混
- SD（样本标准差，分母 n-1）：描述重复之间的离散程度，与 n 大小无关地反映生物学变异。回答「样本之间差多少」。
- SEM = SD/√n：均值的标准误，反映均值估计精度，随 n 增大自动变小。回答「均值估得多准」，但单独画 SEM 会让图看起来比实际变异小得多，是审稿人最警惕的画法。
- 95%CI = mean ± t(0.975, n-1)×SEM：均值的区间估计。小样本必须用 t 临界值：n=3 时 t=4.303，CI 半宽约为 SEM 的 4.3 倍；用 1.96 会把区间低估一半以上。脚本内置 df 1–30 的 t 表。
- 中位数/IQR：偏态数据（计数常右偏）的稳健描述；CV>100% 或均值远离中位数时优先报告中位数与 IQR，或对数变换后作图并声明。

## 误差线选择规则
- 目的为描述（展示各组分布与变异）：SD。
- 目的为推断（比较组间均值、估计效应）：95%CI。
- SEM：仅当期刊/课题组惯例明确要求时使用，图注必须写 SEM 且正文或补充表同时给 SD 与 n，使读者可换算。
- 无论哪种，图注必须写明类型；只写「error bars」视为不合格。同一图内各组误差线类型必须一致。

## 小样本与个体点
- n<3：SD/CI 极不稳定，误差线只能作参考，个体点是主要证据；n=1 不画误差线。
- n≤10 左右一律叠加个体点（本包 SVG 默认全画），避免柱状图掩盖双峰、离群与真实分布（dynamite plot 问题）。
- 柱状图纵轴从 0 起；数据范围远离 0 时改点图/箱线图，不截断柱子。

## 重复性质与伪重复
- 生物学重复（独立样本/独立实验）决定推断的 n；技术重复（同一样本多次计数、同一孔多个视野）应先在样本内平均，再以生物学重复数作 n。把 3 只动物×5 个视野报成 n=15 是伪重复，CI 会虚假变窄约 √5 倍。
- 输入盘点必须问清重复层级；不明时 uncertainties 明示，结论降级为描述性。

## 离群与计数特性
- IQR 法（<Q1-1.5IQR 或 >Q3+1.5IQR）只作标记：核查计数记录、污染、孔位边缘效应后决定保留或剔除，剔除必须预设标准并在图注声明，禁止看图删点。
- 计数数据下限为 0：均值减 SD/CI 为负时提示分布偏态，考虑中位数/IQR 或泊松/负二项模型，而不是把误差线截到 0 装作对称。
- 阳性率等比例数据接近 0/100% 时对称误差线同样失真，声明并考虑 Wilson 区间（本包不计算时写入 uncertainties）。

## 证据要求
逐组原始值完整保留在 stats.json；evidence 定位到输入字段并给出 n 与重复性质。任何人可用原始值复算 mean/SD/SEM/CI，t 临界值来源（df）可查。

## 交付完整性异常处置表（平台测试）

评分只看 /app/output 实际落盘文件；下表任一情形都必须当场处置并继续产出，禁止只汇报失败就结束。强制顺序（定位输入→result.json 骨架→运行脚本→逐项验证→补产→补全 result.json→ls 自检）见 SKILL.md 文首第一步。题面必交：figure.svg、figure.png（600 dpi）、caption.txt、result.json。

| 异常 | 处置 |
|---|---|
| 不知道 raw.csv / design.json 在哪、叫什么 | `ls -R /input` + 读 `/input/case.json`，按扩展名与文件头判定：CSV 表头含组别/独立个体/技术重复/测量值列者为 `<RAW>`，JSON 含 groups/paired/error_bar/scale 字段者为 `<DESIGN>`；不假设文件名。case.json 是平台案例文件，不等于 design.json |
| 多个 CSV/JSON 候选 | 读 case.json 字段与各文件头判定，判定依据记入 result.json log |
| 脚本路径找不到 | 脚本确切路径 `/skills/weekly-skill/scripts/make_plot.py`；先 `ls /skills/weekly-skill/scripts/` 核对实际文件名，禁止凭相对路径 `scripts/...` 猜当前目录 |
| 脚本报路径/参数错误 | 重新定位 `<RAW>`、`<DESIGN>`、核对参数顺序 `<raw.csv> <design.json> /app/output`，修正后重试一次完整命令 |
| 脚本重试仍失败/列名解析报错 | 先查 raw.csv 表头与 design.json 键名（别把 case.json 当 design.json），选对文件可再重试一次；仍失败手工降级：按 design.json 逐组重算（技术重复先聚合到独立个体、配对缺任一条件整体剔除、线性算术均值/对数 log10 尺度几何均值、误差线类型服从设计），真实生成 figure.svg + caption.txt + figure.png + result.json；失败与降级如实记入 log/uncertainties |
| 依赖缺失（matplotlib 不可用） | 只影响 figure.png：依次试 matplotlib 重绘（dpi=600）、rsvg-convert（-d 600 -p 600）、cairosvg（dpi=600）、Pillow 按同一数值绘制；全失败才允许缺失并记录每次报错、status=partial。禁止造空/假 PNG，禁止拿旧图冒充 |
| figure.svg 缺失/为空/只有空壳 | 按重算的逐组 n/中心/误差上下限/个体值手工生成 SVG（个体点、中心线、误差线、逐组 n、轴标签带单位、配对连线）真实落盘；不得只写说明不产文件 |
| caption.txt 缺失/为空 | 手工写英文图注：中心量、误差线类型、逐组 n（独立个体数）、技术重复聚合、配对处理与剔除、对数口径说明，与图和 result.json 一致 |
| result.json 缺失/字段不全/case_id 为 null 但 case.json 有值 | 按 SKILL.md 第 5 步字段手工补全，case_id 以 /input/case.json 为准原样回填，artifacts 与实际文件一致 |
| raw.csv 或 design.json 缺失/不可读 | status=blocked/partial 并写明缺什么、已完成什么；能算的部分照常产出，result.json 仍必须落盘 |
| 结束前自检 | `ls -la /app/output` 清单写入 result.json evidence/uncertainties，artifacts 与实际文件一致；缺必交文件回补产步骤 |
