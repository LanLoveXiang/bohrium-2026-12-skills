#!/usr/bin/env python3
"""文献元数据标准化：DOI/作者/期刊/年份规范化 + 异常标记 + 原始值对照。
标准库 only，不联网，不删除任何记录。输入 {"records":[{authors,title,journal,year,doi,...}]}
用法: python3 metadata_standardize.py input.json [-o cleaned.json] [--csv comparison.csv]
      python3 metadata_standardize.py --self-test
"""
import argparse, csv, io, json, re, sys
from collections import defaultdict

RULES_VERSION = "rules-v1"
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
    return {"rules_version": RULES_VERSION,
            "summary": {"total": len(records), "changed_records": changed,
                        "anomaly_counts": dict(anomaly_counts),
                        "duplicate_doi_groups": dup_doi,
                        "suspected_duplicate_title_groups": dup_title,
                        "note": "格式校验通过不等于 DOI 真实存在；异常与重复仅标记，未删除任何记录"},
            "records": out}


def to_csv(rep):
    buf = io.StringIO()
    w = csv.writer(buf)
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
