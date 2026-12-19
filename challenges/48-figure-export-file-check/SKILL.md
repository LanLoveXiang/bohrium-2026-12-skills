---
name: figure-export-file-check
description: 科研图规范导出与文件检查：按目标媒介（印刷/屏幕）核查图文件命名、栏宽尺寸、DPI 与像素尺寸换算、字体嵌入与最小字号、颜色模式，产出逐图 pass/warn/fail 清单报告，并可解析真实 SVG 文本核查。
---

# 规范导出与文件检查

## 触发 / 不触发
- 触发：投稿/交付前检查一组图文件是否符合期刊或交付规范；决定导出格式、尺寸、DPI；核查 SVG/PDF 是否矢量、字体是否嵌入、命名是否规范。
- 不触发：图的内容对错（数据与结论）、美学改版、把位图描摹成矢量冒充原始矢量图；本包查文件规范，不改数据。
- 相邻区分：目标期刊规范未知时用通用默认值（单栏 85 mm、双栏 175 mm、照片 300 dpi、线条图 600 dpi、最小字号 7 pt）并声明是默认值，拿到作者指南后以其为准重跑。

## 输入盘点
逐图列：文件名、类型（lineart 线条图/photo 照片/mixed 混合）、导出宽高 mm、DPI（位图必填）、颜色模式（RGB/CMYK/灰度）、字体是否嵌入（未知填 null）、最小字号 pt；目标规范：媒介 print/screen、栏宽、DPI 门槛、最小字号。
- 尺寸只给了像素没给 mm/DPI：无法判断印刷尺寸，标记缺失并要求补齐，不猜。
- 字体嵌入状态未知：填 null 得 warn 并给出核查方法，不默认通过。
- 有真实 SVG 文件时用 --svg 解析其尺寸属性、文本元素与内嵌位图。

## 执行步骤
1. 把清单整理为脚本输入 JSON（字段见 scripts/figure_export_check.py 头部注释）。
2. 运行 `python3 scripts/figure_export_check.py --input <input.json> --out-dir output`，有 SVG 时加 `--svg <file.svg>`。
3. 逐图处置 fail/warn：改名、改导出尺寸、提高 DPI、嵌字体、转颜色模式；每项修复后重跑直到 fail 清零或显式接受并记录理由。
4. 核对像素尺寸换算：px = mm/25.4×DPI，确认导出软件里像素数与清单一致。
5. 交付 report.md 清单与最终文件列表，命名与正文引用（Fig. 1 等）逐一对应。

## 官方运行时脚本约定（平台测试）

平台测试时先运行随包脚本，不要临时另写：`python3 scripts/export_artwork.py <要求.json> <作图脚本.py> <输出目录>`。作图脚本由平台提供、含 make_figure() 返回 matplotlib Figure；脚本按要求.json 的 file_name/格式（TIFF/PDF/EPS）/物理尺寸/分辨率/颜色模式/压缩/字体/透明度导出（矢量字体保留 Type42 文本，CMYK TIFF 经 PIL 转换并声明），再对真实生成文件实测预检。输出：按 file_name 命名的图文件、preflight.json（逐项 required/measured/pass 并以 all_pass 汇总）、result.json。无法实测的指标（如最小线宽）measured/pass 填 null 并说明，禁止谎报通过；禁止把改 dpi 标签或插值放大说成原生高分辨率；未在外部软件实测不得声称兼容。matplotlib 缺失或导出失败时如实记录 blocked，不伪造文件。

## 判断规则要点
详见 references/rules.md。核心：线条图优先矢量（PDF/SVG/EPS），位图线条图 600 dpi、照片 300 dpi；尺寸按最终印刷栏宽导出，缩小导出会等比缩小字号与线宽；印刷 CMYK、屏幕 sRGB；字体嵌入或转曲二选一并验证。

## 质量门
- [ ] 每图 verdict 已处置，fail 清零或有书面接受理由
- [ ] 文件名符合 FigN[_label].ext 且与正文引用对应
- [ ] 宽高 mm 在栏宽内，最小字号在最终尺寸下达标
- [ ] 位图 DPI 达标且像素尺寸换算一致
- [ ] 颜色模式与媒介匹配
- [ ] 字体嵌入已验证（非未知状态交付）

## 异常与不确定性
期刊规范未提供、字体嵌入无法核查、SVG 内嵌位图分辨率不明时写入 uncertainties；SVG 本身默认不嵌字体，最终 PDF/EPS 导出后须再验一次并在报告中声明这一限制。

## 输出契约
输出到 output/：report.json、report.md（逐图逐项清单）、result.json。
result.json 字段：case_id、result（pass/warn/fail 计数、逐图 verdict、所用目标规范）、evidence（每项检查的实测值定位到输入字段或 SVG 解析结果）、status、uncertainties、artifacts、log（含脚本调用与规则版本 figure-export-rules-1.0）。

## 禁止事项
- 禁止把低清位图放大/改 DPI 元数据冒充高清（像素数不变不算达标）。
- 禁止文件名带空格与版本词（如 final2）交付。
- 禁止字体未嵌且未声明就交付矢量图。
- 禁止用默认规范冒充目标期刊规范不声明。
