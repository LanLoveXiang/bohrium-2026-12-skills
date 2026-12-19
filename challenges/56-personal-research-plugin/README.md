# 个人科研插件 使用说明

一个本地运行的科研工作流自动化工具：文献收件箱自动分类、阅读队列排序、周报生成。一条命令跑通，不联网、不需要账号，Python 标准库实现。

## 快速开始
1. 准备输入 JSON（格式见 examples/input.json）：topics 主题词表、inbox 文献收件箱、done 本周完成、read 已读及收获、blockers 卡点、today 日期。
2. 运行：python3 scripts/research_inbox.py examples/input.json -o out
3. 查看 out/ 下三份产出：classified_inbox.json（分类与优先级）、reading_queue.md（阅读队列）、weekly_report.md（周报）。
4. 自检：python3 scripts/research_inbox.py --self-test 应输出 OK。

## 输入字段
- topics[]：name 主题名，keywords 命中词列表。按你的研究方向维护，未命中的文献进未分类。
- inbox[]：title 必填，authors/year/keywords/abstract/source/source_weight 可选。缺摘要时分类置信标注 low。
- done[] / blockers[]：字符串列表，周报原样汇总，不编造。
- read[]：title 与 takeaway（一句话收获），已读文献自动移出阅读队列。
- today：YYYY-MM-DD，用于新近度评分与周报日期。

## 规则说明
- 去重：按标题归一化合并重复收藏并报告合并数，原始输入不动。
- 分类：命中词最多者归类并记录命中词；零命中进未分类，不硬塞。
- 优先级：score = 相关性（命中词数封顶）+ 新近度（近三年衰减）+ 来源权重，明细写进队列。
- 周报：完成、阅读收获、卡点、下周队列前五；无记录写本周无记录。

## 日常节奏
文献随手加进收件箱；每天按队列读一到两篇并回填收获；周五跑一次生成周报；每月把未分类条目的新词补进主题词表。
