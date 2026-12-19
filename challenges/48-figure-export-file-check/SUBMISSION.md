# 提交说明：规范导出与文件检查

## 好任务
把「图导出来了」变成投稿前可核查的清单任务：逐图声明类型、尺寸、DPI、颜色模式与字体状态，按目标媒介逐项判定 pass/warn/fail。规范来源（期刊原文或通用默认值）必须声明，不许用默认值冒充期刊要求。

## 好作品
脚本 figure_export_check.py 输出 report.json 与 report.md：命名、栏宽、格式/DPI（含像素尺寸换算）、颜色模式、字体嵌入、最小字号逐项给实测值与门槛；--svg 模式解析真实 SVG 的尺寸、文本元素与内嵌位图。规则覆盖改 DPI 元数据冒充高清、缩图殃及字号、SVG 不嵌字体等隐蔽坑。

## 好效果
退修风险在投稿前暴露：哪张图 fail、差多少、怎么改一目了然；修复后重跑即可验证清零。交付清单与正文引用对应，避免缺图、错版、字体替换这类低级但致命的问题。

本轮修复记录（交付完整性）：首交平台终分 0，平台 Agent 未产出完整交付物。复盘根因：官方运行时脚本 export_artwork.py 此前只在 SKILL.md 中以相对路径一笔带过，输出契约段写的是本地清单检查模式的文件名，与题面必交的 file_name 图文件 / preflight.json / result.json 不一致，Agent 无从按确切命令落盘交付。本轮未改脚本逻辑与预检口径，只把交付流程写死在 SKILL.md 正文第一步：脚本确切路径 `/skills/weekly-skill/scripts/export_artwork.py` 与完整调用命令（参数顺序要求.json、作图脚本.py、输出目录）、先 `ls -R /input` 并读 `/input/case.json` 定位要求.json 与含 make_figure() 的作图脚本实际路径（不假设文件名，并区分 case.json 与要求.json）、从要求.json 读出 file_name 作为必交图文件名并验证 `/app/output/<file_name>` 存在、输出固定 `/app/output`、先落盘 result.json 骨架再运行脚本、逐项验证图文件/preflight.json/result.json 存在且非空、缺失必须查因重试或手工按要求真实导出并实测补产（禁止只写说明不产文件、禁止假文件/旧图冒充/空文件占位、禁止编造 preflight 实测值）、补全 result.json 全部字段、结束前 `ls -la /app/output` 自检清单写入 evidence/uncertainties；输出契约段文件名已与题面必交逐一对齐，references/rules.md 新增交付完整性异常处置表。此为流程修复说明，不声称任何新分数，实际效果待平台复测。
