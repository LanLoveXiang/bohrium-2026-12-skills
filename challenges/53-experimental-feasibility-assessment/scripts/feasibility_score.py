#!/usr/bin/env python3
"""可行性审查: 七类判定/资源四状态/有限域与成本预订关键路径算术/版本对比 + 六维量表(辅助). 标准库.
输入可选字段: checks{类别:通过/有条件/不通过/未知} 或 [{category,verdict}],
resources[{name,state}], parameters[{name,value,unit,allowed|min,max,domain_unit}],
cost_items[{item,unit_price,quantity}], budget, bookings[{resource,start,end,step}],
steps[{name,duration,depends_on}], time_window,
plans[{version, ...同上字段...}] 做多版本同口径对比."""
import argparse, json
DIMS=["equipment","reagents","time","personnel","budget","risk"]
LABELS={"equipment":"设备","reagents":"试剂样本","time":"时间","personnel":"人员","budget":"预算","risk":"风险"}
DEFAULT_W={"equipment":0.2,"reagents":0.2,"time":0.2,"personnel":0.15,"budget":0.1,"risk":0.15}

# --- v2 deterministic validation: finite domains / cost / booking / critical path ---
def _num(x):
    try: return float(x)
    except (TypeError,ValueError): return None
def validate_parameters(params):
    out=[]
    for p in params or []:
        name=p.get("name","?"); v=p.get("value"); status="in_domain"; detail=""
        if v is None: status,detail="unknown","参数值缺失"
        elif p.get("unit") is not None and p.get("domain_unit") is not None and p["unit"]!=p["domain_unit"]:
            status,detail="unit_mismatch",f"单位 {p['unit']} 与域单位 {p['domain_unit']} 不一致"
        elif p.get("allowed") is not None:
            if v not in p["allowed"]: status,detail="out_of_domain",f"{v} 不在有限集 {p['allowed']}"
        elif p.get("min") is not None or p.get("max") is not None:
            fv=_num(v)
            if fv is None: status,detail="unknown","参数值非数值"
            elif (p.get("min") is not None and fv<float(p["min"])) or (p.get("max") is not None and fv>float(p["max"])):
                status,detail="out_of_domain",f"{v} 超出 [{p.get('min')},{p.get('max')}]"
            elif fv in (_num(p.get("min")),_num(p.get("max"))): status,detail="boundary","边界值,须复核容差依据"
        else: status,detail="unknown","未给有限域,无法校验"
        out.append({"name":name,"value":v,"unit":p.get("unit"),"status":status,"detail":detail})
    return out
def cost_arithmetic(items,budget):
    rows=[]; total=0.0; unknown=0
    for it in items or []:
        price=_num(it.get("unit_price")); qty=_num(it.get("quantity",1))
        if price is None or qty is None: unknown+=1; sub=None
        else: sub=round(price*qty,4); total+=sub
        rows.append({"item":it.get("item") or it.get("name"),"unit_price":it.get("unit_price"),
                     "quantity":it.get("quantity",1),"subtotal":sub})
    b=_num(budget)
    return {"rows":rows,"total":round(total,4),"total_is_lower_bound":unknown>0,
            "unknown_price_items":unknown,"budget":budget,
            "difference":(round(b-total,4) if b is not None else None),
            "over_budget":(b is not None and total>b)}
def booking_conflicts(bookings):
    conflicts=[]; bs=list(bookings or [])
    for i in range(len(bs)):
        for j in range(i+1,len(bs)):
            a,c=bs[i],bs[j]
            if a.get("resource")!=c.get("resource"): continue
            s1,e1,s2,e2=_num(a.get("start")),_num(a.get("end")),_num(c.get("start")),_num(c.get("end"))
            if None in (s1,e1,s2,e2): continue
            if s1<e2 and s2<e1:
                conflicts.append({"resource":a.get("resource"),"a":a.get("step") or i,
                                  "b":c.get("step") or j,"overlap":[max(s1,s2),min(e1,e2)]})
    return conflicts
def critical_path(steps):
    steps=list(steps or []); by={s.get("name"):s for s in steps}; memo={}; visiting=set()
    def longest(name):
        if name in memo: return memo[name]
        if name in visiting: raise ValueError(f"步骤依赖成环: {name}")
        s=by.get(name)
        if s is None: return (0.0,[])
        visiting.add(name); dur=_num(s.get("duration")) or 0.0; best=(0.0,[])
        for dep in s.get("depends_on") or []:
            cand=longest(dep)
            if cand[0]>best[0]: best=cand
        visiting.discard(name); memo[name]=(best[0]+dur,best[1]+[name]); return memo[name]
    best=(0.0,[])
    for s in steps:
        cand=longest(s.get("name"))
        if cand[0]>best[0]: best=cand
    return {"duration":round(best[0],4),"path":best[1],
            "with_buffer_25pct":round(best[0]*1.25,4)}
def arithmetic_block(d):
    params=validate_parameters(d.get("parameters"))
    cost=cost_arithmetic(d.get("cost_items"),d.get("budget"))
    conflicts=booking_conflicts(d.get("bookings"))
    cp=critical_path(d.get("steps")) if d.get("steps") else None
    window=_num(d.get("time_window"))
    blockers=[]
    for p in params:
        if p["status"] in ("out_of_domain","unit_mismatch"): blockers.append(f"参数 {p['name']}: {p['detail']}")
    if cost["over_budget"]: blockers.append(f"成本合计 {cost['total']} 超预算 {cost['budget']}")
    for c in conflicts: blockers.append(f"预订冲突 {c['resource']}: {c['a']} 与 {c['b']}")
    if cp and window is not None and cp["duration"]>window:
        blockers.append(f"关键路径 {cp['duration']} 超时间窗 {window}")
    conditions=[f"参数 {p['name']} 待确认: {p['detail']}" for p in params if p["status"] in ("boundary","unknown")]
    if cost["unknown_price_items"]: conditions.append("存在未知单价项,成本合计为下限")
    if cp and window is not None and cp["duration"]<=window<cp["with_buffer_25pct"]:
        conditions.append("关键路径含25%余量后超时间窗")
    return {"parameters":params,"cost":cost,"booking_conflicts":conflicts,
            "critical_path":cp,"time_window":d.get("time_window"),
            "blockers":blockers,"conditions":conditions,
            "feasible_arithmetic":not blockers}

CATEGORIES=["假设与变量","对照组","设备材料","时间成本","参数范围","风险与异常","伦理与安全"]
CAT_ALIASES={"hypothesis_variables":"假设与变量","controls":"对照组","equipment_materials":"设备材料",
 "time_cost":"时间成本","parameter_range":"参数范围","risk_anomaly":"风险与异常","ethics_safety":"伦理与安全"}
FAIL={"不通过","fail","failed","blocked"}; COND={"有条件","conditional"}; UNK={"未知","unknown","missing"}
def review_block(d):
    raw=d.get("checks") or {}
    checks={}
    if isinstance(raw,dict):
        for k,v in raw.items(): checks[CAT_ALIASES.get(k,k)]=v
    else:
        for c in raw: checks[CAT_ALIASES.get(c.get("category"),c.get("category"))]=c.get("verdict")
    missing=[c for c in CATEGORIES if c not in checks]
    blockers=[f"{c} 不通过" for c,v in checks.items() if str(v) in FAIL]
    conditions=[f"{c} 有条件/未知,须补齐或满足条件" for c,v in checks.items() if str(v) in COND|UNK]
    if checks: conditions+=[f"{c} 未审查(缺失不等于满足)" for c in missing]
    states={}
    for r in d.get("resources") or []:
        st=r.get("state","未知"); states[st]=states.get(st,0)+1
        if st in ("不具备","not_available"): blockers.append(f"资源不具备: {r.get('name')}")
        elif st in ("未知","unknown"): conditions.append(f"资源状态未知: {r.get('name')}")
    arith=arithmetic_block(d); blockers+=arith["blockers"]; conditions+=arith["conditions"]
    if blockers: verdict="分阶段做" if str(checks.get("伦理与安全")) not in FAIL else "不建议做"
    elif conditions: verdict="有条件可行(改造后可做)"
    elif checks: verdict="可直接做"
    else: verdict=None
    return {"checks":checks,"missing_categories":missing,"resource_states":states,
            "arithmetic":arith,"blockers":blockers,"conditions":conditions,"review_verdict":verdict}
def assess(data):
    scores=data.get("scores",{}) or {}; weights=dict(DEFAULT_W)
    weights.update(data.get("weights",{}) or {})
    unknown=[d for d in DIMS if scores.get(d) is None]
    known=[d for d in DIMS if scores.get(d) is not None]
    for d in known:
        if not (0<=float(scores[d])<=5): raise ValueError(f"{d}分数须在0-5")
    wsum=sum(weights[d] for d in known) or 1
    weighted=round(sum(float(scores[d])*weights[d] for d in known)/wsum,2) if known else None
    bottlenecks=[{"dim":d,"label":LABELS[d],"score":scores[d],
                  "evidence":(data.get("evidence",{}) or {}).get(d,"未提供依据")}
                 for d in known if float(scores[d])<=2]
    critical=[b for b in bottlenecks if b["score"]<=1]
    if weighted is None: verdict="无法判定:六维均无评分"
    elif weighted>=4 and not bottlenecks: verdict="可直接做"
    elif weighted>=3: verdict="改造后可做"
    elif weighted>=2: verdict="分阶段做"
    else: verdict="不建议做"
    if critical and verdict=="可直接做": verdict="改造后可做"
    if unknown and verdict=="可直接做": verdict="改造后可做"
    notes=[]
    if unknown: notes.append("未知维度不计入加权且结论降档: "+",".join(LABELS[d] for d in unknown))
    if critical: notes.append("存在<=1分关键瓶颈,须先解决: "+",".join(b["label"] for b in critical))
    est=data.get("estimated_weeks"); dl=data.get("deadline_weeks")
    schedule=None
    if est is not None:
        schedule={"estimated_weeks":est,"with_buffer_weeks":round(est*1.25,1),"deadline_weeks":dl,
                  "fits_deadline_with_buffer":(dl is not None and est*1.25<=dl)}
    review=review_block(data)
    if review["blockers"] and verdict in ("可直接做","改造后可做"):
        verdict=review["review_verdict"]; notes.append("硬阻塞优先于加权分: "+"; ".join(review["blockers"]))
    elif review["conditions"] and verdict=="可直接做":
        verdict="改造后可做"; notes.append("存在有条件/未知项,结论降为有条件可行")
    plans_review=[]
    for pl in data.get("plans") or []:
        r=review_block(pl)
        plans_review.append({"version":pl.get("version"),"review_verdict":r["review_verdict"],
          "blockers":r["blockers"],"conditions":r["conditions"],"checks":r["checks"],
          "missing_categories":r["missing_categories"],"resource_states":r["resource_states"],
          "cost_total":r["arithmetic"]["cost"]["total"],
          "critical_path":(r["arithmetic"]["critical_path"] or {}).get("duration")})
    feasible=[x for x in plans_review if not x["blockers"]]
    recommended=None
    if feasible:
        recommended=sorted(feasible,key=lambda x:(len(x["conditions"]),x["cost_total"],
            x["critical_path"] if x["critical_path"] is not None else 1e18))[0]["version"]
    return {"plan":data.get("plan",""),"scores":{d:scores.get(d) for d in DIMS},
      "labels":LABELS,"weights":weights,"weighted_score":weighted,
      "unknown_dims":unknown,"bottlenecks":bottlenecks,"verdict":verdict,
      "schedule":schedule,"notes":notes,"review":review,
      "plans_review":plans_review,"recommended_version":recommended}
def self_test():
    r=assess({"scores":{"equipment":4,"reagents":2,"time":3,"personnel":4,"budget":3,"risk":3},
              "estimated_weeks":7,"deadline_weeks":8})
    assert r["verdict"]=="改造后可做" and r["bottlenecks"][0]["dim"]=="reagents"
    assert r["schedule"]["fits_deadline_with_buffer"] is False
    r2=assess({"scores":{d:5 for d in DIMS}}); assert r2["verdict"]=="可直接做"
    r3=assess({"scores":{"equipment":5}}); assert r3["verdict"]!="可直接做"
    # v2: domain/cost/booking/critical-path arithmetic + hard gate over weighted score
    r4=assess({"scores":{d:5 for d in DIMS},
      "checks":{"假设与变量":"通过","对照组":"通过","设备材料":"通过","时间成本":"通过",
                "参数范围":"通过","风险与异常":"通过","伦理与安全":"通过"},
      "parameters":[{"name":"T","value":200,"unit":"C","min":20,"max":160,"domain_unit":"C"}],
      "cost_items":[{"item":"a","unit_price":10,"quantity":3}],"budget":100})
    assert r4["verdict"]=="分阶段做" and any("参数 T" in b for b in r4["review"]["blockers"]), r4
    assert r4["review"]["arithmetic"]["cost"]["total"]==30
    r5=assess({"plans":[
      {"version":"v1","cost_items":[{"item":"a","unit_price":50,"quantity":3}],"budget":100},
      {"version":"v2","cost_items":[{"item":"a","unit_price":10,"quantity":3}],"budget":100,
       "steps":[{"name":"s1","duration":2},{"name":"s2","duration":3,"depends_on":["s1"]},
                {"name":"s3","duration":1}],
       "bookings":[{"resource":"E","start":0,"end":2,"step":"s1"},
                   {"resource":"E","start":1,"end":3,"step":"s3"}]}]})
    assert r5["recommended_version"] is None  # v1 over budget, v2 booking conflict
    r6=assess({"plans":[{"version":"v2","cost_items":[{"item":"a","unit_price":10,"quantity":3}],
      "budget":100,"steps":[{"name":"s1","duration":2},{"name":"s2","duration":3,"depends_on":["s1"]}]}]})
    assert r6["recommended_version"]=="v2" and r6["plans_review"][0]["critical_path"]==5
    print("OK feasibility_score self-test")
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("input",nargs="?"); ap.add_argument("-o","--output")
    ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    if a.self_test: self_test(); return
    if not a.input: ap.error("需要输入JSON路径")
    out=json.dumps(assess(json.load(open(a.input,encoding="utf-8"))),ensure_ascii=False,indent=2)
    if a.output: open(a.output,"w",encoding="utf-8").write(out+"\n")
    else: print(out)
if __name__=="__main__": main()
