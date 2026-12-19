---
name: fluorescence-microscopy-scale-bar
description: 荧光显微组图比例尺计算与布局核查：由标定像素尺寸换算比例尺像素长度（1-2-5 优选长度），检查各通道标注与像素尺寸一致性，产出组图布局可编辑 SVG 与逐面板换算表。
---

# 荧光显微组图与比例尺

## 第一步（硬性交付流程，平台测试先做这个，不许跳过、不许只写说明）

平台评分只看 `/app/output` 里实际落盘的文件。**没有文件就没有分**：只在对话里描述计划、只写说明文档、或把文件写到别的目录，都等于未交付。**不得只写说明不产文件**是硬性规则。以下顺序强制执行，任何一步失败都按降级路径继续产出，禁止中途停下只汇报失败。

题面必交文件共五个，全部落盘到 `/app/output`：`figure.svg`、`figure.pdf`、`figure.png`（300 dpi）、`figure_info.json`、`result.json`。

### 1. 定位输入（不要假设目录名）

```bash
ls -R /input
cat /input/case.json
ls -la /skills/weekly-skill/scripts/
```

- 从 `ls -R /input` 与 `/input/case.json` 里找输入目录，记为 `<INDIR>`：即同时含组图要求 `figure.json` 与多页 16 位灰度 TIFF（`.tif`/`.tiff`）的那个目录（可能就是 `/input` 本身，也可能是 `/input/materials/...` 下的某个子目录，名字以实际列出为准）。脚本在 `<INDIR>` 内找 `figure.json`（或 `config.json`/`requirements.json`），TIFF 路径与同名元数据 JSON（物理像素尺寸、位深、通道；或 OME-XML）也按相对 `<INDIR>` 解析，所以必须传真正含 `figure.json` 与 TIFF 的目录，不要想当然传 `/input`。若清单里没有 `figure.json`，则以含 TIFF 的目录为 `<INDIR>` 并记下缺失，不要因此停工。先读一遍 `figure.json`，确认样品、通道、文件与页序的对应关系。
- `case_id` 取 `/input/case.json` 里的 `case_id` 字段（没有该字段时看 `id`；都没有则填 `null` 并在 uncertainties 说明）。原样回填，禁止自造。
- 若 `/input/case.json` 不存在，仍以 `ls -R /input` 的实际清单为准定位 `<INDIR>`，`case_id=null` 并记录。

### 2. 先落盘 result.json 骨架（在运行任何脚本之前）

```bash
mkdir -p /app/output
cat > /app/output/result.json <<'JSON'
{"case_id": "<上一步读到的 case_id，原样填；没有填 null>", "status": "partial",
 "result": {}, "evidence": [], "uncertainties": ["skeleton: work in progress"],
 "artifacts": [], "log": ["skeleton written before running make_figure.py"]}
JSON
ls -la /app/output
```

骨架保证即使后续全失败，输出目录也不是空的。脚本会覆盖它，最后一步再补全（见第 5 步），覆盖不等于可以不写骨架。

### 3. 运行官方脚本（确切路径，完整命令）

脚本确切路径：`/skills/weekly-skill/scripts/make_figure.py`。参数顺序固定为 `<输入目录> <输出目录>`，输出目录固定 `/app/output`，不要写相对路径、不要写当前工作目录：

```bash
python3 /skills/weekly-skill/scripts/make_figure.py "<INDIR>" /app/output
```

示例（`<INDIR>` 换成第 1 步实际定位到的目录）：`python3 /skills/weekly-skill/scripts/make_figure.py /input/materials/fluorescence-case /app/output`。

脚本按样品×通道对应组图、同一通道跨样品统一显示范围、按通道颜色伪彩合成 Merge、比例尺严格按物理像素尺寸计算（像素尺寸缺失时省略比例尺并声明，禁止用放大倍数猜），不裁剪视野、不非等比拉伸、不用生图模型重绘。产出 `/app/output/figure.svg`（显微图为位图、文字与比例尺标签为可编辑文本）、`figure.pdf`、`figure.png`（300 dpi）、`figure_info.json`（逐面板像素尺寸/位深/显示范围/比例尺实测记录）、`result.json`。注意：Pillow 缺失或 TIFF 无法读取时脚本只出布局 SVG、`figure_info.json` 与 `result.json`，`figure.png`/`figure.pdf` 会缺失——缺失必须按第 4 步补产，不能就此结束。

### 4. 逐项验证 + 缺失必补产（硬性规则）

```bash
ls -la /app/output
for f in figure.svg figure.pdf figure.png figure_info.json result.json; do
  test -s "/app/output/$f" && echo "OK $f" || echo "MISSING $f"
done
python3 -m json.tool /app/output/figure_info.json > /dev/null && echo figure_info.json valid
python3 -m json.tool /app/output/result.json > /dev/null && echo result.json valid
head -c 200 /app/output/figure.svg
```

五个必交文件必须全部存在且非空。任何一个 MISSING 或为空，必须当场补产，禁止只在 result.json 里写一句"缺失"就结束，禁止假文件、空文件占位，禁止拿旧图或无关图片冒充本次组图：

- 缺 `figure.svg`：手工生成真实布局 SVG——读 `<INDIR>/figure.json` 与各 TIFF 同名元数据 JSON，按样品×通道排面板框，通道/样品标签写成可编辑 `<text>`，比例尺按 `比例尺像素长 = 目标长度 / pixel_size_um` 换算后按面板显示宽缩放绘制并标注数值；读不到的显微图面板只画占位框并写明 "image not rendered (see result.json)"，绝不伪造显微图像内容。像素尺寸缺失的面板不画比例尺并在框内声明。
- 缺 `figure_info.json`：手工写 JSON，逐面板记录 sample、channel、file、page、image_size_px、pixel_size_um、bit_depth、display_range、scale_bar_um、scale_bar_display_px（数值全部来自 `figure.json` 与元数据，读不到的填 `null` 并说明），另含 columns 与 display_ranges_by_channel，须与 figure.svg 图面一致。
- 缺 `figure.png` 或 `figure.pdf`：依次尝试真实导出（a）Pillow 可用时（`python3 -c "import PIL"`）用 Pillow 按 figure.svg 的面板布局与标签重绘位图，`save(..., dpi=(300,300))` 出 PNG、再由同一位图存 PDF，图面须声明是布局渲染而非原始显微图（若 TIFF 其实可读，应先按第 6 步修正输入后重跑脚本出真图，而不是画布局图）；（b）`rsvg-convert /app/output/figure.svg -o /app/output/figure.png` 与 `rsvg-convert -f pdf /app/output/figure.svg -o /app/output/figure.pdf`；（c）python3 里 `import cairosvg` 后 `cairosvg.svg2png(url="/app/output/figure.svg", write_to="/app/output/figure.png", dpi=300)`、`cairosvg.svg2pdf(url="/app/output/figure.svg", write_to="/app/output/figure.pdf")`。全部失败才允许缺失，且必须把每次报错原文记入 result.json 的 uncertainties、status 设 partial。
- 缺/坏 `result.json`：按第 5 步字段手工重写完整版。

### 5. 补全 result.json 全部字段 + 结束自检

脚本产出的 result.json 要复核补全，字段一个不能少：`case_id`（与 case.json 一致，脚本从 figure.json 取值可能为 null，case.json 有值时必须改回）、`status`（completed/partial/blocked）、`result`（panels 逐面板记录、columns、display_ranges_by_channel）、`evidence[]`（每面板一条：claim/source/locator/quote_or_value，定位到元数据文件的像素尺寸与位深字段）、`uncertainties[]`、`artifacts[]`（实际存在的文件名清单，含 result.json 本身）、`log[]`（含实际执行的完整命令与规则版本 fluorescence-figure-1.0）。对账三件事：figure_info.json 与 figure.svg 的面板顺序、通道标签、比例尺数值一致；同一通道各样品 display_range 相同；每个比例尺可由 pixel_size_um 复算。不一致先修再交付。

结束前最后执行 `ls -la /app/output`，把清单（文件名+字节数）写入 result.json 的 evidence（一条 claim="final output listing"）或 uncertainties，并确认 artifacts 与清单一致。清单里缺任何必交文件时回到第 4 步补产，不许带着缺失结束（PNG/PDF 全部导出路径失败的已记录情形除外）。

### 6. 脚本报错时的降级路径（具体动作，不许停工）

1. 读完整报错。路径类错误（No such file / not a directory）：回到第 1 步重新 `ls -R /input` 核对 `<INDIR>` 实际路径（尤其确认 figure.json 与 TIFF 就在该目录内），修正参数后**重试一次**完整命令。脚本路径报错时先 `ls /skills/weekly-skill/scripts/` 确认实际文件名。
2. 重试仍失败，或解析类报错：改走手工降级——读 `<INDIR>/figure.json` 与元数据 JSON，逐面板核对样品/通道/像素尺寸/位深/显示范围，按第 4 步手工生成 figure.svg（布局+可编辑标签+按像素尺寸换算的比例尺，不伪造显微图）与 figure_info.json，再导出 figure.png/figure.pdf、按第 5 步写 result.json。降级版也必须是真实生成的文件，数值全部来自输入，不得只写说明不产文件。
3. 依赖缺失（Pillow 不可用）或 TIFF 不可读：脚本本身会降级出布局 SVG；此时按第 4 步补齐 PNG/PDF 的真实布局导出并在 uncertainties 如实声明"显微图未渲染"，status=partial。figure.json 与 TIFF 都缺失、连面板清单都无从确定时才允许 status=blocked，且 result.json 骨架仍必须落盘并写明缺什么。
4. 无论哪条路径，失败原因、重试命令、降级方式都写入 result.json 的 log 与 uncertainties，如实记录，不掩盖、不编造成功。

## 触发 / 不触发
- 触发：多通道荧光图拼组图（DAPI/GFP/RFP/Merge 等）、给显微图加比例尺、核查现有比例尺是否正确、不同倍率面板共用一根比例尺是否成立。
- 不触发：图像去噪/反卷积/共定位定量分析、细胞分割计数（计数统计见 46 题思路）；本包不处理像素内容，只处理标定、标注与布局。
- 相邻区分：用户只给放大倍数（如 40×）而无像素尺寸时，本包的结论是「信息不足」，而不是估算一个比例尺。

## 输入盘点
逐面板列：面板编号、通道名、显示颜色、图像宽高（像素）、标定像素尺寸 pixel_size_um（µm/像素，来自显微镜元数据或标尺校准）、是否裁剪、期望比例尺长度（如有）。
- pixel_size_um 缺失：停止该面板的比例尺计算并写入 uncertainties；放大倍数不能换算像素尺寸（还取决于相机像元与中间倍率），禁止用倍数猜。
- 裁剪过的面板：确认裁剪只改画幅不改像素尺寸；若同时缩放（resize）过，必须给出缩放因子并修正像素尺寸。
- 通道名或颜色缺失：标注缺失并提示补齐，不自行按颜色猜通道。

## 执行步骤（本地核查模式；平台测试先执行文首第一步）
1. 把面板信息整理为脚本输入 JSON（字段见 scripts/scale_bar.py 头部注释）。
2. 运行 `python3 scripts/scale_bar.py --input <input.json> --out-dir output`，得到 scale_bars.json 与 layout.svg。
3. 复核警告：像素尺寸不一致的面板必须各自带比例尺；比例尺占面板宽度 <8% 或 >40% 时调整长度；像素取整误差 >2% 时换长度或接受并声明。
4. 把 layout.svg 作为布局框：放入原始显微图后，按 display_bar_px 在最终显示尺寸下画比例尺，标签用 µm（或 nm/mm 换算后）写清数值。
5. 图注写明：比例尺长度、像素尺寸来源、裁剪/缩放情况、通道与颜色对应。

## 官方运行时脚本约定（平台测试）

平台测试时先运行随包脚本，不要临时另写：`python3 /skills/weekly-skill/scripts/make_figure.py "<INDIR>" /app/output`（定位输入、骨架、验证、补产与降级的强制顺序见文首第一步）。输入含 figure.json、多页 16 位灰度 TIFF 与同名 JSON/OME 元数据（物理像素尺寸、位深、通道）。脚本按样品×通道对应组图、同一通道跨样品统一显示范围、按通道颜色伪彩、比例尺严格按物理像素尺寸计算（像素尺寸缺失时省略比例尺并声明，禁止用放大倍数猜），不裁剪视野、不非等比拉伸、不用生图模型重绘。输出到 /app/output：figure.svg（显微图为位图、文字与比例尺标签可编辑）、figure.pdf、figure.png（300 dpi）、figure_info.json（逐面板像素尺寸/位深/显示范围/比例尺实测记录）、result.json。TIFF 无法读取或 Pillow 缺失时脚本只出布局 SVG 并如实记录限制，绝不伪造显微图像，此时须按文首第一步第 4 步补齐 figure.png/figure.pdf 的真实布局导出；交付前核对 figure_info.json 与图面一致。

## 判断规则要点
详见 references/rules.md。核心：比例尺像素长 = 目标长度 / pixel_size_um；自动选长用 1-2-5 序列取约面板宽 20% 的最大优选值；同组图像素尺寸不同则一图一尺；Merge 面板与单通道同像素尺寸时可共用但仍建议标注。

## 质量门
- [ ] 每个面板的比例尺像素长可由 scale_bars.json 的 pixel_size_um 复算
- [ ] 像素尺寸不一致的面板各有比例尺，无共用误导
- [ ] 比例尺标签数值与实际代表长度取整误差 ≤2%，或已声明
- [ ] 通道标注齐全、无重名未解释、颜色与图注一致
- [ ] layout.svg 明确是布局框，未伪造显微图像内容
- [ ] 裁剪/缩放情况已记录
- [ ] 平台测试：/app/output 中 figure.svg、figure.pdf、figure.png、figure_info.json、result.json 五个必交文件全部存在且非空（ls -la 自检清单已写入 result.json）

## 异常与不确定性
像素尺寸来源不明、面板缩放历史不明、通道对应关系冲突时写入 uncertainties，status=partial；能算的面板照常交付，缺标定的面板只给布局不给比例尺，并在 SVG 对应位置留空标注。

## 输出契约
平台测试必交输出（全部落盘到 /app/output，与题面逐一对齐）：figure.svg（组图矢量文件，显微图为位图、文字可编辑）、figure.pdf、figure.png（300 dpi）、figure_info.json（像素尺寸/位深/显示范围等实际信息记录）、result.json。本地核查模式另产 layout.svg（可编辑布局框）与 scale_bars.json，但不得用它们替代平台必交的五个文件名。
result.json 字段：case_id（原样回填，缺失填 null 并说明）、result（panels 逐面板记录含比例尺 µm 与像素长、columns、display_ranges_by_channel）、evidence（每个面板的像素尺寸与来源定位到输入字段）、status（completed/partial/blocked）、uncertainties、artifacts（实际存在的文件名清单）、log（含实际执行的完整命令与规则版本 fluorescence-figure-1.0；本地模式为 scale-bar-rules-1.0）。

## 禁止事项
- 禁止只写说明不产文件：平台测试的五个必交文件必须真实落盘到 /app/output，缺失当场补产，禁止假文件/空文件占位/旧图冒充。
- 禁止凭放大倍数猜像素尺寸或比例尺。
- 禁止生成/伪造显微图像内容充当原始图；布局框必须声明非图像数据。
- 禁止不同像素尺寸面板共用一根比例尺不声明。
- 禁止比例尺标签写 20 µm 而实际像素长代表 18 µm 级别的取整误差不声明。
