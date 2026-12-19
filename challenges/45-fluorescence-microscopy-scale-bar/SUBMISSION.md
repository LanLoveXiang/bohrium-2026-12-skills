# 提交说明：荧光显微组图与比例尺

## 好任务
任务被收紧为可核查的标定问题：给定逐面板像素尺寸与通道信息，算比例尺像素长、选优选长度、查像素尺寸一致性与通道标注，产出布局框 SVG。明确拒绝凭放大倍数猜比例尺、拒绝伪造显微图像。

## 好作品
脚本 scale_bar.py 输出逐面板换算表（视野宽、比例尺 µm/像素长、取整误差、显示尺寸下像素长）与布局 SVG（面板框、通道名、比例尺线与标签，并声明非图像数据）。规则覆盖 1-2-5 优选、8%–40% 占比、裁剪与缩放的区别、一图一尺原则。

## 好效果
比例尺从「目测画一根」变成可复算的数值：任何人用像素尺寸一除即可验证；不同倍率面板共用一根尺这类隐蔽错误会被警告直接指出。排版缩放时按 display_bar_px 重画，避免图放大尺没跟上的经典翻车。

本轮迭代记录（交付完整性）：首交终分 0，平台 Agent 未产出完整交付物。复盘根因：官方运行时脚本 make_figure.py 在 SKILL.md 中只以相对路径一笔带过，输出契约写的是本地模式的 layout.svg/scale_bars.json，与题面必交文件（figure.svg、figure.pdf、figure.png、figure_info.json、result.json）不一致，Agent 无从知道确切脚本路径、输入定位与必交清单。本轮未改脚本逻辑与判断规则，只把交付流程写死在 SKILL.md 正文第一步：先 `ls -R /input` 并读 `/input/case.json` 定位同时含 figure.json 与 TIFF 的输入目录（不假设目录名）、先落盘 result.json 骨架到 /app/output、确切命令 `python3 /skills/weekly-skill/scripts/make_figure.py "<INDIR>" /app/output`、逐项验证五个必交文件存在且非空、缺失当场补产（含 Pillow 缺失/TIFF 不可读时 figure.png/figure.pdf 的真实布局导出与手工降级，禁止只写说明不产文件、禁止假文件/旧图冒充）、补全 result.json 全部字段、结束前 `ls -la /app/output` 自检；输出契约与题面必交文件逐一对齐，references/rules.md 新增交付完整性异常处置表。此为流程修复说明，不声称任何新分数，实际效果待平台复测。
