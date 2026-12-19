# SUBMISSION — 15 文献知识图谱构建

## 好任务

从文献抽实体-关系建图谱，是把阅读成果变成可查询资产的关键一步，质量判定维度明确：schema 一致、边边有证据、方向不反、重复与孤立显形。A/B 对照增益显著：无 Skill 的 Agent 容易交出一张看似丰富的图，实则同名实体未归一、关系方向随原文语序漂移、共现被写成因果、无证据的边混在其中；有 Skill 后先定 schema、脚本校验去重/方向/证据定位/孤立节点、统计成文，图谱可审计可复用。

## 好作品

交付物：节点表、边表（证据句与定位随边走）、三元组文本、graph_report.md（类型/谓语分布、度、连通分量、孤立与重复处置）。脚本 `kg_validate.py` 标准库实现校验与统计，支持 --self-test；对称关系反向重复、domain/range 方向冲突、证据句找不到实体提及等机器可查项全部确定性检出，人工只裁决语义项。

## 好效果

使用者拿到的图谱能直接进可视化与查询工具，且每条边可回溯到原文句子，质疑时有据可查。孤立节点与连通分量报告反过来暴露抽取遗漏，指导补抽方向。schema 与别名表沉淀后，后续文献按同一口径增量入图，图谱越积越可用，而不是每批数据重建一套。

本轮迭代（第七批）：对照题面输入修订纠正错位——旧版是通用单批抽取校验、定位用页码式 locator、无跨篇台账与实跑查询；新版 SKILL.md 开头加平台执行协议（盘点 corpus-manifest/material/primary/secondary、result.json 骨架、双篇同图、source_id+paragraph_id+短引锚定、合并/不合并台账、≥3 查询实跑、必交验证），新增 scripts/kg_query.py（provenance 校验、跨篇候选未决检出、neighbors/relation/path/entity_search 四类查询执行、graph/nodes/edges/query_results/merge_ledger/report 导出，纯标准库），rules.md 增双篇专属规则与对齐分级表，示例定位改为 paragraph_id。真实验证：kg_query.py --self-test 与 kg_validate.py --self-test 均通过；另在 /tmp 用自造双源合成图谱实跑 kg_query.py CLI，3 查询执行、issue_types 为空、六个输出文件落盘。未做平台正式案例运行，不声称分数。
