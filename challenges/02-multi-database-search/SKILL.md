---
name: multi-database-search
description: 合并多个数据库的检索结果、按 DOI 与题名去重并产出来源覆盖与重叠矩阵时使用
---

# 多数据库联合检索

触发：同一主题在多个数据库（PubMed、WoS、Embase、CNKI 等）分别检索后需合并、去重、统计每来源独有贡献；或多份导出清单合并成一份。不触发：单来源纳排、漏检评估（需独立参考集）、新增文献追踪。细则见 `references/rules.md`，执行前通读，冲突时以其为准并在 log 注明规则版本。

## 平台执行协议（先于一切步骤）

1. **先盘点**：读 `/input/case.json`（记 `case_id`、`output_contract` 全部字段、要求查的库集合/研究问题/筛选口径）与 `/input/materials/` 及 case.json 指明的材料，逐份打开各来源真实响应/导出（如 Crossref、EuropePMC、出版社响应）、参考文献材料、增量导入状态，记录来源、查询式与参数、返回条数。材料是既有响应时结论只对这批响应成立：不宣称实时覆盖、最新发表或全球新颖性，不补造未提供的全文/引用/状态。
2. **骨架先落盘**：盘点后立刻写 `/app/output/result.json` 骨架：`case_id` 原样回填 + `output_contract` 全部字段（未知填 null/空表并在 `uncertainties` 说明）+ `status:"partial"`，之后增量更新。中间文件放 `/app/work`，原始响应不覆盖。
3. **逐库编排留痕**：不把同一查询机械复制到各库。逐库记录实际查询式（主题词/字段代码按该库语法，如 MeSH vs Emtree vs 自由词）、限定条件、日期、分页/额度处理（截断须声明截断点与覆盖影响）、返回数与状态（ok/空结果/限流/不可用/解析失败）。失败或为空明确写缺口并降级 status，禁止用其他库结果冒充全覆盖；既有响应写明"基于所给响应"及每份对应的查询，查不到写「材料未提供」不反推。预印本与正式版是否同一文献未确认时，默认同题不同 DOI 不合并并报告。
4. **脚本实跑**：字段映射（规范字段 id/source/doi/title/authors/year/journal/type/abstract，保留原始 id 与原值）完成后，先 `python3 scripts/dedup_sources.py --self-test`，再把映射后记录写 `/app/work/input.json` 运行 `python3 scripts/dedup_sources.py /app/work/input.json /app/work/deduped.json --strict`。合并簇、重叠矩阵、独有贡献、doi_conflicts 与 `validation`（计数闭合/去重键唯一/来源标注/字段出处一致性）必须纳入 result.json 的 `evidence`（注明命令与输出文件）；`validation.ok=false` 先修输入（缺/重 id、缺 source）再复跑，修不了进 uncertainties 并降级。冲突与模糊合并（0.92–0.97）逐条人工裁定留痕；不许只引用不运行、不许手抄冒充脚本输出。
5. **强制交付表**（写入 report.md 并在 result.json 以结构化字段镜像；某类为空在 uncertainties 说明原因）：
   - 逐库检索式台账（逐库一行不合并）：`source | 概念块 | 该库主题词/字段代码 | 实际执行查询式(逐字) | 限定条件 | 分页与额度/是否截断 | 日期 | 响应文件 | 原始返回数 | 状态`；
   - 字段映射表：`source | 原字段 | 规范字段 | 变换规则 | missing/unknown/not_in_source 区分`，关键字段逐库给映射，年份语义（在线年 vs 期次年）注明；
   - 合并记录/去重台账（逐簇一行）：`canonical_id | dedup_key | 题名 | DOI | 年份 | 作者 | sources | member_ids | 合并依据(doi/title/fuzzy+分数) | 关键字段逐字段出处(source+原字段) | 是否库内重复 | 是否待裁定`；
   - 冲突仲裁表：`conflict_id | 涉及记录 | 类型(同题不同DOI/同DOI异题名/预印本vs正式版/勘误/撤回/年份或作者冲突) | 裁定 | 依据 | 未裁定时对计数的影响`；
   - 覆盖汇总表：每库 `原始数 | 去重后命中 | 独有贡献 | 关键字段完整率%` + 两两重叠矩阵 + 仅单库收录清单 + 系统性缺失字段清单；
   - 参考文献图与迭代表（材料含参考文献/追踪要求时）：`种子文献 | 抽出参考文献数 | 已在集合内 | 新增候选 | 迭代轮次 | 停止理由`，新增候选与原集合分开计数；
   - 增量导入状态表（材料含导入状态时）：`批次 | 输入条数 | 新增 | 更新 | 重复跳过 | 未变化 | 依据的状态文件`，五数闭合，同一批重跑新增应为 0（幂等）并验证说明；
   - 筛选/排序依据表（任务含筛选或排序时）：`canonical_id | 纳入/排除/排序位 | 逐条依据(命中的概念块/字段/片段定位) | 不确定标记`，排除理由用预设口径逐条标注；
   - 异常表：`类型(库不可用/额度耗尽/空结果/编码异常/缺DOI/缺题名/标识符冲突/撤回标记) | 受影响来源或记录 | 处置 | 对 status 与计数的影响`。
   每条判断（同一文献、字段取值、独有贡献、筛选结论）锚定 source + member_id + 原始响应文件/字段，无定位降级为不确定项；排序给逐条依据，不只给名次。
6. **结束前自检**（逐项打勾写入 log）：□ result.json 含 case_id 与 output_contract 全部字段且可解析（实跑 `python3 -m json.tool /app/output/result.json`）；□ 脚本 `validation.ok=true` 且算术闭合：输入总数 = 去重后数 + duplicates_removed、member_ids 全覆盖且唯一、矩阵对角线/独有贡献可由合并记录表复算；□ 每条合并记录保留 dedup_key、sources、member_ids，关键字段有出处；□ doi_conflicts 与模糊合并已逐条裁定或声明未裁定及计数影响；□ 残缺记录（缺 DOI/题名）单独列出未丢弃，source 缺失归 unknown 并报数；□ 每库状态已报，失败/空结果/截断未写成已覆盖；□ 未把去重后数量冒充覆盖率、未宣称实时/最新/全球新颖性（材料不支持时）；□ status 与实际完成度一致；□ artifacts 列全 /app/output 实际文件，log 含脚本命令、规则版本与自检结果。

复核入口：任一合并记录 → member_ids 回各库原始响应 → field_provenance 核字段出处 → 去重台账看合并依据与分数 → 覆盖表复算独有贡献；同一输入重跑 canonical、dedup_key 与排序不变。

## 判断规则要点

DOI 规范化相同即合并；无 DOI 靠规范化题名+年份/作者或模糊题名≥0.92（标注分数供抽查）；同题不同 DOI 绝不自动合并，列冲突待裁定；合并保留最完整记录补缺失字段，sources 与 member_ids 全保留。独有贡献为零只说明本主题本检索式下冗余，不表述为来源无价值；独有文献抽查相关性（独有且不相关提示该库检索式过宽）。增益对照只在同库集合/同额度/同查询式且有真实对照时填，无对照只报本包侧（人工比对条数、重复残留、字段出处可答率），不编造对照值。与基础方案的边界：文献管理软件与手工检索不保证跨库字段语义对齐、合并依据可解释与覆盖缺口显式化，本包补字段映射+双通道去重+冲突仲裁+来源回溯这一层；不绕过服务限制、不做单库全文阅读、不把未授权数据汇总到未批准服务。

## 输出契约与禁止事项

产出：`deduped_records.json`（去重清单、合并簇、矩阵、独有贡献、冲突、validation）、`report.md`（盘点、字段映射、上述各表、冲突裁定、来源价值）、`result.json`。result.json 字段：`case_id`（原样回填，缺失填 null 并在 uncertainties 说明）、`result`（含 input_count、deduped_count、per_source_counts、overlap_matrix、unique_contribution）、`evidence`（每条含 claim/source/locator/quote_or_value，引用合并簇与冲突）、`status`（completed/partial/blocked）、`uncertainties`（含未裁定冲突）、`artifacts`、`log`（关键步骤、脚本调用、规则版本）；`output_contract` 另有字段时全部镜像，不得只交自创字段。无定位结论不得写成事实；检索式/日期缺失声明不可复现。

禁止：凭题名相似合并 DOI 不同的记录；丢弃合并簇成员信息；捏造检索式、日期、来源名、引用或检索记录（无法核验进 uncertainties）；用去重后数量冒充覆盖率；静默处理缺数据与冲突。

## 输入盘点 / 执行步骤 / 质量门 / 不确定性（索引）

- 输入盘点：按平台执行协议第 1 步逐项盘点并记录，缺失项写入 uncertainties。
- 执行步骤：按平台执行协议逐步执行，脚本实跑输出纳入 evidence。
- 质量门：结束前按协议自检清单逐项核对，不通过必须修复或显式声明。
- 不确定性：异常与不确定性如实写入 result.json 的 uncertainties 与 status，不编造。
