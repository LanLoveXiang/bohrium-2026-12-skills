#!/usr/bin/env python3
"""描述统计 + 置信区间 + 效应量 + 解读模板;含 p 值误读检查。标准库 only。
用法: python3 stats_interpret.py --input examples/input.json
      python3 stats_interpret.py --csv data.csv --group-col species --value-cols a,b [--outcome y]
      python3 stats_interpret.py --db data.db --table t --group-col class --value-cols a,b
      python3 stats_interpret.py --self-test
输入JSON: {"groups":{"A":[...],"B":[...]}, "paired":{"before":[],"after":[]},
  "contingency":[[..],[..]], "correlation":{"x":[],"y":[]},
  "regression":{"y":[],"x":{"x1":[],"x2":[]}}, "interpretation_text":"待检查解读(可选)"}
CSV/SQLite 模式先做数据画像（缺失/重复/异常/类型），再按组别做描述+推断。
"""
import argparse, csv, json, math, sqlite3, statistics, sys
from collections import Counter

RULES_VERSION = "interpret-rules-2.0"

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


# ---------- v2 扩展：分布函数 / 假设核查 / 多组 / 非参 / 分类 / 回归 / 数据画像 ----------
def gammainc_reg(a, x):
    """正则化下不完全伽马 P(a,x)，级数/连分式（Numerical Recipes）。"""
    if x <= 0: return 0.0
    if x < a + 1:
        ap, s, d = a, 1.0 / a, 1.0 / a
        for _ in range(500):
            ap += 1; d *= x / ap; s += d
            if abs(d) < abs(s) * 1e-14: break
        return s * math.exp(-x + a * math.log(x) - math.lgamma(a))
    tiny = 1e-300; b, c, d = x + 1 - a, 1 / tiny, 1.0 / (x + 1 - a); h = d
    for i in range(1, 500):
        an = -i * (i - a); b += 2
        d = an * d + b; d = tiny if abs(d) < tiny else d
        c = b + an / c; c = tiny if abs(c) < tiny else c
        d = 1 / d; delta = d * c; h *= delta
        if abs(delta - 1) < 1e-14: break
    return 1 - math.exp(-x + a * math.log(x) - math.lgamma(a)) * h

def chi2_sf(x, df): return 1 - gammainc_reg(df / 2, x / 2)
def f_sf(f, d1, d2):
    if f <= 0: return 1.0
    return betainc(d2 / 2, d1 / 2, d2 / (d2 + d1 * f))
def norm_cdf(z): return 0.5 * (1 + math.erf(z / math.sqrt(2)))

def ranks(vals):
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    r = [0.0] * len(vals); i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and vals[order[j + 1]] == vals[order[i]]: j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1): r[order[k]] = avg
        i = j + 1
    return r

def jarque_bera(vals):
    n = len(vals); m = statistics.fmean(vals)
    m2 = sum((v - m) ** 2 for v in vals) / n
    if m2 == 0 or n < 8: return {"jb": None, "p": None, "note": "n<8 或零方差，正态性无法可靠检验，靠图形/偏度与稳健方法"}
    skew = (sum((v - m) ** 3 for v in vals) / n) / m2 ** 1.5
    kurt = (sum((v - m) ** 4 for v in vals) / n) / m2 ** 2 - 3
    jb = n / 6 * (skew ** 2 + kurt ** 2 / 4)
    return {"jb": jb, "p": chi2_sf(jb, 2), "skewness": skew, "excess_kurtosis": kurt,
            "note": "JB p<0.05 提示偏离正态；大样本下微小偏离也会显著，须结合偏度与 QQ 图判断"}

def levene(groups):
    zs = [[abs(v - statistics.median(g)) for v in g] for g in groups]  # Brown-Forsythe
    return anova(zs, label="levene_brown_forsythe")

def anova(groups, label="one_way_anova"):
    k = len(groups); ns = [len(g) for g in groups]; N = sum(ns)
    means = [statistics.fmean(g) for g in groups]
    grand = sum(n * m for n, m in zip(ns, means)) / N
    ssb = sum(n * (m - grand) ** 2 for n, m in zip(ns, means))
    ssw = sum(sum((v - m) ** 2 for v in g) for g, m in zip(groups, means))
    dfb, dfw = k - 1, N - k
    if ssw == 0 or dfw <= 0:
        return {"method": label, "error": "组内方差为零或自由度不足，F 不可计算", "ss_between": ssb, "ss_within": ssw}
    F = (ssb / dfb) / (ssw / dfw)
    eta2 = ssb / (ssb + ssw)
    omega2 = max(0.0, (ssb - dfb * ssw / dfw) / (ssb + ssw + ssw / dfw))
    return {"method": label, "F": F, "df": [dfb, dfw], "p": f_sf(F, dfb, dfw),
            "eta_squared": eta2, "omega_squared": omega2,
            "ss_between": ssb, "ss_within": ssw, "group_means": means, "group_ns": ns}

def kruskal(groups):
    allv = [v for g in groups for v in g]; N = len(allv)
    r = ranks(allv); idx, rsums, ns = 0, [], []
    for g in groups:
        rsums.append(sum(r[idx:idx + len(g)])); ns.append(len(g)); idx += len(g)
    H = 12 / (N * (N + 1)) * sum(R ** 2 / n for R, n in zip(rsums, ns)) - 3 * (N + 1)
    ties = Counter(allv); tie_corr = 1 - sum(t ** 3 - t for t in ties.values()) / (N ** 3 - N) if N > 1 else 1
    if tie_corr > 0: H /= tie_corr
    df = len(groups) - 1
    eps2 = max(0.0, (H - df) / (N - len(groups))) if N > len(groups) else None
    return {"method": "kruskal_wallis", "H": H, "df": df, "p": chi2_sf(H, df),
            "epsilon_squared": eps2, "rank_sums": rsums, "group_ns": ns}

def mann_whitney(a, b):
    na, nb = len(a), len(b); r = ranks(list(a) + list(b))
    ra = sum(r[:na]); Ua = ra - na * (na + 1) / 2; Ub = na * nb - Ua
    U = min(Ua, Ub); mu = na * nb / 2
    ties = Counter(list(a) + list(b)); N = na + nb
    var = na * nb / 12 * ((N + 1) - sum(t ** 3 - t for t in ties.values()) / (N * (N - 1)))
    z = (U - mu + 0.5) / math.sqrt(var) if var > 0 else 0.0
    return {"method": "mann_whitney_u", "U_a": Ua, "U_b": Ub, "z_approx": z,
            "p_two_sided_approx": 2 * (1 - norm_cdf(abs(z))),
            "rank_biserial_r": 1 - 2 * U / (na * nb),
            "note": "正态近似（含结校正与连续性校正）；小样本宜用精确法复核"}

def holm(pairs):
    """pairs: [(name,p)] -> 带 Holm 校正 p 的列表（保持原顺序输出）。"""
    m = len(pairs); order = sorted(range(m), key=lambda i: pairs[i][1])
    adj = [None] * m; running = 0.0
    for rank, i in enumerate(order):
        running = max(running, (m - rank) * pairs[i][1]); adj[i] = min(1.0, running)
    return [{"comparison": pairs[i][0], "p_raw": pairs[i][1], "p_holm": adj[i]} for i in range(m)]

def multi_group(named):
    names = list(named); groups = [named[n] for n in names]
    out = {"group_names": names,
           "descriptive": {n: describe(named[n]) for n in names},
           "normality_jarque_bera": {n: jarque_bera(named[n]) for n in names},
           "variance_homogeneity": levene(groups),
           "anova": anova(groups), "kruskal_wallis": kruskal(groups)}
    pair = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            tg = two_group(groups[i], groups[j])
            pair.append({"comparison": f"{names[i]} vs {names[j]}", "mean_diff": tg["mean_diff"],
                         "ci95_diff": tg["ci95_diff"], "hedges_g": tg["hedges_g"],
                         "p_raw": tg["p_two_sided"],
                         "mann_whitney": mann_whitney(groups[i], groups[j])})
    adj = {h["comparison"]: h["p_holm"] for h in holm([(p["comparison"], p["p_raw"]) for p in pair])}
    for p in pair: p["p_holm"] = adj[p["comparison"]]
    out["pairwise_welch_holm"] = pair
    out["decision_note"] = ("先看 JB/偏度与 Levene：近似正态且方差齐→ANOVA 为主；偏态/小样本/方差不齐→"
                            "Kruskal-Wallis 与 Mann-Whitney 为主、ANOVA 作敏感性对照；两两比较必须报 Holm 校正 p，"
                            "不得只挑显著对。")
    return out

def paired(before, after):
    diffs = [a - b for a, b in zip(after, before)]; n = len(diffs)
    d = describe(diffs); sd = d["sd"]
    t = d["mean"] / (sd / math.sqrt(n)) if sd else float("inf")
    nz = [x for x in diffs if x != 0]; r = ranks([abs(x) for x in nz])
    w_pos = sum(ri for ri, x in zip(r, nz) if x > 0); w_neg = sum(ri for ri, x in zip(r, nz) if x < 0)
    return {"n_pairs": n, "diff_after_minus_before": d, "paired_t": t, "df": n - 1,
            "p_two_sided": 2 * (1 - t_cdf(abs(t), n - 1)) if sd else 0.0,
            "cohen_dz": d["mean"] / sd if sd else None,
            "wilcoxon": {"W_pos": w_pos, "W_neg": w_neg, "n_nonzero": len(nz),
                         "note": "W 统计量；p 需精确/近似法，解读时与配对 t 对照"}}

def contingency(table):
    rows, cols = len(table), len(table[0])
    rt = [sum(r) for r in table]; ct = [sum(table[i][j] for i in range(rows)) for j in range(cols)]
    N = sum(rt); chi2, expected = 0.0, []
    for i in range(rows):
        erow = []
        for j in range(cols):
            e = rt[i] * ct[j] / N; erow.append(e)
            chi2 += (table[i][j] - e) ** 2 / e if e else 0
        expected.append(erow)
    df = (rows - 1) * (cols - 1)
    cramers_v = math.sqrt(chi2 / (N * (min(rows, cols) - 1))) if min(rows, cols) > 1 else None
    small = sum(1 for r in expected for e in r if e < 5)
    out = {"method": "chi_square_independence", "chi2": chi2, "df": df, "p": chi2_sf(chi2, df),
           "cramers_v": cramers_v, "expected_counts": expected, "n": N,
           "cells_expected_lt5": small,
           "note": "期望频数<5 的格子过多时改 Fisher 精确/合并类别并声明；报行/列百分比须带分母"}
    if rows == 2 and cols == 2:
        (a, b), (c, d) = table
        if b * c:
            orr = (a * d) / (b * c); se = math.sqrt(1/a + 1/b + 1/c + 1/d) if min(a,b,c,d) else None
            out["odds_ratio"] = orr
            if se: out["or_ci95"] = [math.exp(math.log(orr) - 1.96 * se), math.exp(math.log(orr) + 1.96 * se)]
    return out

def _solve(A, b):
    n = len(A); M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        if abs(M[piv][col]) < 1e-12: raise ValueError("设计矩阵奇异（完全共线）")
        M[col], M[piv] = M[piv], M[col]
        for r in range(n):
            if r != col and M[r][col]:
                f = M[r][col] / M[col][col]
                M[r] = [x - f * y for x, y in zip(M[r], M[col])]
    return [M[i][n] / M[i][i] for i in range(n)]

def _invert(A):
    n = len(A)
    cols = [_solve(A, [1.0 if i == j else 0.0 for i in range(n)]) for j in range(n)]
    return [[cols[j][i] for j in range(n)] for i in range(n)]

def regression(y, xs):
    """xs: {name:[...]} OLS，正规方程。返回系数/SE/CI/p、R²、调整R²、残差与 VIF。"""
    names = list(xs); n = len(y); p = len(names) + 1
    X = [[1.0] + [xs[nm][i] for nm in names] for i in range(n)]
    XtX = [[sum(X[r][i] * X[r][j] for r in range(n)) for j in range(p)] for i in range(p)]
    Xty = [sum(X[r][i] * y[r] for r in range(n)) for i in range(p)]
    beta = _solve(XtX, Xty); XtX_inv = _invert(XtX)
    yhat = [sum(X[r][j] * beta[j] for j in range(p)) for r in range(n)]
    resid = [y[r] - yhat[r] for r in range(n)]
    sse = sum(e * e for e in resid); ybar = statistics.fmean(y)
    sst = sum((v - ybar) ** 2 for v in y); df = n - p
    mse = sse / df if df > 0 else float("nan")
    tcrit = t_ppf(0.975, df) if df > 0 else 0
    coefs = []
    for j, nm in enumerate(["intercept"] + names):
        se = math.sqrt(mse * XtX_inv[j][j]) if df > 0 else None
        t = beta[j] / se if se else None
        coefs.append({"term": nm, "coef": beta[j], "se": se, "t": t,
                      "p": 2 * (1 - t_cdf(abs(t), df)) if t is not None else None,
                      "ci95": [beta[j] - tcrit * se, beta[j] + tcrit * se] if se else None})
    r2 = 1 - sse / sst if sst else None
    vif = {}
    for nm in names:
        others = {o: xs[o] for o in names if o != nm}
        if not others: vif[nm] = 1.0; continue
        try:
            sub = regression(xs[nm], others); vif[nm] = 1 / (1 - sub["r_squared"]) if sub["r_squared"] < 1 else float("inf")
        except Exception: vif[nm] = None
    return {"method": "ols", "n": n, "coefficients": coefs, "r_squared": r2,
            "adj_r_squared": 1 - (1 - r2) * (n - 1) / df if r2 is not None and df > 0 else None,
            "residual_sd": math.sqrt(mse) if df > 0 else None, "df_residual": df,
            "residual_jarque_bera": jarque_bera(resid), "vif": vif,
            "note": "系数为其余变量固定时的偏效应；VIF>5-10 提示共线性；残差非正态/异方差时 CI 与 p 降级并考虑稳健 SE 或变换；观察性数据不作因果解读"}

def spearman(x, y):
    return correlation(ranks(x), ranks(y)) | {"method_note": "Spearman=秩的 Pearson；单调关系、抗异常值"}

MISSING_TOKENS = {"", "na", "n/a", "null", "none", "nan", "?", "-", "缺失"}

def profile_rows(rows, columns=None):
    """rows: list[dict] 原始字符串/数值混合。返回逐列画像与重复行数，不修改数据。"""
    cols = columns or (list(rows[0].keys()) if rows else [])
    seen, dup = set(), 0
    for r in rows:
        key = tuple(str(r.get(c)) for c in cols)
        if key in seen: dup += 1
        seen.add(key)
    prof = {}
    for c in cols:
        raw = [r.get(c) for r in rows]
        miss = sum(1 for v in raw if v is None or str(v).strip().lower() in MISSING_TOKENS)
        nums, nonnum = [], 0
        for v in raw:
            if v is None or str(v).strip().lower() in MISSING_TOKENS: continue
            try: nums.append(float(str(v).replace(",", "")))
            except ValueError: nonnum += 1
        entry = {"n": len(raw), "missing": miss,
                 "missing_pct": round(100 * miss / len(raw), 2) if raw else None,
                 "numeric_count": len(nums), "non_numeric_count": nonnum,
                 "distinct": len({str(v) for v in raw if v is not None})}
        if nums:
            d = describe(nums); q1, q3 = d["q1"], d["q3"]; iqr = q3 - q1
            lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
            entry["numeric"] = d
            entry["iqr_outliers"] = {"count": sum(1 for v in nums if v < lo or v > hi),
                                     "fence": [lo, hi],
                                     "note": "IQR 围栏仅标记待核查，不自动删除；删除须有记录依据并做敏感性对照"}
            entry["zeros"] = sum(1 for v in nums if v == 0)
        prof[c] = entry
    return {"rows": len(rows), "duplicate_rows_exact": dup, "columns": prof,
            "note": "缺失不得当 0；整行删除须报告删了多少、为何；重复记录先核对是真重复还是同值不同个体"}

def to_float(v):
    if v is None or str(v).strip().lower() in MISSING_TOKENS: return None
    try: return float(str(v).replace(",", ""))
    except ValueError: return None

def analyze_table(rows, group_col=None, value_cols=None, outcome=None):
    out = {"profile": profile_rows(rows)}
    value_cols = value_cols or []
    if group_col and value_cols:
        labels = sorted({str(r.get(group_col)) for r in rows if r.get(group_col) is not None})
        out["group_col"] = group_col; out["groups_found"] = labels
        out["by_value_col"] = {}
        for vc in value_cols:
            named, dropped = {}, {}
            for lab in labels:
                vals = [to_float(r.get(vc)) for r in rows if str(r.get(group_col)) == lab]
                named[lab] = [v for v in vals if v is not None]
                dropped[lab] = len(vals) - len(named[lab])
            entry = {"missing_excluded_per_group": dropped}
            if len(labels) >= 3: entry["multi_group"] = multi_group(named)
            elif len(labels) == 2:
                a, b = named[labels[0]], named[labels[1]]
                entry["comparison"] = {"a_name": labels[0], "b_name": labels[1], **two_group(a, b)}
                entry["mann_whitney"] = mann_whitney(a, b)
                entry["normality_jarque_bera"] = {labels[0]: jarque_bera(a), labels[1]: jarque_bera(b)}
                entry["variance_homogeneity"] = levene([a, b])
            out["by_value_col"][vc] = entry
    if outcome and value_cols:
        pairs = [(to_float(r.get(outcome)), {vc: to_float(r.get(vc)) for vc in value_cols}) for r in rows]
        clean = [(y, x) for y, x in pairs if y is not None and all(v is not None for v in x.values())]
        out["regression"] = {"outcome": outcome, "n_used": len(clean),
                             "n_excluded_missing": len(rows) - len(clean),
                             **regression([y for y, _ in clean],
                                          {vc: [x[vc] for _, x in clean] for vc in value_cols})}
        out["outcome_correlations"] = {}
        for vc in value_cols:
            xy = [(to_float(r.get(vc)), to_float(r.get(outcome))) for r in rows]
            xy = [(a, b) for a, b in xy if a is not None and b is not None]
            if len(xy) > 3:
                out["outcome_correlations"][vc] = {
                    "pearson": correlation([a for a, _ in xy], [b for _, b in xy]),
                    "spearman": spearman([a for a, _ in xy], [b for _, b in xy])}
    return out

def run(data):
    out={"rules_version":RULES_VERSION}
    groups=data.get("groups") or {}
    if len(groups)>=2:
        (na,a),(nb,b)=list(groups.items())[:2]
        out["comparison"]={"a_name":na,"b_name":nb,**two_group(a,b)}
    elif len(groups)==1:
        (na,a),=groups.items(); out["descriptive"]={na:describe(a)}
    if len(groups)>=3:
        out["multi_group"]=multi_group(groups)
    if "paired" in data:
        out["paired"]=paired(data["paired"]["before"],data["paired"]["after"])
    if "contingency" in data:
        out["contingency"]=contingency(data["contingency"])
    if "regression" in data:
        out["regression"]=regression(data["regression"]["y"],data["regression"]["x"])
    if "correlation" in data:
        out["correlation"]=correlation(data["correlation"]["x"],data["correlation"]["y"])
        out["spearman"]=spearman(data["correlation"]["x"],data["correlation"]["y"])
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
    mg=multi_group({"A":[1,2,3,4,5],"B":[3,4,5,6,7],"C":[8,9,10,11,12]})
    assert mg["anova"]["p"]<0.01 and mg["kruskal_wallis"]["p"]<0.05, mg["anova"]
    assert len(mg["pairwise_welch_holm"])==3 and all(p["p_holm"]>=p["p_raw"]-1e-12 for p in mg["pairwise_welch_holm"])
    assert abs(chi2_sf(3.841,1)-0.05)<0.002 and abs(f_sf(4.965,1,10)-0.05)<0.01
    ct=contingency([[20,10],[10,20]]); assert ct["chi2"]>6 and ct["odds_ratio"]==4.0
    reg=regression([2,4,5,4,5,7,8,9],{"x":[1,2,3,4,5,6,7,8]})
    assert reg["r_squared"]>0.8 and reg["coefficients"][1]["coef"]>0
    pr=paired([10,12,11,13],[12,13,13,16]); assert pr["diff_after_minus_before"]["mean"]==2.0
    rows=[{"g":"A","v":"1"},{"g":"A","v":"NA"},{"g":"B","v":"3"},{"g":"B","v":"3"}]
    prof=profile_rows(rows); assert prof["columns"]["v"]["missing"]==1 and prof["duplicate_rows_exact"]==1
    tab=analyze_table([{"g":g,"v":v} for g,vs in {"A":[1,2,3],"B":[4,5,6],"C":[7,8,9]}.items() for v in vs],
                      group_col="g",value_cols=["v"])
    assert tab["by_value_col"]["v"]["multi_group"]["anova"]["eta_squared"]>0.8
    print("OK stats_interpret self-test passed")

if __name__=="__main__":
    ap=argparse.ArgumentParser(); ap.add_argument("--input"); ap.add_argument("--output")
    ap.add_argument("--csv"); ap.add_argument("--db"); ap.add_argument("--table")
    ap.add_argument("--group-col"); ap.add_argument("--value-cols"); ap.add_argument("--outcome")
    ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    if a.self_test: self_test(); sys.exit(0)
    vcols=[c.strip() for c in a.value_cols.split(",")] if a.value_cols else None
    if a.csv:
        with open(a.csv,encoding="utf-8-sig",newline="") as f: rows=list(csv.DictReader(f))
        result={"rules_version":RULES_VERSION,"source":a.csv,
                **analyze_table(rows,a.group_col,vcols,a.outcome)}
    elif a.db:
        if not a.table: ap.error("--db 需要 --table（先用 sqlite3 .tables 盘点表名）")
        con=sqlite3.connect(f"file:{a.db}?mode=ro",uri=True); con.row_factory=sqlite3.Row
        rows=[dict(r) for r in con.execute(f'SELECT * FROM "{a.table}"')]; con.close()
        result={"rules_version":RULES_VERSION,"source":f"{a.db}:{a.table}",
                **analyze_table(rows,a.group_col,vcols,a.outcome)}
    elif a.input:
        with open(a.input,encoding="utf-8") as f: result=run(json.load(f))
    else:
        ap.error("--input / --csv / --db / --self-test 至少给一个")
    out=json.dumps(result,ensure_ascii=False,indent=2)
    if a.output:
        with open(a.output,"w",encoding="utf-8") as f: f.write(out+"\n")
    print(out)
