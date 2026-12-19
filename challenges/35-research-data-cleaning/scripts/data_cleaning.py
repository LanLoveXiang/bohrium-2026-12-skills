#!/usr/bin/env python3
"""科研数据清洗管线: 类型推断、缺失/异常标记(不静默删除)、清洗前后对照+规则日志。
标准库 only。用法:
  python3 data_cleaning.py --input examples/input.json [--output out.json]
  python3 data_cleaning.py --csv data.csv --output out.json
输入JSON: {"csv_text":"a,b\\n1,2", "rules":{"trim":true,"missing_tokens":["NA","-"],
  "numeric_columns":["a"],"outlier":"iqr","dedupe":false}}
原则: 异常只标记不删除;缺失保留为空并计数;任何值改动写入 rule_log(行/列/原值/新值/规则)。
"""
import argparse, csv, io, json, math, statistics, sys
from collections import Counter

RULES_VERSION = "cleaning-rules-1.0"
DEFAULT_MISSING = ["", "NA", "N/A", "null", "NULL", "nan", "NaN", "-", "--", "缺失", "未知"]

def infer_type(values):
    vals = [v for v in values if v not in (None,"")]
    if not vals: return "empty"
    def is_num(v):
        try: float(str(v).replace(",","")); return True
        except ValueError: return False
    if all(is_num(v) for v in vals):
        return "integer" if all(float(str(v).replace(",","")).is_integer() for v in vals) else "float"
    if len(set(map(str,vals))) <= max(10, len(vals)//5): return "categorical"
    return "text"

def quantile(sorted_vals, q):
    if not sorted_vals: return None
    pos = q*(len(sorted_vals)-1); lo = int(math.floor(pos)); hi = min(lo+1, len(sorted_vals)-1)
    return sorted_vals[lo] + (sorted_vals[hi]-sorted_vals[lo])*(pos-lo)

def clean(rows, rules=None):
    rules = rules or {}
    missing_tokens = set(rules.get("missing_tokens", DEFAULT_MISSING))
    trim = rules.get("trim", True)
    log, flags = [], []
    if not rows: return {"error":"no rows"}
    cols = list(rows[0].keys())
    original_snapshot = [dict(r) for r in rows]
    cleaned = []
    for i, r in enumerate(rows):
        nr = {}
        for c in cols:
            v = r.get(c)
            raw = v
            if isinstance(v, str) and trim and v != v.strip():
                v = v.strip()
                log.append({"row":i,"column":c,"rule":"trim_whitespace","from":raw,"to":v})
            if isinstance(v,str) and v in missing_tokens:
                if v != "":
                    log.append({"row":i,"column":c,"rule":"missing_token_to_empty","from":v,"to":""})
                v = ""
                flags.append({"row":i,"column":c,"flag":"missing","value":raw})
            nr[c] = v
        cleaned.append(nr)
    # 类型推断与数值转换(转换失败标记,不丢弃)
    col_types = {}
    for c in cols:
        t = infer_type([r[c] for r in cleaned])
        if c in (rules.get("numeric_columns") or []): t = "float"
        col_types[c] = t
        if t in ("integer","float"):
            for i, r in enumerate(cleaned):
                if r[c] == "": continue
                try:
                    num = float(str(r[c]).replace(",",""))
                    r[c] = int(num) if t=="integer" and num.is_integer() else num
                except ValueError:
                    flags.append({"row":i,"column":c,"flag":"non_numeric_in_numeric_column","value":r[c]})
    # 异常标记: IQR 1.5 倍 + z>3.5, 只标记
    outlier_stats = {}
    for c in cols:
        if col_types[c] not in ("integer","float"): continue
        nums = sorted(r[c] for r in cleaned if isinstance(r[c],(int,float)))
        if len(nums) < 4: continue
        q1, q3 = quantile(nums,0.25), quantile(nums,0.75)
        iqr = q3-q1; lo, hi = q1-1.5*iqr, q3+1.5*iqr
        mean, sd = statistics.fmean(nums), (statistics.pstdev(nums) or 0)
        outlier_stats[c] = {"q1":q1,"q3":q3,"iqr":iqr,"fence":[lo,hi],"mean":mean,"sd_pop":sd}
        for i, r in enumerate(cleaned):
            v = r[c]
            if isinstance(v,(int,float)) and (v < lo or v > hi):
                z = (v-mean)/sd if sd else 0
                flags.append({"row":i,"column":c,"flag":"outlier_iqr","value":v,"z":round(z,3),
                              "action":"标记保留,未删除;处置须人工决定并记录"})
    # 重复行标记(不自动删,除非 rules.dedupe=true 且日志记录)
    seen, dup_rows = {}, []
    for i, r in enumerate(cleaned):
        key = tuple(str(r[c]) for c in cols)
        if key in seen: dup_rows.append({"row":i,"duplicate_of":seen[key]})
        else: seen[key] = i
    if dup_rows:
        flags.append({"flag":"duplicate_rows","rows":dup_rows,
                      "action":"已删除并记录" if rules.get("dedupe") else "标记保留,未删除"})
    final = cleaned
    if rules.get("dedupe") and dup_rows:
        drop = {d["row"] for d in dup_rows}
        final = [r for i,r in enumerate(cleaned) if i not in drop]
        log.append({"rule":"dedupe_rows","dropped_rows":sorted(drop)})
    def col_summary(data):
        s = {}
        for c in cols:
            vals = [r[c] for r in data]
            nums = [v for v in vals if isinstance(v,(int,float))]
            s[c] = {"type":col_types[c],"missing":sum(1 for v in vals if v in ("",None)),
                    "unique":len(set(map(str,vals)))}
            if nums:
                s[c].update({"n_numeric":len(nums),"mean":statistics.fmean(nums),
                             "min":min(nums),"max":max(nums)})
        return s
    return {"rules_version":RULES_VERSION,"columns":cols,"column_types":col_types,
            "rows_before":len(rows),"rows_after":len(final),
            "summary_before":col_summary(original_snapshot if False else
                [{c:(float(r[c]) if col_types[c] in ("integer","float") and str(r[c]).strip() not in missing_tokens
                     and _is_num(r[c]) else r[c]) for c in cols} for r in original_snapshot]),
            "summary_after":col_summary(final),
            "outlier_stats":outlier_stats,"flags":flags,"rule_log":log,
            "cleaned_rows":final,
            "principle":"异常/缺失/重复默认只标记不删除;删除仅在规则显式开启且写入 rule_log 时发生。"}

def _is_num(v):
    try: float(str(v).replace(",","").strip()); return True
    except (ValueError, AttributeError): return False

def rows_from_csv_text(text):
    return list(csv.DictReader(io.StringIO(text)))

def self_test():
    data = {"csv_text":"id,score,group\n1, 80 ,A\n2,NA,A\n3,82,B\n4,999,B\n5,79,A\n6,81,B\n7,80,A\n8,83,B\n",
            "rules":{"numeric_columns":["id","score"]}}
    r = clean(rows_from_csv_text(data["csv_text"]), data["rules"])
    assert r["rows_before"] == 8 and r["rows_after"] == 8, "异常不得静默删除"
    assert any(f.get("flag")=="outlier_iqr" and f["value"]==999 for f in r["flags"])
    assert any(f.get("flag")=="missing" for f in r["flags"])
    assert any(l["rule"]=="trim_whitespace" for l in r["rule_log"])
    assert r["summary_after"]["score"]["missing"] == 1
    print("OK data_cleaning self-test passed")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--input"); ap.add_argument("--csv")
    ap.add_argument("--output"); ap.add_argument("--self-test", action="store_true"); a = ap.parse_args()
    if a.self_test: self_test(); sys.exit(0)
    if a.csv:
        with open(a.csv, encoding="utf-8-sig", newline="") as f: rows = list(csv.DictReader(f))
        result = clean(rows)
    elif a.input:
        with open(a.input, encoding="utf-8") as f: data = json.load(f)
        rows = rows_from_csv_text(data["csv_text"]) if "csv_text" in data else data["rows"]
        result = clean(rows, data.get("rules"))
    else:
        ap.error("--input or --csv required (or --self-test)")
    out = json.dumps(result, ensure_ascii=False, indent=2)
    if a.output:
        with open(a.output,"w",encoding="utf-8") as f: f.write(out+"\n")
    print(out)
