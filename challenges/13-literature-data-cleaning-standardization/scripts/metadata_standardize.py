#!/usr/bin/env python3
"""文献抽取数据清洗：指标/物质/条件身份、数值解析、单位换算、重复抽取与冲突判定 + 书目元数据规范化。
标准库 only，不联网，不删除任何记录。输入 {"records":[{authors,title,journal,year,doi,...}]}
用法: python3 metadata_standardize.py input.json [-o cleaned.json] [--csv comparison.csv]
      python3 metadata_standardize.py --self-test
"""
import argparse, csv, io, json, re, sys
from collections import defaultdict

RULES_VERSION = "rules-v2"
JOURNAL_MAP = {
    "j. biol. chem.": "Journal of Biological Chemistry",
    "proc. natl. acad. sci. usa": "Proceedings of the National Academy of Sciences",
    "pnas": "Proceedings of the National Academy of Sciences",
    "n engl j med": "New England Journal of Medicine",
    "jama": "JAMA",
    "nat. commun.": "Nature Communications",
    "sci. rep.": "Scientific Reports",
    "plos one": "PLOS ONE",
    "ieee trans. pattern anal. mach. intell.": "IEEE Transactions on Pattern Analysis and Machine Intelligence",
}
KEEP_UPPER = {"DNA", "RNA", "IEEE", "ACM", "JAMA", "PLOS", "BMJ", "USA"}
DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
CORP_WORDS = ("university", "institute", "group", "consortium", "committee", "laboratory")


def norm_doi(raw):
    if raw is None or str(raw).strip() == "":
        return None, [], ["doi_missing"]
    s = str(raw).strip()
    changes = []
    low = s.lower()
    for p in ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/", "http://dx.doi.org/", "doi:"):
        if low.startswith(p):
            s = s[len(p):].strip(); changes.append("doi_strip_prefix"); break
    if s and s[-1] in ".,;":
        s = s.rstrip(".,;"); changes.append("doi_strip_trailing_punct")
    if s != s.lower():
        s = s.lower(); changes.append("doi_lowercase")
    anomalies = [] if DOI_RE.match(s) else ["doi_invalid"]
    return s, changes, anomalies


def norm_author_one(name):
    """返回 (标准化名, anomalies)。歧义不调序。"""
    n = " ".join(str(name).strip().split())
    if not n:
        return n, ["author_empty"]
    if n.lower() in ("et al.", "et al", "等"):
        return "et al.", ["author_truncated"]
    if any(w in n.lower() for w in CORP_WORDS):
        return n, ["author_corporate"]
    if re.search(r"[一-鿿]", n):
        return n, []  # 汉字姓名原样保留
    anomalies = []
    if "," in n:
        family, given = [p.strip() for p in n.split(",", 1)]
    else:
        parts = n.split()
        if len(parts) == 2 and all(p.isalpha() and len(p) > 1 for p in parts) \
                and not any("." in p for p in parts):
            anomalies.append("author_ambiguous")  # 如 Zhang Wei 顺序不明，不调序
            return n, anomalies
        family, given = parts[-1], " ".join(parts[:-1])
    if family.isupper() and len(family) > 1:
        if family.startswith(("MC", "MAC")) or "'" in family:
            anomalies.append("author_case_uncertain")
        else:
            family = family.capitalize()
    initials = []
    for tok in given.replace(".", " ").split():
        if "-" in tok:
            initials.append(".-".join(p[0].upper() for p in tok.split("-") if p) + ".")
        elif tok:
            initials.append(tok[0].upper() + ".")
    std = family + (", " + " ".join(initials) if initials else "")
    return std, anomalies


def norm_authors(raw):
    if raw is None or (isinstance(raw, str) and not raw.strip()) or raw == []:
        return None, [], ["authors_missing"]
    names = raw if isinstance(raw, list) else re.split(r";|\band\b", str(raw))
    # "Picard, Jean-Luc et al." 形式：截断标记连在末位作者后
    extra_anomalies = []
    cleaned_names = []
    for nm in names:
        m = re.search(r"\s+et al\.?$", str(nm).strip(), re.I)
        if m and str(nm).strip().lower() not in ("et al.", "et al"):
            cleaned_names.append(str(nm).strip()[:m.start()])
            extra_anomalies.append("author_truncated")
        else:
            cleaned_names.append(nm)
    names = cleaned_names
    out, anomalies = [], list(extra_anomalies)
    for nm in names:
        if str(nm).strip():
            std, an = norm_author_one(nm)
            out.append(std); anomalies += an
    joined = "; ".join(out)
    changes = ["authors_normalized"] if joined != str(raw).strip() else []
    return joined, changes, anomalies


def norm_journal(raw):
    if raw is None or not str(raw).strip():
        return None, [], ["journal_missing"]
    s = " ".join(str(raw).strip().split())
    key = s.lower()
    if key in JOURNAL_MAP:
        return JOURNAL_MAP[key], ["journal_expand_abbrev"], []
    anomalies = ["journal_unmapped"] if ("." in s or s.isupper()) else []
    titled = " ".join(w if w.upper() in KEEP_UPPER else w.capitalize() for w in s.split())
    changes = ["journal_case"] if titled != s else []
    return titled, changes, anomalies


def norm_year(raw, current_year=2026):
    if raw is None or str(raw).strip() == "":
        return None, [], ["year_missing"]
    s = str(raw).strip()
    m = re.search(r"(1[5-9]\d\d|20\d\d|21\d\d)([a-z])?\b", s)
    if not m:
        return None, [], ["year_unparseable"]
    y = int(m.group(1))
    anomalies = []
    if m.group(2):
        anomalies.append("year_suffix")
    if y < 1800 or y > current_year + 1:
        anomalies.append("year_out_of_range")
    changes = ["year_extracted"] if s != str(y) else []
    return y, changes, anomalies


def norm_title_key(t):
    return re.sub(r"[^a-z0-9一-鿿]+", " ", str(t or "").lower()).strip()


# ===== 抽取数据值清洗（本题主体）：指标/物质/条件身份 + 数值解析 + 单位换算 =====
MISSING_TOKENS = {"", "-", "--", "—", "n/a", "na", "nr", "not reported", "未报告", "无", "null", "none", "未知"}
# unit -> (dimension, canonical_unit, factor_to_canonical, offset)  canonical = value*factor+offset
UNIT_TABLE = {}
def _u(dim, canon, table):
    for unit,(f,o) in table.items(): UNIT_TABLE[unit]=(dim,canon,f,o)
_u("length","m",{"m":(1,0),"km":(1e3,0),"cm":(1e-2,0),"mm":(1e-3,0),"µm":(1e-6,0),"um":(1e-6,0),"nm":(1e-9,0),"Å":(1e-10,0),"angstrom":(1e-10,0)})
_u("mass","kg",{"kg":(1,0),"g":(1e-3,0),"mg":(1e-6,0),"µg":(1e-9,0),"ug":(1e-9,0),"ng":(1e-12,0),"t":(1e3,0)})
_u("volume","L",{"L":(1,0),"l":(1,0),"mL":(1e-3,0),"ml":(1e-3,0),"µL":(1e-6,0),"uL":(1e-6,0),"m3":(1e3,0),"cm3":(1e-3,0)})
_u("time","s",{"s":(1,0),"sec":(1,0),"min":(60,0),"h":(3600,0),"hr":(3600,0),"day":(86400,0),"days":(86400,0),"d":(86400,0)})
_u("temperature","K",{"K":(1,0),"°C":(1,273.15),"℃":(1,273.15),"degC":(1,273.15),"°F":(5/9,255.3722222222222)})
_u("pressure","Pa",{"Pa":(1,0),"kPa":(1e3,0),"MPa":(1e6,0),"GPa":(1e9,0),"bar":(1e5,0),"mbar":(100,0),"atm":(101325,0),"mmHg":(133.322,0),"torr":(133.322,0)})
_u("energy","J",{"J":(1,0),"kJ":(1e3,0),"MJ":(1e6,0),"cal":(4.184,0),"kcal":(4184,0),"eV":(1.602176634e-19,0),"Wh":(3600,0),"kWh":(3.6e6,0)})
_u("power","W",{"W":(1,0),"kW":(1e3,0),"mW":(1e-3,0),"MW":(1e6,0)})
_u("area","m2",{"m2":(1,0),"cm2":(1e-4,0),"mm2":(1e-6,0),"nm2":(1e-18,0)})
_u("density","kg/m3",{"kg/m3":(1,0),"g/cm3":(1000,0),"g/mL":(1000,0),"kg/L":(1000,0),"g/L":(1,0)})
_u("mass_concentration","g/L",{"g/L":(1,0),"mg/L":(1e-3,0),"µg/L":(1e-6,0),"ug/L":(1e-6,0),"mg/mL":(1,0),"µg/mL":(1e-3,0),"ug/mL":(1e-3,0),"ng/mL":(1e-6,0),"g/mL":(1000,0),"ppm":(1e-3,0)})
_u("molar_concentration","mol/L",{"mol/L":(1,0),"M":(1,0),"mmol/L":(1e-3,0),"mM":(1e-3,0),"µmol/L":(1e-6,0),"umol/L":(1e-6,0),"µM":(1e-6,0),"uM":(1e-6,0),"nM":(1e-9,0)})
_u("speed","m/s",{"m/s":(1,0),"km/h":(1/3.6,0),"cm/s":(1e-2,0),"mm/s":(1e-3,0)})
_u("fraction","fraction",{"%":(0.01,0),"percent":(0.01,0),"fraction":(1,0),"‰":(0.001,0)})
_u("voltage","V",{"V":(1,0),"mV":(1e-3,0),"kV":(1e3,0)})
_u("current","A",{"A":(1,0),"mA":(1e-3,0),"µA":(1e-6,0),"uA":(1e-6,0)})
_u("frequency","Hz",{"Hz":(1,0),"kHz":(1e3,0),"MHz":(1e6,0),"GHz":(1e9,0)})
_u("dimensionless","-",{"-":(1,0),"":(1,0),"dimensionless":(1,0),"无量纲":(1,0)})
# g/L 同时是 density 与 mass_concentration：上表后注册覆盖为 mass_concentration，密度语境须用 target_unit/indicator 提示复核（见 rules）
INDICATOR_SYNONYMS = {"temp":"temperature","temperature":"temperature","温度":"temperature","ph":"pH",
  "ic50":"IC50","ec50":"EC50","yield":"yield","产率":"yield","conversion":"conversion","转化率":"conversion",
  "selectivity":"selectivity","选择性":"selectivity","efficiency":"efficiency","效率":"efficiency"}
def norm_unit_raw(raw):
    if raw is None: return ""
    s=str(raw).strip().replace("·","/").replace(" ","").replace("⁻¹","-1").replace("−","-")
    s=re.sub(r"([A-Za-zµÅ°])\^-?1$",r"/\1",s)  # mgL^-1 类不处理，仅占位
    s=s.replace("L-1","/L").replace("m-3","/m3").replace("m-2","/m2").replace("s-1","/s")
    s=s.replace("μ","µ").replace("℃","°C")
    return s
def parse_value(raw):
    """返回 dict(kind,value/low/high/uncertainty/qualifier, anomalies, changes)。缺失保持 None，不编造。"""
    if raw is None or (isinstance(raw,str) and raw.strip().lower() in MISSING_TOKENS):
        return {"kind":"missing","value":None},["value_missing"],[]
    if isinstance(raw,(int,float)):
        return {"kind":"point","value":float(raw)},[],[]
    s=str(raw).strip(); anomalies=[]; changes=[]
    qualifier=None
    m=re.match(r"^(<=|>=|<|>|≤|≥|~|≈)\s*(.+)$",s)
    if m: qualifier=m.group(1); s=m.group(2).strip(); anomalies.append("value_qualified")
    unc=None
    m=re.match(r"^(.+?)\s*(?:±|\+/-)\s*(.+)$",s)
    if m: s,unc=m.group(1).strip(),m.group(2).strip(); anomalies.append("value_with_uncertainty")
    m=re.match(r"^([\d.]+)\((\d+)\)$",s)
    if m: anomalies.append("value_parenthetical_uncertainty"); unc=m.group(2); s=m.group(1)
    # 区间：a–b / a-b / a to b（负数区间需空格或 en dash，避免误拆）
    m=re.match(r"^(.+?)\s*(?:–|—|~|\bto\b)\s*(.+)$",s) or re.match(r"^([\d.,eE+]+)\s*-\s*([\d.,eE+]+)$",s)
    def num(t):
        t=t.strip().replace("×10^","e").replace("x10^","e").replace("×10","e").replace(" ","")
        if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?",t):
            anomalies.append("numeric_comma_ambiguous")  # 1,234 千分位 vs 小数逗号
            return float(t.replace(",",""))
        if re.fullmatch(r"\d+,\d{1,2}",t):
            changes.append("decimal_comma_to_point"); return float(t.replace(",","."))
        return float(t)
    try:
        if m and unc is None:
            lo,hi=num(m.group(1)),num(m.group(2))
            if lo>hi: anomalies.append("range_inverted")
            return {"kind":"range","low":lo,"high":hi,"qualifier":qualifier},anomalies,changes+["range_parsed"]
        v=num(s)
        out={"kind":"point","value":v,"qualifier":qualifier}
        if unc is not None:
            try: out["uncertainty"]=num(unc)
            except ValueError: out["uncertainty_raw"]=unc
        return out,anomalies,changes
    except (ValueError,TypeError):
        return {"kind":"unparseable","value":None,"raw":str(raw)},anomalies+["value_unparseable"],changes
def sig_figs(raw):
    s=re.sub(r"[^0-9]","",str(raw).split("e")[0].split("E")[0]).lstrip("0")
    return max(len(s.rstrip("0")) if "." not in str(raw) else len(s),1)
def convert_value(parsed, unit_raw, target_unit=None):
    """返回 (standardized dict, anomalies, changes, formula)。未知单位不换算、隔离待确认。"""
    u=norm_unit_raw(unit_raw)
    if parsed["kind"] in ("missing","unparseable"):
        return {"value":None,"unit":u or None,"kind":parsed["kind"]},[],[],None
    if u not in UNIT_TABLE:
        return {**parsed,"unit":u,"converted":False},["unit_unknown"],[],None
    dim,canon,factor,offset=UNIT_TABLE[u]
    tgt=norm_unit_raw(target_unit) if target_unit else canon
    if tgt not in UNIT_TABLE or UNIT_TABLE[tgt][0]!=dim:
        return {**parsed,"unit":u,"converted":False},["target_unit_dimension_mismatch"],[],None
    tf,to=UNIT_TABLE[tgt][2],UNIT_TABLE[tgt][3]
    def conv(x): return (x*factor+offset-to)/tf
    out={"kind":parsed["kind"],"unit":tgt,"dimension":dim,"converted":(u!=tgt)}
    for k in ("value","low","high","uncertainty"):
        if parsed.get(k) is not None:
            # 不确定度只乘比例因子，不加偏移
            out[k]=parsed[k]*factor/tf if k=="uncertainty" else conv(parsed[k])
    if parsed.get("qualifier"): out["qualifier"]=parsed["qualifier"]
    formula=f"{tgt} = ({u} × {factor:g} + {offset:g} - {to:g}) / {tf:g}" if u!=tgt else f"{tgt} = {u}（已是目标单位）"
    return out,[],(["unit_converted"] if u!=tgt else []),formula
def norm_term(raw, synonyms=None):
    if raw is None: return None
    s=" ".join(str(raw).strip().split())
    table={**INDICATOR_SYNONYMS,**(synonyms or {})}
    return table.get(s.lower(), table.get(s, s))
def condition_key(rec):
    cond=rec.get("condition") or rec.get("conditions") or {}
    if isinstance(cond,dict):
        items=sorted((str(k).strip().lower(),str(v).strip().lower()) for k,v in cond.items() if v not in (None,""))
        return json.dumps(items,ensure_ascii=False)
    return str(cond).strip().lower()
def clean_data_records(records, synonym_map=None):
    rows=[]; pending=[]
    for i,rec in enumerate(records):
        if not any(k in rec for k in ("value_raw","value","unit_raw","unit","indicator")):
            continue
        parsed,pa,pc=parse_value(rec.get("value_raw",rec.get("value")))
        std,ua,uc,formula=convert_value(parsed,rec.get("unit_raw",rec.get("unit")),rec.get("target_unit"))
        ind=norm_term(rec.get("indicator"),synonym_map); sub=norm_term(rec.get("substance"),synonym_map)
        anomalies=pa+ua
        if rec.get("indicator") and ind!=str(rec.get("indicator")).strip(): pc=pc+["indicator_synonym_normalized"]
        if not rec.get("source_id") and not rec.get("source"): anomalies.append("source_missing")
        if not rec.get("condition") and not rec.get("conditions"): anomalies.append("condition_missing")
        row={"index":i,"row_id":rec.get("row_id",i),"source_id":rec.get("source_id",rec.get("source")),
             "source_locator":rec.get("source_locator"),"indicator_raw":rec.get("indicator"),"indicator_std":ind,
             "substance_raw":rec.get("substance"),"substance_std":sub,"condition":rec.get("condition") or rec.get("conditions"),
             "value_raw":rec.get("value_raw",rec.get("value")),"unit_raw":rec.get("unit_raw",rec.get("unit")),
             "parsed":parsed,"standardized":std,"formula":formula,"changes":pc+uc,"anomalies":anomalies}
        row["identity_key"]="|".join(str(x) for x in (row["source_id"],ind,sub,condition_key(rec)))
        rows.append(row)
        for a in anomalies:
            if a in ("unit_unknown","value_unparseable","value_missing","numeric_comma_ambiguous","range_inverted","target_unit_dimension_mismatch","source_missing"):
                pending.append({"row_id":row["row_id"],"index":i,"reason":a,"value_raw":row["value_raw"],"unit_raw":row["unit_raw"],
                                "action":"人工确认后重跑；确认前保留原值、标准化值不进入统计表"})
    # 重复抽取 vs 科学冲突 vs 不同条件（不可错并）
    groups=defaultdict(list)
    for r in rows: groups[r["identity_key"]].append(r)
    dup_extraction=[]; conflicts=[]
    for key,rs in groups.items():
        if len(rs)<2: continue
        vals=[(r["standardized"].get("value"),r["standardized"].get("low"),r["standardized"].get("high"),r["standardized"].get("unit")) for r in rs]
        def same(a,b):
            return all((x is None and y is None) or (isinstance(x,(int,float)) and isinstance(y,(int,float)) and abs(x-y)<=1e-9*max(1,abs(x))) or x==y for x,y in zip(a,b))
        if all(same(vals[0],v) for v in vals[1:]):
            dup_extraction.append({"identity_key":key,"row_ids":[r["row_id"] for r in rs],
                "judgment":"duplicate_extraction：同来源+同指标+同物质+同条件+标准化值一致，保留一行入统计表、其余留变更记录，不删原始行"})
        else:
            conflicts.append({"identity_key":key,"row_ids":[r["row_id"] for r in rs],
                "values":[{"row_id":r["row_id"],"value_raw":r["value_raw"],"unit_raw":r["unit_raw"],"standardized":r["standardized"]} for r in rs],
                "judgment":"conflict_same_identity：同身份不同值是科学冲突，字面换算不能裁决；全部保留、标待确认，禁止取平均/取一"})
            for r in rs: pending.append({"row_id":r["row_id"],"index":r["index"],"reason":"conflict_same_identity","action":"回原文核对条件/版本后人工裁决"})
    return {"rows":rows,"duplicate_extraction_groups":dup_extraction,"conflict_groups":conflicts,"pending_confirmation":pending,
            "note":"不同 condition/source 的行身份不同，永不合并；未知单位与冲突行不进入可统计表但保留在 cleaned 全表"}

def process(data):
    records = data.get("records", [])
    out, anomaly_counts = [], defaultdict(int)
    doi_groups, title_groups = defaultdict(list), defaultdict(list)
    changed = 0
    for i, rec in enumerate(records):
        std, changes, anomalies = {}, [], []
        for field, fn in (("doi", norm_doi), ("authors", norm_authors),
                          ("journal", norm_journal), ("year", norm_year)):
            v, ch, an = fn(rec.get(field))
            std[field] = v
            changes += [f"{field}:{c}" for c in ch]
            anomalies += an
        for a in anomalies:
            anomaly_counts[a] += 1
        if changes:
            changed += 1
        if std["doi"] and "doi_invalid" not in anomalies:
            doi_groups[std["doi"]].append(i)
        tk = norm_title_key(rec.get("title"))
        if tk:
            title_groups[tk].append(i)
        out.append({"index": i, "original": rec, "standardized": {**rec, **std},
                    "changes": changes, "anomalies": anomalies})
    dup_doi = [{"doi": k, "indexes": v} for k, v in doi_groups.items() if len(v) > 1]
    dup_title = [{"title_key": k, "indexes": v} for k, v in title_groups.items()
                 if len(v) > 1 and not any(set(v) == set(d["indexes"]) for d in dup_doi)]
    data_clean = clean_data_records(records, data.get("synonym_map"))
    return {"rules_version": RULES_VERSION, "data_cleaning": data_clean,
            "summary": {"total": len(records), "changed_records": changed,
                        "anomaly_counts": dict(anomaly_counts),
                        "duplicate_doi_groups": dup_doi,
                        "suspected_duplicate_title_groups": dup_title,
                        "data_rows": len(data_clean["rows"]),
                        "duplicate_extraction_groups": len(data_clean["duplicate_extraction_groups"]),
                        "conflict_groups": len(data_clean["conflict_groups"]),
                        "pending_confirmation": len(data_clean["pending_confirmation"]),
                        "note": "格式校验通过不等于 DOI 真实存在；异常与重复仅标记，未删除任何记录；缺失保持空缺、未知单位不换算、不同条件不合并"},
            "records": out}


def to_csv(rep):
    buf = io.StringIO()
    w = csv.writer(buf)
    dc = rep.get("data_cleaning", {})
    if dc.get("rows"):
        w.writerow(["row_id","source_id","source_locator","indicator_std","substance_std","condition",
                    "value_raw","unit_raw","value_std","low_std","high_std","unit_std","formula","changes","anomalies"])
        for r in dc["rows"]:
            st=r["standardized"]
            w.writerow([r["row_id"],r["source_id"],r["source_locator"],r["indicator_std"],r["substance_std"],
                        json.dumps(r["condition"],ensure_ascii=False) if r["condition"] is not None else "",
                        r["value_raw"],r["unit_raw"],st.get("value"),st.get("low"),st.get("high"),st.get("unit"),
                        r["formula"],";".join(r["changes"]),";".join(r["anomalies"])])
        return buf.getvalue()
    w.writerow(["index", "field", "original", "standardized", "changes", "anomalies"])
    for r in rep["records"]:
        for f in ("authors", "journal", "year", "doi"):
            w.writerow([r["index"], f, r["original"].get(f, ""),
                        r["standardized"].get(f, ""),
                        ";".join(c for c in r["changes"] if c.startswith(f + ":")),
                        ";".join(r["anomalies"])])
    return buf.getvalue()


def self_test():
    assert norm_doi("https://doi.org/10.1000/XYZ123.")[0] == "10.1000/xyz123"
    assert norm_doi("doi:10.1038/nature12373")[0] == "10.1038/nature12373"
    assert "doi_invalid" in norm_doi("10.12/abc")[2]
    assert norm_author_one("SMITH, John A.")[0] == "Smith, J. A."
    assert norm_author_one("Jean-Luc Picard")[0] == "Picard, J.-L."
    assert "author_ambiguous" in norm_author_one("Zhang Wei")[1]
    assert norm_author_one("张伟")[0] == "张伟"
    assert norm_journal("J. Biol. Chem.")[0] == "Journal of Biological Chemistry"
    assert "journal_unmapped" in norm_journal("J. Phys.")[2]
    assert norm_year("Mar 2024")[0] == 2024 and "year_suffix" in norm_year("2024a")[2]
    assert "year_out_of_range" in norm_year(9999)[2] or norm_year(9999)[0] is None
    rep = process({"records": [
        {"authors": "SMITH, John", "title": "A Study!", "journal": "J. Biol. Chem.",
         "year": "2024", "doi": "doi:10.1000/ABC"},
        {"authors": "Smith, J.", "title": "a study", "journal": "Nature",
         "year": 2024, "doi": "10.1000/abc"},
        {"authors": "Zhang Wei", "title": "Other", "journal": "J. Phys.", "year": "2024a"}]})
    assert rep["summary"]["total"] == 3 and len(rep["records"]) == 3
    assert len(rep["summary"]["duplicate_doi_groups"]) == 1
    assert rep["records"][0]["original"]["doi"] == "doi:10.1000/ABC"  # 原始值保留
    assert "index,field,original" in to_csv(rep)
    # 数据值清洗：换算/区间/未知单位/缺失/重复抽取/冲突/不同条件不合并
    dc = clean_data_records([
        {"row_id":"r1","source_id":"S1","indicator":"温度","substance":"X","condition":{"t":"1h"},"value_raw":"25","unit_raw":"°C"},
        {"row_id":"r2","source_id":"S1","indicator":"temperature","substance":"X","condition":{"t":"1h"},"value_raw":"298.15","unit_raw":"K"},
        {"row_id":"r3","source_id":"S1","indicator":"temperature","substance":"X","condition":{"t":"2h"},"value_raw":"25","unit_raw":"°C"},
        {"row_id":"r4","source_id":"S1","indicator":"yield","substance":"X","condition":{"t":"1h"},"value_raw":"10–20","unit_raw":"%"},
        {"row_id":"r5","source_id":"S1","indicator":"yield","substance":"X","condition":{"t":"2h"},"value_raw":"未报告","unit_raw":"%"},
        {"row_id":"r6","source_id":"S1","indicator":"yield","substance":"X","condition":{"t":"3h"},"value_raw":"5","unit_raw":"furlong/fortnight"},
        {"row_id":"r7","source_id":"S1","indicator":"IC50","substance":"X","condition":{"t":"1h"},"value_raw":"1,5","unit_raw":"mg/L"},
        {"row_id":"r8","source_id":"S1","indicator":"IC50","substance":"X","condition":{"t":"1h"},"value_raw":"3","unit_raw":"mg/L"}])
    assert abs(dc["rows"][0]["standardized"]["value"]-298.15)<1e-9
    assert len(dc["duplicate_extraction_groups"])==1 and dc["duplicate_extraction_groups"][0]["row_ids"]==["r1","r2"]
    assert all("r3" not in g["row_ids"] for g in dc["duplicate_extraction_groups"])  # 不同条件不合并
    assert dc["rows"][3]["standardized"]["low"]==0.10 and dc["rows"][4]["standardized"]["value"] is None
    assert "unit_unknown" in dc["rows"][5]["anomalies"] and dc["rows"][5]["standardized"]["converted"] is False
    assert abs(dc["rows"][6]["standardized"]["value"]-0.0015)<1e-12
    assert len(dc["conflict_groups"])==1 and dc["conflict_groups"][0]["row_ids"]==["r7","r8"]
    print("OK metadata_standardize self-test passed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", nargs="?"); ap.add_argument("-o", "--output")
    ap.add_argument("--csv"); ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return 0
    if not a.input:
        ap.error("需要 input.json 或 --self-test")
    rep = process(json.load(open(a.input, encoding="utf-8")))
    out = json.dumps(rep, ensure_ascii=False, indent=2)
    if a.output:
        open(a.output, "w", encoding="utf-8").write(out + "\n")
    else:
        print(out)
    if a.csv:
        open(a.csv, "w", encoding="utf-8", newline="").write(to_csv(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
