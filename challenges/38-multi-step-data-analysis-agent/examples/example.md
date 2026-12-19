# 示例(多步骤数据分析 Agent)

> 自造示例,非正式案例。数据为虚构,仅演示输入→调用→输出要点。

## 输入
见 `input.json`。中文表头经别名对齐;NA 标记缺失(A 组 n=4);999 标记异常保留并给敏感性对照;报告数字全部回填核对。运行:python3 scripts/pipeline.py --input-json examples/input.json --outdir out/

## 调用
```bash
python3 scripts/pipeline.py --self-test
python3 scripts/pipeline.py --input examples/input.json
```

## 输出要点
- 脚本输出 JSON 含规则版本字段,便于复核口径。
- 关键判定逐项给出,不抽样;异常与无法判定项显式列出,不静默处理。
- 正式任务时按 SKILL.md 输出契约组装 result.json,evidence 逐条定位到输入。
