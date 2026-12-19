# 多数据库联合检索：提交说明

## 好任务

好任务：多库价值不在检出总数而在合并后剩多少、每库独贡献什么；要求去重可审计、来源价值可量化。

## 好作品

好作品：DOI/题名双通道去重、合并簇台账、重叠矩阵与独有贡献表；同题不同 DOI 的危险合并被拦截成交人工裁定。

## 好效果

好效果（真实迭代数据）：平台终分首轮 68.67 → 第二轮 72（已交 2 次），涨分来自新增平台执行协议（先盘点真实响应、骨架先落盘、逐库留痕、脚本实跑入 evidence、八张强制表与算术闭合自检）。本轮继续补强（见下），目标 ≥75，未提交前不宣称新分数。后续筛选面对一份无重复清单；某库为何保留、某条为何只剩一条都有据可答；预印本与正式版不被悄悄算错。

配套确定性脚本位于 `scripts/`，支持 `--self-test` 自检；判断细则见 `references/rules.md`，自造示例见 `examples/`。

本轮迭代记录（2026-12-19）：SKILL.md 正文最前新增「平台执行协议」——先读 /input/case.json 与各来源真实响应材料、result.json 骨架先落盘 /app/output、逐库记录实际查询式与状态（失败/空结果不静默冒充覆盖、既有响应不宣称实时覆盖/最新/新颖性）、dedup_sources.py 在字段映射后实际运行且合并簇/矩阵/冲突纳入 evidence、八张强制结构化表（来源查询/字段映射/合并记录字段级出处/冲突仲裁/覆盖汇总/参考文献图迭代/增量导入状态/异常）、结束前自检清单（算术闭合、矩阵可复算、JSON 可解析）。references/rules.md 新增字段映射表与完整率（missing/unknown/not_in_source 三分）、合并取值优先级与字段级出处、冲突仲裁与复核入口、覆盖边界/参考文献图/增量导入幂等对账、异常处置表。自测：脚本 --self-test 通过，示例实跑 input 3 → deduped 2、重叠矩阵与独有贡献与示例说明一致。未改 frontmatter、GITHUB_URL.txt 与脚本。

### 本轮迭代记录（72 后，第三轮补强）

- 脚本健壮性与台账化：dedup_sources.py 年份归一（"2024 Jan"/"e-pub 2023" 抽 4 位年，原值不改写）、作者字符串形态兼容，修复字符串年份参与比较会崩溃的问题；fuzzy 合并记录具体分数（fuzzy_merges，0.92–0.97 标 needs_review）；同 DOI 异题名新增 same_doi_different_title 冲突类型（合并但保留 member_ids 可拆回）；每条合并记录新增 canonical_id 与 field_provenance（关键字段逐字段出处 source+member_id）；输出新增 field_completeness_by_source、incomplete_records、unknown_source_count、within_source_duplicate_clusters、arithmetic_check（输入=去重后+移除、member_ids 全覆盖）；canonical 与簇确定性排序，同输入重跑结果不变。
- SKILL.md 新增逐库检索式台账（概念块/主题词转译/逐字执行式/分页截断/额度）、去重台账、筛选排序依据表、增益对照记录表、复核入口与基础方案边界；rules.md 新增查询式逐库转译、分页额度截断、筛选排序依据粒度、去重抽查与库内重复、增益记录口径。
- 验证（真实运行）：脚本 --self-test 通过（新增字符串年份/字段出处/完整率/残缺清单/算术闭合断言）；示例实跑 input 3 → deduped 2、重叠矩阵与独有贡献与示例一致。未改 frontmatter 与 GITHUB_URL.txt，包内仍只含文本文件。

### 本轮迭代记录（做减法与确定性，2026-12-19）

- SKILL.md 精简：12559 → 8449 字节（-32.7%）。删去与平台执行协议重复的正文段落（输入盘点、执行步骤、质量门、异常与不确定性、逐库/去重台账补全节），合并为单一协议+判断规则要点+输出契约；保留骨架先落盘、逐库留痕、脚本实跑、全部强制交付表（逐库检索式台账、字段映射、合并记录/去重台账、冲突仲裁、覆盖汇总、参考文献图迭代、增量导入、筛选排序依据、异常表）、结束前自检与 result.json 全部字段要求，未新增流程。
- 脚本硬校验：dedup_sources.py 新增每条合并记录的确定性 `dedup_key` 与 `validation {ok, errors, warnings, checks}`——输入缺/重 id 为 error、缺 source 为 warning，计数闭合（member_ids 全覆盖且唯一、per_source+unknown=输入、矩阵对角线、簇成员数）、dedup_key 唯一、簇内不混不同 DOI、sources=成员来源并集、field_provenance 成员/来源一致性逐项机检；`--strict` 时校验不通过退出码为 1（输出仍写出）。rules.md 与示例同步说明。
- 验证（真实运行）：`--self-test` 通过（含新增硬校验断言）；示例实跑 input 3 → deduped 2、`validation.ok=true`、`--strict` 退出码 0；构造重复 id 输入验证 `--strict` 退出码为 1 并报明错误。未改 frontmatter 与 GITHUB_URL.txt，包内只含文本文件。本轮分数待平台复测，不预估。
