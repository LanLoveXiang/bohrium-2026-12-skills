---
name: figure-text-bilingual-typesetting
description: 检查科研图内文字中英双语对照完整性、术语译法一致、数字保真与文本溢出估算，生成可编辑双语标签 SVG 排版稿；适用于双语图注、坐标轴与图例标签的文字修正与排版。
---

# 文字修正与中英双语排版

## 平台执行协议（硬性交付流程，先做这个，不许只给排版建议）

平台评分看 `/app/output` 实际落盘的**更新后图稿本身**与标签核对结果：文字/数字/符号是否准确、语言版本是否符合案例要求、排版是否清楚、非目标图形与关系是否原样。只交标签清单、排版建议或 `bilingual_labels.svg` 标签稿等于未交付。以下顺序强制，失败按降级继续产出，不停工只汇报。

### 1. 定位输入与目标语言（不要假设）
```bash
ls -R /input
cat /input/case.json
ls -la /skills/weekly-skill/scripts/
```
读 `/input/case.json` 与 task.md：记 `case_id`（无则看 `id`，都没有填 null 并声明，禁止自造）、`output_contract` 全部字段与必交文件名、原图路径、目标标签及位置/对应对象、**给定准确替换文字或已确认中英对照表**、字体要求、**目标语言版本（中文/英文/双语，以案例为准）**。只生成案例要求的语言版本，不额外生成未要求的版本；提示词是中文不等于把要求保持英文的图改中文。给定文本逐字照用：不自行决定术语翻译、不为缩短删科学限定语、不自创缩写；对照表缺某标签时标待确认，不编译法冒充给定文本。

### 2. 先落盘 result.json 骨架
```bash
mkdir -p /app/output /app/work
cat > /app/output/result.json <<'JSON'
{"case_id": null, "status": "partial", "result": {}, "evidence": [],
 "uncertainties": ["skeleton: work in progress"], "artifacts": [],
 "log": ["skeleton written before figure production"]}
JSON
```
把 case_id 换成第 1 步读到的值，并按 output_contract 补齐其全部字段（骨架里先占位，status=partial）。

### 3. 标签台账 + 脚本核对（确切命令）
逐个登记全部图内文字（轴标签、刻度说明、图例、数据标注、子图题、色标标题，一个不漏）：id、位置/对应对象、原文字逐字抄录、给定准确文本 expected_text、目标语言、可用宽度与字号（如可测）。写 `/app/work/input.json`（含 `target_language`、labels、glossary），运行：
```bash
python3 /skills/weekly-skill/scripts/bilingual_check.py /app/work/input.json --out-dir /app/work/check
```
输出纳入 result.json 的 evidence。脚本报错：读报错、核对路径/JSON 后重试一次；仍失败记录报错原文并手工逐标签核对（数字/符号/语言泄漏/溢出），不跳过核对。

### 4. 实际生成更新后图稿（按原图形态选路，三路必居其一）
- **A 可编辑源（SVG/PDF 文本层）**：只改目标 `<text>` 节点文字与必要的换行/字号/位置，曲线、图形、颜色、箭头等非目标元素一个字符不动；导出 PNG 预览，SVG 与 PNG 内容必须一致（同文字、同语言版本）。
- **B 位图 + 生图/图像编辑模型可用**：调用生图模型编辑原图，提示词写死：只把所列标签在原位置替换为给定准确文本（逐条列 id/位置/确切文字/语言版本），其余图形结构、颜色、数据、箭头关系、版面保持不变，不新增不删除元素。生成后进入第 5 步逐字验收；任一标签文字不确切、语言版本错、非目标被改，即带具体错误清单重试一次，仍不合格转 C 路修复，不交错字图。
- **C 位图确定性替换（B 不可用或验收失败时）**：量出每个目标标签 bbox（像素坐标），写 `/app/work/spec.json` 后运行确切命令：
```bash
python3 /skills/weekly-skill/scripts/figure_text_replace.py /app/work/spec.json --report /app/output/label_check.json
```
该脚本只 patch 标签框内像素、框外像素逐一验证不变；双语版 text 用 `\n` 分中文行/英文行，长标签自动换行并逐步缩字号到 min_font_size，溢出如实报告——靠加宽框（向空白处）/移位/换行解决，禁止删词改义硬塞。字体按案例字体要求选，中文须 CJK 字体，符号（°C、±、µ、希腊字母、上下标 Unicode）逐字保留。

成稿文件名以 output_contract 为准；契约未指定时交 `/app/output/figure.png`（实际更新后图稿）+ 可编辑源时另交 `figure.svg`，且两者一致。标签核对结果交 `/app/output/label_check.json`（或契约指定名）：逐标签 id/位置/改前/改后确切文本/语言版本/验收结论。

### 5. 成稿逐字验收（评分四维逐项过）
打开成稿（看图/OCR 如有 tesseract 则跑并记录，无则逐标签目视转录为 final_text），更新 input.json 的 final_text 重跑第 3 步脚本：`exact_text_mismatch`/`number_mismatch`/`language_leakage` 必须清零。逐项确认：①文字数字单位符号与给定文本逐字一致（含小数、负号、上下标）；②语言版本严格符合案例（单语版无另一语言整句混入，双语版两行齐全体例一致）；③换行/字号/位置/间距清楚，无重叠拥挤、无遮挡关键图形、字号不低于全图最小字号；④非目标图形结构/颜色/指示关系与原图一致（C 路看框外差异像素=0，A 路 diff 只含文本节点，B 路逐元素目视对照）。任一项不过回到第 4 步修图再验收，不带错交付。

### 6. 必交文件验证 + 缺失补产 + 自检结束
```bash
ls -la /app/output
python3 -m json.tool /app/output/result.json > /dev/null && echo result.json valid
python3 -m json.tool /app/output/label_check.json > /dev/null && echo label_check valid
python3 -c "from PIL import Image; im=Image.open('/app/output/figure.png'); print(im.size, im.mode)"
```
逐一验证必交文件存在非空：更新后图稿（可打开、尺寸与原图一致或差异已声明、文字清晰可读）、标签核对结果、result.json。缺图稿回到第 4 步补产（原图复制不算更新后图稿，除非确证无任何标签需改并在 result.json 说明）；缺核对结果按台账补写。补全 result.json：case_id、output_contract 全部字段、status、result{target_language,label_count,labels_changed,issues_by_type,overflow_labels,non_target_preserved}、evidence（逐标签 claim/source/locator=标签 id 与位置/quote_or_value=改前改后文本，含脚本输出与最终 ls 清单）、uncertainties、artifacts（实际文件清单）、log（含实际命令与规则版本）。最后 `ls -la /app/output` 确认 artifacts 与清单一致才结束。


## 触发 / 不触发边界

触发：图内文字标签需按给定准确文字/中英对照表修正错字、符号、单位，或按案例要求做成中文/英文/中英双语版本，或长标签放不下/溢出需换行字号位置调整。语言版本与准确文本以输入给定为准，本包不自行决定翻译。

不触发：正文段落翻译（非图内标签）；重绘数据曲线/改图形结构（非目标图形必须原样保留）；自行翻译无对照表的术语并冒充给定文本。字体风格统一（线宽色板）属系列图风格任务，本包只管目标文字内容、语言版本与排版占宽。

## 输入盘点

登记：标签清单（id、zh、en、所在位置、可用宽度 box_width_pt、字号 font_size_pt）、术语表 glossary（规定译法与禁用译法）是否存在、排版约定（中文在上英文在下/并排、是否允许缩写）。box_width 缺失时溢出检查跳过并声明，只报估算宽度供参考。术语表缺失时只能查同一中文译法是否自相矛盾，查不了译法是否符合学科规范，写入 uncertainties。原图文字逐字抄录登记，不先"顺手修正"再登记——修正前后对照是证据。

## 执行步骤

1. 枚举全部图内标签写入 input.json（labels+glossary），与原图逐项对数，漏一个标签后面全白查。
2. 运行平台协议第 3 步确切命令（`/skills/weekly-skill/scripts/bilingual_check.py`），得 bilingual_report.json、label_check.json 与 bilingual_labels.svg（标签稿仅作核对辅助，不替代更新后图稿）。
3. 逐条处置：missing_en/missing_zh 只在目标语言版本要求该语言时才补，补的文字取自给定对照表/术语表，无给定译法标待确认不编；exact_text_mismatch/language_leakage 改成稿对齐给定文本与目标语言；glossary_violation/forbidden_translation 按术语表改；number_mismatch 以给定准确文本为准逐字核对；text_overflow 在换行（suggested_lines）、缩字号（max_font_size_pt）、加宽标签区、给定合规缩写四者中选并说明，不许靠删词改义硬塞。
4. 修正后更新 input.json 重跑，问题清零或只剩已声明保留项（如刻意单语标签）。
5. 按平台协议第 4 步三路之一实际生成更新后图稿（可编辑源改 text 节点/生图模型编辑/确定性替换），bilingual_labels.svg 仅供对照，不能替代图稿。
6. 汇总 result.json，evidence 定位到标签 id。

## 判断规则要点

详见 references/rules.md。核心：数字与单位在翻译中必须逐字保真，120°C 变 12°C 是事故级错误；术语一致性优先于译法优美，同一中文全图一个英文；英文通常比中文占宽 1.5–2.5 倍，溢出估算用字符类系数只是预警，最终以排版软件实测为准；缩写必须有依据（术语表/学科惯例），不自创缩写。

## 质量门

- [ ] 标签枚举与原图对数一致
- [ ] 每条 issue 有处置，修正后重跑清零或声明保留
- [ ] 全部标签数字序列中英一致
- [ ] 术语表内术语译法全图统一，无禁用译法
- [ ] 溢出标签有明确排版方案（换行/字号/加宽/缩写）
- [ ] 更新后图稿实际落盘可打开，语言版本符合案例，未额外生成未要求版本
- [ ] 成稿逐字验收 exact/number/language 问题清零，非目标图形原样（框外像素/diff/目视对照有据）
- [ ] 原图未覆盖，必交文件逐一验证存在

## 异常与不确定性

术语无标准译法且无术语表：给出候选译法并标注待学科确认，不装作定论。标签含公式/上下标（如 H₂SO₄、x₁）纯文本估宽不准，声明需排版软件实测。box_width 是估算值时溢出结论降级为预警。原图中文本身有错（错别字/数值错）：报告并请用户确认，不在翻译时静默"修正"成另一个意思。

## 输出契约

平台必交（全部落盘 /app/output，文件名以 output_contract 为准）：实际更新文字后的图稿（案例要求的语言版本，未要求的版本不额外生成）、标签核对结果 label_check.json、result.json。result.json：case_id 原样回填（缺失 null）且含 output_contract 全部字段、result{target_language, label_count, labels_changed, issues_by_type, overflow_labels, non_target_preserved}、evidence[{claim, source, locator（标签 id 与位置）, quote_or_value（改前/改后确切文本）}]、status、uncertainties[]、artifacts[]、log[]（含实际命令与规则版本 bilingual-check-1.0/figure-text-replace-1.0）。提交包只收文本，但平台运行时生成的图稿是二进制产物不受此限；不得以标签稿/建议代替图稿，不得伪造图片数据。

## 禁止事项

禁止翻译时改动数字、单位、条件限定词；禁止同一术语多译法并存；禁止为防溢出删词改义或自创缩写；禁止把估算宽度说成实测结果；禁止静默修正原图中文错误；禁止漏查图例/标注等小字标签只查轴标签。
