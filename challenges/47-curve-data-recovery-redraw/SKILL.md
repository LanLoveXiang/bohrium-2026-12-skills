---
name: curve-data-recovery-redraw
description: 曲线图片的数据恢复与可编辑重绘：用两点坐标标定（线性/对数轴）把数字化像素点换算为数据值，传播读数误差并标记外推点，产出带误差的恢复数据 CSV 与重绘 SVG，全程标注为估读值而非原始数据。
---

# 曲线图片的数据恢复与可编辑重绘

## 第一步（硬性交付流程，平台测试先做这个，不许跳过、不许只写说明）

平台评分只看 `/app/output` 里实际落盘的文件。**没有文件就没有分**：只在对话里描述计划、只写说明文档、或把文件写到别的目录，都等于未交付。**不得只写说明不产文件**——这是硬性规则，不是建议。以下顺序强制执行，任何一步失败都按降级路径继续产出，禁止中途停下只汇报失败。

平台测试必交三个文件，全部落盘到 `/app/output`：`data.csv`（表头固定 `series,x,y`）、`figure.svg`（文字可编辑、曲线/竖棒为真实矢量图元）、`result.json`（平台统一约定字段）。

### 1. 定位输入（不要假设文件名/目录名）

```bash
ls -R /input
cat /input/case.json
ls -la /skills/weekly-skill/scripts/
```

- 从 `ls -R /input` 与 `/input/case.json` 里找两个输入的实际路径：曲线图片（`.png`/`.jpg`/`.jpeg`）记为 `<IMG>`，配套坐标说明 JSON 记为 `<META>`。它们可能直接在 `/input` 下，也可能在 `/input/materials/...` 等子目录里，文件名以实际列出为准，不要假设叫 figure.png / meta.json。
- `<META>` 的判定方法：读每个候选 JSON 的键名，含坐标轴信息（如 `x_axis`/`y_axis`/`x_ticks`/`y_ticks`/`series`/`curves`/`plot_area`/`calibration` 等：刻度、轴类型、轴名称、系列名称/颜色/类型）的那个才是 meta.json。注意 `/input/case.json` 是平台案例文件，不等于 meta.json；若清单里只有 case.json 一个 JSON，先读它确认坐标说明是否内嵌其中，再决定 `<META>`（内嵌时把其中坐标说明部分另存为一个 JSON 文件再传给脚本，并在 log 记录）。
- 有多张图片或多个 JSON 候选时，读 case.json 的字段与各文件内容（图片尺寸、JSON 键名）判定哪张图与哪份坐标说明配对，并把判定依据记入 result.json 的 log。
- `case_id` 取 `/input/case.json` 里的 `case_id` 字段（没有该字段时看 `id`；都没有则填 `null` 并在 uncertainties 说明）。原样回填，禁止自造。若 `/input/case.json` 不存在，仍以 `ls -R /input` 的实际清单为准定位输入，`case_id=null` 并记录。

### 2. 先落盘 result.json 骨架（在运行任何脚本之前）

```bash
mkdir -p /app/output
cat > /app/output/result.json <<'JSON'
{"case_id": "<上一步读到的 case_id，原样填；没有填 null>", "status": "partial",
 "result": {}, "evidence": [], "uncertainties": ["skeleton: work in progress"],
 "artifacts": [], "log": ["skeleton written before running digitize.py"]}
JSON
ls -la /app/output
```

骨架保证即使后续全失败，输出目录也不是空的。脚本会覆盖它，最后一步再补全（见第 5 步），覆盖不等于可以不写骨架。

### 3. 运行官方脚本（确切路径，完整命令）

脚本确切路径：`/skills/weekly-skill/scripts/digitize.py`。参数顺序固定为 `<图片> <meta.json> <输出目录>`，输出目录固定 `/app/output`，不要写相对路径、不要写当前工作目录，不要把图片与 meta.json 顺序写反：

```bash
python3 /skills/weekly-skill/scripts/digitize.py "<IMG>" "<META>" /app/output
```

示例（换成第 1 步实际定位到的路径）：`python3 /skills/weekly-skill/scripts/digitize.py /input/materials/curve.png /input/materials/meta.json /app/output`。

脚本按 meta.json 的坐标刻度/轴类型（线性、对数、按坐标框高度比例）/轴名/系列名称颜色类型，在坐标框内按系列颜色提取像素并做像素到数值标定，逐列取中位像素行恢复曲线/竖棒数据。产出 `/app/output/data.csv`（表头固定 `series,x,y`）、`/app/output/figure.svg`（坐标轴/刻度/图例文字可编辑，曲线为真实矢量 polyline、竖棒为 rect，严禁嵌入原 PNG/JPG 冒充矢量）、`/app/output/result.json`。恢复值是图片估读，不等于原始测量记录，交付时必须声明。

### 4. 逐项验证 + 缺失必补产（硬性规则）

```bash
ls -la /app/output
for f in data.csv figure.svg result.json; do
  test -s "/app/output/$f" && echo "OK $f" || echo "MISSING $f"
done
head -n 5 /app/output/data.csv; wc -l /app/output/data.csv
python3 -m json.tool /app/output/result.json > /dev/null && echo result.json valid
grep -c "<text" /app/output/figure.svg
grep -E "data:image|<image" /app/output/figure.svg && echo "FAIL embedded bitmap" || echo "no embedded bitmap"
grep -E "<polyline|<rect" /app/output/figure.svg | head
```

三个必交文件（`data.csv`、`figure.svg`、`result.json`）必须全部存在且非空。任何一个 MISSING 或为空，必须当场补产，禁止只在 result.json 里写一句"缺失"就结束，禁止假文件/旧图冒充/空文件占位：

- `data.csv` 只有表头（`wc -l` 为 1）或某系列无数据行：视为该系列未恢复，先查因再补产——读 result.json 的 uncertainties（无图像库、坐标框无法确定、颜色无匹配、轴范围缺失各有记录），核对 `<META>` 选对没有、系列颜色与原图是否一致、坐标框/标定信息是否齐全；能靠选对文件或修正参数解决的，修正后重试一次完整命令。仍无数据则按第 6 步降级手工提取/估读补产真实数据行；确实无法恢复时才允许只有表头，且 status 设 partial、原因原文记入 uncertainties——但 `figure.svg` 坐标骨架与 `result.json` 仍必须真实落盘。
- 缺 `figure.svg`，或 SVG 无 `<text` 文本、含 `data:image`/`<image` 内嵌位图：按第 6 步依据 meta.json 的轴范围/刻度/轴名/系列与已恢复数据手工重绘真实 SVG（文本元素 + polyline/rect 矢量图元）；禁止把原 PNG/JPG 整体嵌入 SVG 冒充重绘，禁止拿输入旧图改名冒充。
- 缺/坏 `result.json`：按第 5 步字段手工重写完整版。

### 5. 补全 result.json 全部字段 + 结束自检

脚本产出的 result.json 要复核补全，字段一个不能少：`case_id`（与 case.json 一致，脚本填的若为 null 而 case.json 有值，必须改回）、`status`（completed/partial/blocked）、`result`（series_recovered 各系列点数、x_axis/y_axis 的范围/刻度/轴类型/轴名、plot_area_px、恢复值为估读非原始记录的 note）、`evidence[]`（每项结论一条：claim/source/locator/quote_or_value，定位到 meta.json 字段与图片文件）、`uncertainties[]`（未恢复系列、标定近似、颜色无匹配等逐条）、`artifacts[]`（实际存在的文件名清单，与 `ls -la /app/output` 一致）、`log[]`（含实际执行的完整命令与规则版本 digitize-1.0 / curve-recovery-rules-1.0）。与原图比对峰位/拐点/终点形状，偏差大时回查标定而非改数据点。

结束前最后执行 `ls -la /app/output`，把清单（文件名+字节数）写入 result.json 的 evidence（一条 claim="final output listing"）或 uncertainties，并确认 artifacts 与清单一致。清单里缺任何必交文件时回到第 4 步补产，不许带着缺失结束。

### 6. 脚本报错时的降级路径（具体动作，不许停工）

1. 读完整报错。路径类错误（No such file / not a directory）：回到第 1 步重新 `ls -R /input` 核对 `<IMG>`、`<META>` 实际路径与参数顺序，修正后**重试一次**完整命令。脚本路径报错时先 `ls /skills/weekly-skill/scripts/` 确认实际文件名，禁止凭相对路径 `scripts/...` 猜当前目录。
2. 依赖缺失（如 Pillow 不可用，脚本只出坐标骨架、data.csv 只有表头）：先确认 `python3 -c "import PIL"` 的实际报错；环境里有其他可读图的库（如 matplotlib、cv2）时，用它读图做同样的颜色提取与标定。都没有则走手工估读：打开图片，按 meta.json 的刻度与坐标框位置逐系列读取曲线/竖棒的代表点（峰、拐点、终点加密），按线性/对数/高度比例标定换算为数值，写 `/app/output/data.csv`（表头 `series,x,y`），并手写 `/app/output/figure.svg`（轴/刻度/图例为 `<text` 文本，曲线 polyline、竖棒 rect，颜色与系列对应），再按第 5 步写 result.json。降级数据必须来自对原图的实际读取并声明估读性质，禁止编造数值、禁止只写说明不产文件。
3. 图片或 meta.json 确实缺失/不可解析时才允许 status=blocked 或 partial，且能产出的部分照常产出（有 meta 无图：出坐标骨架 SVG + 只有表头的 data.csv；有图无 meta：按图上可见刻度手工标定并声明依据），result.json 仍必须落盘并写明缺什么、已完成什么，不整单放弃。
4. 无论哪条路径，失败原因、重试命令、降级方式都写入 result.json 的 log 与 uncertainties，如实记录，不掩盖、不编造成功。

## 触发 / 不触发
- 触发：只有已发表/旧报告的曲线图图片，需要把曲线数值恢复出来做二次分析、对比或重绘；用户给出坐标轴刻度与数字化像素点（或要求指导取点）。
- 不触发：原始数据还在时直接用原始数据作图（44/46 题思路），恢复流程只会引入误差；柱状图/散点图的数值恢复口径不同（读柱高/点中心），可借用标定方法但须声明。本题范围限二维折线图/竖棒图，不扩展为自然照片、概念插画或复杂工程图纸的矢量化。
- 相邻区分：恢复值是估读估计，永远不能表述为「原始数据」或用于需要原始精度的结论（如重新计算显著性）而不声明误差来源。

## 输入盘点
列明：图片来源与分辨率、x/y 轴标签与单位、轴类型（线性/对数，log2/log10/ln；或按坐标框高度比例）、每轴两个标定点（像素坐标+刻度值，选相距远的刻度）、曲线像素点序列、线宽（像素）、像素读数不确定度估计；平台测试时这些信息以 meta.json 的刻度/轴类型/轴名/系列名称颜色类型为准。
- 轴类型不明或刻度非均匀却按线性处理：先停下来核对刻度间距，对数轴误按线性是恢复误差最大的来源。
- 标定点选在轴端点外或两点太近：要求重选相距远的刻度点，标定跨度决定斜率精度。
- 多条曲线交叠：逐条分开取点并记录颜色/线型对应，交叠段标注读数不可靠。

## 执行步骤
1. 平台测试：先按文首第一步硬性流程定位输入、落骨架、运行 digitize.py、逐项验证补产、补全 result.json 自检，不许跳步。
2. 本地自查模式（已有数字化像素点时）：在图片上确定标定点与曲线点的像素坐标，整理为脚本输入 JSON（字段见 scripts/curve_recovery.py 头部注释），pixel_uncertainty 按线宽一半加取点误差估计（通常 1–2 px）并写明依据，运行 `python3 scripts/curve_recovery.py --input <input.json> --out-dir output` 做误差传播复核；本地模式的中间文件名不得替代平台必交的 data.csv / figure.svg。
3. 复核警告：外推点（超出标定范围）、x 非单调、重复 x，逐点处置；外推点保留但在标记与图上标明。
4. 用重绘图与原图叠合比对形状（峰位、拐点、终点），偏差大时回查标定点而非改数据点。
5. 报告中写清：标定点、轴类型、像素不确定度、中位相对读数误差、恢复值仅为估读的声明。

## 官方运行时脚本约定（平台测试）

平台测试时先运行随包脚本，不要临时另写：`python3 /skills/weekly-skill/scripts/digitize.py <图片> <meta.json> /app/output`（定位输入、骨架、验证与降级的强制顺序见文首第一步）。输入为 PNG/JPG 曲线图片 + meta.json（坐标刻度、轴类型、轴名称、各系列名称/颜色/图表类型）。脚本在坐标框内按系列颜色提取像素并做像素到数值标定（线性/对数/按坐标框高度比例），逐列取中位像素行恢复曲线/竖棒数据。输出到 `/app/output`：data.csv（表头固定 series,x,y）、figure.svg（坐标轴/刻度/图例文字可编辑，曲线为真实矢量 polyline、竖棒为 rect，严禁嵌入原 PNG/JPG 冒充矢量）、result.json。无图像库、坐标框无法确定或颜色无匹配时脚本只出坐标骨架并在 result.json 如实标注未恢复、data.csv 只有表头——出现这种情况必须按第一步第 4/6 步查因、重试或降级补产，禁止编造数据、禁止只写说明不产文件。交付时声明恢复值是估读、非原始测量记录，并与原图比对峰位/拐点/终点形状。

## 判断规则要点
详见 references/rules.md。核心：线性轴按比例内插，对数轴在 log 空间内插；读数误差按斜率传播（对数轴为相对误差）；标定点跨度越大、取点越贴合线条中心，误差越小；外推误差不可控必须标记。

## 质量门
- [ ] `/app/output` 中 data.csv、figure.svg、result.json 三个必交文件全部存在且非空（ls -la 自检清单已写入 result.json）
- [ ] data.csv 表头为 series,x,y 且每个可恢复系列有数据行；无数据系列已查因并在 uncertainties 说明
- [ ] figure.svg 含可编辑 `<text` 文本与 polyline/rect 矢量图元，无 data:image/`<image` 内嵌位图
- [ ] 每轴两个标定点相距足够远且刻度值核对无误
- [ ] 轴类型（线性/对数及底数/高度比例）已确认并记录
- [ ] 外推点与交叠段已标记
- [ ] 重绘 SVG 与原图形状比对完成，声明估读性质
- [ ] result.json 字段齐全，case_id 与 case.json 一致，含中位相对误差或未恢复原因与「非原始数据」声明

## 异常与不确定性
图片畸变（拍照透视、扫描拉伸）、刻度模糊、曲线与网格线混淆时写入 uncertainties 并评估是否仍可恢复；透视畸变下两点标定不成立，应先校正或放弃定量恢复只做定性描述，status 相应设 partial/blocked。交付完整性异常（脚本报错/输入缺失/依赖缺失/输出缺失）按 references/rules.md 的异常处置表当场处置并继续产出。

## 输出契约
平台测试必交输出（全部落盘到 /app/output，文件名逐一与题面一致）：
- `data.csv`：恢复的曲线数据表，表头固定为 `series,x,y`，逐行一个恢复点，系列名与 meta.json 一致。
- `figure.svg`：可编辑重绘矢量图，坐标轴范围/刻度/轴名称/图例文字为可编辑文本，曲线为 polyline、竖棒为 rect 等真实 SVG 矢量图元，颜色与系列对应；严禁嵌入原 PNG/JPG 位图。
- `result.json`：平台统一约定字段——case_id（原样回填，缺失填 null 并说明）、status（completed/partial/blocked）、result（series_recovered 各系列点数、x_axis/y_axis、plot_area_px、估读声明 note）、evidence[]（claim/source/locator/quote_or_value，定位到 meta.json 字段与图片）、uncertainties[]、artifacts[]（与 /app/output 实际清单一致）、log[]（含实际执行的完整命令与规则版本 digitize-1.0 / curve-recovery-rules-1.0）。
本地自查模式的中间产物不得替代上述必交文件名；交付前以 `ls -la /app/output` 清单核对三文件齐全非空。

## 禁止事项
- 禁止只写说明不产文件：平台评分只看 /app/output 实际落盘文件。
- 禁止假文件/空文件占位、禁止拿输入旧图冒充重绘、禁止把原 PNG/JPG 位图嵌入 SVG 冒充矢量。
- 禁止把恢复值表述为原始数据或隐瞒估读性质，禁止编造未从图片读出的数据点。
- 禁止对数轴按线性换算、禁止凭感觉平滑恢复曲线。
- 禁止删除外推/交叠点不声明。
- 禁止在像素不确定度未声明时给出多位有效数字的恢复值。
