# 专业领域中英术语库建设 — 提交说明

## 好任务

专业文本翻译与写作中同一术语译法漂移，团队需要一份有来源、可维护、覆盖目标文本的双语术语库。

## 好作品

规范化术语表 + 一致性报告：去重完成、冲突逐条裁决留痕、approved 条目皆有来源、覆盖率与未覆盖清单明确。

## 好效果

后续翻译与写作直接查表保持一致；新术语按同一流程增补，库随项目生长而不失控。

## 本轮迭代记录（第七批，目标分 ≥75）

对照题面纠正错位：原版是通用术语表清理，未落地申报领域、C01 审计/C02 建表/C03
维护三环节、七件套交付（terms/pending/sources/evidence/changes/run-log/summary）、
稳定 ID 与证据关联、pending 原因分类（missing/unread/access_failed/
concept_mismatch 等）、同论文不同入口去重、collected 与评审状态分离。本轮：
SKILL.md 重写为三环节协议（平台执行协议同上）；新增
scripts/terminology_package_check.py 校验七件套结构/关联/去重/changes 前后值；
rules.md 补证据分级、收录门槛与异常处置表；新增 examples/demo-package 合成
七件套示例（文献虚构占位，仅演示结构）。真实验证：package_check --self-test
通过（正例通过、反例检出无证据收录/来源重复/原因分类非法）；demo-package
实跑 structure_ok=true、errors/warnings 为空；terminology_tool.py --self-test
通过。未做正式案例运行，不声称分数。
