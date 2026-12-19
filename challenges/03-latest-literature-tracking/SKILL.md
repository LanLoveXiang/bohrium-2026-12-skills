---
name: latest-literature-tracking
description: 对某主题做增量文献追踪、区分新增与更新与消失并按主题相关性过滤新文献时使用
---

# 最新文献发现与追踪

## 1. 触发 / 不触发边界

**触发**：持续追踪某主题/作者/期刊新文献，给出上轮基线与本轮检索或推送结果，要求只看真正新增且相关者时触发；也适用于单次增量整理。

**不触发**：首次全量合并（转多数据库联合检索）；纳排筛选（转文献筛选与智能排序）；漏检评估（转检索覆盖率与遗漏分析）。无基线时声明本轮即基线，不假装增量对比。

## 2. 输入盘点

先清点收到的材料并写入盘点记录，再开始处理；不假设不存在的材料。盘点至少包括：

- 基线清单及建立日期（含 DOI/题名）
- 本轮检索或推送记录，含 published_date 或 year
- 主题画像：关键词权重、相关性阈值、since 起始日
- 缺失处理：无基线全部记新增并声明；无日期标 date_unknown；关键词未给定先确认不自拟

盘点结果（总数、字段完整度、缺失项）必须出现在最终报告中，并与产出计数对账。

## 3. 执行步骤

1. **确认基线窗口**：记录基线条数、日期、since；不一致说明可能漏掉区间。产出：见本步说明与输出契约。
2. **运行增量脚本**：python3 scripts/track_updates.py input.json output.json，产出四分清单与追踪日志。产出：见本步说明与输出契约。
3. **复核消失项**：disappeared 逐条查撤稿/更正/下线/检索漂移，结论写回不静默删除。产出：见本步说明与输出契约。
4. **复核更新项**：changed_fields 逐项看，status 变 retracted/corrected 突出提示。产出：见本步说明与输出契约。
5. **交付简报**：new_relevant_fresh 为头条，被过滤新增附表列理由，日志供下轮作基线。产出：见本步说明与输出契约。

脚本仅用 Python 标准库、不联网；运行前可用 `--self-test` 验证脚本完好。脚本输出是判定依据，人工复核只处理脚本标记的不确定与冲突项，复核结论留痕。

## 4. 判断规则要点

身份以规范化 DOI 为准、无 DOI 用题名；新增/更新/未变/消失四分且消失必报；相关性题名×2+摘要计分否定不计；早于 since 标 stale、日期不明标 date_unknown 不丢弃。细则见 references/rules.md。

完整规则、常见坑与证据要求见 `references/rules.md`，执行前通读，冲突时以 rules.md 的细则为准并在报告中注明所用规则版本。

## 5. 质量门

提交前逐项核对，任一不通过必须修复或在 uncertainties 中显式声明：

- [ ] 四分计数与本轮输入对账
- [ ] disappeared 逐条结论或未核查声明
- [ ] 撤稿/更正单独突出
- [ ] 头条每条有得分与命中词
- [ ] stale/date_unknown 附表列明
- [ ] 日志含 run_date、since、规则版本

## 6. 异常与不确定性

在线与期次日期不一致双报并说明采用者；无 DOI 且题名变更可能误判新增+消失成对出现时提示疑似同一；推送源覆盖未知声明完整性受限。

通用原则：缺数据、冲突、无法核验一律显式标注，绝不静默处理；status 为 partial 或 blocked 时在 uncertainties 中写明缺什么、已完成什么。

## 7. 输出契约

输出文件清单：

- tracking_result.json（四分、得分、日志）
- briefing.md（头条、更新消失警示、过滤附表）
- result.json

`result.json` 字段：`case_id`（来自 case.json 原样回填，缺失填 null 并在 uncertainties 说明）、`result`、`evidence`（每条含 claim/source/locator/quote_or_value）、`status`（completed/partial/blocked）、`uncertainties`、`artifacts`、`log`（关键步骤与脚本调用记录，含规则版本）。

本题 result 结构：result 含 log、new_relevant_fresh 摘要、updated/disappeared 计数；evidence 引用 identity 与 changed_fields；uncertainties 列日期歧义。

无定位的结论不得写成事实；原始输入不覆盖，中间产物与最终产物分开命名。

## 8. 禁止事项

- 不静默删除消失文献
- 不把全表冒充新增
- 不用年份粗过滤冒充精确窗口不声明
- 不把相关性表述为质量或重要性
- 不捏造发表日期
- 不捏造引用、数据、来源或检索记录；无法核验的内容进入 uncertainties。
