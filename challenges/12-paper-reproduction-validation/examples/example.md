# 示例：复现完整性检查

> 自造示例，非正式案例。论文、数据与数值均为虚构，仅演示流程。

## 输入

`input.json`：一篇虚构论文的字段抽取结果。故意留了典型毛病：学习率只有搜索范围、没写种子、没写框架版本、指标没给口径、正文与附录轮次冲突（200 vs 300）。

## 调用

```bash
python3 scripts/reproduction_check.py examples/input.json -o report.json --md checklist.md
```

## 输出要点

- 学习率 `"1e-4~1e-3"` 被标为非数值超参（仅有范围，按缺失处理），不是被当作已声明。
- 数据版本、预处理、代码版本、模型结构、种子、框架版本、指标口径等逐项进入缺口表并分级；指标口径与模型结构缺失为 blocking。
- epochs 冲突单独成条，两个数值都保留，处置写「以代码配置核对后裁决」，不静默选 200。
- verdict 为「材料层面不可复现（存在 blocking 缺口）」，completeness_score 附注「不等于复现成功概率」。
- checklist.md 末尾给出执行顺序，第一步即补 blocking，未补齐不启动重跑。
