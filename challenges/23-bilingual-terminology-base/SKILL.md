---
name: bilingual-terminology-base
description: 建设专业领域中英术语库时使用：术语条目规范化、去重、冲突译法检测、来源标注与覆盖率统计，产出可维护的双语术语表。
---

# 专业领域中英术语库建设

为**申报领域/子方向**积累可靠中英术语：搜集候选、检查原文用法与中英概念对应、
归并重复表达，给出简要含义、使用边界、来源位置与收录状态；无法确认的进待补证表
并说明原因。通用型不因覆盖领域多而自动高分——先声明适用范围，只在已验证领域内交付。
三类公开环节：C01 审计已有旧表（整理+逐项问题+修订依据）、C02 从原始文献材料建新表
（brief.json 给领域/概念主题/来源，不提供现成答案表）、C03 在旧表上按 change-requests
补证/修订/扩充（保留原始版本与稳定 ID，输出 changes.json）。不得为凑数量目标编造术语；
离线材料建表不得声称已完成联网检索；关键词出现不等于定义成立。

## 0. 平台执行协议（每次运行必须按此顺序，失败如实记录、不编造）

1. **盘点材料**：`ls -R /input`，逐个打开 input.json 及其指向的材料
   （brief.json / existing-library.json / existing-evidence.json / sources.json /
   provenance.json / change-requests.json / source-cards/），记录：case_id、环节类型
   （C01 审计/C02 建表/C03 维护）、申报领域与子方向、数量目标、可用来源与网络条件。
   来源卡与 sources.json 是同一材料阅读版/结构化版，**不得重复计数**。
2. **骨架先落盘**：先在 `/app/output/` 写齐七件套骨架——terms.json、pending.json、
   sources.json、evidence.json、changes.json、run-log.json、summary.md（可先为空表+
   说明），并写 result.json 骨架（case_id + output_contract 全部字段 + status 先填
   部分完成 + uncertainties 先记缺口）。之后增量填充，杜绝整案无输出。
3. **强制结构化交付**：术语表逐条结构化（字段见 §3）；每条 collected 术语必须证据锚定：
   evidence 条目含文献标识 + 真实原文短引文 + 具体位置 + 实际阅读范围。无证据不收录。
4. **脚本实跑**：`python3 /skills/weekly-skill/scripts/terminology_package_check.py --package /app/output`
   与（有候选集时）`python3 /skills/weekly-skill/scripts/terminology_tool.py --input /app/work/candidates.json`，
   输出纳入 evidence/run-log；errors 逐条修复后复跑，warnings 逐条处置或说明。
5. **必交文件逐项验证**：七件套逐项确认存在、JSON 可解析、ID 关联闭合；缺失补产，
   补不了的在 status/uncertainties 说明（pending 可为空表，但文件必须在）。
6. **output_contract 自检**：result.json 字段齐全、case_id 一致、计数与七件套一致、
   status 与实际完成度一致。
7. **收尾确认**：`ls -la /app/output` 清单写入 run-log；访问失败/材料缺失如实分类记录
   （missing/unread/access_failed/concept_mismatch），不编造引文、不静默删条目。

## 1. 触发 / 不触发

触发：为申报领域建/审/维护中英术语库，交付术语表+待补证表+逐条证据+运行记录。
不触发：单次翻译临时用词；通用词典编纂；领域外问题（领域型不答本领域外）；
学术定义争议的最终裁决（记录分歧与各自来源，标待专家）。

## 2. 输入盘点与材料状态分类

- 任务输入：领域/子方向、概念范围、数量目标、可用来源、网络条件；维护任务另有旧表与变更请求。
- 材料状态逐项分类，禁止混用：未提供=`missing`；已有未读=`unread`；访问失败=
  `access_failed`；概念确实不对应才=`concept_mismatch`。访问受限不得编造引文或静默删条目。
- 既有词库作资源须注明版本/来源/使用方式，区分已有、补证、新增；人工修订保留原始输出与修订记录。

## 3. 交付形态（七件套，字段以题面示范结构为准）

| 文件 | 最低内容 |
|---|---|
| terms.json | 每条：稳定 `id`、zh、en、subdomain、definition（简要含义）、usage_boundary（使用边界）、aliases、evidence_ids、`collection_status`（collected=整理者收录；评审状态另记 review_status，不得混同） |
| pending.json | 待补证条目：id、zh/en（至少其一）、reason（missing/unread/access_failed/concept_mismatch/insufficient_evidence/conflicting_sources/needs_expert）、reason_detail（缺什么+下一步补证动作）、已有 evidence_ids |
| sources.json | 每源：id、title、identifier（DOI/ISBN/标准号等）、language、access_status（read/unread/access_failed）、版本与阅读范围说明 |
| evidence.json | 每条：id、source_id、quote（真实原文短引文）、locator（章节/页/段等具体位置）、reading_scope（实际阅读范围）、term_ids（双向关联） |
| changes.json | 每项：id、action（add/revise/merge/remove/move_to_pending/promote）、target_id、before/after（修改前后值；合并注明去向）、reason 与依据 |
| run-log.json | 公开输入、原始输出位置、修改记录、执行条件、实际工具、未完成部分 |
| summary.md | 领域范围、计数（收录/待补证/来源/证据）、方法、未完成与限制的人读摘要 |

CSV 可替代 JSON 但须保留同等字段与关联关系；不接收 XLSX 等二进制。结构检查通过
不能等同于学术核验通过——summary 与 result 中须分开声明。

## 4. 执行步骤

1. 盘点与骨架落盘（§0.1–0.2）；确认环节类型与申报范围，冻结本轮概念清单。
2. 整理候选：C01 逐行审旧表（重复表达、待核对中英对应、无学术来源旧笔记逐项标问题）；
   C02 从文献语境抽候选并自定规范表达；C03 逐项执行 change-requests。
3. 读取证据：逐条回原文核对用法与概念对应（不是只看关键词出现）；摘短引文+定位+阅读范围。
4. 归并与裁决：同中异英选首选、余入 aliases 注语境；同英异中辨同义/异概念，异概念
   拆条目加限定；同一论文不同入口合并为一条 source 并记录去向；缩写冲突加领域限定。
5. 分流：证据充分→terms(collected)；证据不足/冲突/访问失败→pending 并写明原因；
   数量目标达不到就如实报实际数与缺口，不编造凑数。
6. 脚本校验（§0.4）→修复→复跑；写 summary/run-log/result.json；`ls -la /app/output` 收尾。

## 5. 判断规则要点（详见 references/rules.md，执行时打开对照）

- 每条 collected 必须有可指认来源与原文短引文；无来源译法一律 pending/draft，不冒充既定译法。
- 冲突不静默删除：落选译法进 aliases 并注语境与来源，保留检索入口；合并保留稳定 ID 与去向。
- 定义须来自原文语境核对；使用边界写清适用子方向、易混概念、测定/语境条件。
- 增益主张须有同输入/模型/工具/预算的基础 Agent 对照；无对照只评价成果与能力，不声称增益。

## 6. 质量门

- terminology_package_check errors 为零；warnings 逐条处置。
- collected 条目 evidence 关联闭合（双向）；pending reason 分类合法且有下一步动作。
- 来源无重复计数（同 DOI/同题合并）；changes 前后值齐全、稳定 ID 未被复用改义。
- 计数三方一致：summary、result.json、七件套实际条数。
- 离线/联网声明与实际一致；未完成部分明示。

## 7. 异常与不确定性

- 全文未取得：相关条目 pending(access_failed)，说明对结论的影响，不编引文。
- 来源冲突：并列记录分歧与各自来源，首选标注依据，状态保持待核。
- 新术语无现成译法：拟译入 pending 或 draft 并注构词依据，不标 collected。
- 材料与 input.json 不一致：以实际材料为准，差异写入 run-log 与 uncertainties。

## 8. 脚本与资源

- `scripts/terminology_package_check.py`：七件套结构/关联/去重/pending 分类/changes
  校验，`--package` 或 `--input`，`--self-test` 自检。
- `scripts/terminology_tool.py`：候选集去重、冲突检测、覆盖率统计（建表中间步骤）。
- `references/rules.md`：R01–R16 对照规则、证据分级与维护流程。
- `examples/demo-package/`：自造合成七件套示例（非真实文献），演示字段与关联。
- 依赖：纯 Python 标准库。
