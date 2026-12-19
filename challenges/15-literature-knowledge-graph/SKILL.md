---
name: literature-knowledge-graph
description: 文献知识图谱构建：校验实体-关系抽取表、关系方向与证据句定位，报告孤立节点与图谱统计
---

# 文献知识图谱构建（双篇、证据绑定、可查询）

## 平台执行协议（硬性交付流程，先做这个）

平台给的是**两篇独立、真实的论文**，评分看 `/app/output` 实际落盘的同一图谱（两篇节点/关系/来源都在）、至少 3 个**实际执行**的查询结果、跨篇合并/不合并台账。只写抽取计划、只交单篇图、把同篇 JSON+Markdown 当两篇、或查询只列问题不跑，都等于未交付。失败如实记录并降级继续产出，不停工只汇报，不编造。

### 1. 输入盘点：先认清两篇各自是谁
```bash
ls -R /input
cat /input/case.json
ls -la /skills/weekly-skill/scripts/
```
逐个打开实际文件（不要按文件名猜内容）：`corpus-manifest.json`（各篇 DOI/作者/来源哈希/许可证）、`material.json`（两篇正文段落汇总索引）、`primary-material.json`（第一篇）、`secondary-material.json`（第二篇）、`secondary-publisher.xml`（公式/上下标核对用，如有）。**根 DOI/title/authors 只属于第一篇，绝不套到第二篇**；第二篇的书目信息从 manifest/secondary 自身取，取不到写「未报告」。为两篇各定一个稳定 `source_id`（如 manifest 给的标识，否则 `primary`/`secondary` 并在 result.json 说明映射）。记 `case_id`（无则看 `id`，都没有填 null 并声明，禁止自造）与 `output_contract` 全部字段、必交文件名。位置一律是组织方 **JATS paragraph_id，不是 PDF 页码**；本包无 PDF 页码，禁止把自建「page 1」称原 PDF 页。正文行内公式/上下标已被线性化，关键公式回 `secondary-publisher.xml` 核对并注明；无图像像素、补充附件、底层临床/实验数据，不推断其中数值。

### 2. 先落盘 result.json 骨架
```bash
mkdir -p /app/output /app/work
cat > /app/output/result.json <<'JSON'
{"case_id": null, "status": "partial", "result": {}, "evidence": [],
 "uncertainties": ["skeleton: work in progress"], "artifacts": [],
 "log": ["skeleton written before graph extraction"]}
JSON
ls -la /app/output
```
把 case_id 换成第 1 步读到的值，并按 output_contract 补齐其全部字段（先占位，status=partial）。

### 3. 执行步骤：结构化交付表逐篇抽取，节点/边全部证据锚定
先定 schema 再抽：实体类型只用 Researcher/Material/Method/Task/Metric/Conclusion/Dataset/Model/Sample/Other；关系谓语用 uses/compares/outperforms/supports/contradicts/associated_with 等并写方向约定与对称性。**两篇分别抽、同一图谱呈现**：每个实质节点至少一条 mention、每条边至少一条 evidence，字段固定 `source_id + paragraph_id + 原文短引（逐字）`，另记 surface（原文表述）、attribution（author_claim 作者自述 / reported_other 转述他人 / background）、关系 conditions（原文适用条件，未报告写「not reported in source」）、evidence_strength（direct/reported/inferred/weak）。共现、综述转述、推测不得写成直接证据；谓语强度不超原文（「相关」≠ causes，「可能」保留 hedged 标记）。抽取表写 `/app/work/graph.json`，结构见脚本 docstring：`sources/entities/relations/merge_decisions/queries`。

### 4. 跨篇对齐台账（合并与不合并都要有据）
逐个登记跨篇候选同一概念（同名/别名/缩写/大小写变体）到 `merge_decisions`：decision 只能 merged/kept_separate/undecided。merged 必须写 basis（同一对象的证据，如全称展开、唯一标识、定义一致）；kept_separate 必须写 conflicts（不同样品/模型实例/数据集/实验条件/定义不同）；拿不准写 undecided 并说明缺什么。**不强迫每个别名都合并；相同通用方法/材料术语不代表同一物理样品、模型实例、数据集或实验条件；不得把两篇的条件、样本、数值结果合成一个结论或一条无依据的跨篇边**（跨篇边须填 cross_source_basis 并保留两边各自条件）。同名异义拆分加限定；实例与类别（is_a）不合并。源内冲突、未报告项原样保留进 uncertainties，不抹平。

### 5. 至少 3 个真实查询，脚本实跑（确切命令）
在 graph.json 的 `queries` 写至少 3 个针对本图谱的真实问题（neighbors/relation/path/entity_search 混搭，至少一个跨篇或查证据的问题），然后实跑：
```bash
python3 /skills/weekly-skill/scripts/kg_query.py /app/work/graph.json --out-dir /app/output
python3 /skills/weekly-skill/scripts/kg_validate.py /app/work/kg_input.json -o /app/output/validation_report.json --md /app/work/validation.md
```
`kg_query.py` 校验每节点/边 provenance（source_id/paragraph_id/quote 齐全、source_id 已知、无页码冒充、跨篇边有 basis、合并有据）、执行查询并写 `graph.json`、`nodes.csv`、`edges.csv`、`query_results.json`、`merge_ledger.json`、`graph_report.md` 到 /app/output；查询结果含结果子图、支撑证据、无法确定部分（weak/inferred 边、undecided 合并、无路径≠无关系）。`kg_input.json` 是把 entities/relations/schema 映射成校验脚本格式（evidence_sentence=quote、source=source_id、locator=paragraph_id）的副本，用于方向/重复/孤立节点复核。脚本报错：读报错、修 graph.json 后重试一次；仍失败记录报错原文并手工逐项核对 provenance 与查询，不跳过。校验问题逐条处置（改方向/拆分/降级待核/保留写理由），处置后重跑到问题清零或只剩已声明保留项；不自动删点删边。

### 6. 必交文件验证 + 缺失补产 + 自检结束
```bash
ls -la /app/output
for f in graph.json nodes.csv edges.csv query_results.json merge_ledger.json graph_report.md result.json; do test -s "/app/output/$f" && echo "OK $f" || echo "MISSING $f"; done
python3 -m json.tool /app/output/result.json > /dev/null && echo result.json valid
python3 -m json.tool /app/output/query_results.json > /dev/null && echo query_results valid
```
文件名以 output_contract 为准，契约另有指定时按契约改名/补产，上表为默认必交集。缺任何一项当场补产（缺查询结果就补 queries 重跑脚本；缺台账就按第 4 步补写），不许只在 result.json 写「缺失」结束。补全 result.json：case_id、output_contract 全部字段、status、result{sources（各自 DOI/title/authors，未报告注明）,node_count,edge_count,nodes_by_source,edges_by_source,queries_executed,merge_decisions 计数（merged/kept_separate/undecided）,validation_issue_types}、evidence（逐条 claim/source=source_id/locator=paragraph_id/quote_or_value=原文短引，含脚本实际命令与输出摘要、最终 ls 清单）、uncertainties（未报告/源内冲突/公式线性化/无图像与底层数据等边界）、artifacts（实际文件清单）、log（含实际命令与规则版本 kg-query-2.0/rules-v1）。最后 `ls -la /app/output` 确认 artifacts 与清单一致才结束。

## 触发 / 不触发边界
触发：给一批（本平台为两篇）论文要求抽实体与关系建可查询图谱、做别名归一/来源绑定/增量更新，或已有抽取表要求校验方向、证据、重复与孤立。节点是领域实体（研究者/材料/方法/任务/指标/结论等），边是带证据的关系；无证据的边不进图，只进待核清单。
不触发：只写综述叙事；引文网络计量（节点是论文）；单条断言 nanopublication、批量清洗元数据字段（相邻题）；凭常识补全论文未出现的概念节点。

## 判断规则要点
详见 `references/rules.md`。核心：抽得准（实体真实出现在论文）、连得对（类型/方向/条件与原文一致）、对得齐（别名归一有据、不错合并）、查得到回得去（查询实跑、节点边回 paragraph_id+短引）。去重先实体后关系；孤立节点单列不自动删；图谱统计只描述本图谱，不外推领域重要性；增量加新论文时保留既有节点 id，新增/合并/冲突逐项登记。

## 质量门
- [ ] 两篇各自 source_id/书目信息分开，根 DOI 未套第二篇
- [ ] 每实质节点/边有 source_id+paragraph_id+逐字短引，无页码冒充
- [ ] 跨篇候选逐个有 merged/kept_separate/undecided 台账，合并有 basis、不合并有 conflicts
- [ ] 未把两篇条件/样本/数值合成一结论，同术语未默认同一实例
- [ ] ≥3 查询脚本实跑，结果子图+证据+无法确定部分落盘
- [ ] kg_validate 复核已跑，重复/方向/孤立逐条处置
- [ ] 必交文件逐一验证存在非空，result.json 含 output_contract 全部字段

## 异常与不确定性
文献缺失/某篇无法解析：已解析篇照常建图，缺失篇在 status=partial 与 uncertainties 明说，不拿另一篇内容顶替。实体同名、关系证据冲突、查询无结果：分别登记为 kept_separate/undecided、冲突边并存标注、无路径如实报告，不强行合并或造边。公式线性化导致符号不确定：回 publisher XML 核对，仍不确定标 weak 并声明。schema 自拟时声明并 status 不高于 partial（除非案例认可）。

## 输出契约
默认必交（/app/output，契约优先）：`graph.json`、`nodes.csv`、`edges.csv`（含 source_id/paragraph_id/quote 列）、`query_results.json`、`merge_ledger.json`、`graph_report.md`、`validation_report.json`、`result.json`。result.json 字段见平台协议第 6 步；evidence 每条锚定 source_id+paragraph_id+短引。

## 禁止事项
禁止无证据造节点/边；禁止共现/转述/推测写成直接证据或因果强谓语；禁止强迫别名合并、静默合并同名实体、删孤立节点掩盖问题；禁止把两篇条件样本数值合成一结论；禁止页码冒充 paragraph_id、根书目信息套第二篇；禁止编造标准标识（数据库 ID）冒充已对齐本体；禁止只列查询问题不实跑。
