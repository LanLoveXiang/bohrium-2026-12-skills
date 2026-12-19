# 提交说明：生物实验样本计数与误差线

## 好任务
把「画个柱状图加误差线」收紧为统计口径问题：输入必须是逐重复原始值并声明重复性质与用途，误差线类型按描述/推断规则选择，个体点与 n 必须上图。明确不从误差线重叠推显著性、不静默删离群值。

## 好作品
脚本 counting_stats.py 一次算齐 n、mean、样本 SD、SEM、t 分布 95%CI、中位数与 IQR，自动按 purpose 选 SD 或 CI 并给出理由，SVG 柱状图叠加全部个体点、逐组标 n、脚注写误差线类型。规则文件讲清 SD/SEM/CI 区别、小样本 t 值、伪重复与计数偏态。

## 好效果
读者能从图上同时看到均值、变异与真实分布，审稿人可由 stats.json 原始值复算每个数。SEM 冒充 SD、n=15 伪重复、截断纵轴这三类最常见误报在流程里被直接拦截。

本轮迭代记录（交付完整性）：首交终分 0，平台 Agent 未产出完整交付物。复盘根因：官方运行时脚本 make_plot.py 在 SKILL.md 中只以相对路径一笔带过，输出契约写的是本地模式的 counts.svg/stats.json，与题面必交文件（figure.svg、figure.png、caption.txt、result.json）不一致，Agent 无从知道确切脚本路径、输入定位与必交清单。本轮未改脚本逻辑与统计口径，只把交付流程写死在 SKILL.md 正文第一步：先 `ls -R /input` 并读 `/input/case.json` 按表头/键名定位 raw.csv 与 design.json 的实际路径（不假设文件名，并区分 case.json 与 design.json）、先落盘 result.json 骨架到 /app/output、确切命令 `python3 /skills/weekly-skill/scripts/make_plot.py "<RAW>" "<DESIGN>" /app/output`（参数顺序写死）、逐项验证四个必交文件存在且非空、缺失当场补产（含 matplotlib 缺失时 figure.png 的多路真实导出与手工重算降级，禁止只写说明不产文件、禁止假文件/旧图冒充）、补全 result.json 全部字段并核对图/caption.txt/result.json 三处 n 与口径一致、结束前 `ls -la /app/output` 自检；输出契约与题面必交文件逐一对齐，references/rules.md 新增交付完整性异常处置表。此为流程修复说明，不声称任何新分数，实际效果待平台复测。
