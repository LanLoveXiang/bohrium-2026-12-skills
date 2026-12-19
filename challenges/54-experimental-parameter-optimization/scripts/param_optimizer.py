#!/usr/bin/env python3
"""参数优化: 正交表/单因素梯度/极差分析. 标准库."""
import argparse, json
L9=[[1,1,1,1],[1,2,2,2],[1,3,3,3],[2,1,2,3],[2,2,3,1],[2,3,1,2],[3,1,3,2],[3,2,1,3],[3,3,2,1]]
L8=[[1,1,1,1,1,1,1],[1,1,1,2,2,2,2],[1,2,2,1,1,2,2],[1,2,2,2,2,1,1],
    [2,1,2,1,2,1,2],[2,1,2,2,1,2,1],[2,2,1,1,2,2,1],[2,2,1,2,1,1,2]]
def gradient(center,step,n=5,geometric=False):
    if geometric:
        return [round(center*(step**(i-(n-1)/2)),4) for i in range(n)]
    return [round(center+step*(i-(n-1)/2),4) for i in range(n)]
def design(factors):
    levels=[len(f.get("levels",[])) for f in factors]
    if all(x==3 for x in levels) and len(factors)<=4: table,name=L9,"L9(3^4)"
    elif all(x==2 for x in levels) and len(factors)<=7: table,name=L8,"L8(2^7)"
    else: raise ValueError("正交设计支持<=4个3水平因素或<=7个2水平因素;其余先筛选或分阶段")
    runs=[{"run":i+1,"levels":[factors[j]["levels"][row[j]-1] for j in range(len(factors))]}
          for i,row in enumerate(table)]
    return {"array":name,"runs":runs}
def range_analysis(data):
    factors=data["factors"]; runs=data["runs"]; goal=data.get("goal","max")
    per_factor=[]
    for j,f in enumerate(factors):
        means={}
        for lv in f["levels"]:
            ys=[r["y"] for r in runs if r["levels"][j]==lv]
            means[str(lv)]=round(sum(ys)/len(ys),3) if ys else None
        vals=[v for v in means.values() if v is not None]
        best_lv=(max if goal=="max" else min)(means,key=lambda k:means[k])
        # 还原为原始水平值类型
        best_val=next(lv for lv in f["levels"] if str(lv)==best_lv)
        per_factor.append({"factor":f["name"],"level_means":means,
          "range_R":round(max(vals)-min(vals),3) if vals else None,"best_level":best_val})
    ranking=[x["factor"] for x in sorted(per_factor,key=lambda x:-(x["range_R"] or 0))]
    best_combo=[x["best_level"] for x in per_factor]
    tested=any(list(r["levels"])==best_combo for r in runs)
    best_run=(max if goal=="max" else min)(runs,key=lambda r:r["y"])
    return {"goal":goal,"per_factor":per_factor,"factor_ranking":ranking,
      "best_combination_candidate":best_combo,"candidate_already_tested":tested,
      "best_observed_run":best_run,
      "next_step":"最优组合须做验证运行(重复2-3次)后才可宣称最优;再围绕最优加密梯度"}
def self_test():
    d=design([{"name":"A","levels":[1,2,3]},{"name":"B","levels":[4,5,6]}])
    assert d["array"]=="L9(3^4)" and len(d["runs"])==9
    assert gradient(100,20,5)==[60,80,100,120,140]
    data={"goal":"max","factors":[{"name":"温度","levels":[80,120,160]}],
          "runs":[{"levels":[80],"y":41},{"levels":[120],"y":64},{"levels":[160],"y":57}]}
    r=range_analysis(data); assert r["best_combination_candidate"]==[120]
    print("OK param_optimizer self-test")
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("input",nargs="?"); ap.add_argument("-o","--output")
    ap.add_argument("--design",action="store_true",help="生成正交运行表而非分析")
    ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    if a.self_test: self_test(); return
    if not a.input: ap.error("需要输入JSON路径")
    data=json.load(open(a.input,encoding="utf-8"))
    result=design(data["factors"]) if (a.design or not data.get("runs")) else range_analysis(data)
    out=json.dumps(result,ensure_ascii=False,indent=2)
    if a.output: open(a.output,"w",encoding="utf-8").write(out+"\n")
    else: print(out)
if __name__=="__main__": main()
