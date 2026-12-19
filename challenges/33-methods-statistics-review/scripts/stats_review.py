#!/usr/bin/env python3
"""统计审查计算器：复算 t 检验/效应量/样本量/多重比较校正 + 检验选择决策表。
标准库 only（statistics/math 手写分布函数）。用法:
  python3 stats_review.py --input examples/input.json
输入模式（可组合）: {"welch_t":{"a":[...],"b":[...]},
  "reported":{"t":2.1,"df":28,"p_reported":0.04},           # 复算 p 并核对报告值
  "sample_size":{"effect_d":0.5,"alpha":0.05,"power":0.8}, # 两样本均数比较,正态近似
  "multiple_p":[0.01,0.04,0.03],                            # Bonferroni/Holm/BH
  "design":{"outcome":"continuous|binary|ordinal|count","groups":2,"paired":false,
            "normal":true,"expected_cell_min":10}}
"""
import argparse, json, math, statistics, sys

RULES_VERSION = "stats-review-1.0"

def _betacf(a,b,x):
    MAXIT, EPS, FPMIN = 200, 3e-14, 1e-300
    qab,qap,qam = a+b, a+1, a-1
    c, d = 1.0, 1-qab*x/qap
    if abs(d) < FPMIN: d = FPMIN
    d = 1/d; h = d
    for m in range(1, MAXIT+1):
        m2 = 2*m
        aa = m*(b-m)*x/((qam+m2)*(a+m2))
        d = 1+aa*d;  d = FPMIN if abs(d)<FPMIN else d
        c = 1+aa/c;  c = FPMIN if abs(c)<FPMIN else c
        d = 1/d; h *= d*c
        aa = -(a+m)*(qab+m)*x/((a+m2)*(qap+m2))
        d = 1+aa*d;  d = FPMIN if abs(d)<FPMIN else d
        c = 1+aa/c;  c = FPMIN if abs(c)<FPMIN else c
        d = 1/d; delta = d*c; h *= delta
        if abs(delta-1) < EPS: break
    return h

def betainc(a,b,x):
    if x <= 0: return 0.0
    if x >= 1: return 1.0
    bt = math.exp(math.lgamma(a+b)-math.lgamma(a)-math.lgamma(b)
                  + a*math.log(x) + b*math.log(1-x))
    if x < (a+1)/(a+b+2): return bt*_betacf(a,b,x)/a
    return 1 - bt*_betacf(b,a,1-x)/b

def t_two_sided_p(t, df):
    return betainc(df/2, 0.5, df/(df+t*t))

def norm_ppf(p):  # Acklam 近似
    a=[-3.969683028665376e+01,2.209460984245205e+02,-2.759285984469534e+02,1.383577518672690e+02,-3.066479806614716e+01,2.506628277459239e+00]
    b=[-5.447609879822406e+01,1.615858368580409e+02,-1.556989798598866e+02,6.680131188771972e+01,-1.328068155288572e+01]
    c=[-7.784894002430293e-03,-3.223964580411365e-01,-2.400758277161838e+00,-2.549732539343734e+00,4.374664141464968e+00,2.938163982698783e+00]
    d=[7.784695709041462e-03,3.224671290700398e-01,2.445134137142996e+00,3.754408661907416e+00]
    plow, phigh = 0.02425, 1-0.02425
    if p < plow:
        q = math.sqrt(-2*math.log(p))
        return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5])/((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    if p > phigh:
        q = math.sqrt(-2*math.log(1-p))
        return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5])/((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    q = p-0.5; r = q*q
    return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q/(((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1)

def welch_t(a,b):
    na,nb = len(a),len(b)
    ma,mb = statistics.fmean(a),statistics.fmean(b)
    va,vb = statistics.variance(a),statistics.variance(b)
    se = math.sqrt(va/na+vb/nb)
    t = (ma-mb)/se
    df = (va/na+vb/nb)**2/((va/na)**2/(na-1)+(vb/nb)**2/(nb-1))
    sp = math.sqrt(((na-1)*va+(nb-1)*vb)/(na+nb-2))
    d = (ma-mb)/sp
    hedges = d*(1-3/(4*(na+nb)-9))
    return {"n_a":na,"n_b":nb,"mean_a":ma,"mean_b":mb,"sd_a":math.sqrt(va),"sd_b":math.sqrt(vb),
            "mean_diff":ma-mb,"se_diff":se,"t":t,"df":df,"p_two_sided":t_two_sided_p(t,df),
            "cohen_d":d,"hedges_g":hedges,
            "variance_ratio":max(va,vb)/min(va,vb)}

def check_reported(rep):
    p = t_two_sided_p(rep["t"], rep["df"])
    pr = rep.get("p_reported")
    out = {"t":rep["t"],"df":rep["df"],"p_recomputed":p,"p_reported":pr}
    if pr is not None:
        out["abs_diff"] = abs(p-pr)
        out["consistent"] = abs(p-pr) <= max(0.005, 0.1*pr)
        out["significance_flip"] = (p<0.05) != (pr<0.05)
        if out["significance_flip"]:
            out["flag"] = "复算与报告 p 跨越 0.05，结论可能翻转，须核原文数据与检验类型（单/双侧）"
    return out

def sample_size_two_sample(d, alpha=0.05, power=0.8):
    if d == 0: raise ValueError("effect_d 不能为 0")
    za, zb = norm_ppf(1-alpha/2), norm_ppf(power)
    n = 2*((za+zb)/abs(d))**2
    return {"effect_d":d,"alpha":alpha,"power":power,"n_per_group_exact":n,
            "n_per_group_ceil":math.ceil(n),
            "note":"正态近似；小样本或非正态须用 t 分布迭代/模拟并考虑脱落率"}

def adjust_p(ps):
    m = len(ps); order = sorted(range(m), key=lambda i: ps[i])
    bonf = [min(1,p*m) for p in ps]
    holm_sorted, running = [0]*m, 0
    for rank,i in enumerate(order):
        running = max(running, min(1,(m-rank)*ps[i])); holm_sorted[rank]=running
    holm = [0]*m
    for rank,i in enumerate(order): holm[i]=holm_sorted[rank]
    bh_sorted, running = [0]*m, 1
    for rank in range(m-1,-1,-1):
        i = order[rank]; running = min(running, min(1, ps[i]*m/(rank+1))); bh_sorted[rank]=running
    bh = [0]*m
    for rank,i in enumerate(order): bh[i]=bh_sorted[rank]
    return {"m":m,"raw":ps,"bonferroni":bonf,"holm":holm,"benjamini_hochberg":bh,
            "note":"校正方法须与研究计划一致；探索性分析报 BH、确证性报 Holm/Bonferroni，并说明未校正结果"}

def choose_test(design):
    o, g, paired = design.get("outcome"), design.get("groups",2), design.get("paired",False)
    normal, cell = design.get("normal",True), design.get("expected_cell_min")
    table = {
      ("continuous",2,False,True):"Welch 两样本 t 检验（默认不假设方差齐）",
      ("continuous",2,False,False):"Mann-Whitney U（报中位数/IQR 与秩效应量）",
      ("continuous",2,True,True):"配对 t 检验（检验差值正态性，非原始值）",
      ("continuous",2,True,False):"Wilcoxon 符号秩检验",
      ("ordinal",2,False,True):"Mann-Whitney U（有序结局不用 t 检验硬套）",
      ("ordinal",2,True,True):"Wilcoxon 符号秩检验",
      ("count",2,False,True):"Poisson/负二项回归（查过离散），率比较可用精确法",
    }
    if o == "binary":
        if paired: rec = "McNemar 检验"
        elif cell is not None and cell < 5: rec = "Fisher 精确检验（期望频数<5）"
        else: rec = "卡方检验（报风险差/OR 及 95%CI）"
    elif o == "continuous" and g and g > 2:
        rec = "单因素 ANOVA（方差不齐用 Welch ANOVA）+ 预设事后比较校正" if normal else "Kruskal-Wallis + 校正的事后比较"
    else:
        rec = table.get((o,g,paired,normal)) or table.get((o,g,paired,True)) or "无法由决策表判定：补充结局类型/配对/分布信息后人工判定"
    warns = []
    if o=="continuous" and not normal: warns.append("非正态时均数±SD 可能误导，补中位数/IQR")
    if paired: warns.append("配对设计误用独立样本检验会损失效能并错估 SE")
    return {"design":design,"recommended":rec,"warnings":warns}

def run(data):
    out = {"rules_version":RULES_VERSION}
    if "welch_t" in data: out["welch_t"] = welch_t(data["welch_t"]["a"], data["welch_t"]["b"])
    if "reported" in data: out["reported_check"] = check_reported(data["reported"])
    if "sample_size" in data:
        s = data["sample_size"]
        out["sample_size"] = sample_size_two_sample(s["effect_d"], s.get("alpha",0.05), s.get("power",0.8))
    if "multiple_p" in data: out["multiple_comparison"] = adjust_p(data["multiple_p"])
    if "design" in data: out["test_choice"] = choose_test(data["design"])
    return out

def self_test():
    # 已知值: t=2.306, df=8 -> 双侧 p≈0.05
    assert abs(t_two_sided_p(2.306,8)-0.05) < 0.001
    assert abs(t_two_sided_p(0,10)-1.0) < 1e-9
    r = welch_t([1,2,3,4,5],[3,4,5,6,7])
    assert abs(r["mean_diff"]+2) < 1e-9 and r["p_two_sided"] < 0.1
    assert sample_size_two_sample(0.5)["n_per_group_ceil"] == 63
    adj = adjust_p([0.01,0.04,0.03])
    assert adj["bonferroni"] == [0.03,0.12,0.09] or all(abs(x-y)<1e-9 for x,y in zip(adj["bonferroni"],[0.03,0.12,0.09]))
    assert adj["holm"][0] <= adj["bonferroni"][0] + 1e-9
    assert "Fisher" in choose_test({"outcome":"binary","groups":2,"expected_cell_min":3})["recommended"]
    assert check_reported({"t":1.0,"df":20,"p_reported":0.03})["significance_flip"] is True
    print("OK stats_review self-test passed")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--input"); ap.add_argument("--output")
    ap.add_argument("--self-test", action="store_true"); a = ap.parse_args()
    if a.self_test: self_test(); sys.exit(0)
    if not a.input: ap.error("--input required (or --self-test)")
    with open(a.input, encoding="utf-8") as f: result = run(json.load(f))
    out = json.dumps(result, ensure_ascii=False, indent=2)
    if a.output:
        with open(a.output,"w",encoding="utf-8") as f: f.write(out+"\n")
    print(out)
