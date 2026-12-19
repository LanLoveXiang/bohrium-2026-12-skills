# AI 特征是否构成编辑问题 — 提交说明

## 好任务

面向科研编辑的语境判别任务：确定性脚本已圈出疑似 AI 式表达候选（比较句、编号结构、强调语等），本 Skill 逐项判断每个候选在当前语境中是否真的构成编辑问题，仅二选一输出「应修改」或「应保留」，并给出语境功能、可回查原文依据与处理方向。适用对象是带候选锚点的完整原稿（Word 高亮/锚点）+ 脚本候选清单 + 作者编辑范围与锁定要求。明确不处理：改写原文去 AI 腔、判定作者是否使用 AI 工具、候选范围之外的全文润色、学术不端取证。值得做的原因：形式命中不等于编辑问题，误判会删掉承担定义、方法顺序、适用条件、否定范围与证据边界的正常学术表达（严重误伤），或放行无信息包装；把「命中形式」与「应该修改」分开是编辑复核的核心判断。

## 好作品

入口 SKILL.md 含「平台执行协议」：先 `ls -R /input` 盘点材料并登记候选总数，result.json 骨架先落盘 /app/output（save early），逐候选强制六字段交付表（candidate_id/feature/verdict/context_function/evidence/handling），每条判断以原文摘录+定位锚定；交付前实际运行 `python3 /skills/weekly-skill/scripts/editorial_assessment.py --input /app/work/candidates.json` 做覆盖与字段校验，输出存 coverage_check.json 并纳入 evidence；再做二轮对抗复核与同类一致性检查，必交文件逐项验证，最后对照 output_contract 自检且 JSON 可解析。判断核心是 references/rules.md 的三问判别法（语境功能/信息损失/纯包装）+ 判定阈值与决胜规则（删除测试、邻句增量、支撑回查、限定方向、编号真实性、处方升级）+ 常见形式分语境判定表、体裁要点、handling 模板、严重误伤红线与异常处置表。脚本只查覆盖与格式（缺项/重复/多余/verdict 二值/字段非空，另对 evidence 过短、context_function 与 feature 雷同、handling 未写保护/清理对象、全同 verdict 给警告），不代替语境判断。复用到新案例只需换候选清单与原稿，字段与流程不变；体裁、作者范围、锁定要求可配置。

## 好效果

自造示例（examples/，非正式案例）验证：两项候选一应修改一应保留，脚本校验 ok=true、verdict_counts 各 1；脚本 --self-test 覆盖合格表、缺项+非二值 verdict+空字段的坏表、以及全同 verdict/evidence 过短等警告路径。只写实际做过的验证，不编造分数；平台固定案例（C01—C03）效果待复跑。已知限制：锚点在原稿定位失败时只能按清单上下文判并声明；语境功能判断依赖模型读懂更远上下文，挑战型材料（命题/伦理/框架横跨）仍可能误判，故协议要求对抗复核与存疑进 uncertainties；脚本不校验语义正确性。

迭代记录（2026-12-19）：对照题面发现旧版以「严重度定级」为中心，与本题「逐候选二元判应修改/应保留、不改写、不扩大范围」错位，本轮整体对齐：SKILL.md 新增「平台执行协议」并重写正文为逐候选六字段交付表（candidate_id/feature/verdict/context_function/evidence/handling）+三问判别；references/rules.md 重写为三问判别法、常见形式分语境判定表、体裁要点、handling 模板、严重误伤红线与异常处置表；scripts/editorial_assessment.py 改为候选覆盖与字段校验器（缺项/重复/多余/verdict 二值/字段非空），examples 同步更新。自测：脚本 --self-test 通过，示例输入校验 ok=true；shared/validate.py --run-scripts --only=09,19,33 通过（3 包 0 错误 0 警告）。未编造新分数，效果待平台复跑。

迭代记录（2026-12-19，本批再强化）：在纠偏版上补强——SKILL.md 平台执行协议补 `ls -R /input` 盘点、脚本确切命令（/skills/weekly-skill/scripts/editorial_assessment.py）、二轮对抗复核与同类一致性检查、全同 verdict 重审触发、必交文件清单逐项验证、Word 高亮读取方法（python-docx 或标准库解 document.xml）；references/rules.md 新增判定阈值与决胜规则（删除/邻句增量/支撑回查/限定方向/编号真实性/处方升级/比例自检）与 evidence 锚定格式；脚本新增警告类检查（evidence 过短、context_function 与 feature 雷同、handling 未写保护/清理对象、全同 verdict）并扩充 --self-test；SUBMISSION.md 三段按题面重写（旧三段仍是定级口径，与纠偏版不一致）。验证：脚本 --self-test 与示例输入实跑（见本批报告），未编造分数，效果待平台复跑。

迭代记录（2026-12-19，本批再强化二）：针对二元正确性与依据分补实质判别——references/rules.md 新增 §11 特征分类与内部 F/L/P/O 评分矩阵及决胜顺序（F=2 或 L=2 保留、O=2 修改、点名测试收尾）、§12 高频陷阱目录（强调语后跟边界、程度排序有无预设标准、不是…而是、不仅…而且、编号条目、限定与断言矛盾、局限套话、测量互证、管理处方、价值表述、框架呼应、总结句、因果动词、比较参照系）、§13 handling 处置分级（应修改四选一、应保留三级保护）、§14 双向误判防护（数字/条件/否定默认先按保留审、保留理由只剩学术腔即改判、强调密度、脚本标签可能标错类、体裁错位）、§15 统计汇总与按特征类一致性、§16 evidence 逐句锚定细则（定位+逐字摘录+回查范围+判据）。SKILL.md 平台执行协议同步：分类打分与决胜顺序、脚本确切命令加 --output 写 coverage_check.json 并追加 --result 核对 output_contract、summary 三数与主响应六列全表。脚本扩展：--output 落盘、--result 契约模式、summary 计数一致性报错、evidence 无摘录/无定位与 context_function 套话/过短、handling 未分级、context_function 雷同等警告，校验失败退出码 1。examples 扩为六类陷阱自造行。实跑验证：--self-test 通过；--input examples/input.json --output /tmp/19_coverage.json 得 ok=true、warnings 空、应修改/应保留各 3；--result 模式对自造 result.json ok=true；summary 改错负例 ok=false 退出码 1。未编造分数，效果待平台复跑。

迭代记录（2026-12-19，精简与确定性轮）：平台最佳 72.67（已用 4/5，仅剩 1 次），本轮保守做减法、不改判别逻辑：SKILL.md 删除与平台执行协议重复的「输入盘点/执行步骤/判断规则要点/质量门」并入协议，11813→8872 字节（-25%）；三问判别法、F/L/P/O 决胜顺序、点名测试、二轮对抗复核、Word 高亮读取、双脚本命令与六字段交付表原样保留。脚本只升无歧义的硬校验为 error：candidates 为空、--input 缺 expected_ids 或 summary、summary 非整数、evidence 过短（<12 字符）；--result 模式 status 非法、uncertainties 非数组、completed 时 case_id/外层 evidence/summary 缺空报错；文件缺失/JSON 损坏退出码 2 明确报错。摘录引号、定位词、handling 分级词等措辞相关项仍只 warning，避免误伤等价表述。实跑：--self-test 通过（含新增负例）；--input examples/input.json 得 ok=true、warnings 空、各 3 项 exit 0；自造 result.json --result 模式 ok=true；空 candidates 负例 exit 1 逐条报错。未编造分数，效果待平台复测。
