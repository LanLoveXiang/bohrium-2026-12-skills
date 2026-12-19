---
name: latest-literature-tracking
description: 对某主题做增量文献追踪、区分新增与更新与消失并按主题相关性过滤新文献时使用
---

# 最新文献发现与追踪

本题交付的是一条可回放的追踪链路，不是把一次主题检索改名叫追踪：**订阅配置 → 按固定时间窗检索/导入 → 与上一次快照比对 → 产出新增清单 → 按合并/抑制规则提醒 → 留下可复算的版本记录**。判断做对与否看三件事：窗口内是否真的找出相对上次快照新增的文献、重复与误报是否被压住、每次增量判定能否拿出可回放依据。抓了多少条、发了多少提醒不算成绩。

## 平台执行协议（先读本节，逐条执行）

1. **先读输入再动手**：读 `/input/case.json` 与同目录 `task.md`，再盘点全部材料文件（订阅配置、上次快照/本轮导入、Crossref/EuropePMC/出版社响应、参考文献图谱、增量导入状态等，以实际文件为准）。材料是事实依据：案例给的是组织方本地导入状态与来源响应快照时，只对这些快照下结论，**禁止声称实时全网覆盖、全球最新或已完成在线检索**；无联网证据就不写联网。案例的 `output_contract` 字段逐字抄入工作记录，最终 `result.json` 必须含全部字段与 `case_id`（原样回填，缺失填 null 并在 uncertainties 说明）。
2. **骨架先落盘**：盘点完立即把 `result.json` 骨架（case_id + output_contract 全部字段，result 内含下文六张交付表的空结构、status=partial）写入 `/app/output/result.json`，再增量填充；中间产物放 `/app/work`，最终产物放 `/app/output`。先有可解析的诚实部分结果，再改进，禁止攒到最后一次写。
3. **结构化交付表强制**：result 必须含 §7 的六张表（订阅与窗口、来源执行、增量判定、版本链合并、提醒、异常与未覆盖），逐行填写；禁止用一段泛化摘要代替表格。**每条判定锚定证据**：来源记录 id / 文件名 + 字段定位（如 `incoming[3].doi`、响应文件中的条目键）；无证据支撑的判断明确标 `evidence_missing` 并说明缺什么，绝不编造文献、日期、DOI、作者或检索记录。
4. **脚本实际运行并纳入 evidence**：把盘点出的基线快照、本轮记录、窗口、主题画像组装为 `/app/work/track_input.json` 后运行（顺序固定）：
   ```bash
   python3 /skills/weekly-skill/scripts/track_updates.py --self-test
   python3 /skills/weekly-skill/scripts/track_updates.py /app/work/track_input.json /app/work/track_output.json
   ```
   脚本路径不存在时在 Skill 目录内定位同名脚本。脚本输入字段：`run_date, since, window_start, window_end, timezone, watermark_before, topic{keywords[{term,weight}],threshold}, baseline[], incoming[], sources[], previously_reminded[]`；记录字段尽量保留 `id, doi, arxiv_id, pmid, title, authors, journal/venue, published_date, indexed_date, year, version, status, source`。脚本输出的四分计数、去重键、版本升级标记、元数据缺口、提醒分级与日志是判定依据，整段纳入 result 的 `log`/`evidence`（含命令、退出状态、rule_version）；人工复核只处理脚本标记的不确定/冲突项，复核结论逐条留痕。脚本失败时记录失败原因、按 references/rules.md 手工判定，不得跳过增量比对。
5. **计数对账**：交付前核对恒等式 `本轮记录数 = 新增+更新+未变+本轮内重复`、`基线数 = 更新+未变+消失`、提醒三档（immediate/digest/suppressed）之和 = 判定表行数；对不上先查身份匹配，不许调数凑平。
6. **结束前自检**：对照 output_contract 逐字段核对存在且非空壳；`python3 -c "import json;json.load(open('/app/output/result.json'))"` 可解析；每条新增有去重键+窗口判定+证据定位；消失/撤稿逐条有处置；未覆盖区间、空窗口、来源失败显式声明。任一不过先修复，修不了的写进 uncertainties 并把 status 降为 partial/blocked。

## 1. 触发 / 不触发边界

**触发**：持续追踪某主题/作者/期刊新文献，给出上轮基线（快照）与本轮检索/推送/导入结果，要求只看真正新增且相关者；也适用于单次增量整理、订阅配置设计、窗口推进与提醒规则制定。

**不触发**：首次全量合并（转多数据库联合检索）；纳排筛选（转文献筛选与智能排序）；漏检评估（转检索覆盖率与遗漏分析）；全文阅读、自动写综述、未经授权的定时抓取。提醒内容不是科学结论。无基线时声明本轮即基线，不假装增量对比。

## 2. 输入盘点

先清点收到的材料并写入盘点记录，再开始处理；不假设不存在的材料。盘点至少包括：

- 订阅配置：主题/作者/期刊、检索式、来源清单、调度周期、相关性阈值；缺项逐项登记，不自拟检索式冒充既定配置
- 上次快照：建立时间、条数、身份键（DOI/arXiv/PMID/题名）完整度、水位（上次窗口终点）
- 本轮记录：来源、抓取/导入时间、每条的 DOI/作者/期刊/日期/版本/status 字段完整度
- 时间窗：起止、时区、与上次水位是否衔接（有缝即未覆盖区间）
- 缺失处理：无基线全部记新增并声明；无日期标 date_unknown；关键词未给定先确认不自拟

盘点结果（总数、字段完整度、缺失项）必须出现在最终报告中，并与产出计数对账。

## 3. 执行步骤（闭环六步，缺步须声明）

1. **确认订阅与窗口**：记录订阅配置版本、窗口 `[window_start, window_end)`（左闭右开）、时区、上次水位；窗口与上次水位有缝/重叠时显式声明未覆盖或重复覆盖区间。产出：表 A。
2. **按来源执行并留痕**：每个来源记录检索式原文、执行/导入时间、返回条数、快照定位、成功/失败状态；案例只给导入状态时如实记为「组织方本地导入快照」，不写成在线检索。含参考文献图谱时，引文扩展单独记一轮迭代（种子→扩展来源→新增候选），不与主题检索混计。产出：表 B。
3. **运行增量脚本**：按平台协议组装输入并运行 `track_updates.py`，得到新增/更新/未变/消失四分、版本升级、元数据缺口、提醒分级与日志。产出：表 C、E 与日志。
4. **复核消失与更新项**：disappeared 逐条查撤稿/更正/下线/检索漂移，结论写回不静默删除；changed_fields 逐项看，status 变 retracted/corrected 最高优先级置顶提醒。产出：表 C 处置列、表 F。
5. **版本链合并复核**：预印本→正式版（DOI 变化、arXiv 号/题名相同）判为版本升级而非新增；同批多源重复合并保留正式版并登记被合并键。产出：表 D。
6. **提醒与水位推进**：按 immediate/digest/suppressed 三档产出提醒清单（含幂等键，已提醒过的不重发）；本轮日志（窗口、计数、去重键、配置版本）作为下轮基线，水位推进到 window_end，失败来源的水位不推进并声明待补抓。产出：表 E、日志。

脚本仅用 Python 标准库、不联网；脚本输出是判定依据，人工复核只处理脚本标记的不确定与冲突项。

## 4. 判断规则要点

身份判定多键并行：规范化 DOI > arXiv 号 > PMID > 规范化题名，任一键命中即同一文献（处理 DOI 与 arXiv 并存、标题大小写标点差异、同文多源收录）；新增/更新/未变/消失四分且消失必报；相关性题名×2+摘要计分、否定语境不计；早于窗口标 stale、晚于窗口标 after_window、日期不明标 date_unknown 不丢弃；发表早但本窗才入库（indexed_date 在窗内）标 late_indexed 补回并说明。细则、阈值与异常处置表见 references/rules.md，执行前通读，冲突时以 rules.md 为准并注明规则版本。

## 5. 质量门

提交前逐项核对，任一不通过必须修复或在 uncertainties 中显式声明：

- [ ] 六张交付表齐全，计数恒等式对账通过
- [ ] 每条新增有去重键、窗口判定、元数据完整度与证据定位
- [ ] disappeared 逐条结论或未核查声明；撤稿/更正单独突出并 immediate 提醒
- [ ] 预印本→正式版判为版本升级，未重复当新发现
- [ ] 头条每条有相关性得分与命中词；被过滤新增附表列理由
- [ ] stale/date_unknown/late_indexed 附表列明；未覆盖区间与来源失败已声明
- [ ] 日志含窗口起止、时区、水位推进、查询式、来源快照、规则与配置版本，可独立回放
- [ ] 同输入重跑不产生二次提醒（幂等键已核对）

## 6. 异常与不确定性

空窗口（本窗确无新增）如实报零并保留窗口记录，不拿旧文献填充；限流/超时/来源改版记失败来源与重试结果，水位不推进、待补抓区间声明；日期缺失、时区错位、在线与期次日期不一致双报并说明采用者；无 DOI 且题名变更可能误判新增+消失成对出现时提示疑似同一；推送源覆盖未知声明完整性受限。通用原则：缺数据、冲突、无法核验一律显式标注，绝不静默处理；status 为 partial/blocked 时写明缺什么、已完成什么。

## 7. 输出契约与强制交付表

输出文件（/app/output）：`result.json`（主交付）、`tracking_result.json`（脚本输出原文）、`briefing.md`（头条新增、更新/消失警示、提醒清单、过滤附表）。

`result.json` 字段：`case_id`、`result`、`evidence`（每条含 claim/source/locator/quote_or_value）、`status`（completed/partial/blocked）、`uncertainties`、`artifacts`、`log`（关键步骤与脚本调用记录，含规则版本）；案例 output_contract 有额外字段时一并包含，不得删减。

result 内强制六表（字段不得删减，无内容写空表+原因）：

- **表 A subscription_window**：subscription_id、topic、query、sources[]、window_start、window_end、timezone、watermark_before、watermark_after、baseline_snapshot、config_version
- **表 B source_runs**：source、query_text、executed_or_imported_at、returned_count、after_dedup_count、status（ok/failed/partial）、error、snapshot_locator
- **表 C increment_table**（本轮每条 + 消失条目各一行）：identity_keys{doi,arxiv,pmid,title_norm}、title、authors、venue、published_date、indexed_date、version、classification（new/updated/unchanged/disappeared/duplicate_in_batch）、window_verdict（in_window/stale/after_window/date_unknown/late_indexed）、relevance_score、keyword_hits、changed_fields、metadata_missing[]、reminder、evidence_locator
- **表 D version_chain**：work_identity、from_version、to_version、match_basis（arxiv/title/doi_link）、verdict（version_upgrade/duplicate_merged/suspected_same）、evidence_locator
- **表 E reminders**：reminder_key（幂等键）、identity、tier（immediate/digest/suppressed）、reason、previously_reminded
- **表 F exceptions**：type（empty_window/source_failure/date_missing/timezone/retraction/correction/uncovered_interval/other）、affected、disposition、needs_followup

无定位的结论不得写成事实；原始输入不覆盖，中间产物与最终产物分开命名。

## 8. 禁止事项

- 不静默删除消失文献；不把全表冒充新增；不把预印本与正式版当两条新发现
- 不用年份粗过滤冒充精确窗口而不声明；不捏造发表/入库日期
- 不声称实时全网覆盖、全球最新或未实际执行的在线检索/定时抓取
- 不把相关性表述为质量或重要性；提醒内容不写成科学结论
- 不捏造引用、数据、来源或检索记录；无法核验的内容进入 uncertainties
