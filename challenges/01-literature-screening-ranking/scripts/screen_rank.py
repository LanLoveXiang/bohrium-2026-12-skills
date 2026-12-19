#!/usr/bin/env python3
"""Literature screening & ranking: criteria scoring with per-record reason ledger.

Input JSON:
{
  "threshold": 0.5,
  "criteria": {
    "include": [{"id":"I1","label":"人群","field":"title_abstract",
                 "keywords":["adults","成人"],"weight":2,"required":true}],
    "exclude": [{"id":"E1","label":"动物实验","field":"title_abstract",
                 "keywords":["mice","小鼠"]}]
  },
  "records": [{"id":"R1","title":"...","abstract":"...","year":2024}]
}
field: title | abstract | title_abstract | any text field name on the record.
Rules: hard-exclude hit -> exclude; required include missed -> exclude;
required include unjudgeable (field missing) -> uncertain, never silently
excluded; score = weighted share of satisfied non-required+required includes.
Negated keyword mentions ("non-adults", "not in adults", "非成人") do not count.
Usage: screen_rank.py input.json [output.json] | --self-test
"""
import csv, io, json, re, sys

NEG_BEFORE = re.compile(r"(non[- ]?|not\s+(?:in|among|for)?\s*|no\s+|without\s+|非|无|未纳入?)\s*$", re.I)

def field_text(rec, field):
    if field == "title_abstract":
        parts = [rec.get("title"), rec.get("abstract")]
        if all(p is None for p in parts):
            return None
        return " ".join(p for p in parts if p)
    v = rec.get(field)
    return v if isinstance(v, str) and v.strip() else None

def find_keyword(text, keyword):
    """Return (status, snippet): hit / negated_only / miss."""
    low, kw = text.lower(), keyword.lower()
    found_negated = False
    start = 0
    while True:
        i = low.find(kw, start)
        if i < 0:
            return ("negated_only", None) if found_negated else ("miss", None)
        before = text[max(0, i - 24):i]
        if NEG_BEFORE.search(before):
            found_negated = True
            start = i + len(kw)
            continue
        snippet = text[max(0, i - 40):i + len(kw) + 40].strip()
        return ("hit", snippet)

def judge_criterion(rec, crit):
    text = field_text(rec, crit.get("field", "title_abstract"))
    if text is None:
        return {"criterion_id": crit["id"], "label": crit.get("label", ""),
                "status": "unjudgeable", "matched_keyword": None,
                "evidence": None, "locator": crit.get("field", "title_abstract") + " (missing)"}
    negated = []
    for kw in crit.get("keywords", []):
        status, snippet = find_keyword(text, kw)
        if status == "hit":
            return {"criterion_id": crit["id"], "label": crit.get("label", ""),
                    "status": "hit", "matched_keyword": kw, "evidence": snippet,
                    "locator": crit.get("field", "title_abstract")}
        if status == "negated_only":
            negated.append(kw)
    return {"criterion_id": crit["id"], "label": crit.get("label", ""),
            "status": "miss", "matched_keyword": None,
            "evidence": ("only negated mention of: " + ", ".join(negated)) if negated else None,
            "locator": crit.get("field", "title_abstract")}

def norm_title(s):
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", str(s or "").lower())

def duplicate_groups(records):
    """Group duplicate exports / version variants by DOI or normalized title.
    Returns (groups, group_of): groups=[{group, canonical_id, member_ids, basis}]."""
    buckets = {}
    for rec in records:
        doi = str(rec.get("doi") or "").strip().lower()
        key = ("doi", doi) if doi else ("title", norm_title(rec.get("title")))
        if key[1]:
            buckets.setdefault(key, []).append(rec)
    groups, group_of = [], {}
    for (kind, _), members in buckets.items():
        if len(members) < 2:
            continue
        def completeness(r):
            return sum(1 for f in ("title", "abstract", "year", "doi", "authors", "source") if r.get(f))
        canonical = max(members, key=lambda r: (completeness(r), r.get("year") or 0))
        gid = f"DUP-{len(groups)+1}"
        groups.append({"group": gid, "canonical_id": canonical.get("id"),
                       "member_ids": [m.get("id") for m in members],
                       "basis": "same DOI" if kind == "doi" else "same normalized title"})
        for m in members:
            group_of[m.get("id")] = (gid, canonical.get("id"))
    return groups, group_of

def screen(data):
    crit = data.get("criteria", {})
    includes, excludes = crit.get("include", []), crit.get("exclude", [])
    threshold = data.get("threshold", 0.5)
    total_weight = sum(c.get("weight", 1) for c in includes) or 1
    seen, dup_ids, results = set(), [], []
    for rec in data.get("records", []):
        rid = rec.get("id")
        if rid in seen:
            dup_ids.append(rid)
        seen.add(rid)
        inc = [judge_criterion(rec, c) for c in includes]
        exc = [judge_criterion(rec, c) for c in excludes]
        score = sum(c.get("weight", 1) for c, j in zip(includes, inc) if j["status"] == "hit") / total_weight
        reasons = []
        hard = [j for j in exc if j["status"] == "hit"]
        req_miss = [j for c, j in zip(includes, inc) if c.get("required") and j["status"] == "miss"]
        req_unknown = [j for c, j in zip(includes, inc) if c.get("required") and j["status"] == "unjudgeable"]
        any_unknown = [j for j in inc + exc if j["status"] == "unjudgeable"]
        if hard:
            decision = "exclude"
            reasons += [f"命中排除标准 {j['criterion_id']}（{j['label']}）关键词「{j['matched_keyword']}」" for j in hard]
        elif req_miss:
            decision = "exclude"
            reasons += [f"未满足必需纳入标准 {j['criterion_id']}（{j['label']}）" for j in req_miss]
        elif req_unknown:
            decision = "uncertain"
            reasons += [f"必需纳入标准 {j['criterion_id']}（{j['label']}）因字段缺失无法判定，须补材料后复筛" for j in req_unknown]
        elif score >= threshold:
            decision = "include"
            reasons.append(f"加权得分 {score:.3f} ≥ 阈值 {threshold}")
        else:
            decision = "exclude"
            reasons.append(f"加权得分 {score:.3f} < 阈值 {threshold}")
        if any_unknown and decision != "uncertain":
            reasons.append("注意：部分标准因字段缺失无法判定（见台账 unjudgeable 项），结论为暂定")
        tier = ("direct" if decision == "include" else
                "uncertain" if decision == "uncertain" else
                "indirect" if score > 0 and not hard else "irrelevant")  # provisional; semantic review may override
        results.append({"id": rid, "title": rec.get("title"), "year": rec.get("year"),
                        "doi": rec.get("doi"), "decision": decision,
                        "relevance_tier": tier,
                        "score": round(score, 4), "reasons": reasons,
                        "include_ledger": inc, "exclude_ledger": exc})
    order = {"include": 0, "uncertain": 1, "exclude": 2}
    ranked = sorted(results, key=lambda r: (order[r["decision"]], -r["score"],
                                             -(r["year"] or 0), str(r["id"])))
    for i, r in enumerate(ranked, 1):
        r["rank"] = i
    counts = {d: sum(1 for r in results if r["decision"] == d) for d in order}
    groups, group_of = duplicate_groups(data.get("records", []))
    for r in ranked:
        gid, canonical = group_of.get(r["id"], (None, None))
        r["duplicate_group"] = gid
        r["canonical_id"] = canonical
        if gid and canonical != r["id"]:
            r["reasons"].append(f"重复/版本变体：属 {gid}，canonical={canonical}，推荐排序只计 canonical 一次")
    return {"threshold": threshold, "counts": counts, "total": len(results),
            "unique_studies": len(results) - sum(len(g["member_ids"]) - 1 for g in groups),
            "duplicate_groups": groups,
            "duplicate_record_ids": sorted(set(dup_ids), key=str), "ranked": ranked}

def ledger_csv(out):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["rank", "id", "decision", "score", "criterion_id", "kind", "status",
                "matched_keyword", "locator", "evidence"])
    for r in out["ranked"]:
        for kind, led in (("include", r["include_ledger"]), ("exclude", r["exclude_ledger"])):
            for j in led:
                w.writerow([r["rank"], r["id"], r["decision"], r["score"], j["criterion_id"],
                            kind, j["status"], j["matched_keyword"] or "", j["locator"],
                            j["evidence"] or ""])
    return buf.getvalue()

def self_test():
    data = {"threshold": 0.5,
            "criteria": {"include": [
                {"id": "I1", "label": "成人", "keywords": ["adults"], "weight": 2, "required": True},
                {"id": "I2", "label": "随机对照", "keywords": ["randomized"], "weight": 1}],
                "exclude": [{"id": "E1", "label": "动物", "keywords": ["mice"]}]},
            "records": [
                {"id": "A", "title": "Trial in adults", "abstract": "randomized study", "year": 2024},
                {"id": "B", "title": "Study in mice", "abstract": "adults mentioned", "year": 2025},
                {"id": "C", "title": "Cohort study", "year": 2023},
                {"id": "D", "title": "Trial in non-adults", "abstract": "randomized", "year": 2024},
                {"id": "E", "year": 2022}]}
    out = screen(data)
    by = {r["id"]: r for r in out["ranked"]}
    assert by["A"]["decision"] == "include" and by["A"]["score"] == 1.0 and by["A"]["rank"] == 1
    assert by["B"]["decision"] == "exclude" and "E1" in by["B"]["reasons"][0]
    assert by["C"]["decision"] == "exclude"  # required I1 miss in title, abstract missing but title present
    assert by["D"]["decision"] == "exclude"  # negated 'non-adults' must not satisfy I1
    assert by["E"]["decision"] == "uncertain"  # no title/abstract: never silently excluded
    assert out["counts"] == {"include": 1, "uncertain": 1, "exclude": 3}
    assert "criterion_id" in ledger_csv(out)
    dup = {"criteria": {"include": [{"id": "I1", "keywords": ["adults"], "required": True}],
                        "exclude": []},
           "records": [
               {"id": "P1", "title": "Trial in Adults!", "abstract": "adults", "doi": "10.1/x", "year": 2023},
               {"id": "P2", "title": "trial in adults", "abstract": "adults", "doi": "10.1/X", "year": 2024,
                "authors": "A", "source": "J"},
               {"id": "P3", "title": "Other study", "abstract": "adults", "year": 2024}]}
    out2 = screen(dup)
    assert len(out2["duplicate_groups"]) == 1 and out2["unique_studies"] == 2, out2["duplicate_groups"]
    assert out2["duplicate_groups"][0]["canonical_id"] == "P2"  # metadata most complete
    by2 = {r["id"]: r for r in out2["ranked"]}
    assert by2["P1"]["duplicate_group"] and by2["P3"]["duplicate_group"] is None
    assert by2["P3"]["relevance_tier"] == "direct"
    print("OK screen_rank self-test passed")

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    elif len(sys.argv) >= 2:
        with open(sys.argv[1], encoding="utf-8") as f:
            out = screen(json.load(f))
        text = json.dumps(out, ensure_ascii=False, indent=2)
        if len(sys.argv) >= 3:
            with open(sys.argv[2], "w", encoding="utf-8") as f:
                f.write(text + "\n")
            with open(sys.argv[2].rsplit(".", 1)[0] + "_ledger.csv", "w", encoding="utf-8") as f:
                f.write(ledger_csv(out))
        else:
            print(text)
    else:
        print(__doc__); sys.exit(2)
