---
name: personal-research-plugin
description: 个人科研工作流自动化插件：一条命令把文献收件箱自动分类、生成阅读队列并产出周报Markdown，含完整使用说明，本地运行不联网。
---

# 个人科研插件

## 触发 / 不触发边界
触发：用户希望把日常科研杂务自动化：批量整理待读文献、排阅读优先级、按周生成进展周报；或要求一个可直接运行的个人科研插件包。

不触发：课题组多人协作台账走57；系统综述级文献筛选走文献类技能；要求联网抓取数据库或自动下载全文时声明本插件只处理本地清单数据，不联网不碰账号。

## 输入盘点
- 文献收件箱：inbox条目含title/authors/year/abstract或keywords/source/added_date
- 个人主题词表：topics[]含name与keywords，用于自动分类；缺失时用内置通用分类并声明
- 本周记录：done[]已完成事项、read[]已读文献及一句话收获、blockers[]卡点
- 缺失处理：条目缺摘要时按标题关键词分类并标注低置信；无周记录时周报只含阅读队列部分
- 盘点产出：先输出输入清单（文件/字段/条目数/缺失项），再开始执行；不假设不存在的材料。

## 执行步骤
1. 盘点收件箱条目数、字段完整性与主题词表
2. 整理 plugin_input.json：inbox/topics/done/read/blockers/today
3. 运行 scripts/research_inbox.py plugin_input.json -o out_dir 一条命令跑通
4. 检查分类结果：未分类条目人工归类或补主题词后复跑
5. 按阅读队列优先级安排本周阅读，读完回填read记录
6. 每周固定时间复跑生成weekly_report.md并归档
7. 产出 classified_inbox.json、reading_queue.md、weekly_report.md、result.json

## 判断规则要点
- 分类可解释：每条文献给出命中的主题词，未命中进未分类不硬塞
- 优先级透明：评分由相关性、新近度、来源权重组成，公式写进报告
- 周报只写事实：完成事项来自done记录，不把计划写成已完成
- 本地优先：全部处理在本地文件完成，不联网、不需要账号
- 可重复运行：同一输入同一输出，复跑不产生重复条目（按标题去重）
- 低置信标注：仅靠标题分类的条目标注置信低，建议补摘要
- 详见 references/rules.md，执行时逐条对照，冲突时以更严格的证据要求为准。

## 质量门
- 收件箱全部条目有处置：分类或未分类清单
- 去重结果报告：重复标题合并并计数
- 阅读队列含优先级分数与排序理由
- 周报含完成、已读收获、卡点、下周队列四部分
- 一条命令可复跑且输出稳定
- 任一项不通过：修复后复检，或在 result.json 的 uncertainties 中显式声明，不静默交付。

## 异常与不确定性
- 条目缺摘要与关键词时：分类置信低并逐条标注
- 主题词表未提供时：用通用分类并声明需按方向定制
- 周记录不完整时：周报标注数据截至日期与缺失部分
- 日期字段缺失时：新近度按0计并声明
- 无法核验的结论不写成事实；假设必须标注假设及其影响。

## 输出契约
- classified_inbox.json：逐条分类、命中词、优先级分数
- reading_queue.md：按优先级排序的待读清单
- weekly_report.md：本周完成、阅读收获、卡点、下周计划
- result.json：case_id/result{inbox_count,classified,duplicates}/evidence/status/uncertainties/artifacts/log
- result.json 字段：case_id（原样回填，缺失填 null 并说明）、result（本题结构化摘要）、evidence[]（claim/source/locator/quote_or_value）、status（completed/partial/blocked）、uncertainties[]、artifacts[]、log[]（含脚本调用与规则版本）。
- 产出均为文本文件（.md/.json/.csv/.html）；需要二进制格式时交付可编辑文本源并在 uncertainties 注明。

## 禁止事项
- 不联网抓取、不登录任何账号、不下载受限全文
- 不把未读文献写成已读、不把计划写成完成
- 不硬塞分类：未命中主题词就进未分类
- 不删除收件箱原始条目；去重只合并并报告
- 不放假链接、不编造引用与数据、不静默丢弃输入条目。
