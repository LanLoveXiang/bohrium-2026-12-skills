# 文献筛选与智能排序：示例

> 自造示例，非正式案例。以下数据为演示脚本行为而虚构，不对应任何真实文献或平台案例。

## 输入

见 `examples/input.json`。

## 调用

```bash
python3 scripts/screen_rank.py examples/input.json output.json
python3 scripts/screen_rank.py --self-test
```

## 输出要点

A 纳入（direct）得分 1.0 排第一；B 命中排除 E1（关键词 mice）被排除（irrelevant）；E 无题名摘要标 uncertain。台账中每条有 I1/I2/E1 三行；输出含 duplicate_groups（本例为空）与 unique_studies=3。

正式任务中把 input.json 换成真实材料，并按 SKILL.md 的质量门逐项核对后再交付。
