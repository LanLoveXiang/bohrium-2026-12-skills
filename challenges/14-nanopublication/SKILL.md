---
name: nanopublication
description: Nanopublication 生成与校验：构建 assertion/provenance/pubinfo 三段 RDF 结构并核查证据链完整性
---

# Nanopublication 生成与校验

## 触发 / 不触发边界

触发：用户要求把一条科学断言（某基因与疾病关联、某药物疗效、某材料性质等）做成 nanopublication，或校验已有的 nanopublication 三段结构是否完整、URI 命名是否规范、证据链是否闭合，或把论文中的结论拆成可机读的最小断言单元。

不触发：写论文摘要、做文献综述、构建整张知识图谱（走 15 题）、批量清洗文献元数据（走 13 题）。本 Skill 一次处理一条（或一组同源）断言的最小出版单元，不负责断言本身的科学真伪判定，也不负责向 nanopub 服务器实际发布——产出是可发布的 TriG 文本与校验报告，发布动作需用户另行授权与账号。相邻区分：断言抽取多了变图谱、元数据多了变清洗，边界在「一条断言+其证据+其出版信息」。

## 输入盘点

登记：断言内容（主语/谓语/宾语，或自然语言原句）、证据材料（来源文献、原文摘录、定位页码/段落、实验方法）、作者与时间、拟用命名空间（base URI）。四类缺一不可先行盘点：无证据材料的断言只能产出草稿并标证据链断裂；无命名空间时用模板 URI 并在 uncertainties 声明「未绑定持久命名空间，不可直接发布」。实体与关系是否已有现成 URI（本体术语、数据库标识）逐项登记，没有的先用本地模板 URI 并列出待映射清单，不自创冒充标准本体 URI。

## 执行步骤

1. 断言形式化：把自然语言结论拆为三元组（subject/predicate/object），区分 URI 宾语与字面量宾语（数值/文本），数值带单位与数据类型；一条 nanopub 只承载一条核心断言，复合结论拆多条并互相引用。
2. 证据链登记：provenance 段记录 derivedFrom（来源）、证据摘录、定位、方法或抽取方式；摘录必须逐字来自材料，改写句不算证据。
3. 出版信息登记：pubinfo 段记录 creator、created 时间、license、标题；时间用 ISO 8601，许可缺失时标缺口不默认套用。
4. 脚本生成与校验：把结构化输入写成 JSON，运行 `python3 scripts/nanopub_build.py input.json -o nanopub.trig --report validation.json`。脚本确定性生成 Head/Assertion/Provenance/Pubinfo 四个命名图（TriG 文本），以断言内容哈希生成 nanopub 本地标识，并校验：三元组完整、谓语为 URI、URI 语法合法、provenance 指向 assertion 图、pubinfo 指向 nanopub 本体、证据链字段齐全。
5. 人工复核：核对三元组语义是否忠实于原句（方向、限定词、否定、条件），脚本只能查结构，语义忠实靠人工对照证据摘录逐词检查。
6. 交付说明：注明模板 URI 待替换项、未发布状态、与源文献的关系。

## 判断规则要点

详见 `references/rules.md`。核心：assertion 只放断言本身，证据与方法进 provenance，作者/许可/时间进 pubinfo，三段不串位；限定条件（物种、剂量、样本、统计显著性）是断言的一部分，丢限定等于改断言；URI 模板规范——用自己可控的持久命名空间、标识由内容哈希派生保证可复现、不冒用他人域名与本体命名空间；证据链至少含来源+定位+摘录三件套，缺一标断裂。

## 质量门

- [ ] 四图齐全（Head/Assertion/Provenance/Pubinfo），图间引用闭合
- [ ] 每条三元组主谓宾完整，谓语为合法 URI
- [ ] 证据摘录逐字可回溯到材料定位
- [ ] 限定条件未丢失，否定/条件语义未反转
- [ ] creator/created/license 齐全，时间格式合法
- [ ] 模板 URI 清单已列明，未冒充已注册持久标识
- [ ] 脚本校验报告无 error，或 error 已逐条处置

## 异常与不确定性

实体无标准 URI、关系无合适本体谓语、证据只有二手转述、断言带争议（文献结论冲突）等逐条进 uncertainties：争议断言可照常形式化，但在 provenance 中登记争议来源，不替学术界裁决。输入只有自然语言无结构化字段时，先形式化再请用户确认拆分是否忠实，status 用 partial。校验 error 未修复时不得宣称「可发布」。

## 输出契约

输出到 `/app/output`：`nanopub.trig`（TriG 文本）、`validation.json`（脚本校验报告）、`nanopub_notes.md`（拆分说明、模板 URI 待映射清单）、`result.json`。result.json 字段：case_id（原样回填，缺失填 null 并说明）、result（含 nanopub_id、triple_count、validation errors/warnings 计数）、evidence（断言↔证据摘录↔定位）、status（completed|partial|blocked）、uncertainties、artifacts、log（含脚本调用与规则版本 rules-v1）。

## 禁止事项

禁止捏造证据摘录或定位；禁止丢弃断言的限定条件、否定词与条件从句；禁止冒用他人域名、本体命名空间或伪造 DOI/持久标识；禁止把模板 URI 说成已发布、已注册；禁止在 provenance 中把推断写成实验事实；禁止一条 nanopub 塞入多条无关断言以凑数量；禁止实际向外部服务器发布（无授权与账号时只产出文本）。
