#!/usr/bin/env python3
"""可行性六维量表: 加权分/瓶颈识别/结论档位. 标准库."""
import argparse, json
DIMS=["equipment","reagents","time","personnel","budget","risk"]
LABELS={"equipment":"设备","reagents":"试剂样本","time":"时间","personnel":"人员","budget":"预算","risk":"风险"}
DEFAULT_W={"equipment":0.2,"reagents":0.2,"time":0.2,"personnel":0.15,"budget":0.1,"risk":0.15}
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
    return {"plan":data.get("plan",""),"scores":{d:scores.get(d) for d in DIMS},
      "labels":LABELS,"weights":weights,"weighted_score":weighted,
      "unknown_dims":unknown,"bottlenecks":bottlenecks,"verdict":verdict,
      "schedule":schedule,"notes":notes}
def self_test():
    r=assess({"scores":{"equipment":4,"reagents":2,"time":3,"personnel":4,"budget":3,"risk":3},
              "estimated_weeks":7,"deadline_weeks":8})
    assert r["verdict"]=="改造后可做" and r["bottlenecks"][0]["dim"]=="reagents"
    assert r["schedule"]["fits_deadline_with_buffer"] is False
    r2=assess({"scores":{d:5 for d in DIMS}}); assert r2["verdict"]=="可直接做"
    r3=assess({"scores":{"equipment":5}}); assert r3["verdict"]!="可直接做"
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
