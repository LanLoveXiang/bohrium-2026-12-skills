---
name: citation-fact-verification
description: 核验论文/报告中每条主张与引用是否对应:引用存在性、著录格式、主张强度与证据等级匹配,输出逐条核验台账
---

# 引用与事实核验

## 平台执行协议（先读本节，优先级最高）

评分核心：把固定材料（通常是完整科学文本）审成**条目化问题清单**——每条有位置、原文、判定、严重度、修改建议——覆盖事实核验、引用支持、方法设计、统计报告、论证链、学术规范六类。只给总体评价、只查引用格式、或只套医学证据等级，都不算完成。**不预设材料有缺陷**：查无问题就如实记 pass，不为凑条数制造问题；判定含糊时记待复核，不硬判错误。

1. **先盘点材料**：运行 `输入盘点：ls -R /input`，读 `/input/case.json`（含 `output_contract` 时逐字段抄下，字段名不得改写、不得省略）与全部材料文件。登记：材料形态（全文/仅摘要/扫描 PDF）、章节结构、图表与参考文献条数、案例指定的审查面（facets）与输出字段。PDF 须实际解析原文（文本层/OCR/渲染核对图表），不依据标题或标签假设内容；解析失败的页/表记入 uncertainties 并降级处置（见 rules.md 异常表）。
2. **result.json 骨架先落盘**：盘点后立即写 `/app/output/result.json` 骨架——`case_id` 原样回填、output_contract 全部字段（无 contract 时用 `result/evidence/status/uncertainties/artifacts/log`）、`status: "partial"`，随后增量填充。
3. **强制结构化交付表 + 证据锚定**：下方表 A–E 逐表填满写入 `audit_report.md`，台账另存机读版。每条 finding 必须锚定：定位串（统一格式 `§章节 ¶段号`，有页码加 `p.N`，表图写 `Table 2`/`Fig. 1`，如 `§Results ¶3 / Table 2`）+ 原文片段（逐字短引，≤40 字/词，不改写、不拼接不同位置的句子）+ 判定依据；引用类另附被引来源的对应片段+位置。无原文锚定的问题不报；锚不到的记 pending 并说明缺什么。**主张清点口径**（防漏检与凑数）：纳入——带引用的论断、全部数值/日期/专名论断、因果/疗效/比较/新颖性（首次/最大/唯一）论断、方法与统计表述、结论句；不纳入——纯过渡句、作者明确标注的假设/展望（但须核其是否被后文当事实引用）、无争议背景常识（在表 C 备注判定理由，一行带过）。同一主张在摘要/正文/结论重复出现只编号一次，locator 列全部出现位置，数值不一致另进表 D。
4. **脚本实际运行（写死命令与时机）**：主张清单与 findings 台账初稿完成后、定稿前，把主张/参考文献/findings/**coverage/numeric_checks/unverifiable** 六块一并整理为 `/app/work/citation_input.json`（字段见脚本头注；claims 须带 locator、support_verdict、exceeded_dimensions、verification_level、source_quote，references 须带 publication_status，findings 的 pending/insufficient_evidence 须带 missing_info——脚本会逐项拦截缺失；非医学层级来源 evidence_level 用 `primary_source/dataset/standard/not_applicable`，不硬套 RCT 层级），运行：
   `python3 /skills/weekly-skill/scripts/citation_check.py --input /app/work/citation_input.json --output /app/output/citation_report.json`
   把脚本输出（summary、claim_results、findings_validation、categories_missing）纳入 `result.json` 的 `evidence` 与 `log`（含完整命令）。任一校验（findings/coverage/numeric/unverifiable）=blocked、categories_missing 非空、或 numeric 有 fail 时，补齐字段/补审缺失类别/回原文核数值后重跑，直到 blocked 清零（numeric fail 若确为原文矛盾则保留并对应一条 finding，不为过脚本改数）；脚本 fail/review 项逐条回原文复核后才定判定，脚本 pass 不等于语义支持——表 C 判定仍以读原文为准。脚本不存在或失败时记录命令与报错，改按 rules.md 手工核对并在报告中声明，status 降为 partial——不得跳过台账完整性核对。
5. **误报控制（报 error 前必做）**：回查定义、脚注、补充材料、图表注，确认不是口径/版本/四舍五入差异；把「主张原文」与「证据原文」并排比对后再定级。仍含糊 → finding_type=pending 或 insufficient_evidence，不报 error。
6. **必交文件逐项验证**：结束前逐项确认存在且非空，缺失当场补产：`/app/output/result.json`、`/app/output/audit_report.md`（含表 A–D）、`/app/output/findings_ledger.csv`（表 B 机读版）、`/app/output/citation_report.json`。output_contract 要求其他文件时以 contract 为准并同样验证。
7. **结束前自检**：对照 output_contract 全部字段逐项核对；六类审查在覆盖矩阵中每类有状态（pass/issue/pending/not_checked+理由）；findings 条数与台账行数、报告计数三处一致；每条 error/major 以上有具体改写建议；`result.json` 可解析；最后运行 `ls -la /app/output` 确认交付清单与 artifacts 一致。

### 强制交付表（列名固定）

表 A 覆盖矩阵：| 审查类别（fact/citation_support/method/statistics/argument/norm） | 覆盖章节（摘要/引言/方法/结果/讨论/表图/参考文献/声明） | 状态（pass/issue/pending/not_checked） | finding 条数 | 未查/待复核理由 |
表 B findings 台账（每条一行）：| finding_id | category | finding_type（error/insufficient_evidence/norm_issue/suggestion/pass/pending） | severity（critical/major/minor/suggestion） | locator | quote（原文片段） | 证据/依据（来源片段+位置或复算过程） | revision（具体改写/补证/删除/待复核动作） |
表 C 引用支持判定（每条带引用主张一行）：| claim_id | 主张原文+定位 | 引用键 | 来源对应片段+位置 | 支持判定（完全支持/部分支持/不支持/无法判定） | 超出范围维度（对象/干预/结局/数值/时间/确定性措辞） | 处置 |
表 D 数值一致性（每个关键量一行）：| 量（名称+单位+分母+时间窗） | 摘要值 | 正文值 | 表值 | 图值 | 复算（分子/分母→%） | 是否一致 | 差异处置 |
表 E 无法核实登记（每项一行，无则写「无」）：| item_id | claim/finding 引用 | locator | 缺什么 | 已尝试路径（≥1，材料内/DOI/题名） | 处置（pending/降级表述/删除） |

## 触发 / 不触发
- 触发：审查论文/报告的引用支持、事实、方法、统计、逻辑、规范，逐条给证据与严重度。
- 不触发：单纯语言润色、从零写综述找文献、只排版参考文献格式。相邻区分：文献筛选看相关性，本包看已引证据与主张的对应真实性及全文审查。

## 执行步骤
1. 盘点与骨架落盘（协议 1–2）；通读全文建章节/表图/参考文献索引，案例指定审查面优先且必须全覆盖，六类为底线覆盖。
2. 主张清点：列全部可核查主张并编号 C1..Cn（数值型、因果/疗效、比较、新颖性、方法与统计表述优先），禁止抽样；背景常识句标明无引用判定理由。强度按措辞判定并记录依据词。**三遍扫查法**（防漏）：第一遍通读建章节/表图/参考文献索引并标核心结论句；第二遍逐段抽主张并做六类审查；第三遍专项扫——(a) 全部数字/百分比/p 值/CI/样本量逐个进表 D 候选，(b) 全部日期/年份（研究期间、随访、引用年份、版本年份）核时序与正文-文献表一致，(c) 全部专名/缩略语/机构/试剂型号/量表名核拼写与首次定义，(d) 全部引用标记核存在性与作者-年份元数据。按被引来源分组批量核（同一来源一次读完其全部主张），省预算且易发现单源集中风险。
3. 六类逐项审查（细则见 rules.md）：
   - 事实核验：数值、单位、分母、时间窗、对象与来源逐项比对（表 D）；方向性错误（升/降写反）记 error。
   - 引用支持：区分「引用存在」与「引用支持结论」；逐条做语义对齐（表 C 四级判定，超出维度逐项点名：对象/干预/结局/数值/时间/确定性/方向/场景），识别结论超出引文范围的过度推断；核来源类型/出版状态/版本（预印本 vs 正式版、更正/撤稿）——能查则查并记 publication_status，查不到填 unknown 并声明未核，不冒充已核。**元数据一致性**逐条核：正文作者姓氏/年份 vs 文献表、同作者同年 a/b 消歧、同 DOI/同题名重复著录、DOI 格式、孤儿引用与无引用主张双向清单。**过度引用**：单主张堆叠 ≥6 条、装饰性引用（引而不论）、单源支撑 ≥4 条强主张，逐条指出哪条真支持。**二手引用**：数据引综述/教科书而非原始研究须标注并建议直引；转述数值与原始研究不符以原始为准。
   - 方法设计：设计类型、对照、样本与纳入、测量有效性、混杂控制、数据/代码可复现信息是否足以支撑结论。
   - 统计报告：n、检验方法、效应量与 CI、p 值表述、多重比较、缺失数据处理、假设声明；正文/表/图/摘要数字交叉核对，能复算的复算并留过程。
   - 论证链：结论跳跃、循环论证、以偏概全、缺对照推断、替代解释未排除；逐条指出断点位置。
   - 学术规范：署名与贡献、伦理、利益冲突、基金、数据/代码可用性、重复发表信号——只标记信号与证据，不作 misconduct 定性指控。
4. 脚本核对（协议 4）：内部一致性（引用键存在、著录格式、孤儿引用、强度-层级、台账完整性）交脚本；语义支持、方向、数值真实性靠原文复核，两者分开呈现。
5. 逐条定级与处置：每条 finding 按 rules.md 严重度阈值定级，revision 写具体改写句（保留被支持部分、删改超出部分）或补证/删除/待复核动作，不写「建议修改」空话。
6. 汇总：表 A 覆盖矩阵先行，报告按严重度排序呈现 findings，pass 与 pending 同样列明；result.json 的 result 含六类计数、严重度计数、覆盖状态、支持判定分布（full/partial/none/unjudgeable 计数）。**预算纪律**（64 请求/900 秒）：骨架与表 A 先落盘保底；核心结论相关主张优先深核，背景引用可只核到摘要层并声明 verification_level；外部检索每来源 ≤2 条路径（见 rules 停止规则），不为单条引用耗尽预算导致其余类别未查。

## 判断规则要点
见 references/rules.md。核心：引用存在 ≠ 支持结论；支持判定四级（完全/部分/不支持/无法判定）；强度看措辞不看意图；医学层级只适用于临床证据，非层级来源做语义对齐；错误/证据不足/规范问题/建议四分，不得混报；查不到原文记 pending，不写成已核实。

## 质量门
- [ ] 六类审查覆盖矩阵齐全，每类有状态与条数，not_checked 有理由。
- [ ] 主张总数 = 表 C 行数（带引用主张）+ 无引用主张清单，无抽样遗漏；三遍扫查（数字/日期/专名/引用标记）已完成。
- [ ] 脚本四校验（findings/coverage/numeric/unverifiable）无 blocked；support 判定与 verification_level 自洽（未读原文不判 full/partial/none）。
- [ ] 表 E 无法核实登记齐全：unjudgeable 主张与 pending finding 全部登记缺什么+已尝试路径。
- [ ] 每条 finding 有 locator+quote+依据+revision；脚本 findings_validation=pass。
- [ ] 数值关键量已填表 D 并交叉核对；能复算的已复算留痕。
- [ ] error 均已过误报控制（查定义/脚注/补充/版本）；含糊项记 pending。
- [ ] 来源版本/撤稿核查状态如实（已查/未查），未查不冒充。
- [ ] 无凑数问题：pass 结论与 issue 结论同等有据。

## 异常与不确定性
原文取不到、PDF 无法解析、引文严重歧义、来源撤稿/版本不一致、数据库权限不足时按 rules.md 异常处置表登记：能降级核的降级核（如仅摘要则支持判定上限为部分支持并声明），不能核的记 pending 进 uncertainties，status 相应降为 partial。材料缺失、无法判断、运行失败分别说明。

## 输出契约
必交：`result.json`、`audit_report.md`（表 A–E）、`findings_ledger.csv`（列：finding_id,category,finding_type,severity,locator,quote,basis,revision,missing_info）、`citation_report.json`（均在 /app/output）。result.json：case_id 原样回填、output_contract 全部字段、result（六类/严重度计数、覆盖矩阵摘要、关键 findings）、evidence（逐条 locator+quote、脚本输出）、status、uncertainties（pending 与未查项）、artifacts、log（含规则版本、脚本命令）。覆盖矩阵有 not_checked 且无理由、或台账校验未过时 status 不得为 completed。

## 禁止事项
不捏造 DOI、作者、年份、文献条目或原文片段；不把未查原文写成已核实；不静默删除问题引用；不以期刊名气代替证据判定；不预设缺陷凑条数；不对作者作学术不端定性指控（只报信号与证据）。
