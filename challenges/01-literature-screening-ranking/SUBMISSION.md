# 文献筛选与智能排序：提交说明

## 好任务

好任务：把筛文献从凭印象挑几篇变成标准先行、逐条判定、临界复核的可审计流程，每条记录都有处置与理由，杜绝抽样糊弄。

## 好作品

好作品：结构化 criteria、确定性评分脚本、逐条逐标准台账 CSV 与计数对账；同一输入重跑得同一排序，改标准只改 criteria 并留版本。

## 好效果

好效果：评审追问任一条为何排除，能定位到具体标准、关键词与原文片段；uncertain 显式隔离，补到摘要后只复筛该子集。

配套确定性脚本位于 `scripts/`，支持 `--self-test` 自检；判断细则见 `references/rules.md`，自造示例见 `examples/`。

迭代记录（2026-12-19，本批强化）：本包此前未按平台新方法强化，本轮补齐——SKILL.md 新增「平台执行协议」：`ls -R /input` 盘点、result.json 骨架先落盘 /app/output（save early）、逐条强制结构化交付表（decision/relevance_tier/rank/score/reasons/evidence 原文片段锚定/duplicate_group/canonical_id）、语义判断优先于关键词（标题命中≠相关，脚本冲突时以摘要语义为准并写明依据）、脚本确切命令 `python3 /skills/weekly-skill/scripts/screen_rank.py /app/work/screen_input.json /app/output/screening_result.json` 实跑且输出纳入 evidence、必交文件清单逐项验证、结束前对照 output_contract 自检与 JSON 可解析；明确有限快照边界（不联网、不声称全局召回）。references/rules.md 新增相关性分层（direct/indirect/irrelevant/uncertain 与 decision 对应）、重复与版本变体归组（预印本/正式版、重复导出、同研究多报道区分）、冲突意见裁定顺序、排序/k/平局可复核口径、异常处置表与复核入口。scripts/screen_rank.py 新增 DOI/规范化题名重复归组与 canonical 选择、relevance_tier、unique_studies 双口径计数，--self-test 扩充重复归组用例。验证：脚本 --self-test 通过；examples/input.json 实跑产出 screening_result.json 与台账 CSV，计数 include/uncertain/exclude 各 1、排序 A>E>B。未编造分数，平台固定案例效果待复跑（此前两次为平台 JudgeUnavailable/evaluation_error，非终分）。
