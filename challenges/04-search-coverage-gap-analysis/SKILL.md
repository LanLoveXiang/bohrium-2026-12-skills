---
name: search-coverage-gap-analysis
description: 以独立参考集为分母计算检索覆盖率、逐条归因漏检原因并在补检后复算覆盖率时使用
---

# 检索覆盖率与遗漏分析

## 平台执行协议（先读本节）

评分核心：完成「算覆盖—列漏检—做补检」闭环，且覆盖率分子分母来自可核对的独立参考集。禁止以检索结果定义分母、禁止把未命中当不相关划掉、禁止归因泛泛、禁止补检空转后宣称遗漏下降。

案例形态（组织方修订）：真实科学文档 + Crossref/EuropePMC/出版商的真实响应记录 + 保留的参考文献图谱（reference graph）+ 明确的查询/参考集/迭代/质量流程 + 组织方本地增量导入状态。**只对给定材料与本地导入状态下结论**：不宣称实时远程库覆盖、不宣称全球新颖性/最新发表、不编造全文/引用/撤稿状态；响应里没有的字段写缺失，不用常识补。

1. **先盘点材料**：先 `ls -R /input`，再读 `/input/case.json` 与 task.md。逐项登记：case_id、output_contract 全部字段（原样抄录字段名）、参考集（provenance、独立性、冻结版本、条数）、检出集（每条来源与响应出处：Crossref/EuropePMC/出版商哪一份响应、哪个字段）、查询式与检索字段/时间窗/迭代轮次、参考文献图谱边、增量导入状态、诊断信息。盘点表（文件/字段/条目数/缺失项）写入报告开头；参考集不独立时停止报覆盖率并说明同义反复。
2. **Save early**：盘点后立即写 `/app/output/result.json` 骨架（case_id、output_contract 各字段占位、result、evidence、status=partial、uncertainties），命中矩阵逐条增量填入并回写。
3. **先建命中矩阵**：参考集去重冻结后逐条判定命中状态（标识符匹配优先，标题+作者+年份近似匹配须标注待人工裁决并留裁决记录），每条漏检必须指认具体原因：哪一次查询、哪一个字段、哪一个来源、哪条限定造成的；证据不足写 unknown 并列待补查项，不猜。每条判断带**字段级证据锚点** `evidence_anchor{file, field, record_id, value}`（字段写到 JSON 路径/响应字段名粒度，如 `records[3].indexed_in_searched_sources`，value 为原始值，不写转述）；脚本对缺锚点的归因逐条报警，报警未清零须在 uncertainties 声明。多来源响应字段冲突时并列呈现两值与取舍理由，不静默覆盖（见 rules.md）。
4. **脚本实跑**：矩阵整理为 `/app/work/input.json` 后运行 `python3 /skills/weekly-skill/scripts/coverage_gap.py /app/work/input.json /app/work/output.json --report /app/output/report.md`（路径不存在时在 Skill 目录内定位同名脚本并记录实际命令）。`--report` 直出的报告数值与 output.json 同源，**报告以它为底稿增补裁决/复核列，禁止手改其中数字**。把总覆盖率（同报分子/分母原数与 `coverage_ci95` Wilson 区间）、毛/可评价双分母、**剔除模糊匹配的保守覆盖率**、来源级覆盖率与独有命中、**分层覆盖矩阵 coverage_by_stratum**（年份段/语言/类型/收录状态，指出系统性缺口在哪一层）、漏检归因（含 `pinpoint{query_id,field,source_checked,excluded_by_limits,synonym_term,time_window}`，材料有哪项填哪项，缺项不编）、**脚本生成的逐条 hit_matrix**（不要手拼矩阵，避免与脚本判定不一致）、标识冲突清单、图谱与迭代汇总（含每轮 newly_matched_ids 与 zero_gain 空转标记）、对账结果纳入 evidence；补检后以**同一分母**重跑复算并报 newly_matched、边际收益与残余漏检再归因。分母指纹 `denominator_fingerprint` 写入报告，补检前后指纹不一致即分母被改动，必须回滚。脚本失败时记录原因并手工逐条复算，不得跳过复算。输入字段名容错：脚本接受 DOI/Title/database/Year 等别名与 records/items、retrieved/results 变体，但映射时仍须逐项核对材料原字段，不得靠容错猜字段含义。
   - **近似漏检候选必裁决**：`near_miss_candidates`（题名相似度 0.80–0.95）逐条裁决是否为同一文献（副标题省略/版本差异常见）：确认同一文献→在 input 中补标识后重跑改判；确认不同→记录理由维持漏检。未裁决条目进 uncertainties，不得静默当硬漏检、也不得直接算命中。
5. **补检必须定向**：以脚本 `supplementary_plan` 为执行清单——已按漏检类别分组、给出动作、目标 id、上限可找回数，术语类附由漏检文献实际用词生成的查询式模板 `query_template`（`synonym_term` 须来自漏检文献题名/摘要原文并带锚点）。逐条记录实际执行的新增查询式、迭代轮次、导入状态与新增命中，并与 plan 的上限对照；补检无新增命中时如实报告边际收益为零与残余遗漏，不宣称改善。停止规则见 rules.md，并参考 `saturation_estimate`（末轮零新增=饱和信号；衰减外推仅作是否再补一轮的参考）；脚本 `stop_assessment` 与人工判断不一致时以更保守者为准并记录分歧。`capture_recapture_sensitivity` 与 `retrieved_reference_overlap` 只作敏感性提示，禁止表述为绝对覆盖率/查准率。
6. **完整性对账（交付前必过）**：原始参考条数−重复=去重分母；命中+漏检=分母；归因条数=漏检数；可评价+不可用=分母；补检后命中=补检前+新增命中；命中矩阵行数=分母。任一等式不成立先修矩阵再交付，并在报告中原样呈现对账表。
7. **必交文件清单逐项验证**：结束前逐项核对、缺失补产——`result.json`、覆盖率报告（.md）、逐条命中矩阵、漏检分类汇总、补检/迭代记录与复算、残余遗漏清单、脚本输出 output.json。output_contract 另有指定文件/字段时以其为准逐项对勾。
8. **结束前自检**：①output_contract 字段逐个存在；②分母口径与公式写明、双分母都报；③参考集每条都有命中状态，无一条被划掉；④每条漏检有类别+锚点或 unknown，unknown 占比已报；⑤补检前后同分母、参考集外新文献未进分子；⑥残余遗漏完整保留；⑦对账等式全成立；⑧`python3 -m json.tool /app/output/result.json` 可解析；⑨status 与完成度一致。

### 强制交付物与命中矩阵模板
| 参考文献（标识） | 命中状态 | 匹配依据 | 检出查询/来源 | 漏检类别 | 归因证据 | 补检动作 | 补检后状态 |
|---|---|---|---|---|---|---|---|

交付物：覆盖率报告（公式、分子分母、来源级覆盖率）、逐条命中矩阵、漏检分类汇总、补检记录与复算结果、残余遗漏及解释、`/app/output/result.json`。

**强制附加表**（报告内必须出现）：
| 对账项 | 数值 | 等式是否成立 |
|---|---|---|
（原始/重复/去重分母/命中/漏检/归因合计/可评价/不可用/补检新增，逐行填）
| 迭代轮次 | 查询式（原文） | 来源 | 导入状态计数 | 本轮新增命中 id | 累计覆盖率 |
|---|---|---|---|---|---|
| 参考图谱边（from→to） | 两端是否在参考集内 | 与漏检的关系（如漏检文献被谁引用） |
|---|---|---|
| 复核抽查 id | 原判定（命中/漏检+类别） | 复核人/依据（锚点） | 复核结论（一致/不一致） | 分歧处置（改判/维持+理由） |
|---|---|---|---|---|

命中矩阵直接采用脚本 `hit_matrix` 输出逐行呈现（reference_id/doi/title/usable/status/match_basis/match_flags/retrieved_id/source/miss_reason_code/evidence/evidence_anchor/supplementary_status），人工只补裁决列，不改脚本判定值；改判须重跑脚本。

## 1. 触发 / 不触发边界

**触发**：用户问检索是否检全、漏了哪些已知文献、检索式或数据库选择是否足够，或给出一份已知相关文献清单要求核对检出情况时触发。系统综述检索策略验证、查新报告的完整性论证都属此类。

**不触发**：没有独立参考集、只是想合并多库结果去重（转多数据库联合检索）；对检出集做纳排筛选（转文献筛选与智能排序）。若用户拿检出集本身当参考集，先指出这是同义反复并协助建立独立参考集，不直接计算。

## 2. 输入盘点

先清点收到的材料并写入盘点记录，再开始处理；不假设不存在的材料。盘点至少包括：

- 独立参考集：来自本次检索之外的已知相关文献（如既往系统综述纳入文献、专家清单、引文追踪结果），必须注明 provenance 来源与 independent 独立性
- 检出集：本次检索结果，每条带 source 来源字段
- 诊断信息（用于漏检归因）：漏检文献是否被所检数据库收录、题名摘要是否含检索词/同义词、是否被年份语言等限定排除、是否曾检出但被筛选误排；缺失时归因只能写 unknown
- 可选补检集：针对漏检原因补检后的新增检出，用于复算覆盖率

盘点结果（总数、字段完整度、缺失项）必须出现在最终报告中，并与产出计数对账。

## 3. 执行步骤

1. **审查参考集独立性**：确认参考集来源独立于本次检索；不独立则停止计算覆盖率，先说明同义反复问题并建议参考集构建方式（既往综述、引文追踪、专家提名）。产出：见本步说明与输出契约。
2. **参考集内部去重**：同一文献在参考集中重复会虚增分母，脚本先去重并报告重复条目。产出：见本步说明与输出契约。
3. **运行覆盖率脚本**：python3 scripts/coverage_gap.py input.json output.json，得到总覆盖率、各来源覆盖率、漏检清单与逐条归因。产出：见本步说明与输出契约。
4. **逐条核实归因证据**：unknown_insufficient_evidence 的漏检逐条补查诊断字段（查数据库收录、看题名摘要用词、核限定条件）后重跑；模糊题名匹配逐条人工确认。产出：见本步说明与输出契约。
5. **针对性补检**：按归因采取对应动作：术语不匹配补同义词、未被收录补数据库、限定排除放宽限定、筛选误排恢复记录；补检集单独保存不与原检出集混同。产出：见本步说明与输出契约。
6. **复算并报告**：以同一参考集为分母复算补检后覆盖率，报告增量、仍漏检清单及原因、补检带入的参考集外新文献（不进分子）。产出：见本步说明与输出契约。

脚本仅用 Python 标准库、不联网；运行前可用 `--self-test` 验证脚本完好。脚本输出是判定依据，人工复核只处理脚本标记的不确定与冲突项，复核结论留痕。

## 4. 判断规则要点

覆盖率=参考集中被检出的条数/参考集去重后总条数，分母永远来自独立参考集，严禁用检出集定义分母；漏检逐条归因且证据不足时写 unknown 不猜测；补检后以同一分母复算。细则见 references/rules.md。

完整规则、常见坑与证据要求见 `references/rules.md`，执行前通读，冲突时以 rules.md 的细则为准并在报告中注明所用规则版本。

## 5. 质量门

提交前逐项核对，任一不通过必须修复或在 uncertainties 中显式声明：

- [ ] 参考集 provenance 与 independent 已声明，不独立时未报告覆盖率数字
- [ ] 分母是参考集去重后条数，分子是其中被检出条数，公式写在报告中
- [ ] 每条漏检有归因代码与证据，或显式 unknown 并说明待补查项
- [ ] 模糊题名匹配已逐条人工确认或列入待确认
- [ ] 各来源覆盖率与总覆盖率口径一致（同一分母）
- [ ] 补检后覆盖率以同一分母复算，参考集外新文献未计入分子
- [ ] 仍漏检清单完整保留，未因补检而消失
- [ ] 对账等式全成立（原始−重复=分母、命中+漏检=分母、归因合计=漏检、可评价+不可用=分母、矩阵行数=分母）
- [ ] 毛/可评价双分母覆盖率都报且主结论注明口径；unknown 归因占比已报（>1/3 须声明分析未完成）
- [ ] 图谱边与迭代/导入状态已登记，悬空边与孤立参考条目已列；结论未越出给定材料与本地导入状态
- [ ] 保守覆盖率（剔除模糊匹配）与主覆盖率同报；年份/作者不一致标记与标识冲突逐条裁决或列待裁决
- [ ] 每条漏检归因带字段级 evidence_anchor 或缺锚点已声明；补检边际收益与 zero_gain 如实报告
- [ ] 分母指纹补检前后一致；复核抽查表已填，不一致条目已改判重跑或记录分歧理由
- [ ] 覆盖率同报分子/分母原数与 Wilson CI；分层矩阵已呈现或声明材料无分层字段；近似候选逐条裁决或列待裁决；补检按 supplementary_plan 执行并与上限对照，饱和估计已引用；报告为 --report 直出底稿、数字未手改

## 6. 异常与不确定性

参考集本身可能不完整或有偏倚（只代表已知相关文献），覆盖率结论须限定为对该参考集而言；诊断字段缺失的漏检归因写 unknown 并列补查清单；题名模糊匹配存在误判可能，确认前覆盖率标注为含待确认匹配。

通用原则：缺数据、冲突、无法核验一律显式标注，绝不静默处理；status 为 partial 或 blocked 时在 uncertainties 中写明缺什么、已完成什么。

## 7. 输出契约

输出文件清单：

- coverage_result.json（覆盖率、来源覆盖率、漏检归因、补检复算）
- report.md（参考集说明、公式、漏检逐条表、补检动作与复算、仍漏检清单）
- result.json

`result.json` 字段：`case_id`（来自 case.json 原样回填，缺失填 null 并在 uncertainties 说明）、`result`、`evidence`（每条含 claim/source/locator/quote_or_value）、`status`（completed/partial/blocked）、`uncertainties`、`artifacts`、`log`（关键步骤与脚本调用记录，含规则版本）。

本题 result 结构：result 含 reference_provenance、reference_independent、coverage_before_supplementary{reference_total,matched,coverage}、per_source_coverage、misses_by_reason、coverage_after_supplementary 与 coverage_delta（如有补检），并须含脚本输出的 denominators（毛/可评价双口径）、coverage_excluding_fuzzy、coverage_ci95、coverage_by_stratum、supplementary_plan、saturation_estimate、near_miss_reference_ids、denominator_fingerprint、hit_matrix、identifier_conflicts、unique_source_hits、reference_graph、iterations、reconciliation、supplementary_newly_matched_ids、supplementary_marginal_benefit、still_missed_by_reason、stop_assessment（如有补检）；evidence 引用匹配依据与归因证据定位（文件名+字段/记录 id+原始值）；uncertainties 列参考集局限、unknown 归因、未裁决近似候选与响应字段冲突。

## 7.1 与基础方案的边界（增益对照口径）

同参考集、同查询预算下与不加载 Skill 的基础 Agent 对照，增益只认下表可核验差异，不认自述：

| 基础 Agent 常见失效 | 本 Skill 的机制 | 可核验落点 |
|---|---|---|
| 以检索结果定义分母，覆盖率虚高 | 独立性审查 + 分母指纹，independent 非 true 拒绝报覆盖率 | reference_independent、denominator_fingerprint、warnings |
| 未命中当不相关划掉 | 逐条 hit_matrix 全保留，矩阵行数=分母对账 | hit_matrix、reconciliation |
| 归因泛泛（数据库不足/关键词不好） | 六类证据门控归因 + 字段级锚点，证据不足写 unknown | miss_attribution、evidence_anchor、unknown 占比 |
| 补检空转后宣称遗漏下降 | 每轮 newly_matched/zero_gain、边际收益、停止评估 | iterations、supplementary_marginal_benefit、stop_assessment |
| 模糊匹配/同题不同 DOI 静默算命中 | 模糊单列+保守覆盖率；同题不同 DOI 不自动匹配并单列冲突 | coverage_excluding_fuzzy、identifier_conflicts |

边界：本 Skill 不替代数据库接入、全文阅读与系统综述正式纳排；参考集质量决定结论上限，覆盖率只对该参考集成立。

无定位的结论不得写成事实；原始输入不覆盖，中间产物与最终产物分开命名。

## 8. 禁止事项

- 严禁用检出集或其子集定义分母计算覆盖率
- 不把检出总数多表述为覆盖率高
- 漏检归因无证据时不编造原因，写 unknown
- 补检带入的参考集外文献不计入覆盖率分子
- 不删除仍漏检记录或把它们移出分母以抬高覆盖率
- 不把对参考集的覆盖率表述为对全部相关文献的覆盖率
- 不捏造引用、数据、来源或检索记录；无法核验的内容进入 uncertainties。
