---
name: figure-export-file-check
description: 科研图规范导出与文件检查：按目标媒介（印刷/屏幕）核查图文件命名、栏宽尺寸、DPI 与像素尺寸换算、字体嵌入与最小字号、颜色模式，产出逐图 pass/warn/fail 清单报告，并可解析真实 SVG 文本核查。
---

# 规范导出与文件检查

## 第一步（硬性交付流程，平台测试先做这个，不许跳过、不许只写说明）

平台评分只看 `/app/output` 里实际落盘的文件。**没有文件就没有分**：只在对话里描述计划、只写说明文档、或把文件写到别的目录，都等于未交付。**不得只写说明不产文件**——这是硬性规则，不是建议。以下顺序强制执行，任何一步失败都按降级路径继续产出，禁止中途停下只汇报失败。

平台测试必交三个文件，全部落盘到 `/app/output`：按要求文件 `file_name` 字段指定名称与格式导出的图文件（TIFF/PDF/EPS）、`preflight.json`（逐项 required/measured/pass 并以 all_pass 汇总）、`result.json`（平台统一约定字段）。图文件名以要求.json 的 `file_name` 为准，不要假设叫 figure.tiff 之类。

### 1. 定位输入 + 读出目标图文件名（不要假设文件名/目录名）

```bash
ls -R /input
cat /input/case.json
ls -la /skills/weekly-skill/scripts/
```

- 从 `ls -R /input` 与 `/input/case.json` 里找两个输入的实际路径：技术要求配置文件 JSON 记为 `<REQ>`，平台提供的作图脚本 Python 文件记为 `<ART>`。它们可能直接在 `/input` 下，也可能在 `/input/materials/...` 等子目录里，文件名以实际列出为准。
- `<REQ>` 的判定方法：读每个候选 JSON 的键名，含 `file_name` 以及格式/物理尺寸/分辨率/颜色模式/压缩/字体/透明度/线宽/文件大小限制等导出要求的那个才是要求.json。注意 `/input/case.json` 是平台案例文件，不等于要求.json；若清单里只有 case.json 一个 JSON，先读它确认要求是否内嵌其中，再决定 `<REQ>`（内嵌时把要求部分另存为一个 JSON 文件再传给脚本，并在 log 记录）。
- `<ART>` 的判定方法：`.py` 文件且含 `def make_figure`（返回 matplotlib Figure）；多个 .py 候选时用 `grep -l "def make_figure" <候选...>` 筛出作图脚本，不要把包内脚本或工具脚本误当作图脚本。判定依据记入 result.json 的 log。
- 读出目标图文件名 `<TARGET>`：读 `<REQ>` 全文找 `file_name` 字段（可能嵌套在子对象里），其值即必交图文件名（含扩展名，如 `figure.tiff`/`fig1.pdf`）。可用命令辅助：`grep -o '"file_name"[[:space:]]*:[[:space:]]*"[^"]*"' "<REQ>"`；grep 无结果时手工读 JSON 全文找等价字段并记录。若要求里确实没有 file_name，脚本默认导出 `figure.tiff`，此时 `<TARGET>` 按 `figure.tiff` 验证并把"file_name 缺失、用默认名"记入 uncertainties。运行后验证对象是 `/app/output/<TARGET>` 本身，不是任何其他名字的图文件。
- `case_id` 取 `/input/case.json` 里的 `case_id` 字段（没有该字段时看 `id`；都没有则填 `null` 并在 uncertainties 说明）。原样回填，禁止自造。若 `/input/case.json` 不存在，仍以 `ls -R /input` 的实际清单为准定位输入，`case_id=null` 并记录。

### 2. 先落盘 result.json 骨架（在运行任何脚本之前）

```bash
mkdir -p /app/output
cat > /app/output/result.json <<'JSON'
{"case_id": "<上一步读到的 case_id，原样填；没有填 null>", "status": "partial",
 "result": {}, "evidence": [], "uncertainties": ["skeleton: work in progress"],
 "artifacts": [], "log": ["skeleton written before running export_artwork.py"]}
JSON
ls -la /app/output
```

骨架保证即使后续全失败，输出目录也不是空的。脚本会覆盖它，最后一步再补全（见第 5 步），覆盖不等于可以不写骨架。

### 3. 运行官方脚本（确切路径，完整命令）

脚本确切路径：`/skills/weekly-skill/scripts/export_artwork.py`。参数顺序固定为 `<要求.json> <作图脚本.py> <输出目录>`，输出目录固定 `/app/output`，不要写相对路径、不要写当前工作目录，不要把要求.json 与作图脚本顺序写反：

```bash
python3 /skills/weekly-skill/scripts/export_artwork.py "<REQ>" "<ART>" /app/output
```

示例（换成第 1 步实际定位到的路径）：`python3 /skills/weekly-skill/scripts/export_artwork.py /input/materials/requirements.json /input/materials/make_artwork.py /app/output`。

作图脚本由平台提供、含 make_figure() 返回 matplotlib Figure；脚本按要求.json 的 file_name/格式（TIFF/PDF/EPS）/物理尺寸/分辨率/颜色模式/压缩/字体/透明度导出（矢量字体保留 Type42 文本，CMYK TIFF 经 PIL 转换并声明），再对真实生成文件实测预检。产出 `/app/output/<TARGET>`（file_name 指定名的图文件）、`/app/output/preflight.json`（逐项 required/measured/pass 并以 all_pass 汇总）、`/app/output/result.json`。无法实测的指标（如最小线宽）measured/pass 填 null 并说明，禁止谎报通过。

### 4. 逐项验证 + 缺失必补产（硬性规则）

```bash
ls -la /app/output
test -s "/app/output/<TARGET>" && echo "OK <TARGET>" || echo "MISSING <TARGET>"
for f in preflight.json result.json; do
  test -s "/app/output/$f" && echo "OK $f" || echo "MISSING $f"
done
python3 -m json.tool /app/output/preflight.json > /dev/null && echo preflight.json valid
python3 -m json.tool /app/output/result.json > /dev/null && echo result.json valid
cat /app/output/preflight.json
```

三个必交文件（`<TARGET>` 图文件、`preflight.json`、`result.json`）必须全部存在且非空，图文件名必须与要求.json 的 file_name 逐字一致。任何一个 MISSING 或为空，必须当场补产，禁止只在 result.json 里写一句"缺失"就结束，禁止假文件/旧图冒充/空文件占位：

- 缺 `<TARGET>` 或图文件名与 file_name 不一致：先核对 `<REQ>`、`<ART>` 是否选对、参数顺序是否写反、`<TARGET>` 是否读错；修正后重试一次完整命令。若导出的图文件名字不对（如默认名），不要简单改名了事——先确认 file_name 真实值，改名只允许在文件内容确为按要求导出的真实图、且仅文件名偏差时进行，并在 log 记录。重试仍无图文件则按第 6 步降级手工导出真实图文件。
- 缺/坏 `preflight.json`：对 `/app/output/<TARGET>` 真实文件实测后手工写：逐项 `{"item","required","measured","pass"}`（required 来自要求.json，measured 来自对生成文件的实际读取：文件大小、格式、像素尺寸/DPI/颜色模式或 PDF MediaBox/EPS BoundingBox/字体），`all_pass` 为各项 pass 的汇总；无法实测的指标 measured/pass 填 null 并说明，禁止谎报通过。
- 缺/坏 `result.json`：按第 5 步字段手工重写完整版。
- preflight 有 pass=false 的项：先按要求调整导出参数重跑脚本修复（如尺寸/DPI/颜色模式），修复后重新实测；确实修不了的如实保留 false 并在 uncertainties 说明，禁止改报告数值冒充通过。

### 5. 补全 result.json 全部字段 + 结束自检

脚本产出的 result.json 要复核补全，字段一个不能少：`case_id`（与 case.json 一致，脚本填的若为 null 而 case.json 有值，必须改回）、`status`（completed/partial/blocked）、`result`（file=<TARGET>、all_pass、checks 逐项 required/measured/pass、measured 实测汇总）、`evidence[]`（每项结论一条：claim/source/locator/quote_or_value，定位到要求.json 字段与对生成文件的实测值）、`uncertainties[]`（无法实测项、CMYK 转换、file_name 缺失等逐条）、`artifacts[]`（实际存在的文件名清单，与 `ls -la /app/output` 一致，含 <TARGET>、preflight.json、result.json）、`log[]`（含实际执行的完整命令与规则版本 export-preflight-1.0 / figure-export-rules-1.0）。复核 preflight.json 的 measured 确实来自真实生成文件（抽查文件大小、尺寸与 ls/实测一致），不一致先修正再交付。

结束前最后执行 `ls -la /app/output`，把清单（文件名+字节数）写入 result.json 的 evidence（一条 claim="final output listing"）或 uncertainties，并确认 artifacts 与清单一致、`<TARGET>` 在清单中且非空。清单里缺任何必交文件时回到第 4 步补产，不许带着缺失结束。

### 6. 脚本报错时的降级路径（具体动作，不许停工）

1. 读完整报错。路径类错误（No such file / not a directory）：回到第 1 步重新 `ls -R /input` 核对 `<REQ>`、`<ART>` 实际路径与参数顺序，修正后**重试一次**完整命令。脚本路径报错时先 `ls /skills/weekly-skill/scripts/` 确认实际文件名，禁止凭相对路径 `scripts/...` 猜当前目录。
2. 作图脚本报错（无 make_figure、导入失败、绘图异常）：先确认 `<ART>` 选对（grep make_figure）；是作图脚本自身的问题时，读报错定位后做最小修复（如补导入、改路径）再重试，并在 log 记录改了什么；不改图稿的科学内容与数据。仍失败则手工降级：直接在 python3 里导入 `<ART>` 的 make_figure()，按要求.json 的 file_name/格式/物理尺寸（英寸=mm/25.4）/dpi/透明度/压缩调用 `fig.savefig("/app/output/<TARGET>", ...)` 真实导出，再对生成文件实测写 preflight.json 与 result.json。
3. 依赖缺失（matplotlib/PIL 不可用）：先确认 `python3 -c "import matplotlib"`、`python3 -c "import PIL"` 的实际报错。matplotlib 缺失且无替代绘图库时，图文件确实无法真实生成——此时 preflight.json 与 result.json 仍必须落盘（preflight 逐项 measured=null/pass=null 并写明 export_error，status=blocked），禁止伪造图文件、禁止拿旧图改名冒充、禁止空文件占位；能在现有库下导出的格式照常导出，不整单放弃。
4. 要求.json 或作图脚本确实缺失/不可解析时才允许 status=blocked 或 partial，且能产出的部分照常产出，result.json 与 preflight.json 仍必须落盘并写明缺什么、已完成什么。
5. 无论哪条路径，失败原因、重试命令、降级方式都写入 result.json 的 log 与 uncertainties，如实记录，不掩盖、不编造成功；未在外部软件实测不得声称兼容，禁止把改 dpi 标签或插值放大说成原生高分辨率。

## 触发 / 不触发
- 触发：投稿/交付前检查一组图文件是否符合期刊或交付规范；决定导出格式、尺寸、DPI；核查 SVG/PDF 是否矢量、字体是否嵌入、命名是否规范；平台测试时按要求.json 导出图稿并预检。
- 不触发：图的内容对错（数据与结论）、美学改版、把位图描摹成矢量冒充原始矢量图、新增科学数据分析或重新设计科研内容；本包查文件规范与导出，不改数据。
- 相邻区分：目标期刊规范未知时用通用默认值（单栏 85 mm、双栏 175 mm、照片 300 dpi、线条图 600 dpi、最小字号 7 pt）并声明是默认值，拿到作者指南后以其为准重跑；平台测试时以要求.json 为准，不用默认值替代。

## 输入盘点
平台测试：要求.json 的 file_name、格式、物理尺寸、分辨率、颜色模式、压缩方式、字体、透明度、线宽与文件大小限制逐项登记；作图脚本确认含 make_figure()。本地清单检查时逐图列：文件名、类型（lineart 线条图/photo 照片/mixed 混合）、导出宽高 mm、DPI（位图必填）、颜色模式（RGB/CMYK/灰度）、字体是否嵌入（未知填 null）、最小字号 pt；目标规范：媒介 print/screen、栏宽、DPI 门槛、最小字号。
- 尺寸只给了像素没给 mm/DPI：无法判断印刷尺寸，标记缺失并要求补齐，不猜。
- 字体嵌入状态未知：填 null 得 warn 并给出核查方法，不默认通过。
- 有真实 SVG 文件时用 --svg 解析其尺寸属性、文本元素与内嵌位图。

## 执行步骤
1. 平台测试：先按文首第一步硬性流程定位输入并读出 file_name、落骨架、运行 export_artwork.py、逐项验证补产、补全 result.json 自检，不许跳步。
2. 本地清单检查模式：把清单整理为脚本输入 JSON（字段见 scripts/figure_export_check.py 头部注释），运行 `python3 scripts/figure_export_check.py --input <input.json> --out-dir output`，有 SVG 时加 `--svg <file.svg>`；本地模式的中间文件名不得替代平台必交的图文件/preflight.json。
3. 逐图处置 fail/warn：改名、改导出尺寸、提高 DPI、嵌字体、转颜色模式；每项修复后重跑直到 fail 清零或显式接受并记录理由。
4. 核对像素尺寸换算：px = mm/25.4×DPI，确认导出软件里像素数与清单一致。
5. 交付文件列表与正文引用（Fig. 1 等）逐一对应，图文件名与要求 file_name 一致。

## 官方运行时脚本约定（平台测试）

平台测试时先运行随包脚本，不要临时另写：`python3 /skills/weekly-skill/scripts/export_artwork.py <要求.json> <作图脚本.py> /app/output`（定位输入、读 file_name、骨架、验证与降级的强制顺序见文首第一步）。作图脚本由平台提供、含 make_figure() 返回 matplotlib Figure；脚本按要求.json 的 file_name/格式（TIFF/PDF/EPS）/物理尺寸/分辨率/颜色模式/压缩/字体/透明度导出（矢量字体保留 Type42 文本，CMYK TIFF 经 PIL 转换并声明），再对真实生成文件实测预检。输出到 `/app/output`：按 file_name 命名的图文件、preflight.json（逐项 required/measured/pass 并以 all_pass 汇总）、result.json。无法实测的指标（如最小线宽）measured/pass 填 null 并说明，禁止谎报通过；禁止把改 dpi 标签或插值放大说成原生高分辨率；未在外部软件实测不得声称兼容。matplotlib 缺失或导出失败时按第一步第 4/6 步查因、重试或降级，禁止只写说明不产文件、禁止伪造图文件。

## 判断规则要点
详见 references/rules.md。核心：线条图优先矢量（PDF/SVG/EPS），位图线条图 600 dpi、照片 300 dpi；尺寸按最终印刷栏宽导出，缩小导出会等比缩小字号与线宽；印刷 CMYK、屏幕 sRGB；字体嵌入或转曲二选一并验证。

## 质量门
- [ ] `/app/output` 中 <TARGET> 图文件、preflight.json、result.json 三个必交文件全部存在且非空（ls -la 自检清单已写入 result.json）
- [ ] 图文件名与要求.json 的 file_name 逐字一致，格式为要求指定的 TIFF/PDF/EPS
- [ ] preflight.json 逐项含 required/measured/pass 且 measured 来自对真实生成文件的实测，all_pass 与逐项一致；无法实测项为 null 并说明
- [ ] 宽高 mm 与要求一致（最终尺寸），位图 DPI 达标且像素尺寸换算一致
- [ ] 颜色模式、压缩、透明度与要求一致；CMYK 转换已声明
- [ ] 矢量格式字体信息保留并已实测（非未知状态交付）
- [ ] result.json 字段齐全，case_id 与 case.json 一致

## 异常与不确定性
期刊规范未提供、字体嵌入无法核查、SVG 内嵌位图分辨率不明时写入 uncertainties；SVG 本身默认不嵌字体，最终 PDF/EPS 导出后须再验一次并在报告中声明这一限制。交付完整性异常（脚本报错/输入缺失/依赖缺失/输出缺失）按 references/rules.md 的异常处置表当场处置并继续产出。

## 输出契约
平台测试必交输出（全部落盘到 /app/output，文件名逐一与题面一致）：
- 按要求.json 的 `file_name` 字段指定名称与格式导出的图文件（TIFF、PDF 或 EPS）：物理尺寸、分辨率、颜色模式、压缩、字体、透明度按要求，文件能正常读取/渲染、图文完整无裁切。
- `preflight.json`：预检报告，逐项含 required（要求值）、measured（对真实生成文件的实测结果）、pass（单项是否通过），并以 all_pass 汇总各项是否全部通过；无法实测项 measured/pass 为 null 并说明。
- `result.json`：平台统一约定字段——case_id（原样回填，缺失填 null 并说明）、status（completed/partial/blocked）、result（file、all_pass、checks、measured）、evidence[]（claim/source/locator/quote_or_value，定位到要求.json 字段与实测值）、uncertainties[]、artifacts[]（与 /app/output 实际清单一致）、log[]（含实际执行的完整命令与规则版本 export-preflight-1.0 / figure-export-rules-1.0）。
本地清单检查模式的中间产物不得替代上述必交文件名；交付前以 `ls -la /app/output` 清单核对三文件齐全非空、图文件名与 file_name 一致。

## 禁止事项
- 禁止只写说明不产文件：平台评分只看 /app/output 实际落盘文件。
- 禁止假文件/空文件占位、禁止拿旧图改名冒充按要求导出的图文件、禁止伪造 preflight 实测数值或谎报通过。
- 禁止把低清位图放大/改 DPI 元数据冒充高清（像素数不变不算达标），禁止把插值放大说成原生高分辨率。
- 禁止文件名与要求 file_name 不一致就交付；本地模式禁止文件名带空格与版本词（如 final2）。
- 禁止字体未嵌且未声明就交付矢量图；未在外部软件实测不得声称兼容。
- 禁止用默认规范冒充目标期刊规范/要求.json 不声明。
