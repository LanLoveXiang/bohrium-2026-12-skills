# 提交说明：曲线图片的数据恢复与可编辑重绘

## 好任务
任务被定义为带不确定度的估读：输入是标定点与数字化像素点，输出是逐点带传播误差的恢复值与重绘图，并强制声明非原始数据。轴类型判定、外推标记、像素不确定度依据都是任务的一部分，而不是事后补丁。

## 好作品
脚本 curve_recovery.py 实现线性/对数两点标定与误差传播，输出 recovered.csv（值、误差、像素坐标、标记）、recovery.json 与带误差刻度的 redraw.svg。规则讲清对数轴误读、标定跨度与斜率精度、有效数字与误差匹配。

## 好效果
恢复结果可复算、可审计：任何人用标定式能重算每个点，用中位相对误差判断够不够支撑二次分析。避免把估读值包装成原始数据、对数轴按线性读出数倍误差这两类最危险的误用。

本轮修复记录（交付完整性）：首交平台终分 0，平台 Agent 未产出完整交付物。复盘根因：官方运行时脚本 digitize.py 此前只在 SKILL.md 中以相对路径一笔带过，输出契约段写的是本地自查模式的文件名，与题面必交的 data.csv / figure.svg / result.json 不一致，Agent 无从按确切命令落盘交付。本轮未改脚本逻辑与标定口径，只把交付流程写死在 SKILL.md 正文第一步：脚本确切路径 `/skills/weekly-skill/scripts/digitize.py` 与完整调用命令（参数顺序图片、meta.json、输出目录）、先 `ls -R /input` 并读 `/input/case.json` 定位图片与 meta.json 的实际路径（不假设文件名，并区分 case.json 与 meta.json）、输出固定 `/app/output`、先落盘 result.json 骨架再运行脚本、逐项验证 data.csv/figure.svg/result.json 存在且非空（含 data.csv 表头与数据行、SVG 文本与无内嵌位图检查）、缺失必须查因重试或按 meta.json 与原图实际读取降级手工补产真实文件（禁止只写说明不产文件、禁止假文件/旧图冒充/空文件占位、禁止编造数据）、补全 result.json 全部字段、结束前 `ls -la /app/output` 自检清单写入 evidence/uncertainties；输出契约段文件名已与题面必交逐一对齐，references/rules.md 新增交付完整性异常处置表。此为流程修复说明，不声称任何新分数，实际效果待平台复测。
