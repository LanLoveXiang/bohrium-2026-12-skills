#!/usr/bin/env python3
"""描述统计 + 置信区间 + 效应量 + 解读模板;含 p 值误读检查。标准库 only。
用法: python3 stats_interpret.py --input examples/input.json
输入: {"groups":{"A":[...],"B":[...]}, "correlation":{"x":[...],"y":[...]},
       "interpretation_text":"待检查的解读文字(可选)"}
"""
import argparse, json, math, statistics, sys

RULES_VERSION = "interpret-rules-1.0"

def _betacf(a,b,x):
    FPMIN=1e-300; qab,qap,qam=a+b,a+1,a-1
    c=1.0; d=1-qab*x/qap; d=FPMIN if abs(d)<FPMIN else d; d=1/d; h=d
    for m in range(1,201):
        m2=2*m
        aa=m*(b-m)*x/((qam+m2)*(a+m2))
        d=1+aa*d; d=FPMIN if abs(d)<FPMIN else d
        c=1+aa/c; c=FPMIN if abs(c)<FPMIN else c
        d=1/d; h*=d*c
        aa=-(a+m)*(qab+m)*x/((a+m2)*(qap+m2))
        d=1+aa*d; d=FPMIN if abs(d)<FPMIN else d
        c=1+aa/c; c=FPMIN if abs(c)<FPMIN else c
        d=1/d; delta=d*c; h*=delta
        if abs(delta-1)<3e-14: break
    return h

def betainc(a,b,x):
    if x<=0: return 0.0
    if x>=1: return 1.0
    bt=math.exp(math.lgamma(a+b)-math.lgamma(a)-math.lgamma(b)+a*math.log(x)+b*math.log(1-x))
    return bt*_betacf(a,b,x)/a if x<(a+1)/(a+b+2) else 1-bt*_betacf(b,a,1-x)/b

def t_cdf(t,df):
    ib=betainc(df/2,0.5,df/(df+t*t))
    return 1-0.5*ib if t>=0 else 0.5*ib

def t_ppf(p,df):
    lo,hi=-100.0,100.0
    for _ in range(200):
        mid=(lo+hi)/2
        if t_cdf(mid,df)<p: lo=mid
        else: hi=mid
    return (lo+hi)/2

def quantile(sv,q):
    pos=q*(len(sv)-1); lo=int(math.floor(pos)); hi=min(lo+1,len(sv)-1)
    return sv[lo]+(sv[hi]-sv[lo])*(pos-lo)

def describe(vals):
    sv=sorted(vals); n=len(vals)
    mean=statistics.fmean(vals)
    sd=statistics.stdev(vals) if n>1 else 0.0
    se=sd/math.sqrt(n) if n else 0
    tcrit=t_ppf(0.975,n-1) if n>1 else 0
    skew=(sum((v-mean)**3 for v in vals)/n)/(sd**3) if sd else 0.0
    return {"n":n,"mean":mean,"sd":sd,"se":se,"median":statistics.median(vals),
            "q1":quantile(sv,0.25),"q3":quantile(sv,0.75),"min":sv[0],"max":sv[-1],
            "ci95_mean":[mean-tcrit*se,mean+tcrit*se],"skewness":skew,
            "note":"|偏度|>1 时同时报告中位数/IQR,均数CI仅供参考" if abs(skew)>1 else ""}

def two_group(a,b):
    da,db=describe(a),describe(b)
    na,nb=len(a),len(b)
    va,vb=statistics.variance(a),statistics.variance(b)
    se=math.sqrt(va/na+vb/nb); diff=da["mean"]-db["mean"]; t=diff/se
    df=(va/na+vb/nb)**2/((va/na)**2/(na-1)+(vb/nb)**2/(nb-1))
    p=2*(1-t_cdf(abs(t),df)); tcrit=t_ppf(0.975,df)
    sp=math.sqrt(((na-1)*va+(nb-1)*vb)/(na+nb-2)); d=diff/sp
    g=d*(1-3/(4*(na+nb)-9))
    mag=("可忽略" if abs(g)<0.2 else "小" if abs(g)<0.5 else "中" if abs(g)<0.8 else "大")
    return {"group_a":da,"group_b":db,"mean_diff":diff,"ci95_diff":[diff-tcrit*se,diff+tcrit*se],
            "welch_t":t,"df":df,"p_two_sided":p,"cohen_d":d,"hedges_g":g,"effect_magnitude":mag,
            "interpretation":(f"两组均数差 {diff:.3g}(95%CI {diff-tcrit*se:.3g} 至 {diff+tcrit*se:.3g}),"
                              f"Hedges g={g:.3g}({mag}效应),Welch t({df:.1f})={t:.3g},p={p:.3g}。"
                              "p 值是在零假设成立时得到当前或更极端结果的概率,不是零假设为真的概率;"
                              "是否具实际意义须结合效应量、CI 宽度与领域最小重要差异判断。")}

def correlation(x,y):
    n=len(x); mx,my=statistics.fmean(x),statistics.fmean(y)
    sxy=sum((a-mx)*(b-my) for a,b in zip(x,y))
    sxx=sum((a-mx)**2 for a in x); syy=sum((b-my)**2 for b in y)
    r=sxy/math.sqrt(sxx*syy)
    z=0.5*math.log((1+r)/(1-r)); sez=1/math.sqrt(n-3)
    lo,hi=z-1.96*sez,z+1.96*sez
    tanh=lambda v:(math.exp(2*v)-1)/(math.exp(2*v)+1)
    t=r*math.sqrt((n-2)/(1-r*r)) if abs(r)<1 else float("inf")
    return {"n":n,"pearson_r":r,"ci95_r":[tanh(lo),tanh(hi)],"r_squared":r*r,
            "p_two_sided":2*(1-t_cdf(abs(t),n-2)),
            "interpretation":f"r={r:.3g}(95%CI {tanh(lo):.3g} 至 {tanh(hi):.3g}),r²={r*r:.3g};相关不等于因果,须讨论混杂与反向因果。"}

# p 值常见误读句式(命中即标记,须改写)
MISREAD = [
    ("证明了零假设","p>0.05 不能证明无差异/零假设为真,只能说证据不足;报 CI 看兼容范围"),
    ("证明没有差异","同上:无显著≠无差异,等效性须做等效检验"),
    ("没有差异","若由 p>0.05 推出,属误读;改述为未检出统计学显著差异并报效应量 CI"),
    ("零假设为真的概率","p 值不是零假设为真的概率"),
    ("结果为真的概率","p 值不是结论为真的概率;1-p 也不是"),
    ("趋势显著","p 略高于阈值不得称趋势显著;直接报精确 p 与 CI"),
    ("接近显著","同上,禁止显著性擦边表述"),
    ("极显著","显著性不分极/非常;报精确 p 与效应量"),
    ("p=0.000","p 不可能恰为 0,应写 p<0.001"),
    ("p = 0.000","p 不可能恰为 0,应写 p<0.001"),
]

def check_interpretation(text):
    hits=[{"phrase":p,"correction":c} for p,c in MISREAD if p in text]
    return {"misreadings_found":hits,
            "rules":["报精确 p(3 位有效数字)而非仅 p<0.05","效应量+95%CI 与 p 同时报告",
                     "多重比较须校正或声明探索性","样本量小而 CI 宽时结论降级为不确定",
                     "统计显著≠临床/实际重要;与最小重要差异比较"]}

def run(data):
    out={"rules_version":RULES_VERSION}
    groups=data.get("groups") or {}
    if len(groups)>=2:
        (na,a),(nb,b)=list(groups.items())[:2]
        out["comparison"]={"a_name":na,"b_name":nb,**two_group(a,b)}
    elif len(groups)==1:
        (na,a),=groups.items(); out["descriptive"]={na:describe(a)}
    if "correlation" in data:
        out["correlation"]=correlation(data["correlation"]["x"],data["correlation"]["y"])
    if data.get("interpretation_text"):
        out["interpretation_check"]=check_interpretation(data["interpretation_text"])
    return out

def self_test():
    assert abs(t_ppf(0.975,8)-2.306)<0.01
    r=two_group([1,2,3,4,5],[3,4,5,6,7])
    assert r["mean_diff"]==-2 and r["ci95_diff"][0]<r["mean_diff"]<r["ci95_diff"][1]
    c=correlation([1,2,3,4,5],[2,4,5,4,5])
    assert 0<c["pearson_r"]<1
    chk=check_interpretation("p>0.05,证明没有差异,另一组接近显著。")
    assert len(chk["misreadings_found"])>=2
    print("OK stats_interpret self-test passed")

if __name__=="__main__":
    ap=argparse.ArgumentParser(); ap.add_argument("--input"); ap.add_argument("--output")
    ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    if a.self_test: self_test(); sys.exit(0)
    if not a.input: ap.error("--input required (or --self-test)")
    with open(a.input,encoding="utf-8") as f: result=run(json.load(f))
    out=json.dumps(result,ensure_ascii=False,indent=2)
    if a.output:
        with open(a.output,"w",encoding="utf-8") as f: f.write(out+"\n")
    print(out)
