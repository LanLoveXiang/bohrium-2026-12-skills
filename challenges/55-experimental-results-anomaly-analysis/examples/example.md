# 实验结果解释与异常分析 示例

> 自造示例，非正式案例：以下输入与数据均为演示而虚构，不代表真实论文、实验或课题组。

## 输入
见 examples/input.json，核心内容如下：
```json
{
  "unit": "转化率%",
  "values": [
    62,
    64,
    63,
    65,
    64,
    63,
    62,
    64,
    18,
    63
  ],
  "expected": 64,
  "notes": "第9个样本反应釜密封圈老化记录待核实"
}
```

## 调用
```bash
python3 scripts/anomaly_check.py examples/input.json
python3 scripts/anomaly_check.py --self-test
```

## 输出要点
输入十个转化率数值含一个明显低值，运行anomaly_check.py三法标记该点并做敏感性分析，演示标记、归因与默认保留的处置流程。
- 输出为结构化 JSON 或 Markdown 文本，可直接进入 SKILL.md 定义的后续步骤。
- 自检命令应输出 OK 且退出码为 0。
