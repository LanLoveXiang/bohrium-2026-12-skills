# 专利与技术文献检索：提交说明

## 好任务

好任务：专利检索的坑在计数口径——同族多件、同申请多阶段极易把一项技术数成多项；任务要求先规范化号码、按同族归组、再拆权利要求要素，整理口径先于结论。

## 好作品

好作品：号码规范化、同族分组与权利要求要素拆解三合一脚本，模糊限定词与先行基础问题自动标记；每组分组都有依据可查。

## 好效果

好效果：技术布局按同族与覆盖国家汇报而非虚增件数；权利要求保护要素一表看清且风险点被标出；边界声明清楚，不越界冒充法律意见。

配套确定性脚本位于 `scripts/`，支持 `--self-test` 自检；判断细则见 `references/rules.md`，自造示例见 `examples/`。

### 本轮迭代记录（首轮 65 后）

- 错位纠正：首轮包只做「给定专利清单整理」（规范化/同族/要素拆解），未覆盖题面的有限语料检索本体：号码与主题两类查询、筛选判定与遗漏说明、影印件/对比论文定位、权利要求多版本、官方法律状态未知、观察关联非穷尽同族、授权分级。本轮补齐这些判断类型。
- scripts/patent_tools.py 扩展：run_queries（号码查询分 exact/same_application_diff_kind/priority 三档、主题查询关键词+分类号双路评分与 include/uncertain 筛选、零命中=语料未覆盖）、claim_versions（逐版并列、equal_scope_assumed=false、WO OCR 边界）、legal_status_table（无官方来源+查询日期强制 unknown）、authorization_grading（绿/黄/红与能力降级）、corpus_scope 口径声明。
- SKILL.md 新增平台执行协议（定位语料、骨架先落盘、检索结果表+证据锚定、确切脚本命令、计数对账、output_contract 自检）；rules.md 新增有限语料检索口径、版本与 OCR 边界、法律状态与授权处置表、停止规则。
- 验证（真实运行）：`python3 scripts/patent_tools.py --self-test` 通过，含号码精确命中、零命中表述、法律状态强制 unknown、授权绿/红分级、版本不等同断言；示例 input.json 实际运行产出结构核对。未编造平台分数。
