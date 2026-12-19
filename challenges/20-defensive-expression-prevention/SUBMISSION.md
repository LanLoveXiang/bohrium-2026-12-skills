# 起草中的冗余防御性表达预防 — 提交说明

## 好任务

面向讨论起草阶段的预防任务：作者把研究记录、来源状态明确的讨论提纲与文体/范围要求交给 Agent，期望得到一版可继续打磨的完整讨论初稿。本 Skill 在起草当下分清研究事实、待核实问题与未来建议，写出主张有据、边界清楚的讨论正文——发现写清楚（观察到什么、适用于什么条件可直接读出），限定有依据（保留设计边界、阴性结果与真实限制，不把未报告信息写成具体缺陷），正文能接着用（按指定文体与字数范围交付完整讨论）。明确不处理：稿件已完成后的逐句清理（那是去除类任务）、多轮对话中的触发/范围判断、忠实翻译与摘录（不得按预防规则改动原文）、评价他人文本。值得做的原因：提纲里一句待核实的「会不会还有别的因素」一旦被写成已存在的缺陷，作者须逐条回查删除；起草期预防比事后清理成本低且不易误删必要限定。

## 好作品

入口 SKILL.md 含「平台执行协议」：先 `ls -R /input` 盘点材料与 output_contract（字数/文体/锁定要求），动笔前填起草前约束单（设计类型/样本/主要与阴性结果/真实限制/授权/字数段落分配）并写边界清单 boundaries.txt，做来源状态分诊（已确立事实/待核实问题/未来建议/作者指令/锁定文本，逐类固定进正文方式，待核实默认不写、绝不写成缺陷），result.json 骨架先落盘 /app/output（save early）并逐段增量扩写；逐段起草—扫描—处置回路（段首正向主张、限定语过准入三问、证据力度与设计匹配）；全文实际运行 `python3 /skills/weekly-skill/scripts/defensive_prevention_scan.py --text /app/work/discussion_draft.txt --design <设计类型> --checklist /app/work/boundaries.txt --word-range <下限>-<上限>`，预警逐条处置后复跑至 verdict=pass，输出存 prevention_scan.json 并摘要纳入 evidence；强制交付表逐项验证（正文三处逐字一致、result.json、扫描记录、分诊记录），成稿回读后对照 output_contract 自检且 JSON 可解析。主产物是讨论正文本身（result.text 与 discussion.md 逐字一致），正文不附来源表或自评表，核对记录只进 evidence/log。判断细则在 references/rules.md：三类预警与起草期改法、限定语准入三问、段落级预防结构、句式黑名单、必要限定清单、来源状态分诊表、按 R1 40/R2 30/R3 20/R4 10 落地的判定阈值、异常处置表、句式模板正反例（8 场景）、必要限定 vs 冗余防御判别表、提纲条目处置决策树、起草高频陷阱（机制/文献编造、数值漂移、范围偷扩等）与脚本 v2 判读。脚本 v2 六类预警（新增限定叠加、段首退让、观察性设计因果越界），含具体锚点的疑虑/退让句降为 exempted_candidates 待人工核对出处（防误报误删），--checklist 核对边界清单缺项、--word-range 核对字数；脚本只预警不改写事实，是否保留取决于研究记录。

## 好效果

自造示例（examples/，非正式案例）验证：示例一含非随机设计、阴性结果与三类防御性句式的草稿段，实跑 warnings_by_category={unfounded_doubt:1, strong_claim_then_denial:1, vague_concession:3}、preserved 2 处、boundary_missing=[]、word_count_est=76 在范围内、verdict=revise；示例二走查提纲→分诊→成稿→扫描全流程（待核实疑问未写成缺陷），成稿实跑 warnings 为空、boundary_missing=[]、word_count_est=175、preserved 4 处、verdict=pass。脚本 --self-test 覆盖三类预警、干净文本零预警、锚点豁免候选、限定叠加/段首退让、因果越界按设计触发、清单缺项与字数判定，实跑通过。只写实际做过的验证，不编造分数；平台固定案例（C01—C03）效果待复跑。已知限制：脚本是句式层预警，来源状态分诊与证据力度判断依赖模型读懂研究记录；记录不全时只能写有据主张并声明缺口；exempted_candidates 须人工核对锚点出处，脚本不代替该判断。

迭代记录（2026-12-19，本批强化）：对照题面纠正交付错位——旧版以 draft.md+预警处置为中心，未对齐「交付完整讨论正文、正文不附来源表/自评表、按字数与文体交付」；本轮 SKILL.md 新增「平台执行协议」（ls -R /input 盘点、来源状态分诊表、骨架先落盘、脚本确切命令实跑、必交文件逐项验证、output_contract 自检），输出契约改为 discussion.md+result.text 为主产物、预警台账降为复核记录，并明确与事后清理/触发判断两类相邻任务的区分。references/rules.md 新增来源状态分诊表、按评分公式 T=0.4R+0.2V+0.4S 与 R1–R4 权重落地的判定阈值、异常处置表与复核入口。scripts/defensive_prevention_scan.py 新增字数/段落统计输出并扩充 --self-test。验证：脚本 --self-test 通过，examples/input.json 实跑三类预警齐全、保留标注正确。未编造分数，效果待平台复跑。

迭代记录（2026-12-19，第二轮强化，历史最高 69）：在第一轮对齐交付形态基础上做实质增强——SKILL.md 新增起草前约束单与边界清单文件、字数先分配、逐段起草—扫描—处置回路、成稿回读、强制交付表（交付物/位置/完成标准/证据锚点）、证据力度阶梯（随机/观察性/探索性/定性）与段落模板；references/rules.md 新增句式模板正反例、必要限定 vs 冗余防御判别表、提纲处置决策树、高频陷阱与脚本判读；脚本升级 v2（模式库扩充、限定叠加/段首退让/因果越界三类新预警、锚点误报豁免候选、--design/--checklist/--word-range、verdict 与 warnings_by_category 输出）；examples 新增起草全流程走查。验证：--self-test 通过，examples/input.json 与自造成稿实跑结果如上。未编造分数，效果待平台复跑。

迭代记录（2026-12-19 第三轮，历轮终分 60→69→63，已用 3/5）：做减法——SKILL.md 合并「平台执行协议/执行步骤/质量门/输入盘点/判断规则」重复表述为唯一协议 1–9 步 + 四行索引（13726→10791 字节），保留强制交付表、起草前约束单与边界清单、来源状态分诊、result.json 骨架先落盘、必交文件逐项验证、output_contract 自检；与事后清理/触发范围两类相邻任务的区分保留在触发边界。脚本硬校验：新增无歧义硬预警（空稿/未填标记未填/重复段/正文附来源表·自评表·台账，出现即 verdict=revise），--checklist 匹配空格归一防假缺项，新增 --out 落盘与 --strict 退出码、checks_complete 提示参数未传全；六类措辞预警保持 warning 逐条处置，防误伤必要限定。实跑：--self-test 通过（含硬预警与空格归一断言，p<0.05 不误报未填标记）；examples/input.json 结果不变（warnings 三类、word_count_est=76、verdict=revise）。效果待平台复跑，不编造新分数。
