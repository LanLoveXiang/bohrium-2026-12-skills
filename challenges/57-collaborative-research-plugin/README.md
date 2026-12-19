# 科研协作插件 使用说明

课题组共享台账工具：任务分工、截止与逾期、文献分工、进度汇总、周会纪要模板。一条命令生成汇总，本地文件驱动，不联网、不登录在线平台，Python 标准库实现。

## 快速开始
1. 准备台账 JSON（格式见 examples/input.json）：members 成员、tasks 任务、papers 文献分工、today 基准日期、meeting 会议信息。
2. 运行：python3 scripts/team_ledger.py examples/input.json -o out
3. 查看 out/ 下三份产出：ledger_summary.md（台账汇总）、overdue.csv（逾期清单）、meeting_minutes.md（周会纪要模板）。
4. 自检：python3 scripts/team_ledger.py --self-test 应输出 OK。

## 输入字段
- tasks[]：id/title/assignee/due(YYYY-MM-DD)/status/priority/project。status 只允许 todo、doing、done、blocked，非法值逐条报警。
- members[]：成员名单，用于校验无主任务；assignee 为空或不在名单中即报警。
- papers[]：title/owner/status（to_read、reading、shared）。
- today：逾期判定基准日期，必须提供，插件不猜测业务日期。
- meeting：date 与 attendees，写入纪要模板。

## 规则说明
- 逾期：due 早于 today 且未 done，按逾期天数排序；三天内到期单独提示。
- 完成率：done 占全部任务比例，blocked 单独报告不算完成。
- 汇总双维度：按成员与按项目分别统计总数、完成、逾期、阻塞。
- 纪要：上周回顾由台账自动带入，决议与新行动项留空待会上填写，插件不编造。

## 协作节奏
成员更新自己任务状态；周会前负责人跑汇总；会上只讨论逾期、阻塞、无主三张表；会后把纪要新行动项录入台账，形成闭环。台账只报告进度事实，不作个人绩效定性。
