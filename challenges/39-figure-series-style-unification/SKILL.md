---
name: figure-series-style-unification
description: 检查同一论文/报告系列图的配色、字体、线宽、标记等风格令牌一致性，定位逐图偏差并生成可编辑统一 SVG 样式表；适用于多图素材风格漂移的统一任务。
---

# 系列图的素材与风格统一

## 触发 / 不触发边界

触发：用户给出 2 张及以上同系列图（SVG 文本、绘图脚本、或逐图风格参数表），要求统一配色/字体/字号/线宽/标记，或问"这几张图风格一不一致、哪里不一致"。单图内部多字体多字号的自查也触发（脚本会报 within-svg 多取值）。

不触发：只有一张图且要改数据内容（走局部修改类任务）；要从零设计新图的数据表达（先定数据与图型，风格统一是其后一步）；只有位图截图且无任何可编辑源或参数记录时，不凭肉眼估色值下结论——先索取 SVG/脚本/参数，拿不到则 status=partial 并在 uncertainties 写明无法精确核验，只能做定性描述。相邻区分：关系图箭头与版面问题不属本包；图内文字翻译问题不属本包。

## 输入盘点

先逐项登记收到什么，再动手：每张图的 id 与来源类型（SVG 文件 / 声明的参数 / 绘图脚本摘录）、目标规范 target 是否给定（期刊模板、课题组规范）、容差要求。缺 target 时以各令牌众数为基准并在报告中明说基准来源是"众数推断"而非"规范要求"，二者证据等级不同。某图某令牌未声明且无法从 SVG 唯一提取时记 missing，不假设其取值、不拿其他图的值替它填。原始文件只读，任何统一后的产物另行命名，绝不覆盖原图。

## 执行步骤

1. 盘点并编号全部图，产出输入清单（id、来源、缺失项）。
2. 把每图风格整理成令牌表写入 input.json：palette（按数据系列顺序）、font_family、font_size_pt、line_width_pt、axis_line_width_pt、marker、marker_size_pt；有 SVG 的直接登记 svg_files 由脚本提取实际取值，避免手抄色值抄错。
3. 运行 `python3 scripts/style_tokens.py input.json --out-dir out`，得到 style_report.json（基准、逐图偏差、missing）、unified_tokens.json、unified_style.svg。
4. 逐条处置偏差：改到基准 / 保留并说明理由（如该图系列数更多、刻意分级字号）/ 无法判定。每条处置写进交付说明，不许只交脚本原始输出。
5. 若用户要求实际改图：按 unified_tokens 逐图修改可编辑源（改 SVG 属性或绘图脚本参数），改完重跑脚本复核，偏差清零或只剩已声明保留项才算完成。
6. 汇总 result.json，evidence 定位到具体图 id 与令牌键。

## 判断规则要点

详见 references/rules.md。核心：颜色先归一化（#rgb、rgb()、大小写）再比较，相近不等于相同，报告 RGB 距离由人判断是否可接受；palette 按系列顺序逐位比较，多出/缺失系列色单独报告，因为那可能意味着数据系列增减而非风格问题；数值令牌用容差（默认 0.05pt）吸收导出舍入，超容差才算漂移；字体名大小写不敏感但字体族不同（Arial vs Helvetica）即偏差，不因"长得像"放行；单图内部出现多字号/多线宽先问是刻意分级（标题/轴标签/刻度本就可不同）还是漂移，脚本只报告事实，处置由人结合图面层级决定。

## 质量门

- [ ] 全部输入图都进了检查（figures_checked 与盘点清单一致），无抽样
- [ ] 每条偏差有处置结论（改/留/无法判定+理由），无裸报告
- [ ] 基准来源写明：target 规范或众数推断
- [ ] missing 项逐条列出，未用假设值填充
- [ ] 改图后已重跑脚本，复核报告附上
- [ ] 原始文件未被覆盖；产物为可编辑文本（SVG/JSON/MD）

## 异常与不确定性

只有位图、无源文件：不报精确色值结论，status=partial，uncertainties 写明需 SVG 或绘图脚本才能精确核验。SVG 中颜色以 CSS 变量、渐变、currentColor 定义而脚本提取不到：记 missing 并说明提取局限，不猜。target 与众数冲突（规范要求与多数图现状不同）：以 target 为准判偏差，同时在 uncertainties 提示"多数图需改"，避免误以为少数图出错。系列顺序在各图间是否对应同一数据系列无法从风格本身判断，须用户确认，写入 uncertainties。

## 输出契约

输出目录含：style_report.json、unified_tokens.json、unified_style.svg（可编辑样式表文本，非图片数据）、处置说明（.md）、result.json。result.json 字段：case_id（原样回填，缺失填 null）、result{baseline, deviations_count, dispositions, consistent_after_fix}、evidence[{claim, source, locator（图id+令牌键）, quote_or_value（实际值 vs 基准值）}]、status（completed|partial|blocked）、uncertainties[]、artifacts[]、log[]（含脚本调用与规则版本 style-tokens-1.0）。平台只收文本，绘图产出以可编辑 SVG 文本为准；不伪造、不嵌入虚构图片数据，样式表中的色块/线条样本仅示意令牌取值。

## 禁止事项

禁止凭肉眼从位图估读色值/字号并写成精确结论；禁止把相近色静默合并（须报距离、由人确认）；禁止为凑一致而删减某图的数据系列或改动数据本身；禁止覆盖原始图文件；禁止把众数基准冒充期刊/课题组规范；禁止只交脚本输出不给逐条处置。
