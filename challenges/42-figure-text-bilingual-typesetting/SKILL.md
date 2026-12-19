---
name: figure-text-bilingual-typesetting
description: 检查科研图内文字中英双语对照完整性、术语译法一致、数字保真与文本溢出估算，生成可编辑双语标签 SVG 排版稿；适用于双语图注、坐标轴与图例标签的文字修正与排版。
---

# 文字修正与中英双语排版

## 触发 / 不触发边界

触发：图内文字需要中英双语（轴标签、图例、标注、图题），要求补译、校译、统一术语，或英文标签放不下/溢出需排版调整。已有双语但怀疑译法不一致、数字抄错也触发。

不触发：正文段落翻译（非图内标签）；只改一种语言的错别字且与双语无关时可简化处理但仍建议跑数字保真检查；字体风格统一（字号线宽色板）属系列图风格任务，本包只管文字内容与占宽。相邻区分：关系图 label 改名不动拓扑时用本包查双语，不重排版面。

## 输入盘点

登记：标签清单（id、zh、en、所在位置、可用宽度 box_width_pt、字号 font_size_pt）、术语表 glossary（规定译法与禁用译法）是否存在、排版约定（中文在上英文在下/并排、是否允许缩写）。box_width 缺失时溢出检查跳过并声明，只报估算宽度供参考。术语表缺失时只能查同一中文译法是否自相矛盾，查不了译法是否符合学科规范，写入 uncertainties。原图文字逐字抄录登记，不先"顺手修正"再登记——修正前后对照是证据。

## 执行步骤

1. 枚举全部图内标签写入 input.json（labels+glossary），与原图逐项对数，漏一个标签后面全白查。
2. 运行 `python3 scripts/bilingual_check.py input.json --out-dir out`，得 bilingual_report.json 与 bilingual_labels.svg。
3. 逐条处置：missing_en 补译（译法查术语表，无术语表时给出译法并标注待确认）；glossary_violation/forbidden_translation 按术语表改；number_mismatch 回原图逐字核对哪边错；text_overflow 在换行（suggested_lines）、缩字号（max_font_size_pt）、加宽标签区、合规缩写四者中选并说明，不许靠删词改义硬塞。
4. 修正后更新 input.json 重跑，问题清零或只剩已声明保留项（如刻意单语标签）。
5. 把双语标签落回可编辑图源（SVG text 元素），交付 bilingual_labels.svg 排版稿供对照。
6. 汇总 result.json，evidence 定位到标签 id。

## 判断规则要点

详见 references/rules.md。核心：数字与单位在翻译中必须逐字保真，120°C 变 12°C 是事故级错误；术语一致性优先于译法优美，同一中文全图一个英文；英文通常比中文占宽 1.5–2.5 倍，溢出估算用字符类系数只是预警，最终以排版软件实测为准；缩写必须有依据（术语表/学科惯例），不自创缩写。

## 质量门

- [ ] 标签枚举与原图对数一致
- [ ] 每条 issue 有处置，修正后重跑清零或声明保留
- [ ] 全部标签数字序列中英一致
- [ ] 术语表内术语译法全图统一，无禁用译法
- [ ] 溢出标签有明确排版方案（换行/字号/加宽/缩写）
- [ ] 产物为可编辑文本（SVG/JSON/MD），原图未覆盖

## 异常与不确定性

术语无标准译法且无术语表：给出候选译法并标注待学科确认，不装作定论。标签含公式/上下标（如 H₂SO₄、x₁）纯文本估宽不准，声明需排版软件实测。box_width 是估算值时溢出结论降级为预警。原图中文本身有错（错别字/数值错）：报告并请用户确认，不在翻译时静默"修正"成另一个意思。

## 输出契约

输出：bilingual_report.json、bilingual_labels.svg（可编辑双语标签排版稿文本）、修正对照表（.md，逐标签改前改后）、result.json。result.json：case_id 原样回填（缺失 null）、result{label_count, issues_by_type, overflow_labels}、evidence[{claim, source, locator（标签 id）, quote_or_value（zh/en 原文）}]、status、uncertainties[]、artifacts[]、log[]（含规则版本 bilingual-check-1.0）。平台只收文本，排版稿以可编辑 SVG 为准，不伪造图片数据。

## 禁止事项

禁止翻译时改动数字、单位、条件限定词；禁止同一术语多译法并存；禁止为防溢出删词改义或自创缩写；禁止把估算宽度说成实测结果；禁止静默修正原图中文错误；禁止漏查图例/标注等小字标签只查轴标签。
