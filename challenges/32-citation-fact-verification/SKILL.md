---
name: citation-fact-verification
description: 核验论文/报告中每条主张与引用是否对应:引用存在性、著录格式、主张强度与证据等级匹配,输出逐条核验台账
---

# 引用与事实核验

## 平台执行协议（先读本节，优先级最高；细则见 references/rules.md）

评分核心：把固定材料（通常是完整科学文本）审成**条目化问题清单**——每条有位置、原文、判定、严重度、修改建议——覆盖事实核验、引用支持、方法设计、统计报告、论证链、学术规范六类。只给总体评价、只查引用格式、或只套医学证据等级，都不算完成。**不预设材料有缺陷**：查无问题就如实记 pass，不凑条数；判定含糊记待复核，不硬判错误。触发：审查论文/报告的引用支持、事实、方法、统计、逻辑、规范。不触发：单纯润色、从零写综述找文献、只排版参考文献。

1. **盘点**：`ls -R /input`，读 `/input/case.json`（output_contract 逐字段抄下）与全部材料。登记材料形态（全文/仅摘要/扫描 PDF）、章节结构、图表与参考文献条数、案例指定审查面（facets，优先且全覆盖，六类为底线）与输出字段。PDF 须实际解析原文，不依据标题/标签假设内容；解析失败的页/表记入 uncertainties 并降级处置（rules.md 异常表）。
2. **result.json 骨架先落盘**：立即写 `/app/output/result.json`（case_id 原样、contract 全部字段、无 contract 时 result/evidence/status/uncertainties/artifacts/log、status=partial），增量填充。预算纪律（64 请求/900 秒）：骨架与表 A 先落盘保底，核心结论主张优先深核，背景引用可只核到摘要层并声明 verification_level，外部检索每来源 ≤2 条路径。
3. **主张清点（防漏检与凑数）**：通读建章节/表图/参考文献索引后列全部可核查主张编号 C1..Cn，禁止抽样。纳入：带引用论断、全部数值/日期/专名论断、因果/疗效/比较/新颖性（首次/最大/唯一）论断、方法与统计表述、结论句。不纳入：纯过渡句、明确标注的假设/展望（核其是否被后文当事实引用）、无争议背景常识（表 C 备注理由）。同一主张多处出现只编号一次，locator 列全部位置，数值不一致进表 D。**三遍扫查**：①通读标核心结论句；②逐段抽主张做六类审查；③专项扫全部数字/百分比/p/CI/样本量（进表 D 候选）、日期/年份（时序与正文-文献表一致）、专名/缩略语/型号/量表名（拼写与首次定义）、引用标记（存在性与作者-年份元数据）。按被引来源分组批量核。
4. **六类审查+证据锚定**（表 A–E 填满写入 audit_report.md，台账另存机读版）：每条 finding 锚定定位串（`§章节 ¶段号`，有页码加 `p.N`，表图写 `Table 2`/`Fig. 1`）+原文片段（逐字短引 ≤40 字/词，不拼接）+判定依据；引用类另附被引来源对应片段+位置。无锚定的问题不报，锚不到记 pending 并说明缺什么。
   - 事实：数值、单位、分母、时间窗、对象与来源逐项比对（表 D）；方向性错误（升/降写反）记 error。
   - 引用支持：区分「引用存在」与「引用支持结论」，逐条语义对齐（表 C 四级：完全/部分/不支持/无法判定，超出维度逐项点名对象/干预/结局/数值/时间/确定性/方向/场景）；核来源类型/出版状态/版本（预印本 vs 正式版、更正/撤稿），能查记 publication_status，查不到填 unknown 不冒充已核。元数据逐条核：作者姓氏/年份 vs 文献表、同作者同年 a/b 消歧、同 DOI/同题名重复、DOI 格式、孤儿引用与无引用主张双向清单。过度引用（单主张 ≥6 条、装饰性引用、单源支撑 ≥4 条强主张）逐条指出哪条真支持；二手引用（数据引综述而非原始研究）标注并建议直引。
   - 方法：设计类型、对照、样本与纳入、测量有效性、混杂控制、数据/代码可复现信息是否足以支撑结论。
   - 统计：n、检验方法、效应量与 CI、p 值表述、多重比较、缺失处理、假设声明；正文/表/图/摘要数字交叉核对，能复算的复算留过程。
   - 论证链：结论跳跃、循环论证、以偏概全、缺对照推断、替代解释未排除，逐条指出断点。
   - 规范：署名与贡献、伦理、利益冲突、基金、数据/代码可用性、重复发表信号——只标记信号与证据，不作 misconduct 定性。
   强度按措辞判定并记录依据词；医学层级只适用于临床证据，非层级来源（primary_source/dataset/standard/not_applicable）做语义对齐不硬套 RCT。错误/证据不足/规范问题/建议四分，不得混报。
5. **脚本实跑（台账初稿后、定稿前）**：claims/references/findings/coverage/numeric_checks/unverifiable 六块整理为 `/app/work/citation_input.json`（claims 须带 locator、support_verdict、exceeded_dimensions、verification_level、source_quote——带引用缺支持判定/核查层级脚本会拦截；references 带 publication_status；pending/insufficient_evidence 带 missing_info），运行：
   `python3 /skills/weekly-skill/scripts/citation_check.py --input /app/work/citation_input.json --output /app/output/citation_report.json`
   输出（summary、claim_results、findings_validation、categories_missing）纳入 evidence 与 log（含完整命令）；result 计数引脚本 summary 不手数。任一校验 blocked、categories_missing 非空或 numeric 有 fail 时，补齐/补审/回原文核数值后重跑至 blocked 清零（numeric fail 若确为原文矛盾保留并对应一条 finding，不为过脚本改数）；脚本 fail/review 逐条回原文复核才定判定，脚本 pass 不等于语义支持。脚本失败记录命令与报错，手工核对并声明，status 降 partial。
6. **误报控制（报 error 前必做）**：回查定义、脚注、补充材料、图表注，排除口径/版本/四舍五入差异；主张原文与证据原文并排比对再定级。仍含糊 → pending 或 insufficient_evidence。每条 finding 按 rules.md 严重度阈值定级，revision 写具体改写句（保留被支持部分、删改超出部分）或补证/删除/待复核动作，不写空话。
7. **必交验证与自检**：逐项确认存在非空、缺失当场补产：`result.json`、`audit_report.md`（表 A–E）、`findings_ledger.csv`、`citation_report.json`（均 /app/output；contract 另有要求以 contract 为准同样验证）。对照 output_contract 全部字段核对；六类每类有状态（pass/issue/pending/not_checked+理由）；主张总数=表 C 行数+无引用清单；findings 条数与台账行数、报告计数三处一致；表 E 登记全部 unjudgeable 与 pending（缺什么+已尝试路径）；来源版本/撤稿核查状态如实；result.json 可解析；最后 `ls -la /app/output` 确认 artifacts 一致。覆盖矩阵有 not_checked 且无理由、或台账校验未过时 status 不得 completed。

### 强制交付表（列名固定）

表 A 覆盖矩阵：| 审查类别（fact/citation_support/method/statistics/argument/norm） | 覆盖章节（摘要/引言/方法/结果/讨论/表图/参考文献/声明） | 状态（pass/issue/pending/not_checked） | finding 条数 | 未查/待复核理由 |
表 B findings 台账（每条一行）：| finding_id | category | finding_type（error/insufficient_evidence/norm_issue/suggestion/pass/pending） | severity（critical/major/minor/suggestion） | locator | quote（原文片段） | 证据/依据（来源片段+位置或复算过程） | revision（具体改写/补证/删除/待复核动作） |
表 C 引用支持判定（每条带引用主张一行）：| claim_id | 主张原文+定位 | 引用键 | 来源对应片段+位置 | 支持判定（完全支持/部分支持/不支持/无法判定） | 超出范围维度（对象/干预/结局/数值/时间/确定性措辞） | 处置 |
表 D 数值一致性（每个关键量一行）：| 量（名称+单位+分母+时间窗） | 摘要值 | 正文值 | 表值 | 图值 | 复算（分子/分母→%） | 是否一致 | 差异处置 |
表 E 无法核实登记（每项一行，无则写「无」）：| item_id | claim/finding 引用 | locator | 缺什么 | 已尝试路径（≥1，材料内/DOI/题名） | 处置（pending/降级表述/删除） |

## 异常、不确定性与输出契约

原文取不到、PDF 无法解析、引文严重歧义、来源撤稿/版本不一致、数据库权限不足：按 rules.md 异常表登记，能降级核的降级核（仅摘要则支持判定上限部分支持并声明），不能核的记 pending 进 uncertainties，status 降 partial；材料缺失、无法判断、运行失败分别说明。
result.json：case_id 原样、output_contract 全部字段、result（六类/严重度计数、覆盖摘要、支持判定分布，引脚本 summary）、evidence（逐条 locator+quote、脚本输出）、status、uncertainties（pending 与未查项）、artifacts、log（规则版本、脚本命令）。findings_ledger.csv 列：finding_id,category,finding_type,severity,locator,quote,basis,revision,missing_info。报告表 A 先行，findings 按严重度排序，pass 与 pending 同样列明。
禁止：捏造 DOI、作者、年份、文献条目或原文片段；把未查原文写成已核实；静默删除问题引用；以期刊名气代替证据判定；预设缺陷凑条数；对作者作学术不端定性指控。

## 输入盘点 / 执行步骤 / 质量门 / 不确定性（索引）

- 输入盘点：按平台执行协议第 1 步逐项盘点并记录，缺失项写入 uncertainties。
- 执行步骤：按平台执行协议逐步执行，脚本实跑输出纳入 evidence。
- 质量门：结束前按协议第 7 步逐项核对，不通过必须修复或显式声明。
- 不确定性：异常与不确定性如实写入 result.json 的 uncertainties 与 status，不编造。
