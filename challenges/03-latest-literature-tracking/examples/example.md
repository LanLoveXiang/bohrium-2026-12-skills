# 最新文献发现与追踪：示例

> 自造示例，非正式案例。以下数据为演示脚本行为而虚构，不对应任何真实文献或平台案例。

## 输入

见 `examples/input.json`。

## 调用

```bash
python3 scripts/track_updates.py examples/input.json output.json
python3 scripts/track_updates.py --self-test
```

## 输出要点

N1 与 B1 同 DOI 未变记 unchanged；N3 新增且达阈值进头条；B3 未检出记 disappeared 提示核查。

正式任务中把 input.json 换成真实材料，并按 SKILL.md 的质量门逐项核对后再交付。
