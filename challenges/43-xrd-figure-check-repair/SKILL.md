---
name: xrd-figure-check-repair
description: 对 XRD 图稿做数据自查（2θ 范围、步长均匀性、重复点、负强度）与峰位标注核对，并以原始数据点重绘可编辑 SVG；适用于 XRD 图投稿前自查与标注错位修复。
---

# XRD 图稿自查与修复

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

平台测试时先运行随包脚本，不要临时另写：`python3 scripts/fix_figure.py <图稿包目录> <输出目录>`。输入包含 figure.svg、figure.png、data.json、tools/svg2png.py。脚本以 data.json 为唯一依据核对峰位标签、样品名称、PDF 标准卡片编号与图例颜色对应关系，只修正错误标注/图例，绝不改实验曲线数据与数据位置，原本正确的元素不误报不误改。输出到输出目录：figure.svg（修复后矢量图）、figure.png（优先调用输入包 tools/svg2png.py 重新导出，失败时在 result.json 如实记录、不伪造位图）、issues.json（逐项 element/issue/before/after/basis/fixed，须与实际改动相符）、result.json。运行后逐条核对 issues.json 与 SVG 实际差异，确认无多改漏改再交付。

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

输出：xrd_report.json、xrd_redraw.svg（可编辑 SVG 文本：折线+坐标轴+标注，未匹配标注红色虚线标示）、处置说明（.md）、result.json。result.json：case_id 原样回填（缺失 null）、result{point_count, two_theta_range, step_median, annotation_results, issues_by_type}、evidence[{claim, source, locator（2θ 值/标注 label）, quote_or_value}]、status、uncertainties[]、artifacts[]、log[]（含规则版本 xrd-check-1.0）。平台只收文本，重绘以可编辑 SVG 为准；数据点全部来自输入，不伪造、不补造图片数据。

## 禁止事项

禁止编造晶面指数或物相归属；禁止插值补点/平滑数据掩盖步长问题；禁止擅自移动标注掩盖横轴标定偏移（先判成因）；禁止删负强度点或异常步数据行了事；禁止把容差内 matched 说成标注科学上正确；禁止覆盖原始数据文件。
