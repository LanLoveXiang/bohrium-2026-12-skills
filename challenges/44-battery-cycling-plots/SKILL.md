---
name: battery-cycling-plots
description: 电池充放电循环数据作图与核查：由逐循环充/放电容量重算库仑效率与容量保持率，标记异常循环，产出容量-电压曲线与保持率/CE 双联可编辑 SVG 及指标表。
---

# 电池充放电与循环性能作图

## 第一步（硬性交付流程，平台测试先做这个，不许跳过、不许只写说明）

平台评分只看 `/app/output` 里实际落盘的文件。**没有文件就没有分**：只在对话里描述计划、只写说明文档、或把文件写到别的目录，都等于未交付。以下顺序强制执行，任何一步失败都按降级路径继续产出，禁止中途停下只汇报失败。

### 1. 定位输入（不要假设文件名）

```bash
ls -R /input
cat /input/case.json
ls -la /skills/weekly-skill/scripts/
```

- 从 `ls -R /input` 与 `/input/case.json` 里找两个输入的实际路径：电池测试记录 CSV（`.csv`）记为 `<CSV>`，作图配置/要求 JSON（`.json`，含活性物质量、目标循环、保持率基准、容量类型、库仑效率定义、目标图宽等）记为 `<CFG>`。它们可能直接在 `/input` 下，也可能在 `/input/materials/...` 子目录里，文件名以实际列出为准，不要假设叫 data.csv / config.json。注意 `/input/case.json` 是平台案例文件，不等于作图配置；若清单里只有 case.json 一个 JSON，先读它确认配置是否内嵌其中，再决定 `<CFG>`。
- 有多个 CSV/JSON 候选时，读 case.json 的字段与各文件头几行（CSV 表头、JSON 键名）来判定哪个是测试记录、哪个是作图配置，并把判定依据记入 result.json 的 log。
- `case_id` 取 `/input/case.json` 里的 `case_id` 字段（没有该字段时看 `id`；都没有则填 `null` 并在 uncertainties 说明）。原样回填，禁止自造。

### 2. 先落盘 result.json 骨架（在运行任何脚本之前）

```bash
mkdir -p /app/output
cat > /app/output/result.json <<'JSON'
{"case_id": "<上一步读到的 case_id，原样填；没有填 null>", "status": "partial",
 "result": {}, "evidence": [], "uncertainties": ["skeleton: work in progress"],
 "artifacts": [], "log": ["skeleton written before running plot_cycles.py"]}
JSON
ls -la /app/output
```

骨架保证即使后续全失败，输出目录也不是空的。脚本会覆盖它，最后一步再补全（见第 5 步），覆盖不等于可以不写骨架。

### 3. 运行官方脚本（确切路径，完整命令）

脚本确切路径：`/skills/weekly-skill/scripts/plot_cycles.py`。参数顺序固定为 `<数据.csv> <要求.json> <输出目录>`，输出目录固定 `/app/output`，不要写相对路径、不要写当前工作目录，不要把 CSV 与 JSON 顺序写反：

```bash
python3 /skills/weekly-skill/scripts/plot_cycles.py "<CSV>" "<CFG>" /app/output
```

示例（换成第 1 步实际定位到的路径）：`python3 /skills/weekly-skill/scripts/plot_cycles.py /input/materials/cycling.csv /input/materials/plot_config.json /app/output`。

脚本严格按 `<CFG>` 口径：活性物质量及单位换算比容量、指定容量类型与保持率基准算保持率、指定库仑效率定义算 CE、目标图宽出图；缺失循环/缺值不补造。产出 `/app/output/figure.svg`（必交）、`metrics.csv`（逐循环指标，可手算回溯）、`result.json`（必交）。PNG 只是可选预览，不作为必要输出，有余力可另行导出 figure.png，但不得为它耽误必交文件。

### 4. 逐项验证 + 缺失必补产（硬性规则）

```bash
ls -la /app/output
for f in figure.svg result.json metrics.csv; do
  test -s "/app/output/$f" && echo "OK $f" || echo "MISSING $f"
done
python3 -m json.tool /app/output/result.json > /dev/null && echo result.json valid
head -c 200 /app/output/figure.svg; head -n 5 /app/output/metrics.csv
```

`figure.svg` 与 `result.json` 是题面必交，`metrics.csv` 是脚本约定产出——三者都必须存在且非空。任何一个 MISSING 或为空，必须当场补产，禁止只在 result.json 里写一句"缺失"就结束：

- 缺 `figure.svg` 或 `metrics.csv`：按第 6 步降级重绘/重算后真实生成（数值来自 CSV 与配置，见下），降级版 SVG/CSV 也要真实落盘，不得只写说明不产文件。
- 缺/坏 `result.json`：按第 5 步字段手工重写完整版。
- SVG 必须含可编辑文本、轴标签带单位、图例可区分充/放电与保持率/CE；打开检查文本内容（grep 轴标签与图例词），只有空壳 `<svg></svg>` 视为未产出，须重绘。

### 5. 补全 result.json 全部字段 + 结束自检

脚本产出的 result.json 要复核补全，字段一个不能少：`case_id`（与 case.json 一致，脚本填的若为 null 而 case.json 有值，必须改回）、`status`（completed/partial/blocked）、`result`（cycles_plotted、参考/基准循环、CE 定义、容量类型、活性物质量换算、首末保持率、缺号循环、逐循环 metrics）、`evidence[]`（结论定位到 CSV 文件与循环号、配置字段，含原始容量值）、`uncertainties[]`（缺号/缺值/口径假设逐条）、`artifacts[]`（实际存在的文件名清单）、`log[]`（含实际执行的完整命令与规则版本 battery-rules-1.0）。抽查 2–3 个循环，用 metrics.csv 原始容量手算 CE/保持率与图上标注对账，不一致先修再交付。

结束前最后执行 `ls -la /app/output`，把清单（文件名+字节数）写入 result.json 的 evidence（一条 claim="final output listing"）或 uncertainties，并确认 artifacts 与清单一致。清单里缺任何必交文件时回到第 4 步补产，不许带着缺失结束。

### 6. 脚本报错时的降级路径（具体动作，不许停工）

1. 读完整报错。路径/参数类错误（No such file、参数个数不对）：回到第 1 步重新 `ls -R /input` 核对 `<CSV>`、`<CFG>` 实际路径与顺序，修正后**重试一次**完整命令。脚本路径报错时先 `ls /skills/weekly-skill/scripts/` 确认实际文件名。
2. 重试仍失败，或列名/解析类报错：先看 CSV 表头与配置 JSON 键名，判断是列名变体还是文件选错；能靠选对文件解决的换文件重试一次。仍失败则改走手工降级——直接读 CSV 逐循环充/放电容量与配置（质量、基准、容量类型、CE 定义），逐循环重算比容量/CE/保持率（缺值留空不补造），手写双联 SVG（比容量-循环 + 保持率/CE-循环，轴标签带单位、图例齐全）到 `/app/output/figure.svg`，逐循环指标写 `/app/output/metrics.csv`，再按第 5 步写 result.json；也可把整理出的逐循环数据喂给包内 `battery_plot.py` 辅助出图，但最终文件名必须是 figure.svg/metrics.csv。降级版数值必须来自给定 CSV 与配置，不得凭空编数、不得只写说明不产文件。
3. CSV 或配置确实缺失/不可读时才允许 status=blocked 或 partial，且 result.json 仍必须落盘并写明缺什么、已完成什么；能从现有材料算出的部分照常产出 figure.svg/metrics.csv，不整单放弃。
4. 无论哪条路径，失败原因、重试命令、降级方式都写入 result.json 的 log 与 uncertainties，如实记录，不掩盖、不编造成功。


## 触发 / 不触发
- 触发：用户给出逐循环充/放电容量（mAh 或 mAh/g）、容量-电压曲线点、倍率/长循环数据，要求作图、算保持率或库仑效率（CE）、找异常循环、整理成投稿图。
- 不触发：电化学阻抗（EIS）拟合、CV 峰归属、材料合成方案——这些需要另外的模型与判断，不在本包内硬套；只有图片没有数据时转曲线数据恢复流程（47 题思路），不得凭图估读后冒充原始数据。
- 相邻区分：若问题是「这块电池为什么衰减」，本包只提供可核查的图与指标，机理结论必须标注为推测并另行论证。

## 输入盘点
先列清单再动手：文件清单、电芯标识、容量单位（mAh 还是 mAh/g，比容量须有活性物质质量来源）、每个循环的充/放电容量、曲线点（如有）、电压窗口、CE 定义方向、保持率参考循环。
- CE 方向不明：默认 discharge/charge（全电池常用），但半电池或特殊协议可能相反，必须在输出中显式写明所用约定并记入 uncertainties，禁止默认后不声明。
- 参考循环未指定：默认首个有放电容量的循环；若首圈是化成（formation）圈，提示改用化成后首圈作参考，并说明两者保持率数值差异。
- 缺曲线点：只做保持率/CE 图，SVG 左图明确写「无曲线点」，不虚构曲线形状。
- 单位混杂（有的循环 mAh、有的 mAh/g）：停下来对齐单位，不直接拼接。

## 执行步骤
1. 盘点并把原始数据整理为脚本输入 JSON（字段见 scripts/battery_plot.py 头部注释），原始文件不覆盖。
2. 运行 `python3 scripts/battery_plot.py --input <input.json> --out-dir output`，得到 metrics.json、metrics.csv、cycling.svg。
3. 复核脚本标记的异常循环（CE>100.5%、CE<80%、保持率>102%、相邻循环容量跳变>10%、电压越出声明窗口、缺号循环），逐条给出可能原因与处置（保留并标注 / 回查原始记录 / 无法判定），不删除、不平滑。
4. 检查 SVG：左图实线充电、虚线放电，图例含循环号；右图保持率与 CE 分色，异常点黑圈并带 title 说明；轴标签含单位。
5. 写 result.json 与图注草稿：图注必须写清参考循环、CE 定义、异常循环处置。

## 官方运行时脚本约定（平台测试）

平台测试时先运行随包脚本，不要临时另写：`python3 /skills/weekly-skill/scripts/plot_cycles.py <数据.csv> <要求.json> /app/output`（定位输入、骨架、验证与降级的强制顺序见文首第一步）。脚本识别充/放电工步与循环（支持逐循环汇总行与逐工步记录两种 CSV），严格按要求.json 的活性物质量及单位换算比容量、按指定容量类型与保持率基准算保持率、按指定库仑效率定义算 CE、按目标图宽出图；缺失循环/缺值不补造，缺号与缺值写入 result.json uncertainties。输出：figure.svg（比容量-循环与保持率/CE 双联图，文字可编辑）、metrics.csv（逐循环原始容量与指标，可手算回溯）、result.json。运行后抽查 2-3 个循环的 CE/保持率手算复核，并确认图上标注与 metrics 一致。

## 判断规则要点
详见 references/rules.md。核心：CE 与保持率一律由原始容量重算，不抄用户给的百分比；首圈 CE 低（SEI 形成）是常态不算异常；CE>100% 先查约定方向与充放电配对（静置步、跨圈配对），再谈机理；保持率>100% 多为参考圈选在活化前。

## 质量门
- [ ] 每个循环的 CE、保持率能由 metrics.csv 原始容量手算复现
- [ ] 参考循环与 CE 约定在图、表、图注三处一致
- [ ] 异常循环全部有处置说明，无静默删除/平滑
- [ ] 缺号循环已列出（missing_cycle_numbers）
- [ ] SVG 为可编辑文本，轴标签带单位，图例可区分充/放电
- [ ] 比容量单位有质量来源，或已声明为绝对容量

## 异常与不确定性
缺容量、单位不明、CE 约定不明、曲线点与容量对不上（如曲线终点容量≠该圈容量）时，逐条写入 uncertainties 并把 status 设为 partial；能算的部分照常交付。曲线终点与容量不一致时以容量表为准作指标，曲线仅作形状展示并标注差异。

## 输出契约
平台测试必交输出（全部落盘到 /app/output）：figure.svg（可编辑双联图）、result.json，脚本另产 metrics.csv（逐循环指标）一并交付；PNG 仅可选预览。本地模式产 cycling.svg、metrics.csv、metrics.json、result.json，但不得用 cycling.svg 替代平台必交的 figure.svg 文件名。
result.json 字段：case_id（原样回填，缺失填 null 并说明）、result（cell_id、循环数、参考循环、CE 约定、首末保持率、flagged_cycles）、evidence（每条结论定位到输入文件与循环号，含原始容量值）、status（completed/partial/blocked）、uncertainties、artifacts、log（含脚本调用与规则版本 battery-rules-1.0）。

## 禁止事项
- 禁止捏造或补齐缺失循环的容量；缺号就报缺号。
- 禁止为让曲线好看而删异常点、平滑数据或改参考循环不声明。
- 禁止把估读自图片的数值当原始数据作图。
- 禁止只报保持率不报参考循环与原始容量。
