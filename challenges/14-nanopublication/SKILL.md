---
name: nanopublication
description: Nanopublication 生成与校验：构建 assertion/provenance/pubinfo 三段 RDF 结构并核查证据链完整性
---

# Nanopublication 生成与校验

本题四问：**拆得细**（结论拆成各自可判断真假的断言，不把整段摘要塞进一个字段）、**对得上**（每条绑定最小证据片段且位置可指出）、**追得回**（断言—证据—论文—作者—年份—版本链完整）、**读得懂**（字段齐全、下游可直接解析）。交付物是「断言表 + 每条断言一个 nanopublication（四图 TriG）+ 校验报告」：材料中有多少条关键结论就拆多少条（案例另有范围/条数要求时从其要求并声明）。细则见 `references/rules.md`，执行时打开对照。

触发：把论文关键结论拆成可机读最小断言并绑定证据与来源；校验已有 nanopublication 结构与证据链。不触发：写摘要、文献综述、构建整张知识图谱、批量清洗文献元数据。不判定断言科学真伪，不实际发布（需用户另行授权与账号）。

## 平台执行协议（先读本节，逐条执行）

1. **先读输入再动手**：读 `/input/case.json` 与同目录 `task.md`，盘点全部材料（论文 PDF/文本、图表、补充材料、已有 nanopub 等，以实际文件为准；PDF 无文本层时实际解析，不凭标签假设内容）。登记材料清单、来源元数据（题名/作者/年份/版本/DOI，逐项标有/无）、问题边界、命名空间；实体/关系无现成 URI 时用本地模板 URI 并列待映射清单，不自创冒充标准本体 URI；无命名空间时声明「未绑定持久命名空间，不可直接发布」。案例 `output_contract` 字段逐字抄入工作记录，最终 `result.json` 含全部字段与 `case_id`（原样回填，缺失填 null 并说明）。
2. **骨架先落盘**：盘点完立即把 `result.json` 骨架（case_id + output_contract 全部字段，result 内含下文六张交付表空结构、status=partial）写入 `/app/output/result.json`，再增量填充；中间产物 `/app/work`，最终产物 `/app/output`。先有可解析的诚实部分结果，再改进。
3. **逐段扫描拆断言**：按章节/段落顺序扫描关键结论（摘要、结果、讨论、图表注），每条断言一行写入断言表（表 B），覆盖清单（表 C）证明没有整段跳过。复合句按并列/因果拆为单一可验证断言（一个关系、一个极性、限定随行）；数值保留数值+单位+统计口径；谓语映射受控词表，映射不了保留原词标 unmapped；置信度按证据等级、样本与限定完整度分级并写依据。同义重复合并登记（表 E），冲突各自保留互引、不合并不裁决。整段塞进一个字段、只挑一条交差、只给 TriG 不给断言表，都算未完成。
4. **每条断言锚定证据**：逐字摘录（最小充分片段，通常一句或表内一行，不整段复制）+ **句子/表格级定位**（页码+段落序号，或表号+行/列，或图号+面板，如 `p.5, Table 2, row IC50`；只写章节名不合格，脚本报警）；区分 direct（原文直接陈述）/ indirect（需推论，写明推论步）/ missing；跨图表证据同时登记图表号与正文引用处。断言中每个数值必须能在摘录中找到（脚本逐数核对，推导值在 confidence_basis 说明）；找不到支撑标 `evidence_missing` 并降级置信度，不编造摘录、页码、作者、年份或标识符。输入时把表 B 字段（subject_label/predicate_slug/object_or_value/unit/qualifiers/polarity/status/source_id）一并写入批量输入，脚本原样透传，不要事后手拼。
5. **脚本实际运行并纳入 evidence**：把全部断言组装为 `/app/work/nanopub_input.json`（`{"items":[{assertion_id, assertion_text, assertion[], provenance{}, pubinfo{}, confidence{level,basis}, source_metadata{}, 表B字段...}]}`，字段见 rules.md 字段字典）后按序运行：
   ```bash
   python3 /skills/weekly-skill/scripts/nanopub_build.py --self-test
   python3 /skills/weekly-skill/scripts/nanopub_build.py /app/work/nanopub_input.json -o /app/output/nanopub.trig --report /app/output/validation.json
   python3 /skills/weekly-skill/scripts/nanopub_build.py --result /app/output/result.json --report /app/output/result_check.json
   ```
   脚本路径不存在时在 Skill 目录内定位同名脚本。脚本生成四图、内容哈希标识、断言表与校验报告；**硬校验 error**（退出码 1）：assertion_text、confidence.level/basis、polarity、evidence_type、status 缺失或枚举非法，items 为空、assertion_id 缺失/重复，result.json 外层字段/status/evidence/断言表逐行必填与枚举/摘录定位非空（evidence_missing 除外）；来源缺口、定位粒度、模板 URI 为 warning。命令、退出码、errors/warnings 计数与 rules_version 纳入 `log`/`evidence`；error 逐条修复重跑，修不了进 uncertainties 且不得宣称可发布。语义忠实（方向、极性、限定）人工对照摘录复核留痕（表 G）。
6. **计数对账**：断言表行数 = TriG 中 nanopublication 数 = 校验报告 items 数；覆盖清单每段要么有断言 id、要么写明无关键结论理由；合并掉的断言在表 E 登记，不静默消失。脚本 `summary`（证据类型/置信度/极性分布、谓语词表覆盖、evidence_missing 清单）与 `near_duplicates`/`potential_conflicts` 逐项处置：近重复确认限定差异后各自保留并登记，潜在冲突各自保留互引标 conflict。
7. **结束前自检**：对照 output_contract 逐字段核对；`--result` 校验 ok；`python3 -c "import json;json.load(open('/app/output/result.json'))"` 可解析；抽查每条摘录能在定位处逐字找到；限定/否定/条件未丢；来源元数据齐全或缺口已声明；模板 URI 清单已列。任一不过先修复，修不了 status 降为 partial/blocked 并写明缺什么。

核心判据（详见 rules.md）：assertion 只放断言，证据进 provenance，作者/许可/时间进 pubinfo，三段不串位；限定（物种、剂量、样本、显著性）是断言的一部分，丢限定等于改断言；「未发现关联」≠「发现无关联」（no_evidence ≠ negative）；证据三件套（来源+定位+逐字摘录）缺一标断裂。

## 异常与不确定性

扫描版无文本层：实际解析/OCR 并声明质量，无法识别的页标 unreadable 不猜；原文无法访问：只用可得材料并标范围受限；跨图表：双定位登记，数值读不准标 approximate；找不到支撑：标 evidence_missing 降置信度；断言与证据冲突：双报原文，不改断言迁就证据；字段缺失：标 missing 不默认套用、不从题名猜。争议断言照常形式化并登记争议来源，不替学术界裁决。error 未修复不得宣称「可发布」。

## 输出契约与强制交付表

输出到 `/app/output`：`result.json`（主交付）、`nanopub.trig`（全部断言四图 TriG）、`validation.json`（脚本校验报告，含断言表）、`result_check.json`（result 契约校验）、`nanopub_notes.md`（拆分说明、覆盖范围、模板 URI 待映射清单、未发布状态）。必交文件逐项确认存在且非空。

`result.json` 字段：`case_id`、`result`、`evidence`（每条含 claim/source/locator/quote_or_value）、`status`（completed|partial|blocked）、`uncertainties`（数组）、`artifacts`、`log`（脚本调用、规则版本、复核记录）；案例 output_contract 有额外字段时一并包含，不得删减。

result 内强制六表（字段不得删减，无内容写空表+原因）：

- **表 A source_metadata**：title、authors[]、year、venue、version、doi_or_id、material_files[]、missing_fields[]
- **表 B assertion_table**（每条断言一行）：assertion_id、assertion_text（单一可验证陈述）、subject、predicate（受控词表词）、predicate_uri、object_or_value、unit、qualifiers[]、polarity（positive/negative/no_evidence）、evidence_quote（逐字）、evidence_locator（页/段/表/图）、evidence_type（direct/indirect/missing）、confidence_level（high/medium/low）、confidence_basis、source_id、nanopub_id、status（ok/evidence_missing/conflict）
- **表 C coverage**：section_or_paragraph、assertion_ids[]、none_reason（无断言时必填）
- **表 D quality_checks**：check（granularity/evidence_sufficiency/relation_direction/subject_confusion/source_completeness/qualifier_retention）、result（pass/fail）、affected_ids[]、disposition
- **表 E dedup_merges**：kept_id、merged_ids[]、match_basis、evidence_kept[]
- **表 F exceptions**：type（no_text_layer/inaccessible/cross_figure/no_support/conflict/missing_field/other）、affected、disposition、needs_followup
- **表 G review_log**（复核与分歧记录）：assertion_id、reviewer（人工/二次复核）、verdict（agree/disagree）、disagreement_type（direction/polarity/qualifier/evidence/granularity/none）、resolution（改判重跑/维持+理由）、resolved（bool）。语义复核逐条填；分歧未解决的断言 status 降级并进 uncertainties，不删除原判定。

## 与基础方案的边界（增益对照口径）

同材料、同工具权限下与不加载 Skill 的基础 Agent 对照，增益只认可核验差异：

| 基础 Agent 常见失效 | 本 Skill 的机制 | 可核验落点 |
|---|---|---|
| 整段摘要塞进一个断言字段 | 粒度判据 + 过宽/多主体/多三元组报警 + 覆盖清单 | 表 B/C、脚本 warnings |
| 证据摘录改写、定位只写章节 | 逐字摘录 + 句子/表格级定位校验 + 数值逐数核对 | evidence_quote/locator、脚本报警清零记录 |
| 限定/否定被丢，阴性与未报告混同 | qualifiers/polarity 必填并随 TriG 携带，极性一致性校验 | 表 B、TriG provenance、summary 极性分布 |
| 三段串位、URI 随手编 | 四图确定性生成、内容哈希标识、模板 URI 清单 | nanopub.trig、validation.json |
| 重复/冲突断言静默处理 | 重复哈希检出、近重复与潜在冲突单列、表 E/G 登记 | duplicates/near_duplicates/potential_conflicts |

## 禁止事项

禁止捏造证据摘录、定位、作者、年份或标识符；禁止丢弃限定条件、否定词与条件从句；禁止整段摘要冒充断言或只交一条冒充全覆盖；禁止冒用他人域名、本体命名空间或伪造 DOI/持久标识；禁止把模板 URI 说成已发布、已注册；禁止在 provenance 中把推断写成实验事实；禁止一条 nanopub 塞多条无关断言或把一条拆成无意义碎片凑数量；禁止实际向外部服务器发布（无授权与账号时只产出文本）。

## 输入盘点 / 执行步骤 / 质量门 / 不确定性（索引）

- 输入盘点：按平台执行协议第 1 步逐项盘点并记录，缺失项写入 uncertainties。
- 执行步骤：按平台执行协议逐步执行，脚本实跑输出纳入 evidence。
- 质量门：结束前按协议自检清单逐项核对，不通过必须修复或显式声明。
- 不确定性：异常与不确定性如实写入 result.json 的 uncertainties 与 status，不编造。
