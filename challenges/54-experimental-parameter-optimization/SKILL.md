---
name: experimental-parameter-optimization
description: 优化实验参数时使用：生成单因素梯度或正交表设计，整理已有运行数据的极差分析，给出下一轮参数建议与验证要求。
---

# 实验参数优化建议（有限域 + 三候选方案 + 约束/成本算术）

## 平台执行协议（硬性交付流程，先做这个）

平台案例是**有界参数优化**：真实科学来源、组织方给定的前瞻资源/价格/预订合同、**每例 3 个带版本号的候选方案**、有限参数域、真实算术与必备校验。评分看 `/app/output` 落盘的方案比较与推荐是否落在可行域、每条权衡有响应指标与成本口径、整链可复跑。只写经验参数清单、只谈正交表不评三候选、推荐值越界不提示，都等于未交付。**规划数字是前瞻场景算术，不是真实实验室/供应商报价、安全批准或已测未来响应**——措辞必须如此限定。失败如实记录降级产出，不编造。

### 1. 输入盘点：盘点材料，逐字抄录合同（不要假设）
```bash
ls -R /input
cat /input/case.json
ls -la /skills/weekly-skill/scripts/
```
读 case.json、task.md 与全部材料：记 `case_id`（无则看 `id`，都没有填 null 并声明，禁止自造）、`output_contract` 全部字段与必交文件名、研究目标与响应指标（名称/单位/方向/测量方法/可接受波动）、参数清单（名称/单位/有限域或上下限步进/设备量程/材料与安全阈值/互斥关系）、资源合同（机时/耗材/样品/通量、单价与币种、容量、预订时段）、预算与硬阈值、**3 个候选方案各自 plan_id/version/参数值/运行次数**、历史数据（如有）。每条约束记 source（文件+字段/段落定位+原文值）；材料没给的写「未报告」，不凭经验补量程、价格或安全限。科学来源与规划合同分开：论文数值是证据，价格/预订是组织方前瞻合同，两者都不许冒充对方。

### 2. 先落盘 result.json 骨架
```bash
mkdir -p /app/output /app/work
cat > /app/output/result.json <<'JSON'
{"case_id": null, "status": "partial", "result": {}, "evidence": [],
 "uncertainties": ["skeleton: work in progress"], "artifacts": [],
 "log": ["skeleton written before plan evaluation"]}
JSON
ls -la /app/output
```
把 case_id 换成第 1 步读到的值，并按 output_contract 补齐其全部字段（先占位，status=partial）。

### 3. 执行步骤：强制结构化交付表 + 脚本实跑算术（确切命令）
把第 1 步抄录整理成 `/app/work/plan_spec.json`（结构见脚本 docstring：parameters 有限域 domain 或 {min,max,step}+hard_min/hard_max/safety_max、constraints、resources 单价/容量/booking_slots、budgets、hard_thresholds、objectives、candidate_plans 三方案），每个数值带 source。然后实跑：
```bash
python3 /skills/weekly-skill/scripts/plan_evaluator.py /app/work/plan_spec.json --out-dir /app/output
```
脚本做真实算术并写 `plan_evaluation.json`、`candidate_comparison.csv`、`plan_evaluation.md`：逐方案查有限域成员、硬上下限/安全阈值、耦合约束（sum/product/linear/互斥/requires）、逐项成本（量×单价×运行次数，缺价=成本 unknown 绝不记 0）、容量与预订时段、预算与硬阈值，判 verdict=feasible/infeasible/feasibility_unknown（有 unknown 不许称 feasible）；有限域可枚举时报总组合数与可行组合数（超上限明说不穷举）；不可行方案给最近可行修复点（须复评成本/预订/响应才可推荐）；Pareto 前沿只在可行且目标值齐全的方案间算，不自创权重总分。脚本报错：读报错、核对 spec 后重试一次；仍失败记录报错原文并手工逐方案算同一套表，不跳过校验。预测响应只能用案例给的模型/历史数据并标 basis 与不确定度；案例没给响应模型就不预测，只比约束与成本并声明。

### 4. 推荐与搜索策略（结论必须落在可行域）
交付表逐方案列：参数值（带单位）/可行区间/响应口径/成本明细/时长/运行数/verdict 与违规项。推荐只能从 feasible 方案选，或给修复后复评通过的改版（新版本号登记，不覆盖原候选）；三方案全不可行就明说无可行解、指出冲突约束对（如目标温度 vs 材料耐温）与最近修复，不硬推一个越界「最优」。搜索策略写清：初始点依据、下一轮补哪些点（验证运行+围绕推荐的加密/扩围，落在有限域内）、停止判据（预算耗尽/响应改善小于测量波动/硬阈值触发）、每轮如何用上一轮结果调整。需要设计下一批运行时用正交/梯度脚本生成运行表并逐行过 plan_evaluator 同一套约束：
```bash
python3 /skills/weekly-skill/scripts/param_optimizer.py /app/work/optimize_input.json --design -o /app/work/design.json
```
有历史运行数据时同脚本做极差分析（水平均值/极差/排序），最优组合候选标注是否已实测、必须验证运行后才可称最优；单次最佳运行不宣称最优，不外推未测范围。

### 5. 风险/异常/确认项逐项落表
无可行解、约束冲突、数据缺失、设备报错口径、指标互相矛盾、价格/预订合同过期或缺失：逐项写处置（降级/转人工/终止判据）。安全、伦理、设备可用性、专家确认项单列；未经确认的建议不写成可执行事实，安全阈值来自材料不来自经验。假设逐条标注及其影响（改假设结论是否翻转）。

### 6. 必交文件验证 + 缺失补产 + 自检结束
```bash
ls -la /app/output
for f in plan_evaluation.json candidate_comparison.csv plan_evaluation.md optimization.md result.json; do test -s "/app/output/$f" && echo "OK $f" || echo "MISSING $f"; done
python3 -m json.tool /app/output/result.json > /dev/null && echo result.json valid
python3 -m json.tool /app/output/plan_evaluation.json > /dev/null && echo plan_evaluation valid
```
文件名以 output_contract 为准，契约另有指定按契约补产；`optimization.md` 是人读主报告（目标/变量/对照/参数表/三方案比较/推荐与理由/搜索与停止/成本时长/风险确认项），缺则按第 3–5 步补写，不许只交脚本原始输出。补全 result.json：case_id、output_contract 全部字段、status、result{recommended_plan（id+version 或 null+无可行解说明）,plans:[{plan_id,version,verdict,cost,duration_hours,predicted_response}],pareto_front,domain_enumeration,next_runs 摘要,stop_criterion}、evidence（逐条 claim/source=材料文件/locator=字段或段落/quote_or_value=原文值与脚本算术结果，含实际命令输出与最终 ls 清单）、uncertainties（缺价/缺响应模型/假设/待专家确认）、artifacts、log（含实际命令与规则版本 plan-evaluator-2.0）。最后 `ls -la /app/output` 确认 artifacts 与清单一致才结束。

## 触发 / 不触发边界
触发：给定研究目标、参数有限域/约束、资源价格预订合同与候选方案，要求比较、优化或给下一轮参数建议；或给历史运行数据分析最优水平与下一轮设计。
不触发：从零设计整体方案（相邻题）、只判单方案可行性且无参数取舍、要求把规划数字当真实报价/安全批准/实测响应（须纠正口径）、单点数据硬给最优点（先补梯度）。

## 判断规则要点
详见 `references/rules.md`。核心：建议落在真实可行域（有限域+硬约束+安全阈值）；每条权衡有响应指标与成本口径；候选产生/每轮评估/取舍/停止可复核；先筛后优、极差看水平均值不看单次最佳、最优须验证、边界最优提示扩围或声明边界即约束、交互作用不靠主效应设计硬估。

## 质量门
- [ ] 三候选方案逐个 verdict+违规/unknown 明细，推荐在可行域内或明说无可行解
- [ ] 成本逐项量×价×次数可复算，缺价标 unknown 不记 0，币种/单位一致
- [ ] 容量/预订/预算/硬阈值逐项过，安全阈值有材料来源
- [ ] 响应指标口径/方向/测量/不确定度齐全，预测标 basis 非实测
- [ ] 搜索策略含初始点/补点/停止判据，下一轮运行表逐行过约束
- [ ] 规划口径声明（非报价/非安全批准/非实测响应）在报告与 result.json 都有
- [ ] 必交文件逐一验证，result.json 含 output_contract 全部字段

## 异常与不确定性
无可行解：报冲突约束与最近修复，不降硬阈值凑可行。价格/容量缺失：成本 unknown、verdict 不称 feasible。响应模型缺失：只比约束成本。测量误差未知/无重复：极差结论降级为趋势。参数范围未给：不假设经验范围，标未报告并给补数清单。指标矛盾：声明主目标与约束目标，不用单一指标掩盖。

## 输出契约
默认必交（/app/output，契约优先）：`optimization.md`、`plan_evaluation.json`、`candidate_comparison.csv`、`plan_evaluation.md`、`result.json`，有下一轮设计时另交 `next_runs.csv`。result.json 字段见平台协议第 6 步。

## 禁止事项
禁止推荐越界值（设备量程/材料耐温/安全阈值）不提示；禁止缺价记 0、把规划算术写成报价/安全批准/实测响应；禁止单次最佳宣称最优、外推未测范围当已验证；禁止自创权重总分掩盖多目标权衡；禁止删改历史数据；禁止编造量程/价格/引用。
