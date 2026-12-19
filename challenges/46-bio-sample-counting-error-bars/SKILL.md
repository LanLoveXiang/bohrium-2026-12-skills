---
name: bio-sample-counting-error-bars
description: 生物实验样本计数统计与误差线作图：由逐重复原始计数计算均值、样本 SD、SEM 与 t 分布 95%CI，按描述/推断目的选择误差线类型，产出带个体点与 n 标注的可编辑 SVG 柱状图及统计表。
---

# 生物实验样本计数与误差线

## 第一步（硬性交付流程，平台测试先做这个，不许跳过、不许只写说明）

平台评分只看 `/app/output` 里实际落盘的文件。**没有文件就没有分**：只在对话里描述计划、只写说明文档、或把文件写到别的目录，都等于未交付。**不得只写说明不产文件**是硬性规则。以下顺序强制执行，任何一步失败都按降级路径继续产出，禁止中途停下只汇报失败。

题面必交文件共四个，全部落盘到 `/app/output`：`figure.svg`、`figure.png`（600 dpi）、`caption.txt`（英文图注）、`result.json`。

### 1. 定位输入（不要假设文件名）

```bash
ls -R /input
cat /input/case.json
ls -la /skills/weekly-skill/scripts/
```

- 从 `ls -R /input` 与 `/input/case.json` 里找两个输入的实际路径：原始实验数据表记为 `<RAW>`（题面名 `raw.csv`，也可能在 `/input/materials/...` 子目录里、或换了文件名——以 `.csv` 扩展名加表头判定：含组别/独立个体/技术重复/测量值一类列），实验设计说明记为 `<DESIGN>`（题面名 `design.json`——以 JSON 键名判定：含 groups/conditions、paired、error_bar、scale/口径一类字段）。注意 `/input/case.json` 是平台案例文件，不等于 design.json，不要把 case.json 当设计文件传给脚本。先读一遍 design.json 与 raw.csv 前几行，确认组别、独立个体标识、技术重复标识、配对关系、误差线类型与线性/对数口径。
- 有多个 CSV/JSON 候选时，读 case.json 的字段与各文件头几行（CSV 表头、JSON 键名）来判定哪个是原始数据、哪个是实验设计，并把判定依据记入 result.json 的 log。
- `case_id` 取 `/input/case.json` 里的 `case_id` 字段（没有该字段时看 `id`；都没有则填 `null` 并在 uncertainties 说明）。原样回填，禁止自造。
- 若 `/input/case.json` 不存在，仍以 `ls -R /input` 的实际清单为准定位 `<RAW>` 与 `<DESIGN>`，`case_id=null` 并记录。

### 2. 先落盘 result.json 骨架（在运行任何脚本之前）

```bash
mkdir -p /app/output
cat > /app/output/result.json <<'JSON'
{"case_id": "<上一步读到的 case_id，原样填；没有填 null>", "status": "partial",
 "result": {}, "evidence": [], "uncertainties": ["skeleton: work in progress"],
 "artifacts": [], "log": ["skeleton written before running make_plot.py"]}
JSON
ls -la /app/output
```

骨架保证即使后续全失败，输出目录也不是空的。脚本会覆盖它，最后一步再补全（见第 5 步），覆盖不等于可以不写骨架。

### 3. 运行官方脚本（确切路径，完整命令）

脚本确切路径：`/skills/weekly-skill/scripts/make_plot.py`。参数顺序固定为 `<raw.csv> <design.json> <输出目录>`，输出目录固定 `/app/output`，不要写相对路径、不要写当前工作目录，不要把 CSV 与 JSON 顺序写反：

```bash
python3 /skills/weekly-skill/scripts/make_plot.py "<RAW>" "<DESIGN>" /app/output
```

示例（换成第 1 步实际定位到的路径）：`python3 /skills/weekly-skill/scripts/make_plot.py /input/materials/raw.csv /input/materials/design.json /app/output`。

脚本按 design.json 执行：技术重复先聚合到独立个体（n 只数独立个体）、配对设计缺任一条件的个体整体剔除并列明、线性口径算术均值、对数口径在 log10 尺度聚合统计后换回原单位（几何均值+非对称误差）、误差线类型 SD/SEM/95%CI 服从设计，不额外做显著性检验。产出 `/app/output/figure.svg`（个体点+中心值+误差线+逐组 n，文字可编辑）、`figure.png`（600 dpi，matplotlib 可用时）、`caption.txt`（英文图注，写明中心量/误差线/n 含义/配对处理）、`result.json`（逐组 n/中心/误差上下限/个体值）。注意：matplotlib 缺失时脚本不出 figure.png——缺失必须按第 4 步补产，不能就此结束。

### 4. 逐项验证 + 缺失必补产（硬性规则）

```bash
ls -la /app/output
for f in figure.svg figure.png caption.txt result.json; do
  test -s "/app/output/$f" && echo "OK $f" || echo "MISSING $f"
done
python3 -m json.tool /app/output/result.json > /dev/null && echo result.json valid
head -c 200 /app/output/figure.svg; cat /app/output/caption.txt
```

四个必交文件必须全部存在且非空。任何一个 MISSING 或为空，必须当场补产，禁止只在 result.json 里写一句"缺失"就结束，禁止假文件、空文件占位，禁止拿旧图冒充本次作图：

- 缺 `figure.svg`：手工按 design.json 重算后真实生成——技术重复先在个体内聚合（对数口径在 log10 尺度聚合），配对缺任一条件的个体整体剔除，逐组算 n（独立个体数）、中心值与误差上下限，再手写 SVG：全部个体点、中心线、误差线、逐组 `n = X`、轴标签带单位、误差线类型写进标题、配对个体连线。数值全部来自 raw.csv 与 design.json，不得编数。
- 缺 `caption.txt`：手工写英文图注，写明指标与单位、个体点含义（技术重复已在个体内聚合）、中心量（arithmetic/geometric mean）、误差线类型（SD/SEM/95% CI，对数口径注明 log10 尺度计算后换回原单位）、逐组 n（独立个体数）、配对处理与剔除情况；数值与 figure.svg、result.json 完全一致。
- 缺 `figure.png`：依次尝试真实导出（a）matplotlib 可用时（`python3 -c "import matplotlib"`）按 result.json 的逐组个体值/中心/误差上下限重绘，`savefig(..., dpi=600)`；（b）`rsvg-convert -d 600 -p 600 /app/output/figure.svg -o /app/output/figure.png`；（c）python3 里 `import cairosvg; cairosvg.svg2png(url="/app/output/figure.svg", write_to="/app/output/figure.png", dpi=600)`；（d）Pillow 可用时按同一组数值用 Pillow 绘制点/中心/误差线位图并以 dpi=(600,600) 保存。全部失败才允许缺失，且必须把每次报错原文记入 result.json 的 uncertainties、status 设 partial。
- 缺/坏 `result.json`：按第 5 步字段手工重写完整版。

### 5. 补全 result.json 全部字段 + 结束自检

脚本产出的 result.json 要复核补全，字段一个不能少：`case_id`（与 case.json 一致，脚本从 design.json 取值可能为 null，case.json 有值时必须改回）、`status`（completed/partial/blocked）、`result`（design 口径：paired/error_bar/log_scale/measure/unit；groups 逐组 n/中心/误差上下限/个体值；excluded_paired_subjects；caption 全文）、`evidence[]`（结论定位到 raw.csv 与 design.json 字段，含逐组 n）、`uncertainties[]`、`artifacts[]`（实际存在的文件名清单，含 result.json 本身）、`log[]`（含实际执行的完整命令与规则版本 bio-counting-1.0）。对账三处一致性：figure.svg、caption.txt、result.json 的逐组 n、中心量、误差线类型、配对处理完全一致；抽查一组，用 raw.csv 原始值手算技术重复聚合与中心/误差复核。不一致先修再交付。

结束前最后执行 `ls -la /app/output`，把清单（文件名+字节数）写入 result.json 的 evidence（一条 claim="final output listing"）或 uncertainties，并确认 artifacts 与清单一致。清单里缺任何必交文件时回到第 4 步补产，不许带着缺失结束（PNG 全部导出路径失败的已记录情形除外）。

### 6. 脚本报错时的降级路径（具体动作，不许停工）

1. 读完整报错。路径/参数类错误（No such file、参数个数不对）：回到第 1 步重新 `ls -R /input` 核对 `<RAW>`、`<DESIGN>` 实际路径与顺序（CSV 在前、design JSON 在后），修正后**重试一次**完整命令。脚本路径报错时先 `ls /skills/weekly-skill/scripts/` 确认实际文件名。
2. 重试仍失败，或列名/解析类报错：先看 raw.csv 表头与 design.json 键名，判断是列名变体还是文件选错（尤其别把 case.json 当 design.json）；能靠选对文件解决的换文件重试一次。仍失败则改走手工降级——直接读 raw.csv 与 design.json，按第 4 步逐组重算（技术重复先聚合、配对剔除、线性/对数口径、误差线类型服从设计），真实生成 figure.svg、caption.txt、figure.png，再按第 5 步写 result.json；也可把整理出的逐组原始值喂给包内 `counting_stats.py` 辅助核对统计量，但最终文件名必须是 figure.svg/figure.png/caption.txt/result.json。降级版数值必须来自给定 raw.csv 与 design.json，不得凭空编数、不得只写说明不产文件。
3. 依赖缺失（matplotlib 不可用）只影响 figure.png：按第 4 步用其他路径真实导出 PNG，不要因此放弃其余文件。raw.csv 或 design.json 确实缺失/不可读时才允许 status=blocked 或 partial，且 result.json 仍必须落盘并写明缺什么、已完成什么；能从现有材料算出的部分照常产出，不整单放弃。
4. 无论哪条路径，失败原因、重试命令、降级方式都写入 result.json 的 log 与 uncertainties，如实记录，不掩盖、不编造成功。

## 触发 / 不触发
- 触发：细胞计数、菌落数、阳性率、每视野计数等重复测量数据，要求算均值与误差、选误差线（SD/SEM/CI）、画带误差线与样本量的图、写图注统计说明。
- 不触发：显著性检验本身（t 检验/ANOVA 的模型选择与多重比较校正）、生存分析、剂量-反应拟合；本包给出描述与区间估计，检验结论需另行设计，不从误差线重叠与否直接下显著性结论。
- 相邻区分：只有均值和误差、没有逐重复原始值时，只能转述并标注无法复核，不反推原始数据。

## 输入盘点
逐组列：组名、逐重复原始值（不是均值）、单位、重复性质（生物学重复还是技术重复）、计数口径（每视野/每孔/每只动物）、用途（描述分布还是推断组间差异）。
- 重复性质不明：写入 uncertainties；技术重复当生物学重复会虚增 n，是最常见的统计误报。
- 只有汇总值（mean±某误差）且误差类型不明：明确标注无法判断是 SD 还是 SEM，不猜。
- n=1 的组：只画点不画误差线，并说明。

## 执行步骤（本地统计模式；平台测试先执行文首第一步）
1. 把原始值整理为脚本输入 JSON（字段见 scripts/counting_stats.py 头部注释），purpose 按用途填 descriptive 或 inferential。
2. 运行 `python3 scripts/counting_stats.py --input <input.json> --out-dir output`，得到 stats.json 与 counts.svg。
3. 复核警告：n<3、IQR 标记值、CV>100%、计数出现负值，逐条处置并记录；标记值保留不删。
4. 检查 SVG：柱从 0 起、个体点全画、每组标 n、误差线类型写在标题与脚注。
5. 图注写清：中心量、误差线类型、n 的含义（生物学/技术重复）、每组 n 数。

## 官方运行时脚本约定（平台测试）

平台测试时先运行随包脚本，不要临时另写：`python3 /skills/weekly-skill/scripts/make_plot.py "<RAW>" "<DESIGN>" /app/output`（定位输入、骨架、验证、补产与降级的强制顺序见文首第一步）。脚本按 design.json 执行：技术重复先聚合到独立个体（n 只数独立个体）、配对设计缺任一条件的个体整体剔除并列明、线性口径算术均值、对数口径在 log10 尺度聚合统计后换回原单位（几何均值+非对称误差）、误差线类型 SD/SEM/95%CI 服从设计，不额外做显著性检验。输出到 /app/output：figure.svg（个体点+中心值+误差线+逐组 n，文字可编辑）、figure.png（600 dpi，matplotlib 可用时；缺失须按文首第一步第 4 步补产）、caption.txt（英文图注，写明中心量/误差线/n 含义/配对处理）、result.json（逐组 n/中心/误差上下限/个体值）。运行后核对图、caption.txt、result.json 三处 n 与统计口径完全一致。

## 判断规则要点
详见 references/rules.md。核心：描述分布用 SD，推断均值精度用 95%CI，SEM 单独使用须说明理由且不得冒充 SD；小样本 CI 用 t 临界值而非 1.96；误差线不重叠不等于显著、重叠不等于不显著。

## 质量门
- [ ] 每组 mean/SD/SEM/CI 可由 stats.json 原始值复算
- [ ] 误差线类型与用途匹配，理由写进图注与 result.json
- [ ] 个体点全部呈现，n 逐组标注
- [ ] IQR 标记值保留并有处置说明
- [ ] 柱状图纵轴从 0 起（或改用点图并声明）
- [ ] 重复性质（生物/技术）已声明或记入 uncertainties
- [ ] 平台测试：/app/output 中 figure.svg、figure.png、caption.txt、result.json 四个必交文件全部存在且非空（ls -la 自检清单已写入 result.json），且三处 n 与统计口径一致

## 异常与不确定性
原始值缺失、误差类型不明、重复性质不明、计数口径不一致（有的每视野有的每孔）时写入 uncertainties，status=partial；口径不一致的组不直接同图比较，先换算并声明换算方式。

## 输出契约
平台测试必交输出（全部落盘到 /app/output，与题面逐一对齐）：figure.svg（矢量统计图稿，文字可编辑）、figure.png（600 dpi）、caption.txt（英文图注）、result.json。本地统计模式另产 counts.svg（可编辑）与 stats.json，但不得用它们替代平台必交的四个文件名。
result.json 字段：case_id（原样回填，缺失填 null 并说明）、result（design 口径、groups 逐组 n/中心/误差上下限/个体值、excluded_paired_subjects、caption 全文；本地模式为逐组 n/mean/SD/SEM/CI 与 error_bar_kind 理由）、evidence（逐组原始值定位到输入文件字段）、status（completed/partial/blocked）、uncertainties、artifacts（实际存在的文件名清单）、log（含实际执行的完整命令与规则版本 bio-counting-1.0；本地模式为 counting-stats-rules-1.0）。

## 禁止事项
- 禁止只写说明不产文件：平台测试的四个必交文件必须真实落盘到 /app/output，缺失当场补产，禁止假文件/空文件占位/旧图冒充。
- 禁止删除离群值后不声明；标记可以，静默删除不行。
- 禁止把 SEM 画成 SD 的样子或在图注含糊写「误差线」不指明类型。
- 禁止技术重复冒充生物学重复虚增 n。
- 禁止截断纵轴夸大组间差异。
- 禁止由误差线重叠与否直接宣称显著/不显著。
