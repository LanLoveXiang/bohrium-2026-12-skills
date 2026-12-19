#!/usr/bin/env python3
"""异常分析: IQR/z分数/MAD修正z分数 + 敏感性分析. 标记不等于删除."""
import argparse, json, math, statistics
def quantile(sorted_vals,q):
    if len(sorted_vals)==1: return sorted_vals[0]
    pos=q*(len(sorted_vals)-1); lo=int(math.floor(pos)); hi=int(math.ceil(pos))
    if lo==hi: return sorted_vals[lo]
    return sorted_vals[lo]+(sorted_vals[hi]-sorted_vals[lo])*(pos-lo)
def analyze(values):
    vals=[float(v) for v in values]; n=len(vals); s=sorted(vals)
    mean=statistics.fmean(vals); sd=statistics.pstdev(vals) if n>1 else 0.0
    med=statistics.median(vals)
    q1,q3=quantile(s,0.25),quantile(s,0.75); iqr=q3-q1
    mad=statistics.median([abs(v-med) for v in vals])
    points=[]
    for i,v in enumerate(vals):
        z=(v-mean)/sd if sd else 0.0
        mz=0.6745*(v-med)/mad if mad else 0.0
        flags=[]
        if iqr and (v<q1-1.5*iqr or v>q3+1.5*iqr): flags.append("IQR")
        if abs(z)>3: flags.append("z>3")
        if abs(mz)>3.5: flags.append("modified_z>3.5")
        points.append({"index":i,"value":v,"z":round(z,3),"modified_z":round(mz,3),
          "flags":flags,"strength":"strong" if len(flags)>=2 else ("weak" if flags else "none"),
          "disposition":"保留并复查(默认);删除须独立过程证据并报告"})
    flagged=[p for p in points if p["flags"]]
    kept=[p["value"] for p in points if not p["flags"]]
    sens={"all":{"n":n,"mean":round(mean,4),"sd":round(sd,4)},
          "without_flagged":{"n":len(kept),
            "mean":round(statistics.fmean(kept),4) if kept else None,
            "sd":round(statistics.pstdev(kept),4) if len(kept)>1 else None}}
    return {"n":n,"mean":round(mean,4),"sd":round(sd,4),"median":med,
      "q1":q1,"q3":q3,"iqr":round(iqr,4),"mad":mad,
      "small_sample_warning":n<8,"points":points,"flagged":flagged,
      "sensitivity":sens,
      "attribution_checklist":["录入/单位/编号核对","仪器校准与量程","样本污染/降解/批次","操作顺序与条件偏差","真实极端(须复测验证)"]}
def self_test():
    r=analyze([62,64,63,65,64,63,62,64,18,63])
    assert len(r["flagged"])==1 and r["flagged"][0]["index"]==8
    assert r["sensitivity"]["without_flagged"]["mean"]>r["sensitivity"]["all"]["mean"]
    r2=analyze([1,2,3]); assert r2["small_sample_warning"]
    print("OK anomaly_check self-test")
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("input",nargs="?"); ap.add_argument("-o","--output")
    ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    if a.self_test: self_test(); return
    if not a.input: ap.error("需要输入JSON路径")
    data=json.load(open(a.input,encoding="utf-8"))
    if "groups" in data:
        result={g:analyze(v) for g,v in data["groups"].items()}
    else:
        result=analyze(data["values"]); result["unit"]=data.get("unit","")
        result["expected"]=data.get("expected"); result["notes"]=data.get("notes","")
    out=json.dumps(result,ensure_ascii=False,indent=2)
    if a.output: open(a.output,"w",encoding="utf-8").write(out+"\n")
    else: print(out)
if __name__=="__main__": main()
