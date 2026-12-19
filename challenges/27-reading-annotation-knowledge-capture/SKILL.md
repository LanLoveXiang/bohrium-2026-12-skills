---
name: reading-annotation-knowledge-capture
description: 把阅读高亮、批注与页码结构化为可溯源的知识卡片并生成复习队列时使用。
---

# 阅读批注与知识沉淀

## 平台执行协议（硬性交付流程，先做这个，不许假设输入是批注 JSON）

平台固定 3 个案例，输入是**真实科研文件/文件库**（文件、目录、别名、版本说明、元数据、检索问题与恢复/索引操作要求以案例实际材料为准），评分看实际跑完"盘点—抽取—结构化—关联—入库/索引—检索复核"的闭环与可复核证据。只把假想的批注导出整理成卡片、只写说明，等于未交付。以下顺序强制，失败降级继续产出，不停工只汇报；不修改 `/input` 原文件，所有操作在 `/app/work` 与 `/app/output` 进行并留记录。

### 1. 定位输入与任务工单（不要假设文件名/形态）
```bash
ls -R /input
cat /input/case.json
ls -la /skills/weekly-skill/scripts/
```
读 case.json 与 task.md：记 `case_id`（无则看 `id`，都没有填 null 并声明）、`output_contract` 全部字段与必交文件名、材料目录、任务要求（组织/元数据/版本/检索问题/恢复与索引操作逐条抄录成工单清单）。材料可能是 PDF/扫描件/Word/网页剪藏/Markdown/元数据表/版本说明/别名文件等混合形态，以 `ls -R` 实际清单为准，不假设有现成批注 JSON。

### 2. 先落盘 result.json 骨架
```bash
mkdir -p /app/output /app/work
cat > /app/output/result.json <<'JSON'
{"case_id": null, "status": "partial", "result": {}, "evidence": [],
 "uncertainties": ["skeleton: work in progress"], "artifacts": [],
 "log": ["skeleton written before inventory"]}
JSON
```
case_id 换成第 1 步读到的值，并按 output_contract 补齐全部字段占位，status=partial。

### 3. 文件库盘点 + 索引 + 检索（确切命令，实际运行）
把案例的检索问题/搜索词逐条以 `--query` 传入（问题原文与检索词都记入 log）：
```bash
python3 /skills/weekly-skill/scripts/library_inventory.py --input-dir /input --out-dir /app/output --query "<检索问题1的检索词>" --query "<检索问题2的检索词>"
```
（材料在子目录时 --input-dir 换成实际材料目录。）产出 inventory.json（每文件路径/目录层级/大小/sha256/mtime/权限/可读/类型/元数据键/损坏与无文本层标记、重复与别名组、版本组、版本说明候选）、annotations_extracted.json、index.json、search_results.json、operations_log.json，输出纳入 result.json evidence。脚本报错：读报错核对路径后重试一次；仍失败记录原文并手工 `find /input -type f` + `sha256sum` 盘点降级，不跳过盘点。

### 4. 按工单逐项实际操作（每条判断锚定证据）
- **组织与元数据**：按题目规则在 /app/output（或契约指定结构）产出目录/文件清单与元数据表，与 inventory 逐文件对应；元数据缺失写 null/未知并标来源，不编造题名作者年份。
- **版本与别名**：同 sha256 不同名=重复/别名组，保留全部路径与映射，不删原件；版本组结合版本说明（行政版本注记以文件内容为准逐字引用）判定新旧与主版本，依据写明；批注来自旧版本时标版本归属，不串到新版。判定不了标冲突待确认。
- **批注抽取**：PDF 批注/高亮、Markdown 高亮、网页 mark、Word/扫描件批注逐条抽取，保留来源文件、页码/行号/坐标、类型（高亮/划线/页边/手写转录）、颜色与标签原样；无文本层扫描件标 OCR 需求与置信度限制，不编造锚点。抽取结果与 annotations_extracted.json 对账，手工补抽的注明方式。
- **笔记结构化**：把批注整理为 `/app/work/annotations.json`（id/source/page/highlight/comment/tags）后运行确切命令：
```bash
python3 /skills/weekly-skill/scripts/annotation_cards.py --input /app/work/annotations.json --output /app/output/cards.json --markdown /app/output/cards.md
```
逐卡三层分离（原文摘录逐字+定位/批注原话/加工理解新写标日期），每条论断指到支撑原文片段；疑问卡不编答案。
- **知识关联**：批注—笔记—文献—作者—方法—项目关联逐条写依据（同术语不够：须同方法/同结论/引用/矛盾等可解释依据），控制过度连接，无依据不连；重复下载与版本分裂先归并再关联。
- **检索与问题回答**：每个检索问题用 index 实际检索（search_results.json 为据），答案逐条引用命中文件+页码/行号+片段；无命中如实写无命中与已试检索词，不编造答案；召回不足/误召回写处理（扩词/限定字段/人工复核）。
- **恢复与索引操作**：工单要求的恢复（索引重建、别名映射恢复、损坏/缺失文件处置）在副本上实际执行并记 operations_log：做了什么、依据、结果、失败与恢复方式；跳过/冲突/无权限逐条记录，不把未完成写成完成。

### 5. 必交文件验证 + 缺失补产 + 自检结束
```bash
ls -la /app/output
for f in result.json inventory.json index.json cards.md cards.json; do test -s "/app/output/$f" && echo "OK $f" || echo "MISSING $f"; done
python3 -m json.tool /app/output/result.json > /dev/null && echo result.json valid
```
必交以 output_contract 为准，契约未指定时至少交 result.json、inventory.json（清单/元数据/版本关系）、cards.md+cards.json（结构化笔记）、index.json+search_results.json（检索入口与实测）、operations_log.json（操作/失败/恢复记录）。缺失当场补产（无批注材料时 cards 写明零批注与盘点依据，不编造卡片）。对账：文件数=清单行数、批注数=卡片来源+合并+孤儿、每问题有检索记录。补全 result.json：case_id、output_contract 全部字段、status、result（文件/批注/卡片/重复/版本组/疑问/检索命中计数）、evidence（逐结论 claim/source/locator=文件+页码行号/quote_or_value，含脚本输出与最终 ls 清单）、uncertainties、artifacts、log（实际命令、规则版本、跳过失败恢复）。最后 `ls -la /app/output` 确认一致才结束。


## 触发 / 不触发
- 触发：给出真实科研文件/文件库（含 PDF/扫描件/Word/网页/Markdown/元数据/版本说明/别名）或阅读器导出，要求盘点组织、批注抽取、笔记结构化、知识关联、建索引检索、版本/重复处置或恢复操作。
- 不触发：对整篇文献做综述综合（多文档综合）；只问答知识库（知识库问答）；要求代写读后感而无批注材料。无批注只有原文时，先说明这将变成摘要任务，与批注沉淀的溯源要求不同，确认后再做。
- 相邻区分：高亮是原文证据，评论是读者观点，卡片是加工产物；三层必须分开标注，混写会让日后无法分辨“作者说的”与“我以为的”。

## 输入盘点
盘点：来源文献（题名/作者/年份）、批注条数、字段完整度（高亮原文/评论/页码/章节/标签/时间）、导出格式与编码、是否有重复导出。页码体系须确认：PDF 页码与书内页码常差一个偏移，记录偏移量或声明未知。评论为空的纯高亮、只有评论无高亮的条目分别计数，两者加工方式不同。用户目标（考试复习/写作素材/课题积累）决定卡片粒度与复习节奏，先确认。

## 执行步骤
1. 原样登记全部批注（id、来源、页码、高亮、评论），原始导出不覆盖；条数对账。
2. 先按平台协议运行 library_inventory.py 盘点真实文件库并抽取批注，再把批注整理为 annotations.json 运行 `/skills/weekly-skill/scripts/annotation_cards.py --input /app/work/annotations.json --output /app/output/cards.json --markdown /app/output/cards.md`：去重合并、分类、卡片与复习队列、孤儿隔离。
3. 逐卡加工：正面写可自测的问题或概念名，背面分三栏——原文摘录（逐字+页码）、我的批注（原话保留）、加工理解（本次新增，标注日期）。加工理解不得冒充原文。
4. 疑问类卡片单独成队：未解决疑问列清单并标注需查的来源，不自行编答案填平。
5. 按重要性/难度排复习队列：新卡首复习、疑问卡、与课题直接相关卡优先；给出间隔序列与每日量上限，避免一天塞完。
6. 汇总：批注总数、去重数、卡片数、孤儿数、疑问数，数字闭合。

## 判断规则要点
见 references/rules.md。核心：摘录逐字、批注原话、理解新写，三层分离；同段重复高亮合并但保留各次批注；无页码批注不编页码，标定位缺失；卡片一张一个知识点，过长高亮拆卡并共享定位；复习间隔是建议参数，按遗忘与考试日期调整，不宣称科学定值。

## 质量门
- [ ] 每张卡可回溯到来源+页码（或明确标定位缺失），摘录逐字。
- [ ] 原文/批注/理解三层标注清楚，无观点冒充原文。
- [ ] 批注总数 = 卡片来源数 + 合并数 + 孤儿数，闭合。
- [ ] 疑问卡未被编造答案填平，未解决清单完整。
- [ ] 复习队列有日期与每日上限，总量与卡片数一致。

## 异常与不确定性
页码偏移未知、导出乱码、高亮跨页截断、评论指代不明（“这里不对”不知指哪）时逐条标 uncertainties 并进孤儿/待确认队，不猜测补全。同一高亮多条矛盾批注并列保留，标注认识变化时间线而非删旧留新。

## 输出契约
平台必交（落盘 /app/output，文件名以 output_contract 为准）：result.json、inventory.json（文件清单/元数据/版本与别名关系/哈希权限）、cards.md+cards.json（结构化笔记+疑问清单，复习队列为附带）、index.json+search_results.json（可检索入口与问题实测）、operations_log.json（操作/跳过/冲突/失败/恢复记录）。result.json：case_id 原样回填且含 output_contract 全部字段、result（文件/批注/卡片/合并/孤儿/疑问/重复组/版本组/检索命中计数）、evidence（逐结论来源文件+页码/行号+摘录）、status、uncertainties、artifacts、log。

## 禁止事项
禁止改写摘录冒充原文；禁止把读者批注写成作者观点或反之；禁止编造页码、章节、来源；禁止删掉矛盾的旧批注只留新结论；禁止为疑问卡编造答案；禁止把复习间隔宣称为保证记忆效果的定值。
