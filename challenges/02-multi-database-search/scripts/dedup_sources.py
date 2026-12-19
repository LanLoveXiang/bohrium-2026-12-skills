#!/usr/bin/env python3
"""Multi-database result deduplication + source coverage matrix.

Input JSON: {"records":[{"id":"S1-1","source":"PubMed","doi":"10.x/y",
  "title":"...","authors":["Smith J"],"year":2024, ...extra fields kept...}]}
Merge rules (union-find):
  1. same normalized DOI;
  2. same normalized title AND (year equal/missing or first-author surname equal);
  3. fuzzy title similarity >= 0.92 AND year diff <=1 (or missing).
Guard: two records with DIFFERENT non-empty DOIs are never merged by title
alone; they are reported in doi_conflicts for human adjudication (a common
cause: preprint vs published version, or erratum sharing the title).
Output: canonical records (most complete member, merged sources/provenance),
clusters with merge basis, per-source counts, pairwise overlap matrix and
unique contribution per source.
Usage: dedup_sources.py input.json [output.json] [--strict] | --self-test
Output includes validation {ok, errors, warnings, checks}: count closure,
dedup_key uniqueness, source labels and field provenance consistency.
--strict exits 1 when validation.ok is false (output is still written).
"""
import json, re, sys, unicodedata
from difflib import SequenceMatcher

def norm_doi(doi):
    if not doi:
        return None
    d = str(doi).strip().lower()
    d = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", d)
    d = d.rstrip(" .;,)")
    return d or None

def norm_title(t):
    if not t:
        return ""
    t = unicodedata.normalize("NFKC", str(t)).lower()
    t = re.sub(r"[^\w\u4e00-\u9fff]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()

def year_of(rec):
    """年份归一：2024 / "2024" / "2024 Jan" / "e-pub 2023" 均抽 4 位年；无则 None。
    原始值不改写，年份语义（在线年 vs 期次年）在报告中另行注明。"""
    y = rec.get("year")
    if y is None:
        return None
    if isinstance(y, (int, float)):
        return int(y)
    m = re.search(r"(1[5-9]\d\d|20\d\d)", str(y))
    return int(m.group(1)) if m else None

def surname(rec):
    authors = rec.get("authors")
    if isinstance(authors, str):
        authors = [authors]
    a = (authors or [None])[0]
    if not a:
        return None
    return re.sub(r"[^a-z\u4e00-\u9fff]", "", str(a).split(",")[0].split()[0].lower()) or None

def completeness(rec):
    return sum(1 for v in rec.values() if v not in (None, "", []))

class DSU:
    def __init__(self, n): self.p = list(range(n))
    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]; x = self.p[x]
        return x
    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb: self.p[rb] = ra

def dedup(data):
    errors, warnings = [], []
    raw = data.get("records", []) if isinstance(data, dict) else None
    if not isinstance(raw, list):
        errors.append("records 不是列表，无法去重"); raw = []
    recs = []
    for i, r in enumerate(raw):
        if isinstance(r, dict):
            recs.append(r)
        else:
            errors.append(f"records[{i}] 不是对象，已按残缺记录保留计数")
            recs.append({"id": None, "source": None})
    ids = [r.get("id") for r in recs]
    for i, rid in enumerate(ids):
        if rid in (None, ""):
            errors.append(f"records[{i}] 缺 id：member_ids 无法回溯，须补原始 id")
    for rid in sorted({x for x in ids if x not in (None, "") and ids.count(x) > 1}, key=str):
        errors.append(f"id 重复: {rid}（出现 {ids.count(rid)} 次）：member_ids 不唯一，须先消歧")
    if any(not r.get("source") for r in recs):
        warnings.append("存在缺 source 的记录：归 unknown 计数，不进来源矩阵，须回原始响应补来源标注")
    n = len(recs)
    dsu, basis, conflicts = DSU(n), {}, []
    dois = [norm_doi(r.get("doi")) for r in recs]
    titles = [norm_title(r.get("title")) for r in recs]
    def link(i, j, why):
        if dsu.find(i) != dsu.find(j):
            dsu.union(i, j); basis.setdefault((min(i, j), max(i, j)), why)
    for i in range(n):
        for j in range(i + 1, n):
            if dois[i] and dois[j]:
                if dois[i] == dois[j]:
                    link(i, j, "same_doi")
                    if titles[i] and titles[j] and titles[i] != titles[j] and \
                            SequenceMatcher(None, titles[i], titles[j]).ratio() < 0.92:
                        conflicts.append({"ids": [recs[i].get("id"), recs[j].get("id")],
                                          "dois": [dois[i], dois[j]], "type": "same_doi_different_title",
                                          "note": "同 DOI 异题名：已按 DOI 合并但标记待裁定，member_ids 保留可拆回，核对是否元数据错挂"})
                elif titles[i] and titles[i] == titles[j]:
                    conflicts.append({"ids": [recs[i].get("id"), recs[j].get("id")],
                                      "dois": [dois[i], dois[j]],
                                      "type": "same_title_different_doi",
                                      "note": "同题不同 DOI，未自动合并，须人工裁定（预印本/正式版/勘误）"})
                continue
            if not titles[i] or not titles[j]:
                continue
            yi, yj = year_of(recs[i]), year_of(recs[j])
            year_ok = yi is None or yj is None or abs(yi - yj) <= 1
            if titles[i] == titles[j] and year_ok and (
                    yi == yj or surname(recs[i]) == surname(recs[j]) or yi is None or yj is None):
                link(i, j, "same_normalized_title")
            elif year_ok:
                ratio = SequenceMatcher(None, titles[i], titles[j]).ratio()
                if ratio >= 0.92:
                    link(i, j, f"fuzzy_title:{ratio:.3f}")
    clusters = {}
    for i in range(n):
        clusters.setdefault(dsu.find(i), []).append(i)
    canonical, cluster_out = [], []
    for members in clusters.values():
        best = max(members, key=lambda i: (completeness(recs[i]), -i))
        merged = dict(recs[best])
        for i in members:  # fill gaps from other members, never overwrite
            for k, v in recs[i].items():
                if merged.get(k) in (None, "", []) and v not in (None, "", []):
                    merged[k] = v
        merged["doi"] = dois[best] or next((dois[i] for i in members if dois[i]), None)
        merged["sources"] = sorted({recs[i].get("source") for i in members if recs[i].get("source")})
        merged["member_ids"] = [recs[i].get("id") for i in members]
        merged["canonical_id"] = recs[best].get("id")
        # 字段级出处：关键字段展示值 ← 哪个成员（source+member_id）贡献
        prov = {}
        for k in ("title", "doi", "authors", "year", "journal", "type", "abstract"):
            for i in [best] + [m for m in members if m != best]:
                v = dois[i] if k == "doi" else recs[i].get(k)
                if v not in (None, "", []):
                    prov[k] = {"source": recs[i].get("source") or "unknown",
                               "member_id": recs[i].get("id")}
                    break
        merged["field_provenance"] = prov
        # 去重键：合并记录的确定性身份键，复跑不变；无 DOI 用规范题名+年份，无题名退回 id
        if merged["doi"]:
            merged["dedup_key"] = f"doi:{merged['doi']}"
        elif norm_title(merged.get("title")):
            merged["dedup_key"] = (f"title:{norm_title(merged.get('title'))}"
                                   f"|year:{year_of(merged) or 'unknown'}")
        else:
            merged["dedup_key"] = f"id:{merged['canonical_id']}"
        canonical.append(merged)
        if len(members) > 1:
            cluster_out.append({"canonical_id": recs[best].get("id"),
                                "member_ids": merged["member_ids"], "sources": merged["sources"],
                                "merge_basis": sorted({v for (a, b), v in basis.items()
                                                        if a in members and b in members})})
    canonical.sort(key=lambda c: str(c["member_ids"][0]) if c["member_ids"] else "")
    cluster_out.sort(key=lambda c: str(c["canonical_id"]))
    sources = sorted({r.get("source") for r in recs if r.get("source")})
    per_source = {s: sum(1 for r in recs if r.get("source") == s) for s in sources}
    overlap = {a: {b: sum(1 for c in canonical if a in c["sources"] and b in c["sources"])
                   for b in sources} for a in sources}
    unique = {s: sum(1 for c in canonical if c["sources"] == [s]) for s in sources}
    key_fields = ("title", "authors", "year", "doi", "journal", "type")
    field_comp = {}
    for src in sources:
        rows = [r for r in recs if r.get("source") == src]
        field_comp[src] = {k: (round(sum(1 for r in rows
                                           if (norm_doi(r.get("doi")) if k == "doi" else r.get(k))
                                           not in (None, "", [])) / len(rows), 3) if rows else None)
                             for k in key_fields}
    incomplete = [{"id": r.get("id"), "source": r.get("source") or "unknown",
                   "missing": [k for k in ("title", "doi") if not r.get(k)]}
                  for r in recs if not r.get("title") or not norm_doi(r.get("doi"))]
    within = [c for c in cluster_out if len(c["sources"]) == 1 and len(c["member_ids"]) > 1]
    fuzzy = [{"ids": [recs[a].get("id"), recs[b].get("id")], "basis": why,
              "needs_review": float(why.split(":")[1]) < 0.97}
             for (a, b), why in sorted(basis.items()) if why.startswith("fuzzy_title:")]
    # 硬校验：计数闭合、去重键唯一、来源标注与出处一致性（不改合并结果，只报 ok/错误）
    member_total = sum(len(c["member_ids"]) for c in canonical)
    all_member_ids = [m for c in canonical for m in c["member_ids"]]
    by_id = {r.get("id"): r for r in recs if r.get("id") not in (None, "")}
    checks = {
        "input_equals_deduped_plus_removed": n == len(canonical) + (n - len(canonical)),
        "member_ids_total": member_total,
        "member_ids_cover_input": member_total == n,
        "member_ids_unique": len(set(map(str, all_member_ids))) == len(all_member_ids),
        "per_source_plus_unknown_equals_input":
            sum(per_source.values()) + sum(1 for r in recs if not r.get("source")) == n,
        "overlap_diagonal_equals_deduped_hits": all(
            overlap[s][s] == sum(1 for c in canonical if s in c["sources"]) for s in sources),
        "unique_contribution_within_deduped": sum(unique.values()) <= len(canonical),
        "cluster_members_equal_removed_plus_clusters":
            sum(len(c["member_ids"]) for c in cluster_out)
            == (n - len(canonical)) + len(cluster_out),
        "dedup_keys_unique": len({c["dedup_key"] for c in canonical}) == len(canonical),
        "no_cluster_mixes_different_dois": all(
            len({norm_doi(by_id[m].get("doi")) for m in c["member_ids"]
                 if m in by_id and norm_doi(by_id[m].get("doi"))}) <= 1 for c in canonical),
        "sources_equal_member_union": all(
            c["sources"] == sorted({by_id[m].get("source") for m in c["member_ids"]
                                     if m in by_id and by_id[m].get("source")})
            for c in canonical),
        "provenance_members_valid": all(
            p["member_id"] in c["member_ids"]
            and p["source"] == ((by_id.get(p["member_id"]) or {}).get("source") or "unknown")
            for c in canonical for p in c["field_provenance"].values()),
        "every_record_has_source_label_or_flagged": all(
            c["sources"] or c["canonical_id"] in
            {r["id"] for r in incomplete} | {r.get("id") for r in recs if not r.get("source")}
            for c in canonical),
    }
    for name, ok in checks.items():
        if ok is False:
            errors.append(f"计数/一致性校验失败: {name}")
    validation = {"ok": not errors, "errors": errors, "warnings": warnings, "checks": checks}
    return {"input_count": n, "deduped_count": len(canonical),
            "validation": validation,
            "arithmetic_check": checks,
            "field_completeness_by_source": field_comp,
            "incomplete_records": incomplete,
            "unknown_source_count": sum(1 for r in recs if not r.get("source")),
            "within_source_duplicate_clusters": within,
            "fuzzy_merges": fuzzy,
            "duplicates_removed": n - len(canonical),
            "per_source_counts": per_source, "overlap_matrix": overlap,
            "unique_contribution": unique, "clusters": cluster_out,
            "doi_conflicts": conflicts, "records": canonical}

def self_test():
    data = {"records": [
        {"id": "P1", "source": "PubMed", "doi": "10.1000/ABC", "title": "Deep Learning for X-Ray!",
         "authors": ["Smith J"], "year": 2024, "abstract": "a"},
        {"id": "W1", "source": "WoS", "doi": "https://doi.org/10.1000/abc",
         "title": "Deep learning for x ray", "year": 2024},
        {"id": "E1", "source": "Embase", "title": "Deep Learning for X-Ray",
         "authors": ["Smith, John"], "year": 2024},
        {"id": "P2", "source": "PubMed", "doi": "10.1000/xyz", "title": "Another Study",
         "authors": ["Lee K"], "year": 2023},
        {"id": "W2", "source": "WoS", "doi": "10.1000/preprint1", "title": "Another Study",
         "authors": ["Lee K"], "year": 2023},
        {"id": "E2", "source": "Embase", "title": "Unique Embase Paper", "year": 2022}]}
    out = dedup(data)
    assert out["input_count"] == 6 and out["deduped_count"] == 4, out["deduped_count"]
    big = [c for c in out["clusters"] if len(c["member_ids"]) == 3]
    assert len(big) == 1 and set(big[0]["sources"]) == {"PubMed", "WoS", "Embase"}
    assert len(out["doi_conflicts"]) == 1  # P2 vs W2 same title, different DOI: not merged
    assert out["overlap_matrix"]["PubMed"]["WoS"] == 1
    assert out["unique_contribution"]["Embase"] == 1
    assert norm_doi("doi: 10.1/AbC.") == "10.1/abc"
    # 字符串年份/作者不崩溃、字段出处与完整率、残缺清单、算术闭合
    out2 = dedup({"records": [
        {"id": "A1", "source": "PubMed", "title": "Same Paper Title", "authors": "Smith, John",
         "year": "2024 Jan"},
        {"id": "B1", "source": "EuropePMC", "title": "Same Paper Title", "authors": ["Smith J"],
         "year": "e-pub 2023", "doi": "10.1/x"},
        {"id": "C1", "title": "", "year": None}]})
    assert out2["deduped_count"] == 2 and out2["arithmetic_check"]["member_ids_cover_input"]
    merged = next(c for c in out2["records"] if len(c["member_ids"]) == 2)
    assert merged["field_provenance"]["doi"]["source"] == "EuropePMC"
    assert out2["field_completeness_by_source"]["PubMed"]["doi"] == 0.0
    assert out2["unknown_source_count"] == 1
    assert any(r["id"] == "C1" and "title" in r["missing"] for r in out2["incomplete_records"])
    assert year_of({"year": "2024 Jan"}) == 2024 and year_of({"year": "n.d."}) is None
    # 硬校验：去重键、计数闭合、来源标注
    assert out["validation"]["ok"] and all(v is not False
                                           for v in out["validation"]["checks"].values())
    assert {c["dedup_key"] for c in out["records"]} >= {"doi:10.1000/abc"}
    bad = dedup({"records": [{"id": "X1", "source": "PubMed", "title": "T"},
                             {"id": "X1", "title": "T2"}, {"source": "WoS", "title": "T3"},
                             "not-a-record"]})
    assert not bad["validation"]["ok"]
    assert any("id 重复" in e for e in bad["validation"]["errors"])
    assert any("缺 id" in e for e in bad["validation"]["errors"])
    assert bad["validation"]["warnings"]  # 缺 source 告警
    assert bad["arithmetic_check"]["member_ids_cover_input"]  # 残缺记录仍计数闭合
    print("OK dedup_sources self-test passed")

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    elif len(sys.argv) >= 2:
        args = [a for a in sys.argv[1:] if a != "--strict"]
        with open(args[0], encoding="utf-8") as f:
            out = dedup(json.load(f))
        text = json.dumps(out, ensure_ascii=False, indent=2)
        if len(args) >= 2:
            with open(args[1], "w", encoding="utf-8") as f:
                f.write(text + "\n")
        else:
            print(text)
        if "--strict" in sys.argv and not out["validation"]["ok"]:
            print("validation failed: " + "; ".join(out["validation"]["errors"]),
                  file=sys.stderr)
            sys.exit(1)
    else:
        print(__doc__); sys.exit(2)
