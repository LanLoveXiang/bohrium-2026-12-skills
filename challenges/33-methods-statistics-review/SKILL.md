---
name: methods-statistics-review
description: 审查研究方法与统计:复算t检验与p值、效应量、样本量、多重比较校正,按设计给出检验选择决策
---

## 平台执行协议（最先执行，优先于下文一般步骤）

1. **先读输入**：先读 `/input/case.json`（取 `case_id`、`output_contract` 全部字段、任务约束）与 `/input/materials/` 材料清单（逐个登记文件名、页数/段落数、图表数、是否可解析）；材料与任务描述不一致时以实际材料为准并记入 `log`。稿件是 PDF 时读实际 PDF 文本层，不假设标签即内容。
2. **骨架先落盘（save early）**：动手审查前，先把 `result.json` 骨架写到 `/app/output/result.json`：含 `case_id` 与 `output_contract` 全部字段（无契约字段时用下文输出契约字段），`status="partial"`，各检查面先填 `未检查`。之后每完成一个检查面就回写更新，禁止攒到最后一次性写。
3. **强制结构化审查单**：`result.findings` 是逐条问题表，每条必须含：`id`（F1、F2…）、`facet`（五检查面之一：研究设计/变量定义/统计方法/样本量/结果报告）、`cross_facet`（六类审查面映射：事实核验/引用支持/方法设计/统计报告/论证链/学术规范，可多选）、`location`（节号+段落/表号/图号）、`quote`（原文原句或原值，逐字摘录）、`defect_type`（仅四选一：事实错误/证据不足/规范问题/建议性意见）、`severity`（严重/一般/建议，判定阈值见 rules.md）、`basis`（判断依据：方法学常识或复算数字）、`revision`（作者可逐条回复的修改建议）、`status`（问题/待复核）。没有 `location+quote` 的意见不许写入 findings，只能进 `uncertainties`。
4. **覆盖矩阵**：`result.coverage` 逐面给出五检查面与六类审查面各自的状态（通过/问题/待复核/未检查）与 findings 条数；某一面无问题也要写「通过+核查了什么」，不许整面缺席。区分「作者没有报告」（证据不足/规范问题）与「作者做错了」（事实错误），不得混写。
5. **脚本实际运行**：抽取完全部报告统计量（t/df/p/效应量/CI/各比较 p 值/样本量参数）后、写 findings 之前，把它们组装为输入 JSON 实际运行 `python3 scripts/stats_review.py --input <输入>`（design/reported/multiple_p/sample_size/welch_t 按材料有无组合）；脚本原始输出存 `/app/output/stats_review.json`，关键复算值（复算 p、校正后 p、反算 n、推荐检验）逐条写入对应 finding 的 `basis` 与 `evidence`（source 写脚本输出文件名）。脚本没跑成时在 `log` 写明原因，相关 finding 标待复核，不许凭心算填数。
6. **结束前自检**：逐项对照——`output_contract` 字段是否齐全；每条 finding 是否有 location/quote/defect_type/severity/revision；coverage 五面+六类是否都有状态；严重度是否与缺陷性质相称（未把建议写成重大缺陷、未把硬伤写成建议）；`status` 与实际完成度是否一致；`uncertainties` 是否列出全部待复核与未检查项。最后用 `python3 -m json.tool /app/output/result.json` 校验 JSON 可解析，校验不过先修 JSON 再交付。

# 研究方法与统计审查

## 触发 / 不触发
触发:收到论文/方案的方法与统计部分(或原始分组数据+报告的统计量),要求审查检验选择是否恰当、p 值与效应量是否可复算、样本量与多重比较是否合理时触发。

不触发:不触发:从零做数据分析出结果(用 36/38)、只核引用(用 32)、只看论证修辞(用 34)。本包是审查与复算,不是替作者重做全部分析;原始数据缺失时只复算报告统计量并声明边界。

## 输入盘点
- 方法描述:设计类型、结局类型、分组/配对、样本量、所用检验与显著性阈值
- 报告的统计量(t/df/p/效应量/CI)或原始分组数据
- 缺失处理:无原始数据则用 reported 模式复算 p;设计信息不全时检验选择标无法判定并列出缺什么
盘点动作:先列出实际收到的文件与字段清单再开工;材料与任务描述不一致时以实际材料为准并在 result.json 的 log 中记录差异。

## 执行步骤
1. 盘点设计:结局类型、组数、配对与否、分布假设、主要/次要结局与比较次数
2. 检验选择核对:把设计录入脚本 design 字段运行 scripts/stats_review.py,与作者所用检验比对,不一致时说明后果
3. 数值复算:有原始数据跑 welch_t;只有报告值跑 reported 复算 p,核对是否跨 0.05 翻转
4. 效应量与样本量:核对效应量报告与否;用 sample_size 按作者声称的效应量反算所需 n,与实际 n 比较
5. 多重比较:统计全部比较次数,跑 multiple_p 给 Bonferroni/Holm/BH 三种校正,判断结论在校正后是否仍成立
6. 出具审查意见:逐项问题(严重/一般/建议)+复算证据+修改建议,写入 result.json

## 判断规则要点
核心规则:默认 Welch 不假设方差齐;期望频数<5 用 Fisher;配对设计必须用配对检验;多重比较必须校正或声明探索性;只报 p 不报效应量与 CI 记缺陷。详见 references/rules.md。

## 质量门
提交前逐项核对,不通过必须修复或在 uncertainties 显式声明:
- [ ] 每个报告统计量都已复算或声明无法复算原因
- [ ] 检验选择与设计逐项对应,分歧有后果说明
- [ ] 多重比较次数数全,校正后结论变化已指出
- [ ] 样本量反算参数(alpha/power/效应量)全部写明
- [ ] 严重问题与建议分级,未把建议写成错误

## 异常与不确定性
无原始数据时无法核分布假设与数据真实性;单/双侧未声明时 p 复算按双侧并注明;样本量公式为正态近似,小样本结论注明近似性。
通则:异常不静默处理;无法核验的结论不写成事实;status=partial/blocked 时在 uncertainties 说明缺什么、已完成什么。

## 输出契约
输出文件:
- `stats_review.json(脚本复算输出)`
- `审查意见.md(分级问题清单)`
- `result.json`
result.json 字段:case_id(来自 case.json 原样回填,缺失填 null 并说明)、result(核心产出结构化摘要)、evidence(每条关键结论含 source 文件名、locator 段落/行/字段、quote_or_value 原文或原值)、status(completed/partial/blocked)、uncertainties(逐条列出,无则空数组)、artifacts(产出文件相对路径)、log(关键步骤与脚本调用,含规则版本)。原始输入不覆盖,中间产物与最终产物分开命名。

## 禁止事项
- 不把复算一致写成数据真实(复算只证算术)
- 不替作者挑选能得到显著结果的检验
- 不静默忽略多重比较与选择性报告
- 不捏造缺失的设计信息
