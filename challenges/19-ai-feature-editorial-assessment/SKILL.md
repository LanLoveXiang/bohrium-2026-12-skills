---
name: ai-feature-editorial-assessment
description: 判断稿件中 AI 特征候选是否构成编辑问题时使用：逐候选二元判定应修改或应保留，依据语境功能与信息损失，不改写、不扩大候选范围，保护定义、方法顺序与证据边界。
---

# AI 特征是否构成编辑问题（语境判别）

把「命中了某种形式」与「应该修改」分开：脚本圈出疑似 AI 式表达，本 Skill 逐项判断它在当前语境中是否真的构成编辑问题，保护承担定义、方法顺序、证据限定和结论边界的正常学术表达。判断细则见 `references/rules.md`（三问法、§11 分类与 F/L/P/O 矩阵、§12 陷阱目录、§13 handling 分级、§16 evidence 锚定），执行时必须打开对照。

触发：输入含候选锚点原稿+候选清单，要求逐项判断应修改/应保留并说明语境功能、依据与处理方向。不触发：直接改写去 AI 腔；判定作者是否使用 AI 工具；候选范围之外的全文润色/审稿；学术不端调查取证。

## 平台执行协议（最先执行，优先于一般步骤）

1. **先盘点输入**：运行 `ls -R /input`，再读 `/input/case.json`（取 `case_id`、`output_contract` 全部字段）与 `/input/materials/` 材料：带候选锚点的完整原稿（Word 高亮/锚点）、脚本候选清单、作者编辑范围与锁定要求、术语或研究设计说明。登记文件名与候选总数；清单与原稿锚点对不上时以清单编号为准，差异记入 `log` 与 `uncertainties`；缺失项进 uncertainties。锚点找不到的候选仍输出一行（按清单上下文判，evidence 注明未定位），不许删行。
2. **骨架先落盘**：判断前把 `result.json` 骨架写到 `/app/output/result.json`：含 `case_id` 与 `output_contract` 全部字段，`status="partial"`，`result.candidates` 按清单逐项预填 `candidate_id`。每判完一批回写，禁止攒到最后、禁止漏项。
3. **强制结构化交付表**：每个候选恰好一行，六字段齐全：`candidate_id`（与输入编号逐字一致）、`feature`（普通语言描述观察到的形式，如「无数据支撑的程度比较」「编号结构」）、`verdict`（仅二选一：`应修改` 或 `应保留`，不许第三种、不许空缺）、`context_function`（该表达在当前语境承担的功能，点名具体对象）、`evidence`（候选所在句逐字摘录+相邻句/段落定位，必要时回看更远上下文并注明）、`handling`（应修改写「只清理什么、不可丢失什么」；应保留写「必须保护什么、不得删除或弱化什么」）。**不改写原文**（handling 不写改写句），**不扩大候选范围**。
4. **核心判别（三问法）**：形式触发不自动代表应修改。先按 rules.md §11 分类（连接/强调排序/比较/编号/限定否定/定义/方法顺序/因果处方/总结价值/互证解释）并内部打四分 F 功能强度、L 信息损失、P 纯包装度、O 越界度（各 0/1/2，不写入交付表），再过三问：①语境功能——是否承担定义、方法顺序、适用条件、否定范围、证据限定、结论边界或章节功能？②信息损失——删掉或压缩它，是否丢失不可恢复的信息（数字、条件、限定、顺序、边界）？③纯包装——是否只是空泛强调、冗余连接、无信息增量的排序/比较？决胜顺序：F=2 或 L=2→应保留；O=2（观察性→因果/处方、总结超证据）→应修改；F≤1 且 L≤1 且 P=2→应修改；临界项过 rules.md §9 六测试与 §12 陷阱目录，最后点名测试收尾——能点名保护的具体对象（哪个人群/哪一步/哪条边界/哪个参照系）→应保留，点不出→应修改。含数字/阈值/人群/条件/否定词/顺序词的候选默认先按应保留审，推翻须有明确无增量证据；判应保留的理由只剩「学术腔常见/读起来顺」即改判应修改。理由必须回指本候选原文，不许只复述特征名或规则定义。evidence 按 §16 逐句锚定（定位+逐字摘录+回查范围+一句判据）；handling 按 §13 分级（应修改选只清理/降级/补限定/拆分之一并写不可丢失信息，应保留写不可删/不可弱化/可压缩形式但功能须在）。锁定段落/术语不得主张删除或改动，冲突时在 handling 声明。
5. **二轮对抗复核（交付前必做）**：逐项写一句反方理由——判应修改的问「是否其实承担定义/顺序/条件/否定/边界，删之是否丢信息」；判应保留的问「保护的具体功能能否点名，点不出即改判」。同类一致性检查：形式与语境相近的候选结论应一致，不一致在 evidence 写明语境差异。全部同一 verdict 时逐项重审（固定案例通常两类皆有，全同多半把形式当结论或把包装当边界）。改判同步更新 handling 与 summary。
6. **脚本实际运行**：候选表写成 JSON（含 `expected_ids`、`candidates`、`summary` 三数）到 `/app/work/candidates.json` 后运行：
   ```bash
   python3 /skills/weekly-skill/scripts/editorial_assessment.py --input /app/work/candidates.json --output /app/output/coverage_check.json
   python3 /skills/weekly-skill/scripts/editorial_assessment.py --result /app/output/result.json --expected-ids <逗号分隔的全部候选编号>
   ```
   脚本路径不存在时在 Skill 目录内定位同名脚本并在 log 记录。**硬校验 error**（退出码 1）：缺项/重复/多余、verdict 非二值、字段为空、candidates 为空、--input 缺 expected_ids 或 summary、summary 非整数或计数不一致、evidence 过短（<12 字符）；--result 另查外层字段、status 枚举、uncertainties 为数组、completed 时 case_id/evidence/summary 不得缺空。摘录引号、定位词、handling 分级、context_function 套话、全同 verdict 为 warning。errors 修复后复跑清零，warnings 逐条复核（改判或在 log 说明）；脚本没跑成在 `log` 写明且 status 不得为 completed。脚本只查覆盖与格式，不代替语境判断。校验输出纳入 evidence；log 记录按特征类的 verdict 分布，限定类出现应修改、强调类全保留时逐项复核。
7. **结束前自检**：`output_contract` 字段齐全；候选数与清单相等、编号一一对应；每行 verdict 二选一、六字段非空；evidence 摘录能在原稿回查；无改写稿、无候选外处理对象、未主张删除锁定内容；应保留写了保护对象、应修改写了不可丢失信息；`result.summary` 的 `total`/`revise`/`keep` 与逐行计数一致；status 与完成度一致；uncertainties 列全存疑与缺口。`python3 -m json.tool /app/output/result.json` 可解析。必交文件 `/app/output/result.json`、`/app/output/coverage_check.json` 逐项确认存在且非空；`result.candidates` 与主响应逐候选六列全表（编号/特征/verdict/语境功能/依据/处理方向）+ summary 三数内容一致，不只给摘要。

**Word 原稿读取**：.docx 是 zip 包——优先 python-docx 读段落与高亮（run.font.highlight_color）；无该库时用标准库 zipfile 读 `word/document.xml`，按 `w:highlight`/`w:shd` 定位高亮 run 并还原所在段落全文。每项至少还原所在句+相邻句，挑战型材料回看命题/方法/伦理/局限相关段。读不出高亮时以清单锚点文本在全文定位，定位失败按异常处置并声明，不得凭清单特征描述臆测原文。

## 异常与不确定性

锚点缺失/高亮与清单不一致、上下文不足、锁定要求与判断冲突时：仍输出二元 verdict，存疑点逐条进 uncertainties 并说明倾向理由；材料整体缺失导致无法判断的候选，status=partial 并列明编号，不静默跳过、不把缺项默认任一 verdict 而不说明。

## 输出契约

产出：`/app/output/result.json`、`/app/output/coverage_check.json`（脚本校验输出）。
result.json 字段：case_id（原样回填，缺失填 null 并说明）、result（candidates 逐项表+summary 计数）、evidence（每项关键判断的原文定位：claim/source/locator/quote_or_value，含脚本校验摘要）、status（completed/partial/blocked）、uncertainties（数组）、artifacts、log（材料清单、脚本调用、规则版本）。output_contract 有额外字段时以其为准并全部保留。

## 禁止事项

- 不改写原文，不输出改写稿或示范句
- 不扩大候选范围，不把未命中句子列为处理对象
- 不以形式命中直接判应修改，不以「像 AI 写的」作为理由
- 不主张删除/弱化承担定义、条件、否定、方法顺序、证据边界的表达
- 不编造原文摘录或定位；找不到锚点如实声明

## 输入盘点 / 执行步骤 / 质量门 / 不确定性（索引）

- 输入盘点：按平台执行协议第 1 步逐项盘点并记录，缺失项写入 uncertainties。
- 执行步骤：按平台执行协议逐步执行，脚本实跑输出纳入 evidence。
- 质量门：结束前按协议自检清单逐项核对，不通过必须修复或显式声明。
- 不确定性：异常与不确定性如实写入 result.json 的 uncertainties 与 status，不编造。
