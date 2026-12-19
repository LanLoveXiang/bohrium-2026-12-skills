# 多文档比较与整合 — 提交说明

## 好任务
好任务：三到五篇结论不完全一致的文献，要求比较整合。难点不在摘要拼接，而在逐主张对齐、条件随行、冲突不掩盖——矩阵与冲突清单让「综合来看」变成可复核的逐格判定。

## 好作品
好作品：alignment_matrix.md 无空白格、每格带定位；conflicts 逐条有处置分类；synthesis.md 共识/分歧/缺口三分且回指 claim_id。评审任选一格即可回原文验证。

## 好效果
好效果：读者一眼看清哪里一致、哪里真冲突、哪里只是条件不同，不被多数票误导；A/B 增益来自显式 not_addressed、数值分歧自动检测与条件化结论，无脚本时整合最易在空白与口径上失真。

迭代记录（第二轮）：依据题面评分点强化平台执行协议（材料盘点、result.json 先行落盘、脚本实际调用与证据纳入、结束前自检清单）、强制结构化交付模板与证据锚定、异常处置表；已用包内脚本 --self-test 与全量校验脚本验证包结构完整，未编造任何分数或案例结果。

迭代记录（第三轮，2026-12-19）：首轮终分 72、二轮 65.33（降分，平台 3 固定案例实测，无逐项扣分反馈）。二轮的协议加码未带来增益，本轮采取回退式轻量补强：不新增流程、不动字段字典冻结/单元格五段格式/可比性门/不可比清单，只修脚本输出与规范不一致并补最小核对——①JSON 单元格保留 quote 与 source_document_id/paragraph_id，Markdown 矩阵完整呈现五段格式（值+单位｜条件｜source_document_id｜paragraph_id/定位｜原文片段，未报告格亦五段）；②轻量警告：数值缺单位或条件、mixed 缺条件、not_addressed 却带数值（该值不再参与数值分歧比较）；③一页式完整性核对（全部文档/字段组/workorder 维度均落入矩阵或显式未报告/不可比清单）；④paragraph_id 不存在时不得编造，用页码/表/图定位+原文片段并写入 uncertainties。本轮验证：scripts/build_alignment_matrix.py --self-test 通过（含五段格式、quote 保留与四类警告断言）。改进后分数待平台复测，不预估。

迭代记录（第四轮，做减法与确定性，2026-12-19）：延续回退式轻量设计，不新增流程。SKILL.md 精简 8808 → 6806 字节（-22.7%）：删去与平台执行协议重复的输入盘点/执行步骤/质量门/异常段落，合并为单一协议+判断规则要点+输出契约；保留字段字典冻结、单元格五段格式与 paragraph_id 不编造、可比性门与不可比清单、一页式完整性核对、强制交付物与 result.json 全部字段。脚本硬校验：build_alignment_matrix.py 新增字段字典一致性机检（输入 `field_dictionary`、主张 `field` 引用，引用字典外字段/字典重复为 error，字典字段无主张行/未标 field/未提供字典为 warning）与单元格来源定位校验（source_document_id 与 doc_id 不一致、已述格缺 paragraph_id 与页/表定位均为 error），报告新增 `validation {ok, errors, warnings, checks, cell_location_coverage}`（单元格计数闭合、每格来源标注、已述格定位覆盖）；示例输入同步补 field_dictionary 与 field。验证（真实运行）：`--self-test` 通过（含新增字典/来源错位/定位覆盖断言）；示例实跑 `--strict` 退出码 0、validation.ok=true、无 error/warning。未改 frontmatter 与 GITHUB_URL.txt，包内只含文本文件。本轮分数待平台复测，不预估。

迭代记录（第五轮，保守精简与可比性机检，2026-12-19）：历轮终分 72→65.33→66.33→71（最佳 72，已用 4/5，最后一次机会）。延续回退式轻量设计，保留字段字典冻结、单元格五段、可比性门与一页式核对，不新增流程；SKILL.md 7278→7227 字节，仅合并重复表述并同步新字段。脚本补齐：可比性门机检（position 标 `comparable:false`+`comparability_note` 后脚本排除出数值分歧判定并生成 `noncomparable` 不可比清单；无单位数值同样不进定量比较）；报告新增 `summary`（consensus/disputed/gap_claims、stance_counts、field_groups 字段组覆盖、fields_without_row），整合报告与 result.json 直接引用防手数不一致；Markdown 矩阵加字段列、整合概览、冲突细节（支持/反对篇目、min/max/相对差/阈值）与不可比清单。无歧义项升 error：已给字段字典但主张未标 field、布尔 value、documents/claims/positions 类型错误、文档缺 id；措辞类（quote 过长、not_addressed 带证据、疑似重复主张、字段缺 group、阈值 ≥100%）保持 warning。验证：`--self-test` 通过（含可比性排除/汇总/升 error 断言）；示例实跑 `--strict` 退出码 0、validation.ok=true、summary.disputed_claims=[C1]。未改 frontmatter 与 GITHUB_URL.txt。本轮分数待平台复测，不预估。
