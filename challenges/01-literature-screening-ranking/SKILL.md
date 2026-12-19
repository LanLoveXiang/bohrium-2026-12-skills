---
name: literature-screening-ranking
description: 按预设纳排标准对文献清单逐条筛选、加权评分排序并生成可审计的逐条理由台账时使用
---

# 文献筛选与智能排序

## 平台执行协议（最先执行，优先于下文一般步骤）

本题是有限快照内的全记录筛选：固定研究问题 + 给定候选集（可能含实际查询输入、重复导出与冲突意见等明确标注的输入夹具），不联网、不声称全局召回、不编造人工复核。评分看相关性标签与标注标准是否一致、关键文献是否排到用户会看的位置、每条保留/待定/排除能否复核。

1. **先盘点材料**：先运行 `ls -R /input`，再读 `/input/case.json`（取 `case_id`、`output_contract` 全部字段）与全部材料：研究问题、纳排/标注标准、候选记录、查询输入、冲突意见。逐项登记文件名、记录总数、字段完整度（题名/摘要/年份/DOI/来源缺失数）；材料与 case.json 描述对不上时以实际文件为准并记入 `log` 与 `uncertainties`。
2. **骨架先落盘（save early）**：判断前先把 `result.json` 骨架写到 `/app/output/result.json`：含 `case_id` 与 `output_contract` 全部字段，`status="partial"`，`result.records` 按候选集逐条预填 `id`（判断字段先空）。每完成一批回写，禁止攒到最后、禁止漏条——全记录覆盖是硬指标，漏一条即该条 0 分。
3. **强制结构化交付表**：每条记录恰好一行：`id`（与输入逐字一致）、`decision`（include/uncertain/exclude 三选一）、`relevance_tier`（direct/indirect/irrelevant，与 decision 对应关系见 rules.md）、`rank`（全集名次，确定性平局规则）、`score`（加权满足比例，注明口径）、`reasons`（命中/未命中哪条纳排条件）、`evidence`（摘要/题名原文片段+字段定位；无摘要写明缺失）、`duplicate_group`/`canonical_id`（重复与版本变体归组，非重复填 null）、`confidence` 与复核标记。元数据（题名/年份/作者/DOI）原样回填，不改写、不补造；缺失填 null 并说明。
4. **语义判断优先于关键词**：候选集规模可逐条读时（固定案例量级），必须逐条读题名+摘要做语义相关性判断（研究对象/人群/方法/设计是否真匹配），脚本关键词得分只是初筛与台账骨架。标题出现关键词但对象/人群/设计不匹配→不得排前；标题无关键词但摘要实质相关→不得排除。脚本结论与语义判断冲突时以语义为准，在 reasons 写明推翻脚本的依据片段。综述与原始研究、预印本与正式版必须区分标注，不得混排不标识。
5. **脚本实际运行**：把 criteria+records 写成 `/app/work/screen_input.json` 后实际运行 `python3 /skills/weekly-skill/scripts/screen_rank.py /app/work/screen_input.json /app/output/screening_result.json`（路径不存在时在 Skill 目录内定位同名脚本并在 log 记录实际路径），产出排序 JSON 与 `screening_result_ledger.csv` 台账；脚本输出（counts、duplicate_groups、台账行）摘要纳入 `evidence`。脚本没跑成时在 log 写明原因、手工逐条建同格式台账，status 不得为 completed。
6. **必交文件清单逐项验证**：`/app/output/result.json`、`/app/output/screening_result.json`、`/app/output/screening_result_ledger.csv`、`/app/output/report.md` 逐项确认存在且非空；缺失立即补产。report.md 含计数对账、纳入/待定/排除清单、重复归组、临界复核与遗漏说明（快照边界：只对给定候选集负责，不声称库外召回）。
7. **结束前自检**：对照 `output_contract` 字段逐项核对齐全；记录数=输入总数且 id 一一对应；include+uncertain+exclude=总数；rank 为 1..N 无重复、平局规则已声明；每行 decision/tier/reasons/evidence 非空；重复组只保留一个 canonical 参与推荐排序、其余标注变体关系；status 与实际完成度一致。最后用 `python3 -m json.tool /app/output/result.json` 校验 JSON 可解析。

## 1. 触发 / 不触发边界

**触发**：收到一批候选文献（题名/摘要/元数据）与明确的纳入、排除标准，要求筛出纳入集、给出排序或逐条说明为何保留/排除时触发。

**不触发**：尚无候选清单需先检索（转多数据库联合检索）；评价已纳入文献的方法学质量（转文献研究质量评价）；追踪新发表文献（转最新文献发现与追踪）。标准完全未定且未授权拟定时先澄清，不自行发明纳排口径。

## 2. 输入盘点

先清点收到的材料并写入盘点记录，再开始处理；不假设不存在的材料。盘点至少包括：

- 候选文献清单：每条至少 id 与题名，尽量含摘要、年份、作者、来源
- 纳排标准：逐条列明必需（required）、权重与判定字段（题名/摘要/全文）
- 纳入阈值与排序偏好（是否只要前 N 条）
- 缺失处理：摘要缺失标 uncertain 列入补材料清单，不直接排除；标准缺失时向用户确认或以草案标注待确认，绝不静默自拟口径

盘点结果（总数、字段完整度、缺失项）必须出现在最终报告中，并与产出计数对账。

## 3. 执行步骤

1. **盘点输入**：清点总数、字段完整度、重复 id；总数须与后续台账对账。产出：见本步说明与输出契约。
2. **标准结构化**：每条标准转 criteria JSON：id、label、field、keywords（含中英文同义词与缩写）、weight、required；排除标准单独成组。产出：见本步说明与输出契约。
3. **运行筛选脚本**：python3 /skills/weekly-skill/scripts/screen_rank.py /app/work/screen_input.json /app/output/screening_result.json，产出排序与 output_ledger.csv 逐条逐标准台账。产出：见本步说明与输出契约。
4. **人工复核三类**：uncertain 全部复核；阈值±0.1 临界记录复核；命中排除但高分记录复核是否误伤。产出：见本步说明与输出契约。
5. **汇总对账**：纳入/排除/不确定计数之和等于输入总数；排序清单每条理由回指台账行。产出：见本步说明与输出契约。

脚本仅用 Python 标准库、不联网；运行前可用 `--self-test` 验证脚本完好。脚本输出是判定依据，人工复核只处理脚本标记的不确定与冲突项，复核结论留痕。

## 4. 判断规则要点

硬排除优先于得分；必需纳入未满足即排除、无法判定（字段缺失）则 uncertain；否定语境关键词（non-adults、非成人）不算命中；得分是加权满足比例而非质量分，临界区人工复核。细则见 references/rules.md。

完整规则、常见坑与证据要求见 `references/rules.md`，执行前通读，冲突时以 rules.md 的细则为准并在报告中注明所用规则版本。

## 5. 质量门

提交前逐项核对，任一不通过必须修复或在 uncertainties 中显式声明：

- [ ] 输入总数 = 纳入 + 排除 + uncertain
- [ ] 每条记录台账有逐标准判定与证据片段或缺失说明
- [ ] 无摘要记录未被静默排除
- [ ] 临界与高分被排除记录已复核留痕
- [ ] 排序规则写明可复现
- [ ] evidence 能定位到台账行或输入字段

## 6. 异常与不确定性

字段缺失致无法判定标 uncertain 并写明缺什么；标准含糊（如「高质量」无操作定义）列两种解读及影响，不擅自选一；语境存疑保留原文片段交人工裁定。

通用原则：缺数据、冲突、无法核验一律显式标注，绝不静默处理；status 为 partial 或 blocked 时在 uncertainties 中写明缺什么、已完成什么。

## 7. 输出契约

输出文件清单：

- screening_result.json（排序、决策、逐条理由、台账）
- screening_result_ledger.csv（逐条逐标准判定表，脚本自动产出）
- report.md（计数对账、纳入与 uncertain 清单、临界复核）
- result.json

`result.json` 字段：`case_id`（来自 case.json 原样回填，缺失填 null 并在 uncertainties 说明）、`result`、`evidence`（每条含 claim/source/locator/quote_or_value）、`status`（completed/partial/blocked）、`uncertainties`、`artifacts`、`log`（关键步骤与脚本调用记录，含规则版本）。

本题 result 结构：result 含 counts{include,exclude,uncertain}、total、threshold、records 逐条表（id/decision/relevance_tier/rank/score/reasons/evidence/duplicate_group/canonical_id）、duplicate_groups、omission_note（快照边界与遗漏说明）；evidence 引用台账判定与字段定位；uncertainties 列 uncertain 原因。

无定位的结论不得写成事实；原始输入不覆盖，中间产物与最终产物分开命名。

## 8. 禁止事项

- 不捏造文献、摘要或命中证据，片段须来自输入原文
- 不静默丢弃任何记录，包括重复 id 与残缺记录
- 不用期刊名气、被引次数替代纳排标准（标准明文规定除外）
- 不把 uncertain 改判排除凑数字
- 改标准口径或权重须声明并记录版本
- 不捏造引用、数据、来源或检索记录；无法核验的内容进入 uncertainties。
