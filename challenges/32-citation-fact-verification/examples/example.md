# 示例(引用与事实核验)

> 自造示例,非正式案例。数据为虚构,仅演示输入→调用→输出要点。

## 输入
见 `input.json`。C1 为 RCT 支撑因果主张应 pass;C2 以病例系列支撑治愈主张应 fail(strength_exceeds_evidence)。

## 调用
```bash
python3 scripts/citation_check.py --self-test
python3 scripts/citation_check.py --input examples/input.json
```

## 输出要点
- 脚本输出 JSON 含规则版本字段,便于复核口径。
- 关键判定逐项给出,不抽样;异常与无法判定项显式列出,不静默处理。
- 正式任务时按 SKILL.md 输出契约组装 result.json,evidence 逐条定位到输入。
