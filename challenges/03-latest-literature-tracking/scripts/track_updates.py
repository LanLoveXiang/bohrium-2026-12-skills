#!/usr/bin/env python3
"""Latest-literature tracking: incremental diff + relevance filter + log.

Input JSON:
{"run_date":"2026-12-19","since":"2026-12-01",
 "topic":{"keywords":[{"term":"battery","weight":2},{"term":"lithium","weight":1}],
          "threshold":2},
 "baseline":[records from previous run],
 "incoming":[records from this run's search/alert]}
Record identity: normalized DOI, else normalized title. Classification:
new / updated (tracked fields changed, listed) / unchanged / disappeared
(in baseline, absent now -- flagged, never silently dropped).
Relevance: title hit = weight*2, abstract hit = weight; negated mentions
do not count. Records published before `since` are marked stale (online-first
vs issue date ambiguity is reported, not resolved silently).
Usage: track_updates.py input.json [output.json] | --self-test
"""
import json, re, sys, unicodedata

TRACKED = ["title", "abstract", "year", "journal", "doi", "status"]
NEG = re.compile(r"(non[- ]?|not\s+|no\s+|without\s+|非|无)\s*$", re.I)

def norm_doi(doi):
    if not doi: return None
    d = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", str(doi).strip().lower())
    return d.rstrip(" .;,)") or None

def norm_title(t):
    t = unicodedata.normalize("NFKC", str(t or "")).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\u4e00-\u9fff]+", " ", t)).strip()

def identity(rec):
    d = norm_doi(rec.get("doi"))
    return ("doi:" + d) if d else ("title:" + norm_title(rec.get("title")))

def hit(text, term):
    if not text: return False
    low, t, start = text.lower(), term.lower(), 0
    while True:
        i = low.find(t, start)
        if i < 0: return False
        if not NEG.search(text[max(0, i - 20):i]):
            return True
        start = i + len(t)

def relevance(rec, topic):
    score, hits = 0, []
    for kw in topic.get("keywords", []):
        w = kw.get("weight", 1)
        in_title, in_abs = hit(rec.get("title"), kw["term"]), hit(rec.get("abstract"), kw["term"])
        if in_title: score += 2 * w
        if in_abs: score += w
        if in_title or in_abs:
            hits.append({"term": kw["term"], "in_title": in_title, "in_abstract": in_abs})
    return score, hits

def pub_date(rec):
    return rec.get("published_date") or (f"{rec['year']}-01-01" if rec.get("year") else None)

def track(data):
    topic, since = data.get("topic", {}), data.get("since")
    threshold = topic.get("threshold", 1)
    base = {identity(r): r for r in data.get("baseline", [])}
    seen_incoming, dup_incoming = set(), []
    new, updated, unchanged = [], [], []
    for rec in data.get("incoming", []):
        key = identity(rec)
        if key in seen_incoming:
            dup_incoming.append(rec.get("id")); continue
        seen_incoming.add(key)
        score, hits = relevance(rec, topic)
        pd = pub_date(rec)
        entry = {"id": rec.get("id"), "identity": key, "title": rec.get("title"),
                 "published_date": pd, "relevance_score": score, "keyword_hits": hits,
                 "relevant": score >= threshold,
                 "stale_before_since": bool(since and pd and pd < since),
                 "date_unknown": pd is None}
        if key not in base:
            new.append(entry)
        else:
            changed = [f for f in TRACKED
                       if str(base[key].get(f) or "") != str(rec.get(f) or "")]
            if changed:
                entry["changed_fields"] = changed
                entry["old_values"] = {f: base[key].get(f) for f in changed}
                entry["new_values"] = {f: rec.get(f) for f in changed}
                updated.append(entry)
            else:
                unchanged.append(entry)
    disappeared = [{"id": r.get("id"), "identity": k, "title": r.get("title"),
                    "note": "基线中有、本轮未检出：可能为撤稿/更正/检索式漂移，须人工核查，不得静默删除"}
                   for k, r in base.items() if k not in seen_incoming]
    new_relevant = [e for e in new if e["relevant"] and not e["stale_before_since"]]
    log = {"run_date": data.get("run_date"), "since": since,
           "baseline_count": len(base), "incoming_count": len(data.get("incoming", [])),
           "duplicate_in_incoming": dup_incoming,
           "counts": {"new": len(new), "new_relevant_fresh": len(new_relevant),
                      "updated": len(updated), "unchanged": len(unchanged),
                      "disappeared": len(disappeared)},
           "rule_version": "track_updates v1: doi>title identity, title x2 relevance"}
    return {"log": log, "new": new, "new_relevant_fresh": new_relevant,
            "updated": updated, "unchanged_ids": [e["id"] for e in unchanged],
            "disappeared": disappeared}

def self_test():
    data = {"run_date": "2026-12-19", "since": "2026-12-01",
            "topic": {"keywords": [{"term": "battery", "weight": 2},
                                   {"term": "lithium", "weight": 1}], "threshold": 3},
            "baseline": [
                {"id": "B1", "doi": "10.1/a", "title": "Battery study", "year": 2026},
                {"id": "B2", "doi": "10.1/b", "title": "Old paper", "status": "published"},
                {"id": "B3", "doi": "10.1/c", "title": "Gone paper"}],
            "incoming": [
                {"id": "N1", "doi": "10.1/a", "title": "Battery study", "year": 2026},
                {"id": "N2", "doi": "10.1/b", "title": "Old paper", "status": "retracted"},
                {"id": "N3", "doi": "10.1/d", "title": "Lithium battery advances",
                 "abstract": "new lithium results", "published_date": "2026-12-10"},
                {"id": "N4", "doi": "10.1/e", "title": "Unrelated cooking",
                 "published_date": "2026-12-11"},
                {"id": "N5", "doi": "10.1/f", "title": "Battery review",
                 "published_date": "2026-10-01"},
                {"id": "N3dup", "doi": "https://doi.org/10.1/D", "title": "Lithium battery advances"}]}
    out = track(data)
    assert out["log"]["counts"] == {"new": 3, "new_relevant_fresh": 1, "updated": 1,
                                    "unchanged": 1, "disappeared": 1}, out["log"]["counts"]
    assert out["new_relevant_fresh"][0]["id"] == "N3"
    assert out["updated"][0]["changed_fields"] == ["status"]
    assert out["disappeared"][0]["id"] == "B3"
    stale = [e for e in out["new"] if e["id"] == "N5"][0]
    assert stale["stale_before_since"] and stale["relevant"]
    assert out["log"]["duplicate_in_incoming"] == ["N3dup"]
    print("OK track_updates self-test passed")

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    elif len(sys.argv) >= 2:
        with open(sys.argv[1], encoding="utf-8") as f:
            out = track(json.load(f))
        text = json.dumps(out, ensure_ascii=False, indent=2)
        if len(sys.argv) >= 3:
            with open(sys.argv[2], "w", encoding="utf-8") as f:
                f.write(text + "\n")
        else:
            print(text)
    else:
        print(__doc__); sys.exit(2)
