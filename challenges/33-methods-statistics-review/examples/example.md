# 示例(研究方法与统计审查)

> 自造示例,非正式案例。数据为虚构,仅演示输入→调用→输出要点。

## 输入
见 `input.json`。五种模式一次演示:Welch 复算、报告 p 核对、样本量反算(d=0.5 需每组 63)、多重校正、期望频数<5 应推荐 Fisher。

## 调用
```bash
python3 scripts/stats_review.py --self-test
python3 scripts/stats_review.py --input examples/input.json
```

## 输出要点
- 脚本输出 JSON 含规则版本字段,便于复核口径。
- 关键判定逐项给出,不抽样;异常与无法判定项显式列出,不静默处理。
- 正式任务时按 SKILL.md 输出契约组装 result.json,evidence 逐条定位到输入。
