#!/usr/bin/env python3
"""科研数据清洗管线: 类型推断、缺失/异常标记(不静默删除)、清洗前后对照+规则日志。
标准库 only。用法:
  python3 data_cleaning.py --input examples/input.json [--output out.json]
  python3 data_cleaning.py --csv data.csv --output out.json
输入JSON: {"csv_text":"a,b\\n1,2", "rules":{"trim":true,"missing_tokens":["NA","-"],
  "numeric_columns":["a"],"outlier":"iqr","dedupe":false}}
原则: 异常只标记不删除;缺失保留为空并计数;任何值改动写入 rule_log(行/列/原值/新值/规则)。
"""
import argparse, csv, io, json, math, re, statistics, sys, unicodedata
from collections import Counter

RULES_VERSION = "cleaning-rules-2.0-aggregate-workorder"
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


MOJIBAKE_RE = re.compile(r"(\ufffd|Ã.|Â.|æ.|ç.|å.|è.|ï¼|â€)")
def normalize_encoding(v):
    """Deterministic, reversible storage/encoding repairs only. Returns (new, [rules])."""
    if not isinstance(v, str): return v, []
    orig, applied = v, []
    v = v.replace("\u00a0", " ").replace("\u3000", " ").replace("\u2212", "-").replace("\u2013", "-")
    if v != orig: applied.append("unicode_space_minus_normalized")
    fw = unicodedata.normalize("NFKC", v)
    if fw != v: v = fw; applied.append("fullwidth_nfkc_normalized")
    return v, applied

def norm_key(v):
    v, _ = normalize_encoding(str(v))
    return re.sub(r"\s+", "", v.strip().lower())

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
            if isinstance(v, str) and MOJIBAKE_RE.search(v):
                flags.append({"row":i,"column":c,"flag":"encoding_fault_suspected","value":raw,
                              "action":"标记保留原串;仅可逆还原或工单明示时才修复,禁止猜原文"})
            v, _enc_rules = normalize_encoding(v)
            for _er in _enc_rules:
                log.append({"row":i,"column":c,"rule":_er,"from":raw,"to":v})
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
                    sem = ("censored_or_limit" if str(r[c]).strip()[:1] in "<>≤≥" else
                           "range_or_uncertainty" if any(t in str(r[c]) for t in ("±","~","–")) else
                           "percent_value" if str(r[c]).strip().endswith("%") else "non_numeric")
                    flags.append({"row":i,"column":c,"flag":"non_numeric_in_numeric_column",
                                  "semantic":sem,"value":r[c],
                                  "action":"保留原串不插补;按字典/工单语义处置"})
    # 逐指标 QC 范围(字典/工单,按源单位在换算前判定): 越界只标记保留, 绝不删改/插补
    for c, rng in (rules.get("qc_ranges") or {}).items():
        if c not in cols or not rng: continue
        lo_q, hi_q = (list(rng)+[None,None])[:2]
        for i, r in enumerate(cleaned):
            v = r[c]
            if isinstance(v,(int,float)) and ((lo_q is not None and v < lo_q) or (hi_q is not None and v > hi_q)):
                flags.append({"row":i,"column":c,"flag":"qc_out_of_range","value":v,
                              "qc_range":[lo_q,hi_q],"action":"标记保留;处置以工单为准,禁止插补/盖帽"})
    # 单位换算: 仅工单/rules 明示的系数, 逐格记日志, 可逆
    for c, spec in (rules.get("unit_conversions") or {}).items():
        if c not in cols: continue
        factor = spec.get("factor") if isinstance(spec, dict) else spec
        if not factor: continue
        for i, r in enumerate(cleaned):
            if isinstance(r[c], (int, float)):
                old = r[c]; r[c] = old * float(factor)
                log.append({"row":i,"column":c,"rule":"unit_conversion","from":old,"to":r[c],
                            "factor":factor,"from_unit":(spec.get("from") if isinstance(spec,dict) else None),
                            "to_unit":(spec.get("to") if isinstance(spec,dict) else None)})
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
    pk = rules.get("primary_key") or []
    if isinstance(pk, str): pk = [pk]
    if pk and all(c in cols for c in pk):
        groups, ngroups = {}, {}
        for i, r in enumerate(cleaned):
            groups.setdefault(tuple(str(r[c]) for c in pk), []).append(i)
            ngroups.setdefault(tuple(norm_key(r[c]) for c in pk), []).append(i)
        for k, idxs in groups.items():
            if len(idxs) > 1:
                flags.append({"flag":"primary_key_duplicate","key_columns":pk,"key":list(k),
                              "rows":idxs,"action":"逐组决定保留哪条及依据;无工单依据全部保留待确认"})
        for k, idxs in ngroups.items():
            if len(idxs) > 1 and len({tuple(str(cleaned[i][c]) for c in pk) for i in idxs}) > 1:
                flags.append({"flag":"near_duplicate_key","key_columns":pk,"normalized_key":list(k),
                              "rows":idxs,"action":"大小写/空格/全半角归一后同键;核对是否为同一记录"})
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
    flag_counts = Counter(f.get("flag","?") for f in flags)
    quality = {}
    for c in cols:
        vals = [r[c] for r in final]
        miss = sum(1 for v in vals if v in ("",None))
        quality[c] = {"type":col_types[c],"missing":miss,
                      "missing_rate":round(miss/len(vals),4) if vals else None,
                      "flags":dict(Counter(f.get("flag") for f in flags if f.get("column")==c)),
                      "conversions":sum(1 for l in log if l.get("column")==c)}
    consistency = {
        "rows_conserved_or_logged": len(final) == len(rows) or bool(rules.get("dedupe")),
        "missing_recomputed_match": all(
            quality[c]["missing"] == sum(1 for r in final if r[c] in ("",None)) for c in cols),
        "flag_counts": dict(flag_counts),
        "no_imputation": True,
        "note":"报告数字由清洗后行复算;缺失/无效值未插补,聚合值未做总体推断"}
    return {"rules_version":RULES_VERSION,"columns":cols,"column_types":col_types,
            "rows_before":len(rows),"rows_after":len(final),
            "summary_before":col_summary(original_snapshot if False else
                [{c:(float(r[c]) if col_types[c] in ("integer","float") and str(r[c]).strip() not in missing_tokens
                     and _is_num(r[c]) else r[c]) for c in cols} for r in original_snapshot]),
            "summary_after":col_summary(final),
            "outlier_stats":outlier_stats,"flags":flags,"rule_log":log,
            "cleaned_rows":final,"quality_report":quality,"consistency_check":consistency,
            "principle":"聚合表转录:只修确定性编码/存储故障与工单明示转换;缺失/无效绝不插补;QC/IQR只标记;删除仅工单显式开启且逐行记日志。"}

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
    # aggregate/workorder path: encoding fault, QC, primary key, unit conversion, no imputation
    rows2 = rows_from_csv_text("id,val,note\nA1,\uff11\uff10,ok\n a1 ,200,\ufffd\nA2,<0.5,ok\nA3,,ok\n")
    r2 = clean(rows2, {"numeric_columns":["val"],"primary_key":["id"],
                       "qc_ranges":{"val":[0,100]},"unit_conversions":{"val":{"factor":0.001,"from":"mg/L","to":"g/L"}}})
    assert any(f.get("flag")=="qc_out_of_range" for f in r2["flags"]), r2["flags"]
    assert any(f.get("flag")=="near_duplicate_key" for f in r2["flags"]), r2["flags"]
    assert any(f.get("flag")=="encoding_fault_suspected" for f in r2["flags"])
    assert any(f.get("semantic")=="censored_or_limit" for f in r2["flags"])
    assert r2["cleaned_rows"][3]["val"] == "", "缺失不得插补"
    assert r2["consistency_check"]["missing_recomputed_match"]
    print("OK data_cleaning self-test passed")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--input"); ap.add_argument("--csv")
    ap.add_argument("--output"); ap.add_argument("--rules"); ap.add_argument("--cleaned-csv")
    ap.add_argument("--self-test", action="store_true"); a = ap.parse_args()
    file_rules = {}
    if a.rules:
        with open(a.rules, encoding="utf-8") as f: file_rules = json.load(f)
    if a.self_test: self_test(); sys.exit(0)
    if a.csv:
        raw = open(a.csv, "rb").read()
        text = None
        for enc in ("utf-8-sig", "gb18030"):
            try: text = raw.decode(enc); break
            except UnicodeDecodeError: continue
        if text is None: text = raw.decode("utf-8", errors="replace")
        try: dialect = csv.Sniffer().sniff(text[:4096], delimiters=",\t;|")
        except csv.Error: dialect = csv.excel
        rows = list(csv.DictReader(io.StringIO(text), dialect=dialect))
        result = clean(rows, file_rules)
    elif a.input:
        with open(a.input, encoding="utf-8") as f: data = json.load(f)
        rows = rows_from_csv_text(data["csv_text"]) if "csv_text" in data else data["rows"]
        result = clean(rows, {**(data.get("rules") or {}), **file_rules})
    else:
        ap.error("--input or --csv required (or --self-test)")
    if a.cleaned_csv and result.get("cleaned_rows") is not None:
        with open(a.cleaned_csv, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=result["columns"]); w.writeheader()
            w.writerows(result["cleaned_rows"])
    out = json.dumps(result, ensure_ascii=False, indent=2)
    if a.output:
        with open(a.output,"w",encoding="utf-8") as f: f.write(out+"\n")
    print(out)
