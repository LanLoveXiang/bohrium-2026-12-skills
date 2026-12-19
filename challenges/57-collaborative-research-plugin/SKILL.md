---
name: collaborative-research-plugin
description: 课题组协作插件：任务与文献与进度共享台账，一条命令汇总分工、截止、逾期与完成率，并生成周会纪要模板，本地文件驱动。
---

# 科研协作插件

## 触发 / 不触发边界
触发：课题组需要共享台账管理分工、截止日期、文献分工与周会纪要；或要求一个可直接运行的协作插件包供组内使用。

不触发：个人文献与周报走56；要求接入在线协作平台账号时声明本插件为本地台账文件方案，不登录不联网；人事绩效评价不触发，台账只做进度协同。

## 输入盘点
- 任务台账：tasks[]含id/title/assignee/due/status/priority/project
- 文献分工：papers[]含title/owner/status（如有）
- 成员名单：members[]，用于校验分工是否落在组内
- 基准日期today：逾期判定以此为准，缺失时要求提供不猜测系统日期之外的业务日期
- 盘点产出：先输出输入清单（文件/字段/条目数/缺失项），再开始执行；不假设不存在的材料。

## 执行步骤
1. 盘点台账条目、成员、状态取值是否规范
2. 整理 collab_input.json：members/tasks/papers/today/meeting
3. 运行 scripts/team_ledger.py collab_input.json -o out_dir 一条命令汇总
4. 检查逾期与无主任务，组会上逐条确认处置
5. 用生成的周会纪要模板记录决议与新任务，回填台账
6. 产出 ledger_summary.md、overdue.csv、meeting_minutes.md、result.json

## 判断规则要点
- 状态规范：todo/doing/done/blocked四态，非法状态逐条报警不静默改
- 逾期显式：due早于today且未done即逾期，按逾期天数排序
- 无主任务报警：assignee为空或不在成员名单必须显式列出
- 汇总口径一致：完成率按done占全部计，blocked单独报告不算完成
- 纪要闭环：纪要含决议、行动项（责任人加截止）、遗留问题三部分
- 台账只记事实：状态由责任人更新，插件不推测进度百分比
- 详见 references/rules.md，执行时逐条对照，冲突时以更严格的证据要求为准。

## 质量门
- 全部任务有处置：正常/逾期/无主/状态非法逐类计数
- 按成员与按项目两个维度的汇总齐全
- 逾期清单含逾期天数与责任人
- 周会纪要模板含决议、行动项、遗留问题栏目
- 一条命令可复跑，同一输入同一输出
- 任一项不通过：修复后复检，或在 result.json 的 uncertainties 中显式声明，不静默交付。

## 异常与不确定性
- today未提供时：逾期判定无法进行，声明并只做状态汇总
- 状态取值不规范时：列出非法值及条目，不自行映射
- 成员名单缺失时：无主校验降级为仅查空分工并声明
- 文献分工未提供时：纪要文献栏目标注无数据
- 无法核验的结论不写成事实；假设必须标注假设及其影响。

## 输出契约
- ledger_summary.md：总体完成率、按成员/项目汇总、逾期与阻塞清单
- overdue.csv：逾期任务逐条含天数与责任人
- meeting_minutes.md：周会纪要模板（议程、决议、行动项、遗留问题）
- result.json：case_id/result{task_count,overdue,completion_rate}/evidence/status/uncertainties/artifacts/log
- result.json 字段：case_id（原样回填，缺失填 null 并说明）、result（本题结构化摘要）、evidence[]（claim/source/locator/quote_or_value）、status（completed/partial/blocked）、uncertainties[]、artifacts[]、log[]（含脚本调用与规则版本）。
- 产出均为文本文件（.md/.json/.csv/.html）；需要二进制格式时交付可编辑文本源并在 uncertainties 注明。

## 禁止事项
- 不登录在线平台、不索取成员账号信息
- 不把台账用于绩效定性评价；只报告进度事实
- 不静默修改任务状态或截止日期
- 不编造决议与行动项；纪要模板留空待填
- 不放假链接、不编造引用与数据、不静默丢弃输入条目。
