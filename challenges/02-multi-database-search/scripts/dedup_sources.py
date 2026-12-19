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
Usage: dedup_sources.py input.json [output.json] | --self-test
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

def surname(rec):
    a = (rec.get("authors") or [None])[0]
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
    recs = data.get("records", [])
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
                elif titles[i] and titles[i] == titles[j]:
                    conflicts.append({"ids": [recs[i].get("id"), recs[j].get("id")],
                                      "dois": [dois[i], dois[j]],
                                      "note": "同题不同 DOI，未自动合并，须人工裁定（预印本/正式版/勘误）"})
                continue
            if not titles[i] or not titles[j]:
                continue
            yi, yj = recs[i].get("year"), recs[j].get("year")
            year_ok = yi is None or yj is None or abs(yi - yj) <= 1
            if titles[i] == titles[j] and year_ok and (
                    yi == yj or surname(recs[i]) == surname(recs[j]) or yi is None or yj is None):
                link(i, j, "same_normalized_title")
            elif year_ok and SequenceMatcher(None, titles[i], titles[j]).ratio() >= 0.92:
                link(i, j, "fuzzy_title>=0.92")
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
        canonical.append(merged)
        if len(members) > 1:
            cluster_out.append({"canonical_id": recs[best].get("id"),
                                "member_ids": merged["member_ids"], "sources": merged["sources"],
                                "merge_basis": sorted({v for (a, b), v in basis.items()
                                                        if a in members and b in members})})
    sources = sorted({r.get("source") for r in recs if r.get("source")})
    per_source = {s: sum(1 for r in recs if r.get("source") == s) for s in sources}
    overlap = {a: {b: sum(1 for c in canonical if a in c["sources"] and b in c["sources"])
                   for b in sources} for a in sources}
    unique = {s: sum(1 for c in canonical if c["sources"] == [s]) for s in sources}
    return {"input_count": n, "deduped_count": len(canonical),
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
    print("OK dedup_sources self-test passed")

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    elif len(sys.argv) >= 2:
        with open(sys.argv[1], encoding="utf-8") as f:
            out = dedup(json.load(f))
        text = json.dumps(out, ensure_ascii=False, indent=2)
        if len(sys.argv) >= 3:
            with open(sys.argv[2], "w", encoding="utf-8") as f:
                f.write(text + "\n")
        else:
            print(text)
    else:
        print(__doc__); sys.exit(2)
