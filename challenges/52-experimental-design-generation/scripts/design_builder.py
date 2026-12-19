#!/usr/bin/env python3
"""实验设计: 变量表/样本量粗算/全因子运行数/随机化清单. 标准库."""
import argparse, csv, io, itertools, json, math, random
Z={0.05:1.96,0.01:2.576,0.1:1.645}; ZP={0.8:0.842,0.9:1.282,0.7:0.524}
def sample_size(delta,sd,alpha=0.05,power=0.8):
    if delta==0 or sd<=0: raise ValueError("delta非零且sd>0")
    z=Z.get(alpha,1.96)+ZP.get(power,0.842)
    return max(2,math.ceil(2*(z*sd/abs(delta))**2))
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
