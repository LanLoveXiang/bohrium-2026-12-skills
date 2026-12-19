# 示例(科研数据可视化)

> 自造示例,非正式案例。数据为虚构,仅演示输入→调用→输出要点。

## 输入
见 `input.json`。分类比较选柱状图+误差线+每组 n(`ns`);SVG 纵轴从 0 起,数值/n 标签与输入一致,图内注记含误差定义 SD。

## 调用
```bash
python3 scripts/chart_svg.py --self-test
python3 scripts/chart_svg.py --input examples/input.json
```

## 输出要点
- 脚本输出 JSON 含规则版本字段,便于复核口径。
- 关键判定逐项给出,不抽样;异常与无法判定项显式列出,不静默处理。
- 正式任务时按 SKILL.md 输出契约组装 result.json,evidence 逐条定位到输入。
