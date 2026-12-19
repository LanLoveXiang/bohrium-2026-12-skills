# 多数据库联合检索：示例

> 自造示例，非正式案例。以下数据为演示脚本行为而虚构，不对应任何真实文献或平台案例。

## 输入

见 `examples/input.json`。

## 调用

```bash
python3 scripts/dedup_sources.py examples/input.json output.json
python3 scripts/dedup_sources.py --self-test
```

## 输出要点

P1 与 W1 规范化 DOI 相同合并，sources=[PubMed, WoS]；E2 为 Embase 独有；矩阵 PubMed×WoS=1。

正式任务中把 input.json 换成真实材料，并按 SKILL.md 的质量门逐项核对后再交付。
