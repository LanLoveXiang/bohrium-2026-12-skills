# 实验方案可行性评估 示例

> 自造示例，非正式案例：以下输入与数据均为演示而虚构，不代表真实论文、实验或课题组。

## 输入
见 examples/input.json，核心内容如下：
```json
{
  "plan": "改性催化剂制备与活性测试",
  "scores": {
    "equipment": 4,
    "reagents": 2,
    "time": 3,
    "personnel": 4,
    "budget": 3,
    "risk": 3
  },
  "evidence": {
    "reagents": "改性剂需订购，货期未确认"
  },
  "deadline_weeks": 8,
  "estimated_weeks": 7
}
```

## 调用
```bash
python3 scripts/feasibility_score.py examples/input.json
python3 scripts/feasibility_score.py --self-test
```

## 输出要点
输入六维分数与周期信息，运行feasibility_score.py得到加权分、瓶颈维（试剂）与结论档位，演示瓶颈优先规则如何压过平均分。
- 输出为结构化 JSON 或 Markdown 文本，可直接进入 SKILL.md 定义的后续步骤。
- 自检命令应输出 OK 且退出码为 0。
- v2 字段演示：input.json 另含七类 checks、资源四状态、有限域 parameters、cost_items/budget、steps 关键路径与 plans 两版本对比；实跑输出 verdict=改造后可做、recommended_version=v2（v1 成本超预算）、成本合计 70（预算 100）。自造数据，仅演示接口。
