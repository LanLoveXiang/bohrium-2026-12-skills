# 14 规则：Nanopublication 结构与证据链细则（rules-v2）

## 一、四图结构与职责

标准 nanopublication 由四个命名图组成。Head 图声明本体：`<> a np:Nanopublication; np:hasAssertion <...#assertion>; np:hasProvenance <...#provenance>; np:hasPublicationInfo <...#pubinfo>.` Assertion 图只放断言三元组本身，不放证据、不放作者。Provenance 图描述断言如何得来：prov:wasDerivedFrom 来源、证据摘录与定位、所用方法、抽取者；其主语是 assertion 图 URI。Pubinfo 图描述这条 nanopub 的出版信息：dcterms:creator、dcterms:created、dcterms:license、标题；主语是 nanopub 本体 URI。三段串位是最常见错误：把作者写进 assertion 会让「谁说的」与「断言内容」混杂，机器聚合时无法区分断言与署名；把证据写进 assertion 则污染断言本身。校验时逐图核对主语指向。

## 二、断言形式化

一条 nanopub 一条核心断言。自然语言结论先拆主谓宾：主语与宾语优先用已有实体 URI（基因、疾病、化合物数据库标识），谓语优先用本体关系 URI；没有现成 URI 的用本地模板 URI 并登记待映射清单，禁止自创形似标准本体的 URI（如编造 obo 命名空间下的编号）。宾语为数值时用带数据类型的字面量并另加单位三元组或用带单位的复合结构，裸数值无单位等于不可用。限定条件处理：物种、组织、剂量、样本量、统计口径、实验条件若改变断言真值范围，必须进入 assertion（可用限定节点或附加三元组），只写进 provenance 不够——聚合方只读 assertion 时会得到过度泛化的错误断言。否定与条件：「未发现关联」与「发现无关联」不同，前者是证据缺失、后者是阴性结果，形式化时谓语或极性标记必须区分；「在 X 条件下 A 导致 B」的条件不可丢。复合结论（A 抑制 B 且 B 激活 C）拆为两条 nanopub，provenance 互引同一证据。

## 三、URI 模板规范

命名空间用发布者自己可控的持久域名或机构标识服务；无自有命名空间时用 `https://example.org/nanopub/` 形式的示例模板并显式声明待替换，example.org 是保留示例域名，用它不会冒用他人。本地标识由断言规范化文本的 SHA-256 哈希前 16 位派生：同一断言重复生成得同一标识，便于去重与复现；但须说明这只是本地标识，未经注册不是持久标识（trusty URI 需按其规范对整包内容哈希，本地哈希不等同）。子图 URI 用片段后缀：`#assertion`、`#provenance`、`#pubinfo`、`#head`。URI 内禁止空格与中文直写（需百分号编码或改用哈希标识）；实体模板 URI 形如 `<base>entity/<slug>`，slug 小写连字符。禁止把 DOI 形式（10.xxxx/...）写进未注册的 nanopub 标识冒充已注册。

## 四、证据链完整性

证据三件套缺一即断裂：来源（文献标识或材料文件名）、定位（页码/段落/表号/行号）、逐字摘录。摘录必须能在材料中逐字找到， paraphrase（改写）只能作说明不能作证据。provenance 还应含：得出方式（人工抽取/实验/计算预测/文本挖掘）、时间、执行者；计算预测类断言必须标明是预测而非观测，置信度如有则登记数值与来源。证据与断言强度匹配：单篇小样本研究的断言不得在形式化时升级为普适结论，限定条件里保留样本信息。争议断言：多篇文献结论冲突时，各自形式化并在 provenance 登记冲突文献，不合并、不裁决；聚合层面的可信度判断留给使用者。

## 五、校验清单与分级

error（不修复不可发布）：缺任一命名图、图间引用不闭合、三元组缺主谓宾、谓语非 URI、URI 含空格或非法字符、证据三件套缺件、creator/license 缺失、created 非 ISO 8601。warning（可发布但须声明）：实体/谓语为模板 URI 待映射、命名空间为示例域名、置信度未登记、标题缺失。校验报告逐条给定位（图名+三元组序号），修复后重跑脚本确认 error 清零；语义忠实（方向、极性、限定）脚本查不了，人工对照摘录逐词核对并在 notes 中签字式记录核对结论。

## 六、覆盖与断言粒度判据（拆得细）
先逐段扫描再拆：摘要、结果、讨论、图表注逐段登记覆盖清单，每段要么产出断言 id、要么写明无关键结论（如纯方法描述、过渡句）。只拆一条、跳过整段，都是完整性失败；案例指定范围/条数时从其要求并在覆盖清单声明范围外段落。

粒度判据——一条断言须同时满足：一个主体、一个关系、一个宾语/数值、一个极性、限定条件齐全，能被单独判断真假。
| 情形 | 处置 |
|---|---|
| 并列复合（A 抑制 B 且激活 C） | 拆两条，各自绑定证据（可共用同一摘录） |
| 因果链（A 导致 B，B 导致 C） | 拆两条，provenance 互引；不得压成 A 导致 C（原文未直接断言） |
| 数值结果（效应量/IC50/p 值） | 数值、单位、统计口径、比较基准随断言；裸数值无单位不合格 |
| 条件结论（仅在 X 剂量/物种/亚组下成立） | 条件进 qualifiers 并写进 assertion_text，丢条件=改断言 |
| 阴性结果 | 「发现无关联」polarity=negative；「未发现/未报告」polarity=no_evidence，两者不得混同 |
| 背景常识/引言转述 | 非本文结论的标 background，不与本文结果断言混排；案例要求时才拆并注明来源是被引文献 |
| 过碎拆分（把一个数值结果拆成主体/数值/单位三条） | 合并回一条；凑数量的碎片与整段塞一条同为粒度失败 |

脚本启发式报警：assertion_text 含 ≥2 个并列连接或长度 >280 字符疑似过宽，须人工复核拆分。

## 七、证据最小充分性分级（对得上）
| 等级 | 定义 | 处置 |
|---|---|---|
| direct | 摘录原文直接陈述该断言（含数值与限定） | 正常入表，置信度可 high/medium |
| indirect | 需由原文多处或一步推论得出 | 写明推论步与所用片段，置信度至多 medium |
| missing | 找不到支撑片段 | status=evidence_missing，置信度 low，进异常表；不得编造摘录凑证据 |

最小充分：摘录取能支撑断言的最短完整片段（通常一句或表内一行），不整段复制（脚本对 >600 字符摘录报警）；定位精确到**句子/表格行级**：`p.5, Results para 2`、`p.5, Table 2, row IC50`、`Fig. 3B + p.7 para 1`，只写章节名或「见正文」不合格（脚本报警）。断言数值核对：assertion_text 中每个数值必须出现在摘录中，脚本逐数比对报警；换算/推导值（如由 CI 推 SE）在 confidence_basis 写明推导式与所用原文数值，不冒充原文数值。证据强度与断言强度匹配：单篇小样本/体外结果不得形式化为普适结论，限定里保留样本与场景。跨图表证据双定位（图表号+正文引用段落），图表数值读不准标 approximate。置信度—证据一致性：indirect/missing 不得 high，evidence_missing 不得 high，脚本报警须清零或降级；极性一致性：断言含否定表述而 polarity=positive 须复核（negative=发现无关联，no_evidence=未发现/未报告）。

## 八、关系受控词表映射
谓语优先映射到受控词表（slug），映射保留原词对照；映射不了标 unmapped 并保留原文谓语，不硬套近义关系（associated-with ≠ causes，correlated-with ≠ predicts）。
| 受控词 | 适用 | 易混边界 |
|---|---|---|
| associated-with | 统计关联、共现 | 不蕴含因果 |
| causes / inhibits / activates | 干预或机制证据支持的方向性作用 | 仅相关性数据不得用 causes |
| increases / decreases | 量值升降（带数值与基准） | 与 activates/inhibits 区分：前者是量，后者是功能 |
| binds-to / interacts-with | 分子结合/相互作用 | binds-to 需结合证据 |
| treats / prevents / diagnoses / predicts | 临床或预测用途断言 | 预测性能须带指标与人群限定 |
| correlated-with | 相关系数类结果 | 带 r 值与样本 |
| part-of / located-in / expressed-in | 组成/定位/表达 | 组织与条件限定随行 |
| measured-value / effect-size | 数值型宾语的量纲谓语 | 必须带单位/数据类型 |
| no-association-found | 阴性结果 | 与「未报告」区分 |
| supports / contradicts | 断言间或与既有结论的关系 | 用于争议登记，不替代原断言 |

已有本体 URI（RO、OBO 等）时用本体 URI 并在断言表登记映射；无现成 URI 用模板 URI `<base>rel/<slug>` 并列待映射清单。

## 九、置信度分级与依据
| 等级 | 判据 |
|---|---|
| high | direct 证据、限定完整、数值与口径齐全、来源元数据完整 |
| medium | direct 但限定/样本信息部分缺失，或 indirect 推论一步且片段齐全 |
| low | evidence_missing、证据冲突、图表读数 approximate、来源元数据多项缺失 |

confidence_basis 必填一句话依据（证据类型+样本/限定+缺口），禁止无依据数值置信度（如随手写 0.9）；原文报告置信区间/显著性时原样登记进 qualifiers，不换算成自创分数。

## 十、字段字典（断言表与脚本输入）
脚本批量输入 `{"items":[...]}`，每条字段：`assertion_id`（A1、A2…）、`assertion_text`（单一可验证陈述）、`assertion[]`（subject/predicate/object/object_type/datatype）、`provenance{derived_from, evidence_quote, evidence_type, source_locator, method}`、`pubinfo{creator, created, license, title}`、`confidence{level, basis}`、`source_metadata{title, authors[], year, version, doi_or_id}`、`base_uri`，及表 B 透传字段 `subject_label/predicate_slug/object_or_value/unit/qualifiers[]/polarity/status/source_id`（输入时一并填写，脚本原样透传生成完整断言表行，缺省由首条三元组派生）。限定/极性/证据类型/置信度同时写入 TriG provenance，聚合方只读 TriG 也能看到断言边界。批量报告含 summary（证据类型/置信度/极性/状态分布、谓语词表覆盖、模板 URI 计数、evidence_missing 清单）供增益对照复算。下游按表 B 即可解析，不需清洗 TriG。来源元数据五字段（题名/作者/年份/版本/标识符）缺一在表 A missing_fields 与脚本 warning 中双登记。可复用样例：`examples/sample20.json`（20 条虚构断言，覆盖词表/极性/数值/限定，替换 items 即可复用到新论文）。

## 十一、去重、合并与冲突
同主体-关系-宾语-限定-极性的断言为重复：合并为一条，证据取最完整者，其余证据登记在表 E；脚本以内容哈希检出完全重复。限定不同（如不同剂量/物种）不是重复，各自保留。结论冲突（同关系相反极性或数值矛盾）：各自形式化、互引、status=conflict，不合并、不裁决，provenance 登记冲突来源。同一断言在摘要与正文重复出现时只建一条，定位登记正文处并注摘要亦述。

## 十二、质量检查表（交付前逐项，记入表 D）
| 检查 | 失败处置 |
|---|---|
| granularity：无整段断言、无过碎碎片 | 拆分/合并后重跑脚本 |
| evidence_sufficiency：每条 direct/indirect/missing 已标，摘录逐字可定位 | 补摘录或降级 evidence_missing |
| relation_direction：主客体方向、关系词与原文一致 | 按原文修正，留痕 |
| subject_confusion：主体不是宾语/方法/期刊名误填 | 对照摘录逐词复核 |
| qualifier_retention：物种/剂量/样本/条件/否定未丢 | 补回 qualifiers 与 assertion_text |
| source_completeness：来源五字段齐全或缺口声明 | 补登记或标 missing |
| export_parseable：TriG 四图闭合、断言表行数=nanopub 数、JSON 可解析 | 修 error 重跑，不宣称可发布 |

## 十三、异常处置表
| 异常 | 处置 |
|---|---|
| 扫描版无文本层 | 实际解析/OCR 并声明质量；识别不了的页标 unreadable，该页断言不猜 |
| 原文无法访问/只有摘要 | 证据范围声明为摘要级，断言只拆摘要可支撑者，其余标 missing |
| 证据跨图表 | 图表+正文双定位；读数不准 approximate 并降置信度 |
| 断言无支撑片段 | evidence_missing + low，进异常表，不编造 |
| 断言与证据冲突 | 双报原文，status=conflict，不改断言迁就证据 |
| 字段缺失（作者/年份/许可） | 标 missing，不默认套用；license 缺失时 publishable 降级声明 |
| 材料冲突（多版本不一致） | 以案例指定版本为准并登记版本，另一版本差异进 uncertainties |
| 预印本与正式版并存 | 以案例指定版本为准，version 字段登记；两版数值不同各自标版本，不混用摘录 |
| 表格数值缺单位/口径 | unit 标 missing 并降置信度，不凭常识补单位；裸数值三元组须带 datatype |
| 补充材料中的断言 | 定位写补充文件名+表/图号，source_id 区分正文与补充材料 |
| 非英文原文 | 摘录保留原文语言，assertion_text 可用工作语言但须注译自原文，数值/否定词对照原文核 |
| 同主体-关系多宾语/极性相反 | 脚本 potential_conflicts 单列；各自保留互引标 conflict，人工核对是条件差异还是真冲突 |
| 近重复（同三元组不同限定） | 脚本 near_duplicates 单列；限定不同不是重复，确认后各自保留并在表 E 登记 |
| 复核分歧（方向/极性/限定/证据） | 填表 G review_log；改判后重跑脚本，维持原判写理由，未解决降级进 uncertainties |
