---
name: xrd-figure-check-repair
description: 对 XRD 图稿做数据自查（2θ 范围、步长均匀性、重复点、负强度）与峰位标注核对，并以原始数据点重绘可编辑 SVG；适用于 XRD 图投稿前自查与标注错位修复。
---

# XRD 图稿自查与修复

## 第一步（硬性交付流程，平台测试先做这个，不许跳过、不许只写说明）

平台评分只看 `/app/output` 里实际落盘的文件。**没有文件就没有分**：只在对话里描述计划、只写说明文档、或把文件写到别的目录，都等于未交付。以下顺序强制执行，任何一步失败都按降级路径继续产出，禁止中途停下只汇报失败。

### 1. 定位输入（不要假设文件名/目录名）

```bash
ls -R /input
cat /input/case.json
ls -la /skills/weekly-skill/scripts/
```

- 从 `ls -R /input` 与 `/input/case.json` 里找图稿包目录：即同时含 `figure.svg` 与 `data.json` 的那个目录（可能就是 `/input` 本身，也可能是 `/input/materials/...` 下的某个子目录，名字以实际列出为准）。记为 `<PKG>`。包内应有 `figure.svg`、`figure.png`、`data.json`、`tools/svg2png.py`；缺哪项先记下，不要因此停工。
- `case_id` 取 `/input/case.json` 里的 `case_id` 字段（没有该字段时看 `id`；都没有则填 `null` 并在 uncertainties 说明）。原样回填，禁止自造。
- 若 `/input/case.json` 不存在，仍以 `ls -R /input` 的实际清单为准定位 `<PKG>`，`case_id=null` 并记录。

### 2. 先落盘 result.json 骨架（在运行任何脚本之前）

```bash
mkdir -p /app/output
cat > /app/output/result.json <<'JSON'
{"case_id": "<上一步读到的 case_id，原样填；没有填 null>", "status": "partial",
 "result": {}, "evidence": [], "uncertainties": ["skeleton: work in progress"],
 "artifacts": [], "log": ["skeleton written before running fix_figure.py"]}
JSON
ls -la /app/output
```

骨架保证即使后续全失败，输出目录也不是空的。脚本会覆盖它，最后一步再补全（见第 5 步），覆盖不等于可以不写骨架。

### 3. 运行官方脚本（确切路径，完整命令）

脚本确切路径：`/skills/weekly-skill/scripts/fix_figure.py`。输出目录固定 `/app/output`，不要写相对路径、不要写当前工作目录：

```bash
python3 /skills/weekly-skill/scripts/fix_figure.py "<PKG>" /app/output
```

示例（`<PKG>` 换成第 1 步实际定位到的目录）：`python3 /skills/weekly-skill/scripts/fix_figure.py /input/materials/xrd-package /app/output`。

脚本以 `<PKG>/data.json` 为唯一依据，只修峰位标签/样品名/PDF 卡片号/图例颜色对应错误，不动实验曲线数据与位置；产出 `/app/output/figure.svg`、`figure.png`（调用 `<PKG>/tools/svg2png.py` 重新导出）、`issues.json`、`result.json`。

### 4. 逐项验证 + 缺失必补产（硬性规则）

```bash
ls -la /app/output
for f in figure.svg figure.png issues.json result.json; do
  test -s "/app/output/$f" && echo "OK $f" || echo "MISSING $f"
done
python3 -m json.tool /app/output/issues.json > /dev/null && echo issues.json valid
python3 -m json.tool /app/output/result.json > /dev/null && echo result.json valid
head -c 200 /app/output/figure.svg
```

四个文件（`figure.svg`、`figure.png`、`issues.json`、`result.json`）必须全部存在且非空。任何一个 MISSING 或为空，必须当场补产，禁止只在 result.json 里写一句"缺失"就结束：

- 缺 `figure.svg`：把 `<PKG>/figure.svg` 复制到 `/app/output/figure.svg`，再按 `data.json` 手工修正其中确证的错误文本/图例颜色（只改确证错误，曲线 path/polyline 数据一个字符不动）；若连输入 SVG 都没有，则依据 `data.json` 的样品/峰位数据用包内 `xrd_check.py` 或手写 SVG 重绘（数值全部来自 data.json）。
- 缺 `issues.json`：手工写 JSON 数组，逐项 `{"element","issue","before","after","basis","fixed"}`，与对 SVG 的实际改动一一对应；确实无问题时写 `[]` 并在 result.json 说明已核对的样品/峰位/卡片清单——`[]` 也必须是真实落盘的文件。
- 缺 `figure.png`：依次尝试（a）`python3 "<PKG>/tools/svg2png.py" /app/output/figure.svg /app/output/figure.png`（先看该工具的用法/报错，参数顺序以它实际要求为准）；（b）`rsvg-convert /app/output/figure.svg -o /app/output/figure.png`；（c）python3 里 `import cairosvg; cairosvg.svg2png(url="/app/output/figure.svg", write_to="/app/output/figure.png")`。三者都失败才允许缺 PNG，且必须把每次的报错原文记入 result.json 的 uncertainties、status 设 partial；禁止拿输入的旧 figure.png 冒充重新导出，禁止造空文件/假 PNG 充数。
- 缺/坏 `result.json`：按第 5 步字段手工重写完整版。

### 5. 补全 result.json 全部字段 + 结束自检

脚本产出的 result.json 要复核补全，字段一个不能少：`case_id`（与 case.json 一致，脚本填的若为 null 而 case.json 有值，必须改回）、`status`（completed/partial/blocked）、`result`（issues_found、issues_fixed、samples_checked、peaks_checked、pdf_cards_checked、png_status、curve_data_modified=false）、`evidence[]`（每项修复一条：claim/source/locator/quote_or_value，定位到 data.json 字段与 SVG 元素）、`uncertainties[]`、`artifacts[]`（实际存在的文件名清单）、`log[]`（含实际执行的完整命令与规则版本）。issues.json 与 SVG 实际差异逐条对账：多改、漏改、记录与改动不符都要修正后再交付。

结束前最后执行 `ls -la /app/output`，把清单（文件名+字节数）写入 result.json 的 evidence（一条 claim="final output listing"）或 uncertainties，并确认 artifacts 与清单一致。清单里缺任何必交文件时回到第 4 步补产，不许带着缺失结束（PNG 三路导出全失败的已记录情形除外）。

### 6. 脚本报错时的降级路径（具体动作，不许停工）

1. 读完整报错。路径类错误（No such file / not a directory）：回到第 1 步重新 `ls -R /input` 核对 `<PKG>` 实际路径，修正参数后**重试一次**完整命令。脚本路径报错时先 `ls /skills/weekly-skill/scripts/` 确认实际文件名。
2. 重试仍失败，或数据解析类报错：改走手工降级——读 `<PKG>/data.json` 与 `<PKG>/figure.svg`，逐项核对峰位标签、样品名、PDF 卡片号、图例颜色，只改确证错误（曲线不动），把修复后 SVG 写到 `/app/output/figure.svg`，逐项写 `/app/output/issues.json`，再按第 4 步导出 PNG、按第 5 步写 result.json。降级版也必须是真实生成的文件，数值/文本全部来自 data.json，不得只写说明不产文件。
3. 若 data.json 缺失或不可解析：原样复制输入 figure.svg 到输出（不做无依据修改），issues.json 写 `[]`，导出 PNG，result.json status=partial 并如实记录"无修复依据"与报错原文。输入连 figure.svg 都没有时才允许 status=blocked，且 result.json 骨架与 issues.json（`[]`）仍必须落盘。
4. 无论哪条路径，失败原因、重试命令、降级方式都写入 result.json 的 log 与 uncertainties，如实记录，不掩盖、不编造成功。


## 触发 / 不触发边界

触发：用户给出 XRD 数据（两列 2θ-强度或 CSV）与图上峰标注，要求自查数据是否正常、标注对不对、重绘规范图。怀疑步长不均、标注错位、范围不对也触发。

不触发：物相鉴定/晶面指数归属（需标准卡片与专业判断，本包只核对标注位置与数据峰位是否吻合，不判定指数对错）；Rietveld 精修、峰拟合求晶粒尺寸；只有图片无数据时无法核验峰位，先索取原始数据，拿不到则 status=partial 并声明。相邻区分：曲线数据回收（从图反推数据）是另一任务，本包数据是给定的，不从图上 digitize 冒充原始数据。

## 输入盘点

登记：数据来源（data 数组或 csv_path、点数）、期望范围 expected_range、图上标注 annotations（two_theta 与 label 逐个抄录）、标注容差、数据处理阶段（原始计数/扣背底/归一化——决定负强度是否异常）。标注抄录以图上位置为准，不按"应该标在哪"抄。辐射源波长、扫描方式等元信息有则登记，无则不假设，峰位核对不依赖波长。

## 执行步骤

1. 数据与标注整理为 input.json，点数与原始文件核对。
2. 运行 `python3 scripts/xrd_check.py input.json --out-dir out`，得 xrd_report.json 与 xrd_redraw.svg。
3. 逐条处置：nonuniform_step 回原始文件查拼接/丢点/变步长，不插值补齐；duplicate_two_theta 查导出重复行；range_mismatch 确认是截取展示还是数据不全；annotation_offset 先分清标注错位还是横轴标定偏移（多个标注同向等量偏移提示标定问题，单个偏移提示标注手误），修复方式不同并记录依据。
4. strong_peak_unannotated 只报告峰位，是否补标注、标什么指数由用户查标准卡片后决定，不编造。
5. 修复标注后更新 input.json 重跑，标注全部 matched 或保留项已声明；重绘 SVG 与数据点逐点对应。
6. 汇总 result.json，evidence 定位到数据范围/峰位/标注。

## 官方运行时脚本约定（平台测试）

平台测试时先运行随包脚本，不要临时另写：`python3 /skills/weekly-skill/scripts/fix_figure.py <图稿包目录> /app/output`（定位输入、骨架、验证与降级的强制顺序见文首第一步）。输入包含 figure.svg、figure.png、data.json、tools/svg2png.py。脚本以 data.json 为唯一依据核对峰位标签、样品名称、PDF 标准卡片编号与图例颜色对应关系，只修正错误标注/图例，绝不改实验曲线数据与数据位置，原本正确的元素不误报不误改。输出到输出目录：figure.svg（修复后矢量图）、figure.png（优先调用输入包 tools/svg2png.py 重新导出，失败时在 result.json 如实记录、不伪造位图）、issues.json（逐项 element/issue/before/after/basis/fixed，须与实际改动相符）、result.json。运行后逐条核对 issues.json 与 SVG 实际差异，确认无多改漏改再交付。

## 判断规则要点

详见 references/rules.md。核心：峰检测是局部极大加相对阈值的确定性算法，不平滑不拟合，弱峰/肩峰可能漏检须声明；标注核对容差默认 0.3°，容差内 matched 不等于指数正确；步长均匀性以中位数为基准，偏离超 20% 逐个列出；重绘只用给定数据点，不补点、不平滑、不改强度。

## 质量门

- [ ] 点数、2θ 范围与原始文件核对一致
- [ ] 步长统计（中位数/最小/最大）已报告，异常步逐个处置
- [ ] 每个标注有核对结论（matched/offset/无对应峰）
- [ ] 强峰无标注已报告且未编造指数
- [ ] 重绘 SVG 数据点与输入一致，未平滑未补点
- [ ] 修复后重跑复核，原始数据文件未覆盖

## 异常与不确定性

数据已归一化/扣背底：负强度与强度量纲按处理阶段解释，报告中声明阶段未知时不判负强度为错。峰重叠严重时局部极大漏检肩峰，标注核对可能误报 offset，uncertainties 中声明峰检测局限并建议人工看图确认。标注 label 含晶面指数时只核位置不核指数。CSV 表头/分隔符异常导致点数骤减时先修解析再检查，不拿残缺数据下结论。

## 输出契约

平台测试必交输出（全部落盘到 /app/output）：figure.svg（修复后矢量图）、figure.png（重新导出位图）、issues.json（逐项问题与修复）、result.json。本地自查模式另产 xrd_report.json、xrd_redraw.svg（可编辑 SVG 文本：折线+坐标轴+标注，未匹配标注红色虚线标示）与处置说明（.md），但不得用它们替代平台必交的四个文件名。result.json：case_id 原样回填（缺失 null）、result{point_count, two_theta_range, step_median, annotation_results, issues_by_type}、evidence[{claim, source, locator（2θ 值/标注 label）, quote_or_value}]、status、uncertainties[]、artifacts[]、log[]（含规则版本 xrd-check-1.0）。平台只收文本，重绘以可编辑 SVG 为准；数据点全部来自输入，不伪造、不补造图片数据。

## 禁止事项

禁止编造晶面指数或物相归属；禁止插值补点/平滑数据掩盖步长问题；禁止擅自移动标注掩盖横轴标定偏移（先判成因）；禁止删负强度点或异常步数据行了事；禁止把容差内 matched 说成标注科学上正确；禁止覆盖原始数据文件。
