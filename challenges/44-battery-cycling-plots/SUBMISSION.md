# 提交说明：电池充放电与循环性能作图

## 好任务
把「帮我画循环图」变成可核查的任务：输入是逐循环原始容量与可选曲线点，任务要求重算 CE 与保持率、声明参考循环与 CE 约定、标记而非删除异常循环，产出可编辑 SVG 与指标表。边界清楚：不做机理推断、不凭图片估读冒充原始数据。

## 好作品
确定性脚本 battery_plot.py 一次产出 metrics.json/csv 与双联 SVG：左图容量-电压（实线充电、虚线放电），右图保持率与 CE（异常点黑圈加说明）。规则文件给出首效常态、CE>100% 先查配对、跳变分段等专属判读，图注要素（参考圈、约定、异常处置）齐全。

## 好效果
审稿人或合作者能用 metrics.csv 手算复现每个百分比，能一眼看到哪几圈异常及处置理由；换参考循环或 CE 约定时改一个字段重跑即可，不靠手工改图。避免了最常见的三类翻车：保持率参考圈不明、CE 方向反了、异常点被悄悄删掉。

本轮修复记录（交付完整性）：上轮平台反馈为 "The grader did not find a complete, genuinely-derived solution"，即平台 Agent 未产出完整交付物（终分 0）。本轮未改脚本逻辑与指标口径，只把交付流程写死在 SKILL.md 正文第一步：脚本确切路径 `/skills/weekly-skill/scripts/plot_cycles.py` 与完整调用命令（参数顺序 CSV、配置 JSON、输出目录）、先 `ls -R /input` 并读 `/input/case.json` 定位 CSV 与作图配置 JSON 的实际路径（不假设文件名，并区分 case.json 与作图配置）、输出固定 `/app/output`、先落盘 result.json 骨架再运行脚本、逐项验证 figure.svg/result.json/metrics.csv 存在且非空、缺失必须按 CSV 与配置手工重绘/重算补产（禁止只写说明不产文件、禁止补造缺失数据）、补全 result.json 全部字段、结束前 `ls -la /app/output` 自检清单写入 evidence/uncertainties；references/rules.md 新增交付完整性异常处置表。此为流程修复说明，不声称任何新分数，实际效果待平台复测。
