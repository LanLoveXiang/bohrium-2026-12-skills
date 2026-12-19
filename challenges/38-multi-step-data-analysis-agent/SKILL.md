---
name: multi-step-data-analysis-agent
description: 多步骤数据分析Agent:字段对齐-清洗异常-统计假设校验-可视化选型-报告数字回填核对五段串通,输出清洗表/统计/图表/报告与复现日志
---

# 多步骤数据分析 Agent

## 平台执行协议（先读本节，逐条执行）

平台在 3 个固定案例上运行本 Skill：输入在 `/input/case.json` 与同目录材料（可能是多列完整表格、SQLite 数据库、数据字典或多表），工作区 `/app/work`，交付在 `/app/output`，其中必须有 `result.json`（含 `case_id` 与 case.json 里 `output_contract` 的全部字段）。预算有限（64 次模型请求 / 900 秒）：先落盘、增量完善，禁止最后才写文件。

1. **先盘点再动手**：读 `/input/case.json` 全文（任务、output_contract、约束、材料清单），再 `ls -R` 材料目录并逐个打开实际文件（CSV 看表头与行数、SQLite 先查 schema 与各表行数、数据字典逐字段读）。任务描述与实际材料不一致时以实际材料为准，差异写入 log/uncertainties。禁止凭数据集名称或常识补造字段、单位、样本量——一切以文件实测为准。
2. **骨架先落盘**：盘点后立刻写 `/app/output/result.json` 骨架：`case_id` 原样回填，output_contract 每个字段先填占位结构（空表/空数组/`"status":"partial"`），另含 `result/evidence/status/uncertainties/artifacts/log`。之后每完成一个阶段就增量更新同一文件，任何时刻被中断都有可解析的 partial 交付。
3. **分阶段落盘（五段，顺序不可跳）**，每段产物先写文件再进下一段：
   - 阶段0 盘点 → `/app/work/stage0_inventory.json`（文件清单、表/列、行数、哈希、output_contract 字段清单、任务拆解）
   - 阶段1 导入对齐 → `/app/output/field_mapping.json`（实际列名→语义/类型/单位/角色：分组/结局/预测/ID/协变量，未映射列保留并说明）
   - 阶段2 清洗审计 → `/app/output/cleaning_audit.json` + 清洗表（规则、逐列缺失/异常/重复计数、处理前后行数；默认标记保留不删行）
   - 阶段3 统计 → `/app/output/stats.json`（全部数值结果的唯一来源；报告与图表只能引用它）
   - 阶段4 可视化 → `/app/output/chart.svg`（或 PNG）+ 选型理由写入 stats.json 的 `chart_selection`
   - 阶段5 报告 → `/app/output/report.md`（含下方强制交付表）+ 数字回溯核对结果写入 `/app/output/number_trace.json`
   - 复现 → `/app/output/reproducibility_log.json`（输入哈希、脚本与命令、规则版本、Python/库版本、阶段日志）+ 分析代码本身 `/app/output/analysis.py`（实际运行过的版本）
4. **脚本必须实际运行并纳入 evidence**（写死命令，按数据类型选）：
   - 任何表格/SQLite 先跑全列画像：`python3 /skills/weekly-skill/scripts/profile_table.py --input <数据文件> --output /app/work/profile.json`；SQLite 多表时逐表加 `--table <表名>` 各跑一次；有分组列加 `--group <列名>`，有连续结局列加 `--target <列名>`。profile.json 的 shape/逐列缺失/重复/相关/OLS 是阶段1–3 的数值底座，evidence 中引用其具体字段路径。
   - 恰好是「单分组列+单连续结局、两组比较」时再跑五段管线：先把数据与配置写到 `/app/work/data.csv`、`/app/work/config.json`，再 `python3 /skills/weekly-skill/scripts/pipeline.py --input /app/work/data.csv --config /app/work/config.json --outdir /app/output`（多组/多变量/回归型数据不要硬套 pipeline，改走 profile + 自写 analysis.py，见下）。
   - 多变量分析（多预测列、三组以上分类结局、连续结局回归、相关结构、数据库连接查询）用自写脚本完成：代码先写 `/app/work/analysis.py` 再运行，运行通过后原样复制到 `/app/output/analysis.py`；SQL 查询把 SQL 原文存 `/app/output/queries.sql` 并记录每条查询返回行数。禁止心算/目测填数字，禁止只贴代码不运行。
   - 脚本报错：读报错定位（列名/类型/编码/路径），修正后重跑；同一错误重试不超过 2 次，仍失败则降级为更简单的可运行分析并在 uncertainties 写明失败点与替代口径，不许静默跳过该分析。
5. **强制结构化交付表**（report.md 与 result.json 的 result 中都要有，禁止泛化摘要式输出；每张表逐行填满，无内容写「无」并说明原因）：
   - 表A 数据与字段：`文件/表 | 行×列 | 列名 | 类型 | 单位 | 角色 | 缺失数 | 唯一值数`（逐列一行，覆盖全部列，不抽样）
   - 表B 清洗审计：`规则 | 影响列 | 命中行数 | 处理动作(标记/排除/保留) | 处理前后行数 | 依据`
   - 表C 统计结果：`问题/ estimand | 方法 | n | 估计值 | 95%CI | p(精确) | 效应量 | 假设校验结论`（每个分析问题一行；描述统计逐组/逐列给出 n/均值/SD/中位数/IQR）
   - 表D 图表选型：`图 | 数据形态 | 选型 | 轴与聚合层级 | 误差表示定义 | 防误导措施(轴起点/截断声明)`
   - 表E 数字回溯：`报告中的数字(逐个) | 值 | 来源文件 | JSON 路径或表列定位 | 产生命令`——报告正文每个数字必须能在表E 找到一行，且与 stats.json/profile.json 原值在声明的小数位上一致；对不上先改报告再交付。
   - 表F 异常与未决：`异常/失败 | 定位(列/行/查询) | 处置 | 对结论的影响 | 需人工确认事项`
6. **证据锚定**：result.json 的 evidence 每条含 `claim/source/locator/quote_or_value`，locator 精确到文件+JSON 路径/表名列名/行号范围；结论句与证据一一对应，没有脚本输出支撑的判断不写成结论，只能进 uncertainties。
7. **结束前自检**（逐项过，不过先修复）：①result.json 可被 `python3 -m json.tool` 解析；②output_contract 字段逐个存在且非空占位（确实无法完成的字段写明原因而非留空）；③case_id 与 case.json 一致；④表A–F 齐全、表E 覆盖报告全部数字且抽查 3 个数字与 stats.json 一致；⑤artifacts 列出的文件在 /app/output 实际存在；⑥status 与 uncertainties 一致（有未决项不得标 completed）。

## 触发 / 不触发
触发:给原始数据表/数据库与分析问题,要求端到端完成导入对齐、清洗、统计、可视化与报告,且每个报告数字可回溯、过程可复现时触发。本包是五段串通的总控,优先级最高。
不触发:只需单一步骤时用对应单包(清洗 35、统计 36、画图 37);只需审查他人结果用 32/33/34。数据为非表格(图像/文本语料)时先转结构化表再触发。

## 输入盘点与任务拆解
- 先识别数据形态再选分析路线（写进 stage0_inventory.json）：①两组单结局→pipeline 五段；②三组以上分类结局→逐组描述+组间整体检验（ANOVA/Kruskal-Wallis）+必要时校正后两两比较；③连续结局多预测→相关结构+OLS 回归+残差/共线性诊断；④多表/SQLite→schema 盘点、主键/外键核对、连接行数对账后再分析；⑤纯描述/数据质量题→全列画像+异常清单即主结果，不硬凑推断。
- 每个分析问题预登记：estimand（要估什么）、涉及列、方法、完成标准；题目没问的不扩做，题目问了的逐条对应到表C 一行。
- 必需字段对齐失败立即报错停段并列实际表头,不猜列;配置缺项用保守默认(异常只标记)并记入规则表。

## 执行步骤
1. 阶段1 导入字段对齐:快照原始数据并算哈希;表头对齐到语义名,未映射列原样保留不丢弃;SQLite 先导出 schema 与各表行数,连接前核对键唯一性与连接前后行数
2. 阶段2 清洗异常:逐列缺失/非数值/IQR 异常/重复行计数并标记,默认全部保留;排除出分析集须有显式理由且记表B;清洗前后行数与分布变化要对账
3. 阶段3 统计假设校验:逐列/逐组描述统计;按形态选检验或回归;校验缺失率、小样本、偏态、方差齐性、多重比较、共线性与残差,逐项 verdict 进 stats.json;异常敏感性给含/不含对照
4. 阶段4 可视化选型:按数据形态与结论意图选图(分组比较柱状/箱线、连续关系散点+拟合、分布直方、相关热力),轴/聚合/误差与底层数据一致,生成可编辑 chart.svg 并记录选型理由
5. 阶段5 报告数字回填:报告数字全部来自 stats.json/profile.json,逐个登记表E 并核对;未解析标记或数字对不上即修复,不交付脱节报告
6. 复现打包:清洗表/统计/图表/报告+原始快照信息+规则表+analysis.py/queries.sql+复现日志,result.json 汇总

## 判断规则要点
核心规则:五段顺序不可跳;异常不静默(标记保留+敏感性对照);报告数字必须回溯核对通过才交付;原始快照与哈希保证可复现。详见 references/rules.md（执行时打开对照，尤其多变量/数据库/异常处置/停止规则四节）。

## 质量门
提交前逐项核对,不通过必须修复或在 uncertainties 显式声明:
- [ ] 五段产物文件齐全且在 artifacts 中,每段先落盘后推进
- [ ] 表A 覆盖全部列,表B 每条清洗规则有命中行数与前后对账
- [ ] 假设校验逐项有 verdict,警告已进报告或 uncertainties
- [ ] 表E 覆盖报告每个数字,抽查与 stats.json 一致,无手写脱节数字
- [ ] 复现日志含输入/配置/产物哈希、实际运行命令与规则版本
- [ ] result.json 可解析,output_contract 字段齐全,case_id 一致

## 异常与不确定性
缺失机制、异常真伪、最小重要差异无法由数据本身判定;这些逐条进表F 与 uncertainties,status 相应降为 partial。通则:异常不静默处理;无法核验的结论不写成事实;status=partial/blocked 时说明缺什么、已完成什么、复核入口在哪。

## 输出契约
输出文件(在 /app/output):
- `result.json`(case_id、output_contract 全部字段、result 含表A–F 结构化数据、evidence、status、uncertainties、artifacts、log)
- `report.md`(含强制交付表A–F 与结论)
- `stats.json`、`field_mapping.json`、`cleaning_audit.json`、`number_trace.json`、`reproducibility_log.json`
- `chart.svg`(或 PNG)、`analysis.py`(实际运行版)、`queries.sql`(有数据库查询时)、清洗表 CSV
result.json 字段:case_id(来自 case.json 原样回填,缺失填 null 并说明)、result(表A–F 与核心数值)、evidence(每条关键结论含 source 文件名、locator 精确路径、quote_or_value 原值)、status(completed/partial/blocked)、uncertainties(逐条,无则空数组)、artifacts(相对路径)、log(阶段与脚本命令,含规则版本)。原始输入不覆盖,中间产物(/app/work)与最终产物(/app/output)分开。

## 禁止事项
- 不静默删除异常/缺失/重复行;不跳段凑产物
- 不手写报告数字脱离脚本输出;不凭数据集常识补造字段/单位/数值
- 不覆盖原始数据;多组不自动逐对 t 检验刷显著(须整体检验+多重校正)
- 不把相关写成因果;回归系数不冒充干预效应
