# 实验参数优化建议 示例

> 自造示例，非正式案例：以下输入与数据均为演示而虚构，不代表真实论文、实验或课题组。

## 输入
见 examples/input.json，核心内容如下：
```json
{
  "goal": "max",
  "factors": [
    {
      "name": "温度",
      "unit": "摄氏度",
      "levels": [
        80,
        120,
        160
      ]
    },
    {
      "name": "改性剂用量",
      "unit": "wt%",
      "levels": [
        1,
        3,
        5
      ]
    },
    {
      "name": "反应时间",
      "unit": "h",
      "levels": [
        2,
        4,
        6
      ]
    }
  ],
  "runs": [
    {
      "levels": [
        80,
        1,
        2
      ],
      "y": 41
    },
    {
      "levels": [
        80,
        3,
        4
      ],
      "y": 52
    },
    {
      "levels": [
        80,
        5,
        6
      ],
      "y": 55
    },
    {
      "levels": [
        120,
        1,
        4
      ],
      "y": 58
    },
    {
      "levels": [
        120,
        3,
        6
      ],
      "y": 64
    },
    {
      "levels": [
        120,
        5,
        2
      ],
      "y": 60
    },
    {
      "levels": [
        160,
        1,
        6
      ],
      "y": 57
    },
    {
      "levels": [
        160,
        3,
        2
      ],
      "y": 59
    },
    {
      "levels": [
        160,
        5,
        4
      ],
      "y": 61
    }
  ]
}
```

## 调用
```bash
python3 scripts/param_optimizer.py examples/input.json
python3 scripts/param_optimizer.py --self-test
```

## 输出要点
输入三因素三水平与L9九次运行结果，运行param_optimizer.py做极差分析，得到因素排序与最优组合候选，并提示验证运行。
- 输出为结构化 JSON 或 Markdown 文本，可直接进入 SKILL.md 定义的后续步骤。
- 自检命令应输出 OK 且退出码为 0。

> 平台有界优化案例另按 SKILL.md 平台协议：三候选方案整理成 plan_spec.json 后跑 `python3 /skills/weekly-skill/scripts/plan_evaluator.py /app/work/plan_spec.json --out-dir /app/output` 做有限域/硬约束/成本/预订算术与 Pareto。本示例仅演示 param_optimizer 的极差分析，数据为虚构。
