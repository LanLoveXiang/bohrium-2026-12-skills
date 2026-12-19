# 图文件导出检查专属规则（figure-export-rules-1.0）

## 尺寸：先定栏宽再导出
- 常见栏宽：单栏约 85 mm（3.35 in）、双栏约 175 mm（6.9 in），各刊不同，以作者指南为准。按最终印刷尺寸导出：导出 170 mm 再被排版缩到 85 mm，8 pt 字变 4 pt、0.5 pt 线变 0.25 pt，这是字号线宽不达标的最常见原因。
- 高度一般不超过版心高（约 240 mm）；超高图会被整体缩小，同样殃及字号。
- 换算：像素 = mm / 25.4 × DPI。85 mm、300 dpi 的照片应为约 1004 px 宽；导出软件显示的像素数与此不符，说明尺寸或 DPI 有一处是假的。

## 格式与 DPI
- 线条图（曲线、示意图、流程图）：优先矢量 PDF/EPS/SVG，文字与线条分辨率无关；被迫用位图时 600 dpi 起，TIFF/PNG 优于 JPEG（JPEG 压缩会在细线与文字边缘产生伪影）。
- 照片/显微图：300 dpi 起（按最终尺寸算）；混合图（照片加标注文字）按 600 dpi 或矢量容器内嵌 300 dpi 位图加矢量文字。
- 改 DPI 元数据而不增加像素不算提高分辨率：1000 px 宽的图写成 600 dpi 只是把印刷尺寸改小，检查时以像素数除以印刷尺寸复核实际 DPI。
- SVG 检查要点：width/height 属性与 viewBox 是否一致、text 元素是否还是文本（可编辑）、是否内嵌位图（image 元素与 data URI）及其分辨率、外部引用图片是否会丢失。SVG 默认不嵌字体，交付 PDF/EPS 时再验字体嵌入。

## 字体
- 矢量图二选一：嵌入字体，或文字转曲（outline）。转曲后不可编辑，保留一份可编辑源文件。
- 最小字号按最终印刷尺寸计，通用下限 7 pt（轴标签、图例、比例尺标签都算）；面板字母（A/B/C）通常 10–12 pt 加粗。
- 字体族全文统一（常用 Arial/Helvetica），数学符号与希腊字母确认不是缺字方框；µ、±、× 等字符在目标字体下验证一遍。

## 颜色模式
- 印刷：CMYK，饱和的 RGB 蓝/绿转 CMYK 会变暗，转换后打样检查关键区分色；屏幕/预印本：sRGB。
- 灰度可辨性：关键曲线不能只靠颜色区分，叠加线型/标记；红绿配色对色盲不友好，优先蓝橙等组合。
- 黑色文字与线条用单色黑（K100）而非四色黑，避免套印模糊。

## 命名与清单
- 命名 FigN[_label].ext：无空格、无中文、无版本词（final、v2、new），与正文引用一一对应；补充图用 FigS1 形式并在清单中声明。
- 交付清单逐图记录：文件名、类型、尺寸 mm、DPI/像素、颜色模式、字体状态、检查结论。清单与文件一一对应，缺图多图当场暴露。

## 证据要求
每项检查给出实测值与门槛（如 200 dpi < 600 dpi），定位到输入字段或 SVG 解析结果；所用规范是期刊原文还是通用默认值必须声明，默认值结论不得表述为「符合某刊要求」。

## 交付完整性异常处置表（平台测试）

评分只看 /app/output 实际落盘文件；下表任一情形都必须当场处置并继续产出，禁止只汇报失败就结束，禁止只写说明不产文件。强制顺序（定位输入并读 file_name→result.json 骨架→运行脚本→逐项验证→补产→补全 result.json→ls 自检）见 SKILL.md 文首第一步。平台必交：按要求.json 的 file_name 命名的图文件（TIFF/PDF/EPS）、preflight.json、result.json。

| 异常 | 处置 |
|---|---|
| 不知道要求.json/作图脚本在哪、叫什么 | `ls -R /input` + 读 `/input/case.json`，按 JSON 键名（含 file_name/格式/尺寸/分辨率等导出要求）找要求.json，按 `grep -l "def make_figure"` 找作图脚本.py；不假设文件名。case.json 是平台案例文件，不等于要求.json；要求内嵌在 case.json 时另存为 JSON 再传脚本并记录 |
| 不知道必交图文件名 | 读要求.json 全文找 `file_name` 字段（可能嵌套），其值即目标图文件名，验证 `/app/output/<file_name>` 存在且非空；file_name 缺失时脚本默认 `figure.tiff`，按此验证并把缺失记入 uncertainties |
| 多个 JSON/.py 候选 | 读 case.json 字段与各文件键名/内容判定，判定依据记入 result.json log |
| 脚本路径找不到 | 脚本确切路径 `/skills/weekly-skill/scripts/export_artwork.py`；先 `ls /skills/weekly-skill/scripts/` 核对实际文件名，禁止凭相对路径 `scripts/...` 猜当前目录 |
| 脚本报路径/参数错误 | 重新定位要求.json 与作图脚本路径、核对参数顺序 `<要求.json> <作图脚本.py> /app/output`，修正后重试一次完整命令 |
| 作图脚本报错（无 make_figure/导入失败/绘图异常） | 先确认作图脚本选对；脚本自身问题做最小修复（补导入/改路径，不改科学内容与数据）后重试并记录；仍失败手工降级：导入 make_figure() 后按要求 file_name/格式/尺寸/dpi/透明度/压缩 `fig.savefig("/app/output/<file_name>", ...)` 真实导出，再实测写 preflight.json + result.json |
| 依赖缺失（matplotlib/PIL 不可用） | 确认 `python3 -c "import matplotlib"`、`python3 -c "import PIL"` 报错；能在现有库下导出的格式照常导出；确实无法生成图文件时 preflight.json 与 result.json 仍必须落盘（逐项 measured/pass 为 null、写明 export_error，status=blocked）；禁止伪造图文件、旧图改名冒充、空文件占位 |
| 图文件缺失/为空/文件名与 file_name 不一致 | 核对输入选对与否、参数顺序、file_name 读对与否，修正后重试一次；仍缺失按手工降级真实导出；改名只允许在内容确为按要求导出的真实图且仅文件名偏差时进行并记录 |
| preflight.json 缺失/字段不全 | 对真实生成文件实测后手工写：逐项 required/measured/pass，all_pass 汇总；无法实测项 measured/pass 填 null 并说明，禁止谎报通过或编造实测值 |
| preflight 有 pass=false | 按要求调整导出参数重跑修复并重新实测；修不了如实保留 false 并在 uncertainties 说明，禁止改报告数值冒充通过 |
| result.json 缺失/字段不全/case_id 为 null 但 case.json 有值 | 按 SKILL.md 第 5 步字段手工补全，case_id 以 /input/case.json 为准原样回填 |
| 要求.json 或作图脚本缺失/不可解析 | status=blocked/partial 并写明缺什么、已完成什么；能产出的部分照常产出，preflight.json 与 result.json 仍必须落盘；禁止假文件/空文件占位 |
| 结束前自检 | `ls -la /app/output` 清单写入 result.json evidence/uncertainties，artifacts 与实际文件一致；缺必交文件（file_name 图文件、preflight.json、result.json）回补产步骤 |
