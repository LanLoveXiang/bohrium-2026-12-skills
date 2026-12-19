# SUBMISSION — 14 Nanopublication

## 好任务

把一条科学断言做成 nanopublication，是「结论可机读、证据可追溯、署名可归属」的最小出版单元，结构标准明确（Head/Assertion/Provenance/Pubinfo 四图），非常适合 Skill 化。A/B 对照增益在于：无 Skill 的 Agent 容易写出一段看似 RDF 的文本却三段串位、证据缺定位、限定条件被丢、URI 随手编；有 Skill 后脚本确定性生成 TriG 并校验图间引用与证据链，人工只复核语义忠实，产出可直接进入发布流程。

## 好作品

交付物：nanopub.trig（四命名图完整、标识由内容哈希派生可复现）、validation.json 校验报告、拆分说明与模板 URI 待映射清单、result.json 证据链。脚本 `nanopub_build.py` 标准库实现生成+校验双模式，支持 --self-test；字面量转义、URI 语法、日期格式、证据三件套都做确定性检查。未绑定持久命名空间、未实际发布等状态显式声明，不冒充已注册标识。

## 好效果

使用者得到的不是一段散文结论，而是一条可被机器聚合、引用、质疑的断言单元：谁在何时、基于哪段原文、断言了什么，一目了然。批量处理文献结论时，每条 nanopub 独立成件、证据自带，后续做知识图谱或证据综合可直接消费。诚实边界（争议登记、模板 URI 清单）让它在正式发布前只需替换命名空间与补映射，不必返工结构。

## 迭代记录（2026-12-19，第二轮）

首交得分 67.67（平台 3 固定案例实测，无逐项扣分反馈）。复盘发现首版偏重「单条断言的四图 TriG 格式」，与题面评分错位：题面考的是把真实论文关键结论拆细、对齐证据、追回来源并可机读导出，完整性看断言/主体关系/证据片段/证据位置/来源元数据/置信度依据/标识符是否齐全——只交一条 nanopub 会在覆盖与完整性上失分。本轮改进：SKILL.md 开头加平台执行协议（先读 case.json 与材料、result.json 骨架先落盘、逐段扫描+六张强制交付表、写死批量脚本命令、计数对账、结束前对照 output_contract 自检），交付改为「断言表 + 每条断言一个 nanopub + 覆盖清单 + 质量检查表」；脚本升级 rules-v2（批量 items 输入、断言表输出、重复断言哈希检测、过宽断言/主体混淆/受控词表外谓语报警、置信度与来源元数据缺口检查，自检覆盖批量与重复检出）；rules.md 补覆盖与粒度判据表、证据最小充分性分级、关系受控词表映射、置信度分级、字段字典、去重合并与冲突规则、质量检查表与异常处置表（无文本层/跨图表/无支撑/冲突/字段缺失）；示例输入补齐 assertion_text、confidence、source_metadata。改进后分数待平台复测，不预估。

## 迭代记录（第三轮，本次提交）

第二轮改进后平台实测 73 分（首轮 67.67 → 第二轮 73，3 固定案例），「断言表 + 每条断言一个 nanopub + 覆盖清单」方向有效，本轮不推翻，针对剩余短板补强，目标 ≥75，实际以平台复测为准。本轮改进：(1) 生态复用——新增 `examples/sample20.json` 20 条虚构断言样例集（覆盖受控词表、三种极性、数值断言、限定、direct/indirect、置信度分级），实跑 20 条全部 publishable、errors 0、谓语词表覆盖 20/20、TriG 含 20 个 nanopublication，warnings 仅模板 URI 待映射；(2) 完整性——脚本断言表输出补全表 B 字段（subject/predicate/object_or_value/unit/qualifiers/polarity/confidence_level/basis/source_id/status 输入透传），限定/极性/证据类型/置信度随 TriG provenance 携带，批量报告新增 summary 分布统计与 near_duplicates/potential_conflicts 检出；(3) 正确性校验——定位粒度（页/段/表/图）报警、摘录过长/过短报警、断言数值与摘录逐数核对、否定极性一致性、置信度与证据等级一致性、数值字面量 datatype、多主体/多三元组过宽报警、derived_from 非 URI 按字面量写入；(4) SKILL 补表 G 复核与分歧记录、与基础方案边界对照表，rules 补句子/表格级定位与数值核对细则、扩充异常表（预印本/正式版、补充材料、非英文原文、近重复与冲突处置）。脚本 --self-test 通过（含 v3 新断言）。未编造分数或案例结果；样例均为虚构并标注。

## 迭代记录（第四轮，本次提交：精简与确定性）

第三轮后平台最佳 73 分（已用 3/5）。本轮不新增流程，只做减法与硬校验：SKILL.md 删除与平台执行协议重复的「输入盘点/执行步骤/判断规则要点/质量门」四节并入协议，13823→10886 字节（-21%），交付表 A–G、批量脚本命令、20 条样例集（examples/sample20.json）与增益对照表原样保留。脚本硬校验升级：assertion_text、confidence.level/basis、polarity、evidence_type、status 缺失或枚举非法由 warning 升 error；批量 items 为空、assertion_id 缺失/重复报错；新增 `--result` 模式核对 result.json 外层字段（case_id/result/evidence/status/uncertainties）、status 枚举、evidence 非空与断言表逐行必填/枚举/摘录定位非空（evidence_missing 除外），失败退出码 1 并逐条报错；文件缺失/JSON 损坏退出码 2 并给出明确错误。来源元数据缺口、定位粒度、模板 URI 仍为 warning，诚实缺失不阻断；evidence_type=missing 时不再逼填摘录。实跑：--self-test 通过（含新增硬校验负例）；examples/input.json 与 sample20.json 均 exit 0（20 条 errors 0、publishable）；坏 result.json 负例 exit 1 逐条报错。未编造分数，效果待平台复测。
