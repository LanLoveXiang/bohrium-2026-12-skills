# 示例：Nanopublication 生成与校验

> 自造示例，非正式案例。化合物、酶与数值均为虚构，URI 使用保留示例域名 example.org。

## 输入

`input.json`：一条断言（化合物 X 抑制酶 Y，IC50 42 nM，体外）拆为两条三元组——关系三元组 + 带数据类型与单位语义的数值三元组；provenance 含来源、逐字摘录与定位；pubinfo 含 creator/created/license/title。标题保留 `(in vitro)` 限定，不把体外结果泛化。

## 调用

```bash
python3 scripts/nanopub_build.py examples/input.json -o nanopub.trig --report validation.json
```

## 输出要点

- TriG 含 Head/Assertion/Provenance/Pubinfo 四个命名图，Head 以 np:hasAssertion 等谓语闭合引用。
- nanopub 本地标识由断言内容 SHA-256 哈希派生，重复运行不变；报告注明未经注册不是持久标识。
- validation.json 中 errors 为空、publishable 为 true，但 warnings 提示 example.org 命名空间与模板 URI 发布前须替换/映射。
- 若删去 evidence_quote 或 license 重跑，脚本报证据链断裂/pubinfo 缺件且退出码为 1，不宣称可发布。

## 批量模式（正式任务）

正式任务材料含多条关键结论时，把每条断言按相同结构组装为 `{"items":[断言1, 断言2, ...]}`（含 assertion_id、assertion_text、confidence、source_metadata），同一命令运行：脚本拼接全部四图 TriG，报告含 assertion_table、重复断言检测与汇总计数。断言表行数须与 TriG 中 nanopublication 数一致。

## 20 条断言样例集（复用演示）

`examples/sample20.json`：20 条虚构断言的批量样例，覆盖受控词表主要关系、positive/negative/no_evidence 三种极性、数值断言（IC50/效应量/相关系数）、限定条件、direct/indirect 证据与置信度分级。实跑：20 条全部 publishable、errors 0、谓语词表覆盖 20/20、TriG 含 20 个 nanopublication；warnings 仅为 example.org 模板 URI 待映射提示。样例为虚构演示，不是真实文献或正式案例结果；他人可直接替换 items 内容复用到新论文。
