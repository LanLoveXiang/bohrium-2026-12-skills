---
name: patent-technical-search
description: 检索整理专利与技术文献、规范化专利号、按同族去重并拆解权利要求要素时使用
---

# 专利与技术文献检索（有限语料内检索+筛选+版本口径，不越界）

## 平台执行协议（先于一切业务步骤，逐步执行不得跳步）

1. **定位材料**：先 `ls -R /input`，再读 `/input/case.json` 与 `/input/task.md`（若存在），登记 case_id、output_contract 全部字段、语料构成（专利记录数、USPTO 等影印件、对比论文、号码/主题查询要求）。以实际文件为准逐件读原文/影印件，不按标签猜著录项。
2. **骨架先落盘**：`mkdir -p /app/output /app/work`，立即写 `/app/output/result.json` 骨架（case_id 原样回填、output_contract 字段全占位、status=partial），增量覆写。
3. **结构化交付表 + 证据锚定**：主交付为检索结果表（每条：号码规范化前后、命中查询、筛选判定 include/exclude/uncertain+理由、来源定位）；每条判断锚定证据：著录项/权利要求原文片段 + 位置（文件/页/栏/权利要求号）。无锚定结论降级进 uncertainties。
4. **脚本实际运行**：把语料转写为 `/app/work/input.json`（schema 见执行步骤）后、人工复核前运行确切命令：
   `python3 /skills/weekly-skill/scripts/patent_tools.py /app/work/input.json /app/output/patent_result.json`
   先可跑 `python3 /skills/weekly-skill/scripts/patent_tools.py --self-test`。脚本输出（query_results、families、claim_versions、legal_status、authorization、corpus_scope）纳入 result.json 的 evidence 与 log。脚本失败：记录命令与报错、降级手工表同结构，不得假装已运行。
5. **必交文件逐项验证**：result.json、patent_result.json、report.md 存在非空；计数对账：语料件数=结果表行数、筛选三类计数和=命中总数、同族数与件数分开报。
6. **结束前自检**：对照 output_contract 全部字段逐项核对；法律状态、同族穷尽性、权利要求等同三处口径复核（见判断规则）；最后 `ls -la /app/output` 确认并写入 log。

## 1. 触发 / 不触发边界

触发：专利号定位、同族归并、主题检索（关键词+IPC/CPC+申请人+引证）、专利与技术文献混合筛选、权利要求要素拆解与版本对照。
不触发/不越界：侵权、有效性、自由实施、专利价值的法律结论（声明非法律意见，建议咨询专利代理人）；绕付费墙/登录抓取受限库；对外展示受限库原文。纯学术文献检索转多数据库课题。

## 2. 输入盘点与语料口径（先声明再检索）

- 语料是**有限集**：登记专利记录数、影印件数、对比论文数、查询清单（号码查询与主题查询分开）。零命中只说明本语料未覆盖，**禁止写成该专利/技术不存在**；observed links（语料内观察到的同族关联）**不是穷尽同族**，同族成员权利要求**不等同**。
- 每件登记：公开号/申请号/授权号/优先权号（分开，不混用）、申请人、分类号、权利要求文本版本（公开/授权/WO/影印件）与定位、法律状态来源。WO 合并 OCR 文本边界不清处标 ocr_boundary，不据此断言要素缺失或多出。
- 转写 `/app/work/input.json`：`{"patents":[{id,number,application_number?,publication_number?,grant_number?,priority_numbers[],family_id?,title,abstract,applicant,ipc[],keywords[],claims[{no,text,independent}],claim_versions[{version,source_locator,claims,ocr_boundary?}],legal_status{status,official_source,query_date},source_locator}],"technical_literature":[{id,title,abstract,keywords,source_locator}],"queries":[{type:"number",number}|{type:"topic",keywords[],ipc[]}],"sources":[{name,license,version,query_date}]}`。

## 3. 执行步骤

1. 盘点语料与查询清单，号码逐件规范化（保留国家码与种类码；公开 A 与授权 B 是同申请不同阶段文本，关联但不合并删除）。
2. 运行脚本（协议第 4 步）：号码查询（精确命中 vs 同申请不同种类码分开标）、主题查询（关键词+分类号双路、评分可解释、筛选判定）、同族分组（family_id＞共享优先权＞同申请，依据逐组标注）、权利要求要素拆解（模糊词/先行基础标记）、权利要求版本表、法律状态表、数据源授权分级。
3. 人工复核：uncertain 筛选项逐条看摘要/权利要求定 include/exclude 并写理由；exclude 逐条给理由（主题不符/仅背景提及/同一成果重复披露），不静默丢弃。要素拆解回原文逐条核，版本间差异逐版引用不默认等同。
4. 报告按同族而非按件讲技术布局（同族数、覆盖国家、件数仅作清单规模），附检索式、来源与版本、查询日期、筛选计数，使他人可按记录复跑。

## 4. 判断规则要点（详见 references/rules.md）

- **法律状态**：无官方登记来源+查询日期一律 `unknown`；转载页/聚合站/由年份种类码推测均不算依据，未核实状态只能以 reported_status_unverified 呈现。
- **同族口径**：简单族（共享优先权）为默认并声明；语料外成员未知，报「语料内观察到的关联」不报穷尽同族规模；把同族多件报成多项技术成果是虚增，禁止。
- **权利要求**：逐版（公开/授权/WO/影印）拆解与引用，版本间范围可能已改；要素表是整理工具不是保护范围解释；无权利要求原文不凭摘要臆测。
- **授权边界**：数据源绿（公开/官方，可引著录项+定位）/黄（订阅内部，仅著录项与自有摘要）/红（未确认授权，不抓取不展示原文，降级为已给语料+声明缺口）逐项登记。
- 专利与论文同一成果两种披露：提示疑似、计数分开，不重复计进展；优先权日与发表日只陈列事实。

## 5. 质量门

- [ ] 每件号码已规范化或入 unparseable；公开/授权/申请/优先权号未混用
- [ ] 每个查询有命中计数与筛选三类计数，零命中按「语料未覆盖」表述
- [ ] 同族分组有依据标注，件数/同族数分开，未宣称穷尽同族或权利要求等同
- [ ] 法律状态非 unknown 者均有官方来源+查询日期
- [ ] 要素与权利要求原文逐条对应，版本与 OCR 边界已标；报告含非法律意见声明

## 6. 异常与不确定性

限流/鉴权失败/授权不足：停该数据源、记授权分级红/黄、降级已给语料并声明覆盖缺口，不换渠道绕过。法律状态冲突（多源不一致）：并列呈现各源与日期，结论 unknown 待官方核验。字段缺失（无优先权/无权利要求）：分组与拆解相应降级并声明低估风险。号码无法解析：原样保留标 unparseable 不猜修正。

## 7. 输出契约

`/app/output`：`patent_result.json`（脚本全量：规范化、同族、查询结果、筛选、版本表、状态表、授权分级、语料口径）、`report.md`（检索式与复跑记录、结果表、同族布局、要素表、风险标记、非法律意见声明）、`result.json`。
result.json：case_id、result{corpus_scope,query_summary,family_count,families 摘要,screening_counts,unparseable_numbers,legal_status_unknown_count}、evidence[]（claim/source/locator/quote_or_value，含脚本运行证据）、status、uncertainties[]、artifacts[]、log[]（检索式、脚本命令与退出码、规则版本）。output_contract 另有字段逐项补齐。

## 8. 禁止事项

不提供侵权/有效性/自由实施法律结论；不捏造专利号、优先权、申请人、法律状态；不把零命中写成不存在、不把观察关联写成穷尽同族、不默认权利要求等同；不合并删除同申请多阶段记录；不绕付费墙、不展示受限原文；无原文不臆测保护范围。
