# 示例(科研数据清洗与处理)

> 自造示例,非正式案例。数据为虚构,仅演示输入→调用→输出要点。

## 输入
见 `input.json`。999 应被标记 outlier_iqr 但保留;NA 记缺失;空格被 trim 并记日志;行数前后均为 8。

## 调用
```bash
python3 scripts/data_cleaning.py --self-test
python3 scripts/data_cleaning.py --input examples/input.json
```

## 输出要点
- 脚本输出 JSON 含规则版本字段,便于复核口径。
- 关键判定逐项给出,不抽样;异常与无法判定项显式列出,不静默处理。
- 正式任务时按 SKILL.md 输出契约组装 result.json,evidence 逐条定位到输入。
