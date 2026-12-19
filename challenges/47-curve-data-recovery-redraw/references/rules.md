# 曲线数据恢复专属规则（curve-recovery-rules-1.0）

## 两点标定原理
- 每轴取两个刻度点（像素 p1、p2 对应数值 v1、v2）。线性轴：v = v1 + (v2-v1)/(p2-p1) × (p-p1)。斜率 (v2-v1)/(p2-p1) 即每像素代表的数据量，直接决定读数误差。
- 对数轴（log10）：在 log 空间内插，log10(v) = log10(v1) + (log10(v2)-log10(v1))/(p2-p1) × (p-p1)，再取 10 的幂。把对数轴当线性读，中间段误差可达数倍，是恢复工作第一大坑；判断方法是看刻度间距：等比刻度（1、10、100）等距即对数轴。
- 标定点选相距最远的两个清晰刻度：斜率相对误差约等于像素误差除以标定跨度，跨度 400 px、误差 1.5 px 时斜率误差约 0.4%；跨度只有 50 px 时放大到 3%。

## 读数误差传播
- 像素不确定度 σpx 由线宽与取点精度合成：线条中心定位约 ±线宽/2，手工取点再加约 0.5–1 px，典型取 1–2 px，必须声明取值依据，不许写 0。
- 线性轴：σv = |斜率| × σpx，全程恒定。
- 对数轴：相对误差 σv/v = ln(10) × |log 斜率| × σpx，全程恒定百分比；绝对误差随数值增大而增大，CSV 中逐点给出。例：3 个数量级跨 400 px、σpx=1.5，相对误差约 2.6%。
- 误差只覆盖读数环节，不含原图绘制误差、图片压缩与畸变；报告中要分开声明，不能把传播误差当总误差。

## 取点与标记
- 沿曲线中心取点，峰/拐点加密、平直段稀疏；取点顺序沿曲线推进，恢复后 x 应单调（函数型曲线），非单调提示取点跳到了另一条曲线或回描。
- 超出标定像素范围的点是外推：斜率误差与轴畸变被放大，必须逐点标记；能补标定刻度覆盖全程时优先补标定。
- 多曲线交叠、与网格线/误差棒重合的段落读数不可靠，标记并在分析时降权或剔除且声明。
- 有效数字与误差匹配：相对误差 2.6% 的恢复值报 3 位有效数字已足够，报 6 位是虚假精度。

## 重绘与验证
- 重绘图保留原轴标签、单位与轴类型，标题或脚注声明「由图片数字化恢复的估读值」；误差刻度画在点上，让读者看到不确定度。
- 验证：重绘曲线与原图按标定点对齐叠合，检查峰位、终点、平台值是否吻合；系统性偏移说明标定点选错，回查标定而不是挪数据点。
- 恢复数据用于二次分析时，结论须做敏感性说明：关键结论在 ±读数误差内是否仍成立。

## 证据要求
标定点像素与刻度值、轴类型判定依据、σpx 依据、原图来源全部记录在 result.json evidence（本地自查模式另记入其汇总文件）；平台必交 data.csv 的每个恢复值可由标定式复算，本地模式逐点表保留像素坐标。

## 交付完整性异常处置表（平台测试）

评分只看 /app/output 实际落盘文件；下表任一情形都必须当场处置并继续产出，禁止只汇报失败就结束，禁止只写说明不产文件。强制顺序（定位输入→result.json 骨架→运行脚本→逐项验证→补产→补全 result.json→ls 自检）见 SKILL.md 文首第一步。平台必交：data.csv（表头 series,x,y）、figure.svg、result.json。

| 异常 | 处置 |
|---|---|
| 不知道图片/meta.json 在哪、叫什么 | `ls -R /input` + 读 `/input/case.json`，按扩展名（.png/.jpg/.jpeg）找图片，按 JSON 键名（含 x_axis/y_axis/series/plot_area/calibration 等坐标说明）找 meta.json；不假设文件名。case.json 是平台案例文件，不等于 meta.json；坐标说明内嵌在 case.json 时另存为 JSON 再传脚本并记录 |
| 多张图片/多个 JSON 候选 | 读 case.json 字段与各文件内容判定图与坐标说明的配对，判定依据记入 result.json log |
| 脚本路径找不到 | 脚本确切路径 `/skills/weekly-skill/scripts/digitize.py`；先 `ls /skills/weekly-skill/scripts/` 核对实际文件名，禁止凭相对路径 `scripts/...` 猜当前目录 |
| 脚本报路径/参数错误 | 重新定位图片与 meta.json 路径、核对参数顺序 `<图片> <meta.json> /app/output`，修正后重试一次完整命令 |
| 脚本重试仍失败/解析报错 | 先查 meta.json 键名与系列颜色/轴范围是否选对文件；能靠选对文件解决的换文件重试一次；仍失败手工降级：按 meta.json 刻度与坐标框逐系列实际读取原图代表点并标定换算，真实生成 data.csv + figure.svg + result.json；失败与降级如实记入 log/uncertainties |
| 依赖缺失（Pillow 不可用，只出坐标骨架） | 确认 `python3 -c "import PIL"` 报错；有 matplotlib/cv2 等可读图库时用其做同样的颜色提取与标定；都没有则手工估读补产真实 data.csv/figure.svg 并声明估读性质；禁止编造数值 |
| data.csv 缺失/为空/只有表头 | 读 result.json uncertainties 查因（坐标框无法确定/颜色无匹配/轴范围缺失），修正后重试或降级手工提取补产真实数据行；确实无法恢复才允许只有表头，status=partial 且原因原文记录，figure.svg 骨架与 result.json 仍须落盘 |
| figure.svg 缺失/为空/无文本/含内嵌位图 | 依据 meta.json 轴范围/刻度/轴名/系列与已恢复数据手工重绘真实 SVG（`<text` 文本 + polyline/rect 矢量图元）；严禁把原 PNG/JPG 嵌入 SVG 冒充矢量，禁止拿输入旧图改名冒充 |
| result.json 缺失/字段不全/case_id 为 null 但 case.json 有值 | 按 SKILL.md 第 5 步字段手工补全，case_id 以 /input/case.json 为准原样回填 |
| 图片或 meta.json 缺失/不可解析 | status=blocked/partial 并写明缺什么、已完成什么；能产出的部分照常产出（有 meta 无图出坐标骨架 SVG + 表头 data.csv；有图无 meta 按可见刻度手工标定并声明），result.json 仍必须落盘；禁止假文件/空文件占位 |
| 结束前自检 | `ls -la /app/output` 清单写入 result.json evidence/uncertainties，artifacts 与实际文件一致；缺必交文件（data.csv、figure.svg、result.json）回补产步骤 |
