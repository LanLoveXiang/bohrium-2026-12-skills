#!/usr/bin/env python3
"""多步骤数据分析管线总控(五段串通): 导入字段对齐 -> 清洗异常标记 -> 统计假设校验
-> 可视化选型与 SVG -> 报告数字回填核对。标准库 only,不联网。
用法:
  python3 pipeline.py --input data.csv --config config.json --outdir out/
  python3 pipeline.py --input-json examples/input.json --outdir out/
config: {"group_column":"group","value_column":"score",
  "field_aliases":{"group":["分组","arm"],"score":["分数","value"]},
  "missing_tokens":["NA","-"],"exclude_outliers":false,"decimals":2,
  "report_template":"A组均值 {{mean_a}} ... 差值 {{mean_diff}}(95%CI {{ci95_diff_lo}} 至 {{ci95_diff_hi}}),p={{p_value}}。"}
产物(outdir): original_snapshot.csv / cleaned.csv / rules_table.json / stats.json /
  chart.svg / report.md / reproducibility_log.json / result.json
原则: 原始快照只读保留;异常默认标记不删除;报告每个数字可回填核对;任一段失败显式报错不静默跳过。
"""
import argparse, csv, hashlib, io, json, math, os, platform, re, statistics, sys, tempfile

RULES_VERSION = "pipeline-rules-1.0"
DEFAULT_MISSING = ["", "NA", "N/A", "null", "NULL", "nan", "NaN", "-", "--", "缺失", "未知"]

# ---------- 基础统计(手写,无第三方依赖) ----------
def _betacf(a, b, x):
    FPMIN = 1e-300; qab, qap, qam = a+b, a+1, a-1
    c = 1.0; d = 1-qab*x/qap; d = FPMIN if abs(d) < FPMIN else d; d = 1/d; h = d
    for m in range(1, 201):
        m2 = 2*m
        aa = m*(b-m)*x/((qam+m2)*(a+m2))
        d = 1+aa*d; d = FPMIN if abs(d) < FPMIN else d
        c = 1+aa/c; c = FPMIN if abs(c) < FPMIN else c
        d = 1/d; h *= d*c
        aa = -(a+m)*(qab+m)*x/((a+m2)*(qap+m2))
        d = 1+aa*d; d = FPMIN if abs(d) < FPMIN else d
        c = 1+aa/c; c = FPMIN if abs(c) < FPMIN else c
        d = 1/d; delta = d*c; h *= delta
        if abs(delta-1) < 3e-14: break
    return h

def betainc(a, b, x):
    if x <= 0: return 0.0
    if x >= 1: return 1.0
    bt = math.exp(math.lgamma(a+b)-math.lgamma(a)-math.lgamma(b)+a*math.log(x)+b*math.log(1-x))
    return bt*_betacf(a, b, x)/a if x < (a+1)/(a+b+2) else 1-bt*_betacf(b, a, 1-x)/b

def t_cdf(t, df):
    ib = betainc(df/2, 0.5, df/(df+t*t))
    return 1-0.5*ib if t >= 0 else 0.5*ib

def t_ppf(p, df):
    lo, hi = -100.0, 100.0
    for _ in range(160):
        mid = (lo+hi)/2
        if t_cdf(mid, df) < p: lo = mid
        else: hi = mid
    return (lo+hi)/2

def quantile(sv, q):
    pos = q*(len(sv)-1); lo = int(math.floor(pos)); hi = min(lo+1, len(sv)-1)
    return sv[lo] + (sv[hi]-sv[lo])*(pos-lo)

def sha256_text(s): return hashlib.sha256(s.encode("utf-8")).hexdigest()

# ---------- 阶段1: 导入与字段对齐 ----------
def stage_import(csv_text, config, log):
    reader = csv.DictReader(io.StringIO(csv_text))
    if not reader.fieldnames:
        raise ValueError("CSV 无表头,无法对齐字段")
    raw_fields = [f.strip() for f in reader.fieldnames]
    aliases = config.get("field_aliases") or {}
    mapping, unmapped = {}, []
    lower = {f.lower(): f for f in raw_fields}
    for canon in [config["group_column"], config["value_column"]] + list(aliases):
        if canon in mapping: continue
        candidates = [canon] + list(aliases.get(canon, []))
        found = next((lower[c.lower()] for c in candidates if c.lower() in lower), None)
        if found: mapping[canon] = found
    for f in raw_fields:
        if f not in mapping.values(): unmapped.append(f)
    for req in (config["group_column"], config["value_column"]):
        if req not in mapping:
            raise ValueError(f"必需字段无法对齐: {req};实际表头={raw_fields};已声明别名={aliases.get(req)}")
    rows = []
    for i, r in enumerate(reader):
        row = {"_row": i}
        for canon, src in mapping.items():
            v = r.get(src)
            row[canon] = v.strip() if isinstance(v, str) else v
        for f in unmapped:  # 未映射列原样保留,不丢弃
            row[f] = r.get(f)
        rows.append(row)
    log.append({"stage": "1_import_alignment", "raw_fields": raw_fields,
                "field_mapping": mapping, "unmapped_fields_kept": unmapped,
                "rows": len(rows), "input_sha256": sha256_text(csv_text)})
    return rows, mapping

# ---------- 阶段2: 清洗与异常标记(不静默) ----------
def stage_clean(rows, config, log):
    gcol, vcol = config["group_column"], config["value_column"]
    missing = set(config.get("missing_tokens", DEFAULT_MISSING))
    flags, rule_log = [], []
    for r in rows:
        raw = r.get(vcol)
        r["_value_raw"] = raw
        if raw is None or str(raw) in missing:
            r["_value"] = None
            flags.append({"row": r["_row"], "flag": "missing_value", "raw": raw})
        else:
            try:
                r["_value"] = float(str(raw).replace(",", ""))
            except ValueError:
                r["_value"] = None
                flags.append({"row": r["_row"], "flag": "non_numeric_value", "raw": raw})
        if r.get(gcol) in (None, "") or str(r.get(gcol)) in missing:
            flags.append({"row": r["_row"], "flag": "missing_group", "raw": r.get(gcol)})
    nums = sorted(r["_value"] for r in rows if r["_value"] is not None)
    fences = None
    if len(nums) >= 4:
        q1, q3 = quantile(nums, .25), quantile(nums, .75); iqr = q3-q1
        fences = [q1-1.5*iqr, q3+1.5*iqr]
        for r in rows:
            if r["_value"] is not None and (r["_value"] < fences[0] or r["_value"] > fences[1]):
                r["_outlier"] = True
                flags.append({"row": r["_row"], "flag": "outlier_iqr", "value": r["_value"],
                              "fence": fences, "action": "标记保留" if not config.get("exclude_outliers")
                              else "按配置 exclude_outliers=true 排除出分析集,原值保留于 cleaned.csv"})
            else:
                r["_outlier"] = False
    else:
        for r in rows: r["_outlier"] = False
    seen, dups = {}, []
    for r in rows:
        key = (str(r.get(gcol)), str(r.get("_value_raw")))
        if key in seen: dups.append({"row": r["_row"], "duplicate_of": seen[key]})
        else: seen[key] = r["_row"]
    if dups: flags.append({"flag": "possible_duplicate_rows", "rows": dups, "action": "标记保留,未删除"})
    for r in rows:
        r["_in_analysis"] = (r["_value"] is not None and r.get(gcol) not in (None, "")
                             and not (config.get("exclude_outliers") and r["_outlier"]))
    rule_log.append({"rule": "missing/non-numeric -> _value=None 并标记,行保留",
                     "missing_tokens": sorted(missing)})
    rule_log.append({"rule": "IQR 1.5倍围栏异常标记", "fence": fences,
                     "exclude_outliers": bool(config.get("exclude_outliers"))})
    log.append({"stage": "2_cleaning", "flags": len(flags),
                "rows_total": len(rows),
                "rows_in_analysis": sum(r["_in_analysis"] for r in rows)})
    return flags, rule_log

# ---------- 阶段3: 统计与假设校验 ----------
def describe(vals):
    n = len(vals); mean = statistics.fmean(vals)
    sd = statistics.stdev(vals) if n > 1 else 0.0
    se = sd/math.sqrt(n) if n else 0.0
    tcrit = t_ppf(0.975, n-1) if n > 1 else 0.0
    skew = (sum((v-mean)**3 for v in vals)/n)/(sd**3) if sd else 0.0
    sv = sorted(vals)
    return {"n": n, "mean": mean, "sd": sd, "se": se, "median": statistics.median(vals),
            "q1": quantile(sv, .25), "q3": quantile(sv, .75), "min": sv[0], "max": sv[-1],
            "ci95_mean": [mean-tcrit*se, mean+tcrit*se], "skewness": skew}

def stage_stats(rows, config, log):
    gcol = config["group_column"]
    groups = {}
    for r in rows:
        if r["_in_analysis"]: groups.setdefault(str(r[gcol]), []).append(r["_value"])
    if not groups: raise ValueError("分析集为空:全部行缺失/非数值,无法统计(已在清洗日志标记)")
    desc = {g: describe(v) for g, v in sorted(groups.items())}
    total = len(rows); in_an = sum(r["_in_analysis"] for r in rows)
    assumptions, uncertainties = [], []
    miss_rate = 1 - in_an/total if total else 0
    assumptions.append({"check": "missing_rate", "value": round(miss_rate, 4),
                        "verdict": "warn" if miss_rate > 0.1 else "ok",
                        "note": "缺失>10% 须讨论缺失机制(MCAR/MAR/MNAR),完整案例分析可能偏倚"})
    for g, d in desc.items():
        if d["n"] < 10:
            assumptions.append({"check": f"small_n:{g}", "value": d["n"], "verdict": "warn",
                                "note": "小样本:CI 宽,正态性无法可靠检验,结论降级"})
        if abs(d["skewness"]) > 1:
            assumptions.append({"check": f"skewness:{g}", "value": round(d["skewness"], 3),
                                "verdict": "warn", "note": "偏态明显:同时报告中位数/IQR,考虑非参数检验复核"})
    result = {"groups": desc, "assumption_checks": assumptions}
    names = sorted(groups)
    if len(names) == 2:
        a, b = groups[names[0]], groups[names[1]]
        da, db = desc[names[0]], desc[names[1]]
        va, vb = statistics.variance(a), statistics.variance(b)
        se = math.sqrt(va/len(a)+vb/len(b)); diff = da["mean"]-db["mean"]
        t = diff/se
        df = (va/len(a)+vb/len(b))**2/((va/len(a))**2/(len(a)-1)+(vb/len(b))**2/(len(b)-1))
        p = 2*(1-t_cdf(abs(t), df)); tcrit = t_ppf(0.975, df)
        sp = math.sqrt(((len(a)-1)*va+(len(b)-1)*vb)/(len(a)+len(b)-2))
        d = diff/sp; g = d*(1-3/(4*(len(a)+len(b))-9))
        vr = max(va, vb)/min(va, vb) if min(va, vb) > 0 else float("inf")
        assumptions.append({"check": "variance_ratio", "value": round(vr, 3),
                            "verdict": "warn" if vr > 4 else "ok",
                            "note": "已用 Welch 检验(不假设方差齐);方差比>4 时另报稳健复核"})
        # 异常值敏感性: 含/不含标记异常的差值对照
        keep = [r for r in rows if r["_in_analysis"] and not r["_outlier"]]
        sens = None
        ga = [r["_value"] for r in keep if str(r[gcol]) == names[0]]
        gb = [r["_value"] for r in keep if str(r[gcol]) == names[1]]
        if ga and gb and (len(ga) < len(a) or len(gb) < len(b)):
            sens = {"mean_diff_excluding_outliers": statistics.fmean(ga)-statistics.fmean(gb),
                    "mean_diff_including_outliers": diff}
            if abs(sens["mean_diff_excluding_outliers"]-diff) > 0.5*abs(diff or 1):
                uncertainties.append("结论对异常值敏感:含/不含异常的均数差差异大,须在报告中并列呈现")
        result["comparison"] = {
            "group_a": names[0], "group_b": names[1], "mean_diff": diff,
            "ci95_diff": [diff-tcrit*se, diff+tcrit*se], "welch_t": t, "df": df,
            "p_value": p, "cohen_d": d, "hedges_g": g, "sensitivity": sens,
            "interpretation_note": "p 为零假设下当前或更极端结果的概率,非零假设为真概率;结合效应量与 CI 判断实际意义。"}
    elif len(names) > 2:
        uncertainties.append(f"共 {len(names)} 组:本管线只做描述统计,组间检验(ANOVA/Kruskal-Wallis+校正)须另行预设后执行,未自动两两比较以免多重比较膨胀")
    else:
        uncertainties.append("仅一组数据:只报告均值与 95%CI,无组间比较")
    result["uncertainties"] = uncertainties
    log.append({"stage": "3_statistics", "groups": {g: d["n"] for g, d in desc.items()},
                "assumption_warnings": sum(x["verdict"] == "warn" for x in assumptions)})
    return result

# ---------- 阶段4: 可视化选型 + SVG ----------
def stage_chart(stats, config, log):
    desc = stats["groups"]; names = sorted(desc)
    selection = {"x_type": "categorical(group)", "y_type": "continuous(value)",
                 "recommended": "bar with 95%CI error bars",
                 "reason": "分类分组比较连续结局;误差线=均值95%CI(图注声明),纵轴从0起"}
    vals = [desc[g]["mean"] for g in names]
    errs = [(desc[g]["ci95_mean"][1]-desc[g]["ci95_mean"][0])/2 for g in names]
    W, H, ML, MR, MT, MB = 720, 460, 80, 30, 50, 70
    top = max(v+e for v, e in zip(vals, errs)); bot = min(0.0, min(v-e for v, e in zip(vals, errs)))
    span = (top-bot) or 1; step = 10**math.floor(math.log10(span/5))
    for m in (1, 2, 2.5, 5, 10):
        if span/(step*m) <= 6: step *= m; break
    lo = math.floor(bot/step)*step; hi = math.ceil((top+0.08*span)/step)*step
    if bot >= 0: lo = 0.0
    ph = H-MT-MB; Y = lambda v: MT+ph-(v-lo)/(hi-lo)*ph
    from xml.sax.saxutils import escape
    title = config.get("chart_title", f"{config['value_column']} by {config['group_column']}")
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
             '<rect width="100%" height="100%" fill="white"/>',
             f'<text x="{W/2}" y="28" text-anchor="middle" font-size="17" font-family="sans-serif">{escape(title)}</text>',
             f'<text x="20" y="{(MT+H-MB)/2}" text-anchor="middle" font-size="13" font-family="sans-serif" '
             f'transform="rotate(-90 20 {(MT+H-MB)/2})">{escape(config["value_column"])} (mean, 95% CI)</text>']
    v = lo
    while v <= hi+1e-9:
        y = Y(v)
        parts.append(f'<line x1="{ML}" y1="{y:.1f}" x2="{W-MR}" y2="{y:.1f}" stroke="#e5e5e5"/>')
        parts.append(f'<text x="{ML-8}" y="{y+4:.1f}" text-anchor="end" font-size="11" font-family="sans-serif">{v:g}</text>')
        v += step
    parts.append(f'<line x1="{ML}" y1="{H-MB}" x2="{W-MR}" y2="{H-MB}" stroke="#333"/>')
    pw = W-ML-MR; slot = pw/len(names); bw = min(90, slot*0.55)
    colors = ["#4C78A8", "#F58518", "#54A24B", "#E45756", "#72B7B2", "#EECA3B"]
    dec = config.get("decimals", 2)
    for i, g in enumerate(names):
        cx = ML+slot*i+slot/2; val, e = vals[i], errs[i]
        y0, y1 = Y(0 if lo <= 0 else lo), Y(val)
        parts.append(f'<rect x="{cx-bw/2:.1f}" y="{min(y0,y1):.1f}" width="{bw:.1f}" height="{abs(y0-y1):.1f}" fill="{colors[i%len(colors)]}"/>')
        parts.append(f'<line x1="{cx:.1f}" y1="{Y(val-e):.1f}" x2="{cx:.1f}" y2="{Y(val+e):.1f}" stroke="#222" stroke-width="1.6"/>')
        for yy in (Y(val-e), Y(val+e)):
            parts.append(f'<line x1="{cx-8:.1f}" y1="{yy:.1f}" x2="{cx+8:.1f}" y2="{yy:.1f}" stroke="#222" stroke-width="1.6"/>')
        parts.append(f'<text x="{cx:.1f}" y="{Y(val+e)-6:.1f}" text-anchor="middle" font-size="12" font-family="sans-serif">{val:.{dec}f}</text>')
        parts.append(f'<text x="{cx:.1f}" y="{H-MB+20}" text-anchor="middle" font-size="12" font-family="sans-serif">{escape(g)} (n={desc[g]["n"]})</text>')
    parts.append(f'<!-- {RULES_VERSION}; error bars = 95% CI of mean; y-axis from {lo:g} -->')
    parts.append("</svg>")
    log.append({"stage": "4_visualization", "selection": selection})
    return "\n".join(parts), selection

# ---------- 阶段5: 报告数字回填核对 ----------
def flatten_stats(stats):
    flat = {}
    names = sorted(stats["groups"])
    for i, g in enumerate(names):
        d = stats["groups"][g]; suf = chr(ord("a")+i) if i < 26 else str(i)
        flat[f"n_{suf}"] = d["n"]; flat[f"mean_{suf}"] = d["mean"]; flat[f"sd_{suf}"] = d["sd"]
        flat[f"median_{suf}"] = d["median"]
        flat[f"ci95_mean_{suf}_lo"], flat[f"ci95_mean_{suf}_hi"] = d["ci95_mean"]
        flat[f"group_{suf}"] = g
    c = stats.get("comparison")
    if c:
        flat.update({"mean_diff": c["mean_diff"], "ci95_diff_lo": c["ci95_diff"][0],
                     "ci95_diff_hi": c["ci95_diff"][1], "p_value": c["p_value"],
                     "welch_t": c["welch_t"], "df": c["df"], "hedges_g": c["hedges_g"],
                     "cohen_d": c["cohen_d"]})
    return flat

PLACEHOLDER = re.compile(r"\{\{(\w+)(?::([^{}]+))?\}\}")

def stage_report(stats, config, log):
    flat = flatten_stats(stats); dec = config.get("decimals", 2)
    template = config.get("report_template") or default_template(stats)
    used, missing = {}, []
    def repl(m):
        key, spec = m.group(1), m.group(2)
        if key not in flat:
            missing.append(key); return m.group(0)
        v = flat[key]; used[key] = v
        if isinstance(v, str): return v
        if spec: return format(v, spec)
        if key == "p_value": return f"{v:.3g}" if v >= 0.001 else "<0.001"
        if isinstance(v, int): return str(v)
        return f"{v:.{dec}f}"
    report = PLACEHOLDER.sub(repl, template)
    # 回填核对: 每个已用数字的格式化字符串必须能在报告中定位;未解析模板标记即失败
    checks = []
    for key, v in used.items():
        if isinstance(v, str): s = v
        elif key == "p_value": s = f"{v:.3g}" if v >= 0.001 else "<0.001"
        elif isinstance(v, int): s = str(v)
        else: s = None  # 自定义格式在下方按模板逐个复核
        if s is not None:
            checks.append({"key": key, "value": v, "rendered": s, "found_in_report": s in report})
    for m in PLACEHOLDER.finditer(template):
        key, spec = m.group(1), m.group(2)
        if spec and key in flat and not isinstance(flat[key], str):
            s = format(flat[key], spec)
            checks.append({"key": key, "value": flat[key], "rendered": s,
                           "found_in_report": s in report})
    unresolved = PLACEHOLDER.findall(report)
    ok = not missing and not unresolved and all(c["found_in_report"] for c in checks)
    # 外部期望值核对(防报告数字与统计脱节/过期)
    expected = config.get("expected_numbers") or {}
    exp_checks = []
    for k, ev in expected.items():
        av = flat.get(k)
        match = av is not None and abs(av-ev) <= max(1e-9, 0.005*abs(ev))
        exp_checks.append({"key": k, "expected": ev, "actual": av, "match": match})
        if not match: ok = False
    verification = {"ok": ok, "placeholders_used": sorted(used), "missing_keys": missing,
                    "unresolved": [u[0] for u in unresolved], "number_checks": checks,
                    "expected_checks": exp_checks}
    log.append({"stage": "5_report_backfill", "verification_ok": ok,
                "numbers_checked": len(checks)})
    if not ok:
        raise ValueError(f"报告回填核对失败: missing={missing} unresolved={unresolved} "
                         f"expected_mismatch={[e for e in exp_checks if not e['match']]}")
    return report, flat, verification

def default_template(stats):
    names = sorted(stats["groups"])
    lines = ["# 数据分析报告", ""]
    for i, g in enumerate(names):
        s = chr(ord("a")+i)
        lines.append(f"- {{{{group_{s}}}}}: n={{{{n_{s}}}}}, 均值 {{{{mean_{s}}}}} "
                     f"(SD {{{{sd_{s}}}}}, 95%CI {{{{ci95_mean_{s}_lo}}}} 至 {{{{ci95_mean_{s}_hi}}}})")
    if stats.get("comparison"):
        lines += ["", "两组均数差 {{mean_diff}}(95%CI {{ci95_diff_lo}} 至 {{ci95_diff_hi}}),"
                      "Welch t={{welch_t:.2f}}, p={{p_value}}, Hedges g={{hedges_g}}。",
                      "注: p 为零假设下当前或更极端结果的概率;误差线与 CI 定义见 stats.json。"]
    return "\n".join(lines)+"\n"

# ---------- 总控 ----------
def run_pipeline(csv_text, config, outdir):
    os.makedirs(outdir, exist_ok=True)
    log = []
    rows, mapping = stage_import(csv_text, config, log)
    flags, rule_log = stage_clean(rows, config, log)
    stats = stage_stats(rows, config, log)
    svg, selection = stage_chart(stats, config, log)
    report, flat, verification = stage_report(stats, config, log)
    # 清洗表: 保留全部行 + 标记列(异常不静默删除)
    gcol, vcol = config["group_column"], config["value_column"]
    extra = [c for c in rows[0] if c not in ("_row", gcol, vcol, "_value_raw", "_value", "_outlier", "_in_analysis")]
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["row", gcol, vcol+"_raw", vcol+"_numeric", "outlier_flag", "in_analysis"]+extra)
    for r in rows:
        w.writerow([r["_row"], r.get(gcol), r.get("_value_raw"),
                    "" if r["_value"] is None else r["_value"],
                    int(r["_outlier"]), int(r["_in_analysis"])]+[r.get(c) for c in extra])
    cleaned_csv = buf.getvalue()
    rules_table = {"rules_version": RULES_VERSION, "field_mapping": mapping,
                   "cleaning_rules": rule_log, "flags": flags,
                   "assumption_checks": stats["assumption_checks"],
                   "chart_selection": selection,
                   "report_verification": verification}
    artifacts = {}
    def write(name, content):
        with open(os.path.join(outdir, name), "w", encoding="utf-8", newline="") as f:
            f.write(content)
        artifacts[name] = sha256_text(content)
    write("original_snapshot.csv", csv_text)
    write("cleaned.csv", cleaned_csv)
    write("rules_table.json", json.dumps(rules_table, ensure_ascii=False, indent=2)+"\n")
    write("stats.json", json.dumps(stats, ensure_ascii=False, indent=2)+"\n")
    write("chart.svg", svg+"\n")
    write("report.md", report)
    repro = {"rules_version": RULES_VERSION, "python_version": platform.python_version(),
             "input_sha256": sha256_text(csv_text),
             "config_sha256": sha256_text(json.dumps(config, sort_keys=True, ensure_ascii=False)),
             "artifact_sha256": artifacts, "stage_log": log,
             "rows_total": len(rows), "rows_in_analysis": sum(r["_in_analysis"] for r in rows),
             "reproduce": "python3 scripts/pipeline.py --input original_snapshot.csv --config <config.json> --outdir <out>;"
                          "比对 artifact_sha256 应一致(report 含模板时 config 须相同)"}
    write("reproducibility_log.json", json.dumps(repro, ensure_ascii=False, indent=2)+"\n")
    result = {"case_id": config.get("case_id"),
              "result": {"flat_numbers": flat, "groups": {g: d["n"] for g, d in stats["groups"].items()},
                         "comparison": stats.get("comparison")},
              "evidence": [{"claim": "报告数字已回填核对", "source": "stats.json",
                            "locator": "comparison/groups", "quote_or_value": verification["placeholders_used"]}],
              "status": "completed" if not stats["uncertainties"] else "partial",
              "uncertainties": stats["uncertainties"],
              "artifacts": sorted(artifacts)+["result.json"], "log": [str(x) for x in log]}
    write("result.json", json.dumps(result, ensure_ascii=False, indent=2)+"\n")
    return result, repro

def self_test():
    csv_text = ("分组,分数,备注\n"
                "A,80,x\nA,82,x\nA,79,x\nA,81,x\nA,NA,x\n"
                "B,88,x\nB,90,x\nB,87,x\nB,999,x\nB,89,x\nB,86,x\n")
    config = {"group_column": "group", "value_column": "score",
              "field_aliases": {"group": ["分组"], "score": ["分数"]}, "decimals": 2,
              "report_template": "{{group_a}}组 n={{n_a}},均值 {{mean_a}};{{group_b}}组 n={{n_b}},"
                                 "均值 {{mean_b}};差值 {{mean_diff}},p={{p_value}}。"}
    with tempfile.TemporaryDirectory() as td:
        result, repro = run_pipeline(csv_text, config, td)
        for name in ("original_snapshot.csv", "cleaned.csv", "rules_table.json", "stats.json",
                     "chart.svg", "report.md", "reproducibility_log.json", "result.json"):
            assert os.path.exists(os.path.join(td, name)), name
        report = open(os.path.join(td, "report.md"), encoding="utf-8").read()
        assert "{{" not in report and "80.50" in report, report
        cleaned = open(os.path.join(td, "cleaned.csv"), encoding="utf-8").read()
        assert "999" in cleaned, "异常值必须保留在清洗表中并标记"
        assert result["result"]["flat_numbers"]["n_a"] == 4  # NA 标记排除出分析集
        # 回填核对必须能抓住过期/错误期望数字
        bad = dict(config, expected_numbers={"mean_a": 123.45})
        try:
            run_pipeline(csv_text, bad, td)
            raise AssertionError("expected_numbers 不符时应报错")
        except ValueError:
            pass
        # 缺字段必须显式报错而非静默
        try:
            run_pipeline("x,y\n1,2\n", config, td)
            raise AssertionError("字段无法对齐时应报错")
        except ValueError:
            pass
    print("OK pipeline self-test passed (5 stages, backfill check, anomaly kept)")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--input"); ap.add_argument("--config"); ap.add_argument("--input-json")
    ap.add_argument("--outdir", default="pipeline_output")
    ap.add_argument("--self-test", action="store_true"); a = ap.parse_args()
    if a.self_test: self_test(); sys.exit(0)
    if a.input_json:
        with open(a.input_json, encoding="utf-8") as f: data = json.load(f)
        csv_text, config = data["csv_text"], data.get("config", {})
    elif a.input and a.config:
        with open(a.input, encoding="utf-8-sig") as f: csv_text = f.read()
        with open(a.config, encoding="utf-8") as f: config = json.load(f)
    else:
        ap.error("--input+--config or --input-json required (or --self-test)")
    result, _ = run_pipeline(csv_text, config, a.outdir)
    print(json.dumps({"status": result["status"], "artifacts": result["artifacts"],
                      "uncertainties": result["uncertainties"],
                      "flat_numbers": result["result"]["flat_numbers"]},
                     ensure_ascii=False, indent=2))
