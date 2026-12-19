# 检索覆盖率与遗漏分析：示例

> 自造示例，非正式案例。以下数据为演示脚本行为而虚构，不对应任何真实文献或平台案例。

## 输入

见 `examples/input.json`。

## 调用

```bash
python3 scripts/coverage_gap.py examples/input.json output.json
python3 scripts/coverage_gap.py --self-test
```

## 输出要点

分母为参考集 3 条，补检前命中 1 条覆盖率 0.333；G2 归因 not_indexed、G3 归因 terminology_mismatch；补检后命中 2 条覆盖率 0.667，仍漏检 G2。

正式任务中把 input.json 换成真实材料，并按 SKILL.md 的质量门逐项核对后再交付。
- v3 字段演示：input.json 另含 reference_graph 边与 iterations 两轮导入记录；实跑对账等式全成立，两轮累计覆盖率 0.3333→0.6667，与补检复算一致。自造数据，仅演示接口。
- v4 字段演示：参考记录带字段级 evidence_anchor{file,field,record_id,value}、reference_set.version 冻结版本；输出含 hit_matrix 逐条矩阵、coverage_excluding_fuzzy、denominator_fingerprint、supplementary_marginal_benefit。自造数据，仅演示接口。
- v5 字段演示：参考记录带 year/language/type 分层字段与 synonym_term/query_id/field pinpoint；脚本输出 coverage_ci95（Wilson 区间）、coverage_by_stratum 分层矩阵、supplementary_plan 定向补检计划（术语类查询式模板 `(gamma) OR ("gamma legacy term")`）、saturation_estimate 饱和估计；`--report report.md` 直出与 output.json 同源的 Markdown 报告（命中矩阵/来源级/分层/归因/补检/对账表），禁止手改其中数字。输入另容忍 DOI/Title/database 等字段别名与 records/items、retrieved/results 变体。自造数据，仅演示接口。
