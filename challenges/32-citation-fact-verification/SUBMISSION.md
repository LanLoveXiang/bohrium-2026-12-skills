# 引用与事实核验 — 提交说明

## 好任务
好任务:给一篇带完整参考文献表的文稿,要求逐条核主张-引用对应并指出强度超证据处。输入边界清楚、判定可复算,是审查类任务的典型形态。

## 好作品
好作品:逐条台账覆盖全部主张,每条有 verdict、问题类型、定位与处置;脚本报告与人工原文复核分开呈现,查不到的诚实标注。

## 好效果
好效果:作者能按台账逐条改稿;复核者用同一 input.json 重跑脚本得到一致结果;无一条问题引用被静默放过。

本包的增益机制:确定性脚本(scripts/citation_check.py,标准库实现,--self-test 自带断言)把可复算部分固定下来;判断规则(references/rules.md)把口径写成可执行条文;输出契约要求每条结论有证据定位与不确定性声明。对照无 Skill 的自由发挥,差异在于覆盖完整性、数字可复算与异常不静默。

## 迭代记录（2026-12-19，第二轮）

首轮终分 66（平台 3 固定案例实测，无逐项扣分反馈）。复盘发现首版与题面实质错位：只做「主张强度 vs 医学证据等级」一类核验，缺事实/方法/统计/论证链/学术规范五类审查、覆盖矩阵、typed findings 与严重度分级；且默认临床层级适用于一切材料，与案例「完整科学文本、逐案审查面、不预设缺陷」的形态不符。本轮改动：SKILL.md 开头加平台执行协议（ls -R /input 盘点、result.json 骨架先落盘、强制表 A–D 覆盖矩阵/findings 台账/引用支持判定/数值一致性、证据锚定与误报控制、写死脚本命令与时机、必交文件验证、对照 output_contract 自检）；执行步骤补齐六类审查与具体改写要求，明确不凑数、含糊记 pending；rules.md 补支持四级判定、严重度阈值表、数值容差（四舍五入/百分比/p 值跨阈/n 一致性）、方法/论证/规范判定边界、异常处置表、停止规则与复核入口；脚本升 citation-rules-2.0：新增非层级来源类型（primary_source/dataset/standard/not_applicable 不误报 unknown）与 findings 台账完整性校验（类别/类型/严重度/定位/原文/依据/改写，输出 categories_missing）。本轮验证：scripts/citation_check.py --self-test 通过（含新增非层级与台账校验断言），examples/input.json 实跑输出含 findings_validation。改进后分数待平台复测，不预估。

## 迭代记录（2026-12-19，第三轮）

第二轮终分 69（目标 ≥75）。复盘剩余缺口：脚本只核引用存在性/强度层级/findings 字段，支持判定、数值一致性、覆盖矩阵、无法核实登记全靠人工自述、无机读校验，Agent 很容易只填 claims/references 就交差；示例只有 2 条主张、无 findings，演示不了完整结构；元数据一致性（作者姓氏/同题名重复/同作者同年歧义/撤稿预印本状态）、过度引用、二手引用、数字/日期/专名专项扫查均无可执行细则。本轮改动：脚本升 citation-rules-3.0——claims 新增 locator/support_verdict/exceeded_dimensions/verification_level/source_quote 并校验判定自洽（full 不得有超出维度、partial 须点名维度、未读原文不得判 full/partial/none、仅摘要数值主张上限 partial），references 新增 publication_status（撤稿/更正/预印本逐条标记），新增同题名重复、同作者同年歧义、正文作者姓氏不符、引用堆叠（≥6）、二手引用、单源支撑 ≥4 条强主张的集中度检查，新增 numeric_checks（跨摘要/正文/表/图数值一致性+百分比复算）、coverage（六类齐全+条数与台账一致+pending/not_checked 须有理由）、unverifiable（缺什么+已尝试路径+与 unjudgeable 主张对应）三项机读校验，findings 校验补类型-严重度自洽与 pending/insufficient 须带 missing_info；修正 descriptive 主张证据门槛（动物/体外可支撑描述性主张，须限定外推）。SKILL.md 协议同步：citation_input.json 六块必填、任一校验 blocked 须清零重跑、主张清点口径与三遍扫查法（数字/日期/专名/引用标记）、定位串统一格式、表 E 无法核实登记、预算纪律。rules.md 新增第 7–12 节：元数据清单、支持判定八维度表、数字/日期/专名核对、过度/二手引用、无法核实登记与覆盖矩阵纪律、误报控制清单。示例扩为 4 主张/6 findings/覆盖/数值/登记齐全并标注预期输出。本轮验证：--self-test 通过（新增支持自洽、元数据、数值复算、覆盖、登记断言），examples/input.json 实跑 pass1/review2/fail1、四项校验全 pass。改进后分数待平台复测，不预估。

## 迭代记录（2026-12-19，第四轮：精简与判定完整性机检）

历轮终分 66→69→71（最佳 71，已用 3/5）。本轮做减法：SKILL.md 13428→10197 字节（-24%），合并平台执行协议/执行步骤/质量门三处重复表述为单一七步协议，保留强制表 A–E、证据锚定、result.json 先落盘、三遍扫查、六类审查细则、误报控制、必交验证与 output_contract 自检，不新增流程。脚本升 citation-rules-3.1 补完整性机检：带引用主张缺 support_verdict/verification_level 拦截（防只查存在性交差）、无引用判支持拦截、claim_id 缺失/重复与主张原文缺失拦截、DOI 前缀归一后查重、numeric_checks 重复 id/分母非正/分子为负拦截、coverage finding_count 缺失与状态-台账不一致警告、quote 过长警告；summary 新增 support_verdict_missing、verification_levels 与 findings 类别/严重度计数镜像，result 计数直接引用防手数不一致。措辞类保持 warning 防误报。验证：`--self-test` 通过（含新增断言）；示例实跑 pass1/review2/fail1、四项校验全 pass，与改前一致。未改 frontmatter 与 GITHUB_URL.txt。本轮分数待平台复测，不预估。
