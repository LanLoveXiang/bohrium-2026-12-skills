# 提交说明：XRD 图稿自查与修复

## 好任务

输入是 XRD 两列数据（或 CSV）加图上峰标注抄录，可附期望扫描范围；输出是数据完整性台账、逐标注核对结论与原始数据点重绘的 SVG。任务边界明确：只核标注位置与数据峰位是否吻合，不做物相鉴定、不编晶面指数；只有图片无数据时降级声明。

## 好作品

脚本 xrd_check.py 确定性检查：2θ 递增/重复、范围、步长中位数与异常步逐个定位、负强度按处理阶段判读、局部极大峰检测（不平滑不拟合，局限声明）、标注偏差与成因分类（系统偏移 vs 单个手误）。重绘 SVG 未匹配标注红色虚线可见标示，数据点与输入逐点一致。

## 好效果

投稿前揪出步长拼接、丢点、标注错位这类审稿人一眼能看出的硬伤，并区分修复方式（校横轴还是挪标注）。使用者拿到逐标注结论与可编辑重绘图，强峰漏标只报峰位不编指数，科学判断留给查标准卡片的人。

本轮修复记录（交付完整性）：上轮平台反馈为 "The grader did not find a complete, genuinely-derived solution"，即平台 Agent 未产出完整交付物（终分 0）。本轮未改脚本逻辑与判断规则，只把交付流程写死在 SKILL.md 正文第一步：脚本确切路径 `/skills/weekly-skill/scripts/fix_figure.py` 与完整调用命令、先 `ls -R /input` 并读 `/input/case.json` 定位图稿包目录（不假设文件名）、输出固定 `/app/output`、先落盘 result.json 骨架再运行脚本、逐项验证 figure.svg/figure.png/issues.json/result.json 存在且非空、缺失必须当场补产（含 PNG 三路导出与手工降级修复，禁止只写说明不产文件）、补全 result.json 全部字段、结束前 `ls -la /app/output` 自检清单写入 evidence/uncertainties；references/rules.md 新增交付完整性异常处置表。此为流程修复说明，不声称任何新分数，实际效果待平台复测。
