# 专利与技术文献检索：示例

> 自造示例，非正式案例。以下数据为演示脚本行为而虚构，不对应任何真实文献或平台案例。

## 输入

见 `examples/input.json`。

## 调用

```bash
python3 scripts/patent_tools.py examples/input.json output.json
python3 scripts/patent_tools.py --self-test
```

## 输出要点

P1 规范化为 CN118123456A；P1/P2 同申请不同阶段、P2/P3 共享优先权，三件归同一同族；权利要求拆为 3 个要素，其中所述控制器被标记疑似缺乏先行基础。

正式任务中把 input.json 换成真实材料，并按 SKILL.md 的质量门逐项核对后再交付。

## 有限语料检索（input.json 可加 queries/sources/technical_literature）

号码查询与主题查询在 `queries` 中分开声明；脚本输出 query_results（命中档位与筛选判定）、claim_versions、legal_status（无官方来源+查询日期强制 unknown）、authorization（绿/黄/红）。零命中表示本语料未覆盖，不表示专利不存在。
