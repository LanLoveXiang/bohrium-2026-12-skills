---
name: nanopublication
description: Nanopublication 生成与校验：构建 assertion/provenance/pubinfo 三段 RDF 结构并核查证据链完整性
---

# Nanopublication 生成与校验

本题四问：**拆得细**（一段结论拆成若干条各自可判断真假的断言，不把整段摘要塞进一个字段）、**对得上**（每条断言绑定真正支撑它的最小证据片段且原文位置可指出）、**追得回**（断言—证据—论文—作者—年份—版本链路完整）、**读得懂**（导出结构字段齐全、下游可直接解析）。交付物是「断言表 + 每条断言一个 nanopublication（四图 TriG）+ 校验报告」，不是单条断言的格式演示：材料中有多少条关键结论就拆多少条（案例另有范围/条数要求时从其要求并声明）。

## 平台执行协议（先读本节，逐条执行）

1. **先读输入再动手**：读 `/input/case.json` 与同目录 `task.md`，盘点全部材料（论文 PDF/文本、图表、补充材料、已有 nanopub 等，以实际文件为准；PDF 无预抽取文本层时实际解析 PDF，不凭标签假设内容）。案例 `output_contract` 字段逐字抄入工作记录，最终 `result.json` 含全部字段与 `case_id`（原样回填，缺失填 null 并说明）。
2. **骨架先落盘**：盘点完立即把 `result.json` 骨架（case_id + output_contract 全部字段，result 内含下文六张交付表空结构、status=partial）写入 `/app/output/result.json`，再增量填充；中间产物 `/app/work`，最终产物 `/app/output`。先有可解析的诚实部分结果，再改进。
3. **逐段扫描、断言表强制**：按章节/段落顺序扫描材料关键结论（摘要、结果、讨论、图表注），每条断言一行写入断言表（§输出契约表 B），并填覆盖清单（表 C）证明没有整段跳过。禁止泛化摘要式输出：整段话塞进一个 assertion 字段、只挑一条断言交差、只给 TriG 不给断言表，都算未完成。**每条断言锚定证据**：逐字摘录（最小充分片段，通常一句或表内一行，不整段复制）+ **句子/表格级定位**（页码+段落序号，或表号+行/列，或图号+面板，如 `p.5, Table 2, row IC50`；只写章节名不合格，脚本报警）；断言中的每个数值必须能在摘录中找到（脚本逐数核对，推导值在 confidence_basis 说明推导）；找不到支撑片段的断言标 `evidence_missing` 并降级置信度，不编造摘录、页码、作者、年份或标识符。输入时把表 B 字段（subject_label/predicate_slug/object_or_value/unit/qualifiers/polarity/status/source_id）一并写入批量输入，脚本原样透传生成完整断言表，不要事后手拼。
4. **脚本实际运行并纳入 evidence**：把全部断言组装为批量输入 `/app/work/nanopub_input.json`（`{"items":[{assertion_text, assertion[], provenance{}, pubinfo{}, confidence{level,basis}, source_metadata{}}...]}`，字段见 references/rules.md 字段字典）后运行（顺序固定）：
   ```bash
   python3 /skills/weekly-skill/scripts/nanopub_build.py --self-test
   python3 /skills/weekly-skill/scripts/nanopub_build.py /app/work/nanopub_input.json -o /app/output/nanopub.trig --report /app/output/validation.json
   ```
   脚本路径不存在时在 Skill 目录内定位同名脚本。脚本确定性生成每条断言的 Head/Assertion/Provenance/Pubinfo 四图、内容哈希标识、断言表与校验报告（重复断言、过宽断言、置信度/来源元数据缺口都会报警）；命令、退出码、errors/warnings 计数与 rules_version 整段纳入 result 的 `log`/`evidence`。error 逐条修复后重跑，修不了的进 uncertainties 且不得宣称可发布。脚本只查结构与完整性，语义忠实（方向、极性、限定）靠人工对照摘录逐词复核并留痕。
5. **计数对账**：断言表行数 = TriG 中 nanopublication 数 = 校验报告 items 数；覆盖清单中每个段落要么有断言 id、要么写明无关键结论的理由；去重合并掉的断言在表 E 登记，不静默消失。脚本 `summary`（证据类型/置信度/极性分布、谓语词表覆盖、evidence_missing 清单）与 `near_duplicates`/`potential_conflicts` 逐项处置：近重复确认限定差异后各自保留并登记，潜在冲突各自保留互引并标 conflict，不合并不裁决。
6. **结束前自检**：对照 output_contract 逐字段核对；`python3 -c "import json;json.load(open('/app/output/result.json'))"` 可解析；抽查每条证据摘录能在材料定位处逐字找到；限定条件/否定/条件未丢；来源元数据（题名/作者/年份/版本/标识符）齐全或缺口已声明；模板 URI 清单已列。任一不过先修复，修不了 status 降为 partial/blocked 并写明缺什么。

## 触发 / 不触发边界

触发：把论文/材料中的关键结论拆成可机读最小断言单元并绑定证据与来源；把一条或一组科学断言做成 nanopublication；校验已有 nanopublication 三段结构、URI 命名与证据链完整性。

不触发：写论文摘要、做文献综述、构建整张知识图谱（走 15 题）、批量清洗文献元数据（走 13 题）。本 Skill 不判定断言本身的科学真伪，不向 nanopub 服务器实际发布——产出是可发布的 TriG 文本、断言表与校验报告，发布需用户另行授权与账号。

## 输入盘点

登记：材料清单（文件、版本、页数、是否有文本层）、来源元数据（论文题名/作者/年份/期刊或服务器/版本/DOI 等标识符，逐项标有/无）、问题边界（案例指定拆哪部分、要多少条）、作者与时间、拟用命名空间。无证据材料的断言只能产出草稿并标证据链断裂；无命名空间时用模板 URI 并声明「未绑定持久命名空间，不可直接发布」。实体与关系是否已有现成 URI 逐项登记，没有的用本地模板 URI 并列待映射清单，不自创冒充标准本体 URI。

## 执行步骤

1. **来源元数据登记**：填表 A；缺失字段标 missing，不从题名猜作者/年份。
2. **逐段扫描拆断言**：按覆盖清单顺序读材料，复合句按并列/因果结构拆为单一可验证断言（判据见 rules.md：一条断言一个关系、一个极性、限定条件随行）；数值断言保留数值+单位+统计口径。
3. **证据绑定**：每条断言配最小充分证据片段（逐字摘录）+ 定位，区分 direct（原文直接陈述）/ indirect（需推论，写明推论步）/ missing；跨图表证据同时登记图表号与正文引用处。
4. **关系映射与置信度**：谓语映射到受控词表（rules.md 映射表），映射不了的保留原词并标 unmapped；置信度按 direct/indirect、样本与限定完整度分级并写依据，不给无依据的数值置信度。
5. **去重合并**：同义重复断言（同主体-关系-宾语-限定）合并为一条并登记被合并 id 与各自证据；结论冲突的断言各自保留并互引，不合并、不裁决。
6. **脚本生成与校验**：按平台协议批量运行脚本，修复 error、处置 warning。
7. **人工语义复核**：逐条对照摘录核方向、主体、极性、限定，结论记入质量检查表（表 D）。
8. **交付说明**：模板 URI 待替换项、未发布状态、覆盖范围与未覆盖部分。

## 判断规则要点

详见 `references/rules.md`（含断言粒度判据、证据最小充分性分级、关系受控词表、置信度分级、字段字典、异常处置表）。核心：assertion 只放断言本身，证据与方法进 provenance，作者/许可/时间进 pubinfo，三段不串位；限定条件（物种、剂量、样本、统计显著性）是断言的一部分，丢限定等于改断言；「未发现关联」≠「发现无关联」；URI 用可控持久命名空间、标识由内容哈希派生可复现、不冒用他人域名与本体命名空间；证据三件套（来源+定位+逐字摘录）缺一标断裂。

## 质量门

- [ ] 断言表覆盖材料关键结论，覆盖清单无整段空白未说明
- [ ] 每条断言单一可判断真假，无整段摘要冒充断言
- [ ] 每条证据摘录逐字可回溯到定位，direct/indirect/missing 已标
- [ ] 主体/关系方向/极性/限定与原文一致，人工复核留痕
- [ ] 来源元数据（题名/作者/年份/版本/标识符）齐全或缺口声明
- [ ] 置信度有分级依据；关系谓语已映射受控词表或标 unmapped
- [ ] 四图齐全、图间引用闭合，脚本 error 清零或逐条处置
- [ ] 重复断言已合并登记；冲突断言各自保留互引
- [ ] 模板 URI 清单已列明，未冒充已注册持久标识
- [ ] 定位到句子/表格行级；断言数值逐个能在摘录中找到或推导已说明
- [ ] 置信度与证据等级一致（indirect/missing 不得 high）；极性与否定表述一致
- [ ] summary 分布与断言表一致；near_duplicates/potential_conflicts 已处置；表 G 复核记录齐全

## 异常与不确定性

扫描版无文本层：先实际解析/OCR 并声明识别质量，无法识别的页标 unreadable 不猜内容；原文无法访问：只用可得材料并标证据范围受限；证据跨图表：图表与正文定位双登记，图表数值读不准标 approximate 不编造；断言找不到支撑：标 evidence_missing 并降置信度或移入待核清单；断言与证据冲突：双报冲突原文，不改断言迁就证据；字段缺失（作者/年份/许可等）：标 missing 不默认套用。争议断言照常形式化并在 provenance 登记争议来源，不替学术界裁决。校验 error 未修复时不得宣称「可发布」。

## 输出契约与强制交付表

输出到 `/app/output`：`result.json`（主交付）、`nanopub.trig`（全部断言的四图 TriG）、`validation.json`（脚本校验报告，含断言表）、`nanopub_notes.md`（拆分说明、覆盖范围、模板 URI 待映射清单）。

`result.json` 字段：`case_id`、`result`、`evidence`（每条含 claim/source/locator/quote_or_value）、`status`（completed|partial|blocked）、`uncertainties`、`artifacts`、`log`（脚本调用、规则版本、复核记录）；案例 output_contract 有额外字段时一并包含，不得删减。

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

边界：不判定断言科学真伪、不实际发布、不替代整张知识图谱构建与文献元数据批量清洗；模板 URI 未映射前不可直接发布。

## 禁止事项

禁止捏造证据摘录、定位、作者、年份或标识符；禁止丢弃限定条件、否定词与条件从句；禁止把整段摘要塞进一个断言字段或只交一条断言冒充全覆盖；禁止冒用他人域名、本体命名空间或伪造 DOI/持久标识；禁止把模板 URI 说成已发布、已注册；禁止在 provenance 中把推断写成实验事实；禁止一条 nanopub 塞入多条无关断言凑数量，也禁止把一条断言拆成无意义碎片凑数量；禁止实际向外部服务器发布（无授权与账号时只产出文本）。
