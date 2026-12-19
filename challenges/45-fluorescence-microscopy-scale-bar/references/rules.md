# 荧光显微比例尺专属规则（scale-bar-rules-1.0）

## 换算基础
- 比例尺像素长 = 目标物理长度 / pixel_size_um。pixel_size_um 是样品平面上一个像素对应的微米数，来自显微镜软件元数据（如 .czi/.lif/.nd2 的 scaling）或载物台测微尺校准。物镜倍数（如 40×）单独不能推出像素尺寸：还差相机像元尺寸、中间倍率与 binning，凭倍数猜的比例尺误差可达数倍。
- 视野宽度 = 图像宽像素 × pixel_size_um。先算视野再选比例尺，避免选出比视野还长的尺。
- 像素长取整后实际代表长度 = round(像素长) × pixel_size_um；取整误差 = (实际-标签)/标签。误差 >2% 说明目标长度与像素尺寸不匹配（如像素尺寸很大时选 1 µm 尺），应换优选长度。

## 优选长度与占比
- 自动选长用 1-2-5 序列（…5、10、20、50、100 µm…），取不超过视野宽 20% 的最大值，读者心算最方便；3、7、15 这类长度除非有特殊理由不用。
- 比例尺占面板宽度 8%–40% 为宜：太短读数误差占比大，太长遮挡样品。脚本对越界给出警告，处置是换长度而不是硬画。
- 最终排版缩放后，比例尺必须随图等比缩放；把图放大 2 倍却保留原像素长的尺是最常见的投稿错误。用 display_bar_px 按最终显示宽重算可避免。

## 组图一致性
- 同组图各面板 pixel_size_um 相同（同倍率、同 binning、未缩放）时可只在 Merge 或首图放一根尺，但图注要写「比例尺适用于所有面板」；任一面板像素尺寸不同（如高倍局部图），该面板必须自带比例尺。
- 裁剪（crop）不改变像素尺寸，比例尺像素长不变；缩放（resize/插值）改变等效像素尺寸，必须按缩放因子修正并记录。两者混淆是比例尺错误的主因。
- 通道标注：每个单通道面板标通道/标记物（如 DAPI、anti-GFP），Merge 标 Merge；同名通道出现两次要确认是重复样本还是误标。颜色选择考虑色盲友好（避免只靠红绿区分关键信息），且全文同一标记物颜色一致。
- 亮度/对比度调整应全组一致并声明；本包不处理像素，但图注核查时提醒非线性调整（gamma）需声明。

## 常见坑
- 从已发表图或 PPT 里截取面板再加比例尺：截取过程缩放未知，像素尺寸失效，只能标注「比例尺据原图」或不加。
- 比例尺画在图外边距却随图注缩放；比例尺应画在面板内并与面板锁定缩放。
- 单位混写 µm 与 um、nm 与 µm 差 1000 倍；标签数值与单位一起复核。
- z 轴投影（MIP）面板与单层面板混排不声明投影方式。

## 证据要求
每个面板的像素尺寸、来源（元数据文件名/校准记录）、裁剪缩放历史定位到输入字段；result.json 的 evidence 覆盖逐面板换算式（目标长度、像素长、取整误差），使任何人可复算。

## 交付完整性异常处置表（平台测试）

评分只看 /app/output 实际落盘文件；下表任一情形都必须当场处置并继续产出，禁止只汇报失败就结束。强制顺序（定位输入→result.json 骨架→运行脚本→逐项验证→补产→补全 result.json→ls 自检）见 SKILL.md 文首第一步。题面必交：figure.svg、figure.pdf、figure.png（300 dpi）、figure_info.json、result.json。

| 异常 | 处置 |
|---|---|
| 不知道输入目录在哪 | `ls -R /input` + 读 `/input/case.json`，找同时含 figure.json 与 TIFF 的目录记为 `<INDIR>`；脚本在该目录内找 figure.json、TIFF 与同名元数据 JSON，不假设目录名，不要想当然传 /input |
| 脚本路径找不到 | 脚本确切路径 `/skills/weekly-skill/scripts/make_figure.py`；先 `ls /skills/weekly-skill/scripts/` 核对实际文件名，禁止凭相对路径 `scripts/...` 猜当前目录 |
| 脚本报路径类错误 | 重新定位 `<INDIR>`（确认 figure.json 与 TIFF 就在该目录内），修正参数后重试一次完整命令：`python3 /skills/weekly-skill/scripts/make_figure.py "<INDIR>" /app/output` |
| 脚本重试仍失败/解析报错 | 手工降级：读 figure.json 与元数据 JSON，逐面板核对样品/通道/像素尺寸/位深/显示范围，真实生成 figure.svg（布局+可编辑标签+按像素尺寸换算的比例尺，不伪造显微图）与 figure_info.json，再导出 figure.png/figure.pdf、写 result.json；失败与降级如实记入 log/uncertainties |
| 依赖缺失（Pillow 不可用）/ TIFF 不可读 | 脚本降级只出布局 SVG、figure_info.json、result.json；须补齐 figure.png/figure.pdf 的真实布局导出（Pillow 重绘、rsvg-convert、cairosvg 依次尝试），并声明显微图未渲染、status=partial。禁止造空/假图片，禁止拿旧图冒充 |
| figure.svg 缺失/为空 | 按 figure.json 与元数据手工生成布局 SVG：面板框、样品/通道可编辑文本、比例尺按目标长度/pixel_size_um 换算；读不到的图只画声明过的占位框。不得只写说明不产文件 |
| figure_info.json 缺失/为空 | 手工写逐面板记录（sample/channel/file/page/image_size_px/pixel_size_um/bit_depth/display_range/scale_bar_um/scale_bar_display_px）+ columns + display_ranges_by_channel，与图面一致，读不到的填 null 并说明 |
| figure.png / figure.pdf 缺失 | 依次试 Pillow 按布局重绘（300 dpi）、rsvg-convert、cairosvg；全失败才允许缺失并记录每次报错、status=partial |
| 物理像素尺寸缺失 | 该面板省略比例尺并声明，禁止用放大倍数猜；其余面板照常交付，status=partial |
| result.json 缺失/字段不全/case_id 为 null 但 case.json 有值 | 按 SKILL.md 第 5 步字段手工补全，case_id 以 /input/case.json 为准原样回填，artifacts 与实际文件一致 |
| figure.json 与 TIFF 都缺失 | 才允许 status=blocked，且 result.json 骨架仍必须落盘到 /app/output 并写明缺什么 |
| 结束前自检 | `ls -la /app/output` 清单写入 result.json evidence/uncertainties，artifacts 与实际文件一致；缺必交文件回补产步骤 |
