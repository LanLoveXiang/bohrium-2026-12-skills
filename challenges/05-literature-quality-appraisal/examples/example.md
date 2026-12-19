# 文献研究质量评价：示例

> 自造示例，非正式案例。以下数据为演示脚本行为而虚构，不对应任何真实文献或平台案例。

## 输入

见 `examples/input.json`。

## 调用

```bash
python3 scripts/appraise.py examples/input.json output.json
python3 scripts/appraise.py --self-test
```

## 输出要点

CON1 为关键条目且评 no，混杂域判 high_concern；REP1 给了 yes 但无定位摘录，被拦截为 unscored_no_evidence 并出现在 flags 中，且因其为关键条目，总体结论为 insufficient_evidence（关键条目无证据时不强行给总体结论）。

正式任务中把 input.json 换成真实材料，并按 SKILL.md 的质量门逐项核对后再交付。
