# 通用输出契约模板（登录下载任务包后逐题复核）

平台约定（公开信息）：Skill 装到 `/skills/weekly-skill`，输入 `/input/case.json` 与 materials，
输出到 `/app/output`，预算约 64 次模型请求 / 900 秒。

## result.json 字段
```json
{
  "case_id": "来自 case.json，原样回填；缺失则填 null 并在 uncertainties 说明",
  "result": "本题核心产出的结构化摘要（按 SKILL.md 输出契约定义）",
  "evidence": [
    {"claim": "结论", "source": "输入文件名", "locator": "段落/行号/字段/页码", "quote_or_value": "原文摘录或原始值"}
  ],
  "status": "completed | partial | blocked",
  "uncertainties": ["无法核验/材料冲突/假设，逐条列出；无则空数组"],
  "artifacts": ["output 目录下产出文件相对路径"],
  "log": ["关键步骤与脚本调用记录，含规则版本"]
}
```

## 规则
- status=partial/blocked 时必须在 uncertainties 说明缺什么、已完成什么。
- evidence 中每条关键结论至少一条定位；无定位的结论不得写成事实。
- 产出文件用文本格式（.md/.json/.csv/.svg/.tex/.html）；二进制需求（如 PPTX/PDF）先产出可编辑文本源（HTML/大纲/脚本），并在 uncertainties 注明需平台契约确认。
- 原始输入不覆盖；中间产物与最终产物分开命名。
