#!/usr/bin/env python3
"""实验设计: 变量表/样本量粗算/全因子运行数/随机化清单 + 有限域/成本/预订/关键路径算术与候选版本对比. 标准库.
可选字段: parameters[{name,value,unit,allowed|min,max,domain_unit}],
cost_items[{item,unit_price,quantity}], budget, bookings[{resource,start,end,step}],
steps[{name,duration,depends_on}], time_window,
candidate_plans[{version, ...同上字段...}]."""
import argparse, csv, io, itertools, json, math, random
Z={0.05:1.96,0.01:2.576,0.1:1.645}; ZP={0.8:0.842,0.9:1.282,0.7:0.524}
def sample_size(delta,sd,alpha=0.05,power=0.8):
    if delta==0 or sd<=0: raise ValueError("delta非零且sd>0")
    z=Z.get(alpha,1.96)+ZP.get(power,0.842)
    return max(2,math.ceil(2*(z*sd/abs(delta))**2))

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

def candidate_review(pl):
    a=arithmetic_block(pl)
    return {"version":pl.get("version"),"feasible":a["feasible_arithmetic"],
      "blockers":a["blockers"],"conditions":a["conditions"],
      "cost_total":a["cost"]["total"],"budget":a["cost"]["budget"],
      "critical_path":(a["critical_path"] or {}).get("duration"),
      "domain_violations":[x for x in a["parameters"] if x["status"] in ("out_of_domain","unit_mismatch")],
      "booking_conflicts":a["booking_conflicts"]}
def build(data):
    factors=data.get("factors",[]) or []
    combos=list(itertools.product(*[f["levels"] for f in factors])) if factors else [()]
    delta=data.get("delta"); sd=data.get("sd")
    if delta is not None and sd:
        n=sample_size(float(delta),float(sd),data.get("alpha",0.05),data.get("power",0.8))
        basis=f"delta={delta}, sd={sd}, alpha={data.get('alpha',0.05)}, power={data.get('power',0.8)}"
        tiers=None
    else:
        tiers={str(d):sample_size(d,1.0) for d in (0.2,0.5,0.8)}
        n=tiers["0.5"]; basis="无先验效应量,按标准化效应量档位粗算,取d=0.5规划值"
    total=len(combos)*n
    seed=int(data.get("seed",42)); rng=random.Random(seed)
    runs=[]
    for ci,combo in enumerate(combos):
        for rep in range(1,n+1):
            runs.append({"group":ci+1,"levels":list(combo),"replicate":rep})
    order=list(range(len(runs))); rng.shuffle(order)
    for pos,idx in enumerate(order,1): runs[idx]["run_order"]=pos
    runs.sort(key=lambda r:r["run_order"])
    return {"question":data.get("question",""),"outcome":data.get("outcome",""),
      "unit":data.get("unit","未声明:须写明独立实验单位"),
      "variables":[{"name":f["name"],"role":"自变量","levels":f["levels"]} for f in factors]
        +[{"name":data.get("outcome",""),"role":"因变量","levels":[]}],
      "groups":len(combos),"n_per_group":n,"total_runs":total,
      "sample_size_basis":basis,"effect_size_tiers":tiers,"random_seed":seed,
      "arithmetic":arithmetic_block(data),
      "candidate_plans":[candidate_review(pl) for pl in data.get("candidate_plans") or []],
      "recommended_version":(sorted([c for c in [candidate_review(pl) for pl in data.get("candidate_plans") or []] if c["feasible"]],
        key=lambda x:(len(x["conditions"]),x["cost_total"],
          x["critical_path"] if x["critical_path"] is not None else 1e18))[0]["version"]
        if any(candidate_review(pl)["feasible"] for pl in data.get("candidate_plans") or []) else None),
      "checklist":["对照:空白/载体/阳性对照逐项判定需要与否并写理由",
        "随机化:按run_order执行,种子已记录","盲法:结局测量盲法或自动读数",
        "区组:按批次/日期/操作者均衡分组","预注册:主要结局/排除标准/统计方法实验前写死",
        "伪重复核查:重复数按独立实验单位计,技术重复单独报告"],
      "runs":runs}
def runs_csv(result,factors):
    buf=io.StringIO(); w=csv.writer(buf)
    w.writerow(["run_order","group"]+[f["name"] for f in factors]+["replicate"])
    for r in result["runs"]:
        w.writerow([r["run_order"],r["group"]]+list(r["levels"])+[r["replicate"]])
    return buf.getvalue()
def self_test():
    assert sample_size(23,8)==2  # 大效应
    assert sample_size(0.5,1.0)==63
    r=build({"factors":[{"name":"A","levels":[0,1]},{"name":"B","levels":[1,2,3]}],
             "delta":10,"sd":8,"outcome":"y"})
    assert r["groups"]==6 and r["total_runs"]==6*r["n_per_group"]
    assert sorted(x["run_order"] for x in r["runs"])==list(range(1,r["total_runs"]+1))
    r2=build({"factors":[{"name":"A","levels":[0,1]}]})
    assert r2["effect_size_tiers"] is not None
    # v2: finite-domain / cost / booking / critical path + candidate comparison
    r3=build({"factors":[{"name":"A","levels":[0,1]}],
      "parameters":[{"name":"T","value":120,"unit":"C","allowed":[80,120,160],"domain_unit":"C"},
                    {"name":"pH","value":9,"unit":"","min":5,"max":8}],
      "cost_items":[{"item":"a","unit_price":10,"quantity":3},
                    {"item":"b","unit_price":None,"quantity":1}],"budget":100,
      "steps":[{"name":"s1","duration":2},{"name":"s2","duration":3,"depends_on":["s1"]}],
      "time_window":6,
      "candidate_plans":[
        {"version":"v1","parameters":[{"name":"T","value":200,"allowed":[80,120,160]}]},
        {"version":"v2","cost_items":[{"item":"a","unit_price":10,"quantity":2}],"budget":100}]})
    a=r3["arithmetic"]
    assert a["cost"]["total"]==30 and a["cost"]["total_is_lower_bound"] is True
    assert a["critical_path"]["duration"]==5 and a["feasible_arithmetic"] is False
    assert any("pH" in b for b in a["blockers"])
    assert r3["recommended_version"]=="v2"
    assert r3["candidate_plans"][0]["feasible"] is False
    print("OK design_builder self-test")
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("input",nargs="?"); ap.add_argument("-o","--output")
    ap.add_argument("--csv",help="同时写运行表CSV路径")
    ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    if a.self_test: self_test(); return
    if not a.input: ap.error("需要输入JSON路径")
    data=json.load(open(a.input,encoding="utf-8")); r=build(data)
    if a.csv: open(a.csv,"w",encoding="utf-8",newline="").write(runs_csv(r,data.get("factors",[])))
    out=json.dumps(r,ensure_ascii=False,indent=2)
    if a.output: open(a.output,"w",encoding="utf-8").write(out+"\n")
    else: print(out)
if __name__=="__main__": main()
