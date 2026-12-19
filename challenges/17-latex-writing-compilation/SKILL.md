---
name: latex-writing-compilation
description: 撰写、修改或排查 LaTeX 论文源文件时使用：静态检查环境配平、label/ref、cite 与 bib 条目、特殊字符，定位编译错误根源并修复。
---

# LaTeX 写作与编译

LaTeX 排错靠定位不靠猜：先静态扫描结构问题（环境、引用、特殊字符），再结合编译日志逐条修复，每次只改一处并复检。

## 1. 触发 / 不触发边界

**触发（使用本 Skill）：**
- 用户提供.tex（及.bib）要求排查编译错误、未定义引用、引用缺失
- 从零或改写 LaTeX 论文源文件，要求结构正确可编译
- 投稿前检查交叉引用与参考文献完整性

**不触发（不要使用本 Skill）：**
- 只需写论文内容本身、不涉及 LaTeX 源码——走学术写作流程
- PDF 视觉排版微调且源码无误——属版式调整，仍可用本 Skill 检查但不承诺视觉效果
- Word 文档处理——非 LaTeX 任务

## 2. 输入盘点

动手前先逐项盘点并记录在案，缺失项写入 uncertainties，不得假设不存在的材料存在：
- 主.tex 文件与全部 \input/\include 子文件清单——只给主文件时声明子文件未核
- .bib 文件——缺失则 cite 只能列出无法核验，写入 uncertainties
- 编译日志.log（如有）——定位第一处错误，级联错误不逐条修
- 目标期刊模板/文档类要求——不明时不擅自更换 documentclass

## 3. 执行步骤

1. 盘点文件：主文件、子文件、bib、图片引用，记录缺失（产出：文件清单）
2. 运行 `scripts/latex_static_check.py --tex main.tex --bib refs.bib`，得到 errors/warnings 分级清单（产出：静态检查 JSON）
3. 有.log 时对照：以日志第一处错误为准，静态检查结果辅助定位根源（产出：错误根源判定）
4. 逐条修复：环境配平→未定义 ref→缺失 bib 条目→特殊字符转义，每类修完复跑脚本（产出：修复后源码+复检 JSON）
5. 新增内容时遵守引用纪律：先加 label 再写 ref，先加 bib 条目再 cite，键名唯一且可读（产出：增补源码）
6. 过质量门，写 result.json，列明仍存在的 warnings 及保留理由（产出：终稿源码+result.json）

## 4. 判断规则要点

完整规则见 `references/rules.md`，执行时必须打开对照。核心摘要：
- errors 必须清零；warnings 逐条处置或声明保留理由，不静默忽略
- 未定义 ref 的处置：补 label、改 ref 键名、或删引用句——三选一并记录，不留?? 进终稿
- 缺失 bib 条目：向作者索取或标待补，绝不编造作者/年份/标题凑条目
- 特殊字符在正文转义（\% \& \_ \#），URL 用 \url{}，数学模式内不转义下标
- 不用 $$...$$ 写行内展示公式，用 equation/\[ \]；图表 label 放在 caption 之后

## 5. 质量门（提交前逐项核对，不通过必须修复或显式声明）

- 脚本复检 errors 为空，warnings 逐条有处置记录
- 全部 \ref/\cite 键在 label/bib 中存在且无重复定义
- 环境 begin/end 配平、花括号净深度为零
- 未引用 label 与未引用 bib 条目已确认是保留还是删除
- 修改未改变正文事实内容（数值、结论句）——diff 核对

## 6. 异常与不确定性

- 无.bib：cite 核验降级为键清单，status 视任务目标定 partial 并说明
- 宏包/模板缺失导致无法判断：标注所需模板，不臆造宏定义冒充模板功能
- 子文件缺失：检查范围声明为已提供文件，未核部分写入 uncertainties
- 编译器不可用：交付静态检查通过的源码，声明未经实际编译验证

## 7. 输出契约

产出文件：
- main.tex（及修改的子文件）
- latex_check_report.json（静态检查结果）
- result.json

`result.json` 字段：`case_id`（原样回填，缺失填 null 并在 uncertainties 说明）、`result`（errors_fixed、warnings_remaining、undefined_refs、missing_bib_entries）、`evidence`（每条关键结论至少一条定位：claim/source/locator/quote_or_value）、`status`（completed/partial/blocked）、`uncertainties`（逐条列出，无则空数组）、`artifacts`（产出文件相对路径）、`log`（关键步骤与脚本调用记录，含规则版本）。原始输入不覆盖；中间产物与最终产物分开命名。

## 8. 禁止事项

- 不编造参考文献条目填充缺失 cite
- 不删除正文内容来消除报错（删引用句须记录并说明）
- 不擅自更换 documentclass 或删除作者宏包
- 不把静态检查通过说成编译通过——未经编译须声明
