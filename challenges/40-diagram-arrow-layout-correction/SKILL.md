---
name: diagram-arrow-layout-correction
description: 校验关系图/流程图的节点-边结构（箭头方向、孤立节点、重复与缺失边、节点重叠、边交叉与穿框），并生成节点边集合不变的可编辑重排 SVG；适用于机制图、流程图箭头校正与版面重排。
---

# 关系图的箭头校正与版面重排

## 触发 / 不触发边界

触发：用户给出关系图/流程图/机制图（节点边清单、SVG 文本或结构化描述），要求查箭头方向是否反了、版面重叠交叉、重新排版。图已画好但"看着乱、箭头可能指错"也触发。

不触发：要新增/删除科学关系本身（那是内容设计，先确认关系清单再排版）；数据图（折线/柱状）的坐标轴问题；只有位图且节点边无法可靠枚举时，先请用户确认枚举结果再校验，不凭图像猜测关系。相邻区分：系列图风格统一不管拓扑；局部改字不动版面时不重排。

## 输入盘点

登记：节点表（id、label、坐标与尺寸若有）、边表（id、from、to、label）、语义方向依据 required_edges（用户声明的应有方向，如"原料→反应"）是否存在。没有 required_edges 时脚本只能查结构与几何问题，箭头方向对错无从判定，必须在 uncertainties 写明"方向未核验"，不许把"没报错"说成"方向正确"。坐标缺失时几何检查（重叠/交叉/穿框）跳过并声明，只做结构检查+重排。节点 label 与 id 分开登记，重排后 label 原样保留。

## 执行步骤

1. 把图枚举为 input.json（nodes/edges/required_edges），枚举结果先与原图逐项核对：节点数、边数对得上才继续。
2. 运行 `python3 scripts/diagram_check.py input.json --out-dir out`，得 diagram_report.json 与 diagram_relayout.svg。
3. 逐条处置 issues：arrow_reversed 回到语义依据确认后改向（改的是边表方向并记录）；isolated_node 确认是图例注释还是漏连；duplicate_edge 确认是双通道还是误画；overlap/crossing/through_node 用重排结果解决或手动微调坐标。
4. 核对重排 SVG 与输入的节点集、边集（id、from、to、label）完全一致，只有坐标变化；有环图脚本退化为网格排布并在报告声明，须人工确认环的表达（反馈回路通常需弯箭头，脚本直边仅为占位排布）。
5. 汇总 result.json，evidence 定位到节点/边 id。

## 判断规则要点

详见 references/rules.md。核心：箭头方向只能对照语义依据判定，脚本不"理解"科学含义；重排只改坐标，绝不增删节点边、不改向；交叉与穿框按中心连线几何判定，是版面质量信号而非科学错误，处置优先级低于方向错误；孤立节点与自环先问语义（反馈回路、图例）再决定去留，不自动删除。

## 质量门

- [ ] 枚举的节点数/边数与原图核对一致
- [ ] 方向核验状态明确：已对照 required_edges 或声明未核验
- [ ] 每条 issue 有处置（改/留+理由/待用户确认）
- [ ] 重排前后节点集、边集、label 逐项一致，仅坐标不同
- [ ] 重排后无节点重叠（复核 positions）
- [ ] 原图文件未覆盖，产物为可编辑 SVG 文本

## 异常与不确定性

required_edges 与边表冲突且用户未确认哪边对：报告冲突、status=partial，不擅自改向。节点 label 重复但 id 不同：提示可能为同一实体画了两遍，请用户确认是否合并，脚本不自动合并。图中有环：分层排布不适用，网格退化结果只保证不重叠，环路箭头走向须人工调整，写入 uncertainties。边 label 含条件/数值时原样保留，不改写。

## 输出契约

输出：diagram_report.json、diagram_relayout.svg（可编辑 SVG 文本，rect+text+带 marker 的 line，非图片数据）、处置说明（.md）、result.json。result.json：case_id 原样回填（缺失 null）、result{node_count, edge_count, issues_by_type, relayout_method, direction_checked}、evidence[{claim, source, locator（节点/边 id）, quote_or_value}]、status、uncertainties[]、artifacts[]、log[]（含规则版本 diagram-check-1.0）。不伪造图片数据；重排 SVG 由输入节点边确定性生成。

## 禁止事项

禁止在无语义依据时断言箭头方向正确或擅自改向；禁止重排时增删节点/边或改 label；禁止自动删除孤立节点、自环、重复边（先确认语义）；禁止把几何交叉说成科学错误；禁止覆盖原图；禁止凭位图猜测枚举关系后不经核对直接交付。
