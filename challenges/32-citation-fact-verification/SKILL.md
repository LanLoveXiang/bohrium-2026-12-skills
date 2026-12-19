---
name: citation-fact-verification
description: 核验论文/报告中每条主张与引用是否对应:引用存在性、著录格式、主张强度与证据等级匹配,输出逐条核验台账
---

# 引用与事实核验

## 触发 / 不触发
触发:收到带引用的文稿(论文、综述、报告、标书)并要求核查引用是否真实对应主张、著录是否规范、结论强度是否超出证据时触发。典型输入:正文+参考文献表,或主张清单+文献清单。

不触发:不触发:单纯改语言润色(不查引用)、从零写综述找文献、只排版参考文献格式而不核主张对应关系。相邻区分:文献筛选排序看相关性,本包看已引文献与主张的对应真实性;逻辑审查(34)看推理链,本包看证据锚点。

## 输入盘点
- 文稿正文(含文中引用标记)与参考文献表,或结构化主张/文献清单
- 每条文献的作者、年份、标题、出处、DOI(如有)、研究类型
- 缺失处理:无参考文献表时只能核文中标记一致性,status 记 partial;研究类型不明标 evidence_level=unknown 并进 uncertainties,不得猜测等级
盘点动作:先列出实际收到的文件与字段清单再开工;材料与任务描述不一致时以实际材料为准并在 result.json 的 log 中记录差异。

## 执行步骤
1. 盘点:列出全部主张句与全部参考文献条数,逐条编号 C1..Cn,禁止抽样
2. 结构化:把主张(含强度 causal/efficacy/association/descriptive/speculative)与文献录入 input.json,强度按正文措辞判定并记录依据词
3. 运行脚本:python3 scripts/citation_check.py --input input.json --output citation_report.json,得到存在性/格式/强度匹配/孤儿引用结果
4. 原文复核:对 fail/review 项查文献原文(摘要至少),确认原文结论方向、对象、数值与主张一致;查不到原文的写进 uncertainties,不得写成已核实
5. 逐条处置:每条主张给保留/改弱措辞/换引用/删除/无法判定五选一并附理由与定位(段落+引用键)
6. 汇总台账:输出核验表与 result.json,evidence 逐条定位到正文段落与文献条目

## 判断规则要点
核心规则:因果/疗效主张需 RCT 或 Meta 分析级证据;相关性证据只能支撑 association 措辞;引用不存在、年份不符、孤儿引用必须逐条列出;强度判定看措辞不看作者意图。详见 references/rules.md。

## 质量门
提交前逐项核对,不通过必须修复或在 uncertainties 显式声明:
- [ ] 主张总数=台账行数,无遗漏无抽样
- [ ] 每条 fail/review 有处置建议与定位
- [ ] 强度超证据项已改弱或显式声明未改理由
- [ ] 查不到原文的引用全部进 uncertainties,未冒充已核实
- [ ] 脚本已运行且输出文件在 artifacts 中

## 异常与不确定性
文献真实存在性需外部数据库/原文确认,脚本只核内部一致性;无法访问原文、研究类型不明、数值无法比对时逐条写入 uncertainties 并将 status 降为 partial。
通则:异常不静默处理;无法核验的结论不写成事实;status=partial/blocked 时在 uncertainties 说明缺什么、已完成什么。

## 输出契约
输出文件:
- `citation_report.json(脚本输出)`
- `核验台账.md(逐条主张: verdict/问题/处置/定位)`
- `result.json`
result.json 字段:case_id(来自 case.json 原样回填,缺失填 null 并说明)、result(核心产出结构化摘要)、evidence(每条关键结论含 source 文件名、locator 段落/行/字段、quote_or_value 原文或原值)、status(completed/partial/blocked)、uncertainties(逐条列出,无则空数组)、artifacts(产出文件相对路径)、log(关键步骤与脚本调用,含规则版本)。原始输入不覆盖,中间产物与最终产物分开命名。

## 禁止事项
- 不捏造 DOI、作者、年份或文献条目
- 不把未查原文的引用写成已核实
- 不静默删除问题引用或改弱主张而不记录
- 不以期刊名气代替证据等级判定
