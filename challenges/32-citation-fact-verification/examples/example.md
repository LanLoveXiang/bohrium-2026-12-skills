# 示例(引用与事实核验)

> 自造示例,非正式案例。数据为虚构,仅演示输入→调用→输出要点。

## 输入
见 `input.json`:4 条主张(C1 完全支持、C2 病例报告支撑「治愈」、C3 亚组数值写成全样本、C4 原文取不到)、3 条参考文献、6 条 typed findings(六类各一)、2 项 numeric_checks、六类 coverage、1 项 unverifiable 登记。这也是正式审查时 `/app/work/citation_input.json` 应填满的六块结构。

## 调用
```bash
python3 scripts/citation_check.py --self-test
python3 scripts/citation_check.py --input examples/input.json --output /tmp/citation_report.json
```

## 预期输出要点(实跑核对)
- `rules_version: citation-rules-3.1`;summary:claims 4 = pass 1(C1)/review 2(C3 部分支持、C4 无法判定)/fail 1(C2 strength_exceeds_evidence);support_verdicts 分布 full/partial/none/unjudgeable 各 1，support_verdict_missing=0，summary 含 findings 类别/严重度计数镜像。
- `findings_validation.status=pass`(六类齐全、pending/insufficient 带 missing_info);`coverage_validation.status=pass`(条数与台账一致);`numeric_validation` 两项均 pass(25/40 复算 62.5%、n 跨位置一致);`unverifiable_validation.status=pass`(C4 已登记)。
- 脚本只核内部一致性与判定自洽;「C3 是部分支持」这类语义判定来自人工读原文(表 C),脚本负责拦截 full+超出维度、未读原文就下判定等自相矛盾。
- 正式任务时按 SKILL.md 输出契约组装 result.json + audit_report.md(表 A–E)+ findings_ledger.csv,evidence 逐条定位到原文。
