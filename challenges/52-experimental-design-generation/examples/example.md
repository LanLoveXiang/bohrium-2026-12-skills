# 实验方案生成与优化 示例

> 自造示例，非正式案例：以下输入与数据均为演示而虚构，不代表真实论文、实验或课题组。

## 输入
见 examples/input.json，核心内容如下：
```json
{
  "question": "表面改性是否提高低温转化率",
  "outcome": "80摄氏度转化率（%）",
  "factors": [
    {
      "name": "改性",
      "levels": [
        "未改性",
        "改性"
      ]
    },
    {
      "name": "温度",
      "levels": [
        80,
        120,
        160
      ]
    }
  ],
  "delta": 23,
  "sd": 8,
  "alpha": 0.05,
  "power": 0.8,
  "unit": "独立制备批次"
}
```

## 调用
```bash
python3 scripts/design_builder.py examples/input.json
python3 scripts/design_builder.py --self-test
```

## 输出要点
输入两因素问题与预实验效应量，运行design_builder.py得到变量表、每组样本量粗算、全因子运行数与随机化盲法清单，演示方案骨架的生成与核算。
- 输出为结构化 JSON 或 Markdown 文本，可直接进入 SKILL.md 定义的后续步骤。
- 自检命令应输出 OK 且退出码为 0。
- v2 字段演示：input.json 另含有限域 parameters、cost_items/budget、steps 关键路径与 candidate_plans 两版本对比；实跑输出 groups=6、total_runs=12、recommended_version=v2（v1 参数 200 超出有限域 [80,120,160]）、关键路径时长 5。自造数据，仅演示接口。
