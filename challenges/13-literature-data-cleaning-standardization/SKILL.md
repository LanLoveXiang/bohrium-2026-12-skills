---
name: literature-data-cleaning-standardization
description: 文献元数据清洗与标准化：规范化作者名、期刊、DOI与年份，标记异常值并保留原始值对照表
---

# 文献数据清洗与标准化（抽取数据值为主体，书目元数据为辅）

## 平台执行协议（先于一切业务步骤，逐步执行不得跳步）

1. **定位材料**：先 `ls -R /input`，再读 `/input/case.json` 与 `/input/task.md`（若存在），登记 case_id、output_contract 全部字段、材料文件清单（原论文/抽取记录表/单位与数字区域规则/行身份说明）。材料以实际文件为准，不按标签猜内容；抽取记录是「原论文抽取结果」而非作者原始实验数据，报告中保留这一定性。
2. **骨架先落盘**：`mkdir -p /app/output /app/work`，立即写 `/app/output/result.json` 骨架（case_id 原样回填、output_contract 字段全占位、status=partial、uncertainties 写「处理中」），后续增量覆写——宁可交诚实的部分结果，不交空目录。
3. **结构化交付表 + 证据锚定**：主交付是逐行清洗表（见输出契约），每行保留 row_id/source_id/source_locator；每条判断（换算、归一、重复、冲突、异常）必须锚定证据：原文片段或抽取行原值 + 位置（文件/页/表/行号）+ 规则编号，无锚定的判断降级进 uncertainties。
4. **脚本实际运行**：把抽取行转写为 `/app/work/input.json`（schema 见执行步骤）后，在转写完成、人工复核之前运行确切命令：
   `python3 /skills/weekly-skill/scripts/metadata_standardize.py /app/work/input.json -o /app/output/cleaned.json --csv /app/output/comparison.csv`
   先可跑 `python3 /skills/weekly-skill/scripts/metadata_standardize.py --self-test` 验证脚本完好。脚本 stdout/退出码、summary 计数（total/data_rows/duplicate_extraction_groups/conflict_groups/pending_confirmation）纳入 result.json 的 evidence 与 log。脚本失败：记录命令、报错原文与降级方案（手工逐行表 + 同字段结构），不得假装已运行、不得只交一段换算演示。
5. **必交文件逐项验证**：result.json、cleaned.json、comparison.csv、cleaning_report.md、pending_confirmation 清单（可并入报告但须独立成节）逐项确认存在且非空，缺失当场补产；计数对账：输出行数=输入行数（无静默删除）、异常/重复/冲突计数与报告一致。
6. **结束前自检**：对照 output_contract 全部字段逐项核对（有则填实、无则 null+说明），status 与 uncertainties 如实；最后 `ls -la /app/output` 确认并把清单写入 log。

## 触发 / 不触发边界

触发：一批真实文献抽取记录（指标/物质/条件/数值/单位/来源行）要清洗成可直接统计的数据表，并交变更记录与待确认清单；或批量文献记录做作者/期刊/DOI/年份规范化。
不触发：评价文献学术质量、综述写作、联网核验 DOI 真实存在、判断该不该引。DOI 格式合法≠真实存在，报告保留此限定。本题主体是**数据值**清洗（规得齐/换得准/合得对/追得回），书目元数据只是附带字段，不得只做元数据而漏掉数值/单位/条件。

## 输入盘点与行身份（合得对的前提）

- 登记：材料文件、抽取行总数、字段清单、单位/数字区域规则、组织方给的行身份（row_id/source/条件上下文）。先抽查 3~5 行原样确认分隔符、编码、数值写法（小数点/逗号、区间、±、科学计数）。
- **行身份键** = source_id + indicator_std + substance_std + condition（温度/时间/浓度/样品等全部条件字段）。不同条件、不同来源上下文的行身份不同，**永不合并**；值相同也只是巧合，不是重复。
- 转写 `/app/work/input.json`：`{"records":[{row_id,source_id,source_locator,indicator,substance,condition:{...},value_raw,unit_raw,target_unit?,authors?,title?,journal?,year?,doi?}],"synonym_map":{...}}`。value_raw/unit_raw 原样保留（含「未报告」、未知单位、区间写法），不预先改写；原始文件只读。

## 执行步骤

1. 盘点与字段映射：源列名→标准字段映射表写 log；未映射字段原样保留不删除；同义指标/物质写法登记进 synonym_map（给依据：原文定义/缩略语表），无依据不归一。
2. 运行脚本（命令见平台协议第 4 步）：数值解析（区间/±/不等号/百分数/科学计数/小数逗号）、单位换算（复合单位、数量级前缀、温度偏移）、指标同义归一、重复抽取与同身份冲突判定、书目字段规范化；每处改动带规则编号与公式。
3. 人工复核脚本标记：unit_unknown、value_unparseable、numeric_comma_ambiguous、conflict_same_identity、author_ambiguous、journal_unmapped 逐条回原文（片段+位置）决定：补 synonym_map/target_unit 后重跑、保留原值标待确认、或升级 uncertainties。**字面换算不能替代科学冲突裁决**：同身份不同值禁止取平均/取一/按换算「对齐」。
4. 产出可统计表：comparison.csv 即逐行对照表（原值/标准化值/公式/改动/异常）；另在 cleaning_report.md 给「可直接统计子集」口径：排除未知单位、冲突、缺失行后的行数与排除清单，统计子集不得悄悄吞掉被排除行。
5. 汇总报告：总数、改动（按类型）、异常（按类型）、重复抽取组、冲突组、待确认清单；某字段改动率 >50% 时先怀疑字段映射错位并显式警告。

## 判断规则要点（详见 references/rules.md，rules-v2）

- 原始值永远保留，标准化是新增列；缺失保持空缺（null）不编造、不插值、不以 0 代替。
- 换算保留原值、公式、目标单位与精度；未知单位不换算、不猜，隔离进待确认且不进入统计子集。
- 重复分三类：duplicate_extraction（同身份+标准化值一致→统计表留一、原始行全保留）、conflict_same_identity（同身份不同值→全保留待裁决）、不同条件/来源（不合并）。重复实验≠重复抽取。
- 区间值保留 low/high 不取中点；带 ±/不等号保留限定符；百分数与分数换算须声明口径。

## 质量门

- [ ] 输出行数 = 输入行数，差额逐条有处置说明；无静默删除
- [ ] 每处改动有规则编号+公式（换算类），可在 comparison.csv 定位回 row_id 与原文
- [ ] 缺失为 null、未知单位未换算、冲突未裁决——三者均未被「补齐」
- [ ] 不同条件/来源行未被合并；重复抽取组与冲突组计数与报告一致
- [ ] result.json 含脚本实际运行证据（命令/退出码/summary 计数）

## 异常与不确定性

编码乱码行单独列出不猜测还原；空表/整列缺失时 status=partial 并说明未做哪些标准化；单位在映射表外、指标同义无依据、条件字段缺失（condition_missing→身份键不可靠，重复判定降级为疑似）逐条进 uncertainties 并给复核入口（回哪篇原文哪张表）。

## 输出契约

`/app/output`：`result.json`、`cleaned.json`（脚本全量输出：records+data_cleaning+summary）、`comparison.csv`（逐行对照/可统计表底表）、`cleaning_report.md`（汇总、异常/重复/冲突/待确认清单、统计子集口径、字段映射与规则版本）。
result.json：case_id、result{total,data_rows,changed,anomalies,duplicate_extraction_groups,conflict_groups,pending_confirmation,statistical_subset_rows}、evidence[]（每条 claim/source/locator/quote_or_value，含脚本运行证据）、status（completed|partial|blocked）、uncertainties[]、artifacts[]、log[]（字段映射、脚本命令与退出码、rules-v2）。output_contract 另有字段时逐项补齐，不得只交自创字段。

## 禁止事项

禁止覆盖/删除原始值与原始行；禁止编造缺失数值、DOI、年份；禁止把不同条件/来源行合并；禁止未知单位猜换算、期刊缩写猜展开、同名作者自动合并；禁止以换算或平均裁决科学冲突；禁止宣称已核验文献真实性。
