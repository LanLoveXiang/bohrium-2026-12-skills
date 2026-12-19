#!/usr/bin/env python3
"""Latest-literature tracking v2: incremental diff + version chain + reminders.

Closed loop: subscription/window -> source snapshot -> diff vs last snapshot
-> new list -> reminder tiers (immediate/digest/suppressed) -> replay log.
Input JSON:
{"run_date":"2026-12-19","since":"2026-12-01",
 "window_start":"2026-12-01","window_end":"2026-12-19","timezone":"Asia/Shanghai",
 "watermark_before":"2026-12-01","previously_reminded":["<reminder_key>", ...],
 "topic":{"keywords":[{"term":"battery","weight":2}],"threshold":2},
 "sources":[{"source":"EuropePMC","query_text":"...","status":"ok"}],
 "baseline":[records], "incoming":[records]}
Record fields used: id, doi, arxiv_id, pmid, title, authors, journal/venue,
published_date, indexed_date, year, version, status, source, abstract.
Identity: multi-key (normalized DOI > arXiv > PMID > normalized title); any
shared key = same work, so a preprint (arXiv DOI) later published (journal
DOI, same arXiv id/title) is a version upgrade, not a new discovery.
Window verdicts: in_window / stale / after_window / date_unknown /
late_indexed (published before window but indexed_date inside -> backfill).
Reminder tiers: retracted/corrected -> immediate; new relevant fresh and
version upgrades -> digest; duplicate/unchanged/stale/irrelevant/already
reminded -> suppressed (idempotency key = identity|class|window_start).
Usage: track_updates.py input.json [output.json] | --self-test
"""
import json, re, sys, unicodedata

TRACKED = ["title", "abstract", "year", "journal", "doi", "status", "version"]
NEG = re.compile(r"(non[- ]?|not\s+|no\s+|without\s+|非|无)\s*$", re.I)
RULE_VERSION = "track_updates v2: multi-key identity, version chain, window verdicts, reminder tiers"

def norm_doi(doi):
    if not doi: return None
    d = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", str(doi).strip().lower())
    return d.rstrip(" .;,)") or None

def norm_arxiv(a):
    if not a: return None
    s = re.sub(r"^(https?://arxiv\.org/abs/|arxiv:\s*)", "", str(a).strip().lower())
    s = re.sub(r"v\d+$", "", s)  # version suffix is not a new work
    return s or None

def norm_title(t):
    t = unicodedata.normalize("NFKC", str(t or "")).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\u4e00-\u9fff]+", " ", t)).strip()

def identity_keys(rec):
    keys = {}
    if norm_doi(rec.get("doi")): keys["doi"] = norm_doi(rec.get("doi"))
    if norm_arxiv(rec.get("arxiv_id") or rec.get("arxiv")):
        keys["arxiv"] = norm_arxiv(rec.get("arxiv_id") or rec.get("arxiv"))
    if rec.get("pmid"): keys["pmid"] = str(rec["pmid"]).strip()
    if norm_title(rec.get("title")): keys["title"] = norm_title(rec.get("title"))
    return keys

def identity(rec):
    k = identity_keys(rec)
    for kind in ("doi", "arxiv", "pmid", "title"):
        if kind in k: return f"{kind}:{k[kind]}"
    return "title:"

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

def window_verdict(rec, ws, we):
    pd, idx = pub_date(rec), rec.get("indexed_date")
    if ws and idx and ws <= str(idx)[:10] and (not we or str(idx)[:10] < we):
        if pd and pd < ws:
            return "late_indexed"  # old publication, newly indexed: backfill, do not drop
    if pd is None: return "date_unknown"
    if ws and pd < ws: return "stale"
    if we and pd >= we: return "after_window"
    return "in_window"

def metadata_missing(rec):
    checks = {"doi": norm_doi(rec.get("doi")), "authors": rec.get("authors"),
              "venue": rec.get("journal") or rec.get("venue"),
              "published_date": pub_date(rec), "version": rec.get("version") or rec.get("status")}
    return [k for k, v in checks.items() if not v]

def track(data):
    topic = data.get("topic", {})
    ws = data.get("window_start") or data.get("since")
    we = data.get("window_end")
    threshold = topic.get("threshold", 1)
    prev_reminded = set(data.get("previously_reminded") or [])
    base_list = data.get("baseline", [])
    # index baseline by every identity key for cross-key matching
    base_by_key, base_by_id = {}, {}
    for r in base_list:
        base_by_id[identity(r)] = r
        for kind, v in identity_keys(r).items():
            base_by_key.setdefault(f"{kind}:{v}", identity(r))
    seen_keys, dup_incoming = {}, []
    new, updated, unchanged, version_chain = [], [], [], []
    matched_base = set()
    for rec in data.get("incoming", []):
        keys = identity_keys(rec)
        key = identity(rec)
        # duplicate within this batch under any shared key (multi-source收录)
        dup_of = next((seen_keys[f"{k}:{v}"] for k, v in keys.items()
                       if f"{k}:{v}" in seen_keys), None)
        if dup_of is not None:
            dup_incoming.append(rec.get("id"))
            version_chain.append({"work_identity": dup_of, "merged_id": rec.get("id"),
                                  "verdict": "duplicate_merged",
                                  "match_basis": [f"{k}:{v}" for k, v in keys.items()
                                                  if f"{k}:{v}" in seen_keys]})
            continue
        for k, v in keys.items():
            seen_keys[f"{k}:{v}"] = key
        score, hits = relevance(rec, topic)
        pd = pub_date(rec)
        verdict = window_verdict(rec, ws, we)
        entry = {"id": rec.get("id"), "identity": key, "identity_keys": keys,
                 "title": rec.get("title"), "authors": rec.get("authors"),
                 "venue": rec.get("journal") or rec.get("venue"),
                 "published_date": pd, "indexed_date": rec.get("indexed_date"),
                 "version": rec.get("version"), "status": rec.get("status"),
                 "source": rec.get("source"),
                 "relevance_score": score, "keyword_hits": hits,
                 "relevant": score >= threshold,
                 "window_verdict": verdict,
                 "stale_before_since": verdict == "stale",
                 "date_unknown": verdict == "date_unknown",
                 "metadata_missing": metadata_missing(rec)}
        base_id = next((base_by_key[f"{k}:{v}"] for k, v in keys.items()
                        if f"{k}:{v}" in base_by_key), None)
        if base_id is None:
            entry["classification"] = "new"
            new.append(entry)
        else:
            matched_base.add(base_id)
            base_rec = base_by_id[base_id]
            entry["matched_baseline_identity"] = base_id
            changed = [f for f in TRACKED
                       if str(base_rec.get(f) or "") != str(rec.get(f) or "")]
            # preprint -> formal: DOI changed but arXiv/title matched
            if norm_doi(base_rec.get("doi")) != norm_doi(rec.get("doi")) and \
               (keys.get("arxiv") or keys.get("title")):
                entry["version_upgrade"] = True
                version_chain.append({
                    "work_identity": key, "from_identity": base_id,
                    "from_version": base_rec.get("version") or base_rec.get("status"),
                    "to_version": rec.get("version") or rec.get("status"),
                    "verdict": "version_upgrade",
                    "match_basis": [f"{k}:{v}" for k, v in keys.items()
                                    if f"{k}:{v}" in base_by_key]})
                if "doi" not in changed: changed.append("doi")
            if changed:
                entry["classification"] = "updated"
                entry["changed_fields"] = changed
                entry["old_values"] = {f: base_rec.get(f) for f in changed}
                entry["new_values"] = {f: rec.get(f) for f in changed}
                updated.append(entry)
            else:
                entry["classification"] = "unchanged"
                unchanged.append(entry)
    disappeared = [{"id": r.get("id"), "identity": identity(r),
                    "identity_keys": identity_keys(r), "title": r.get("title"),
                    "classification": "disappeared",
                    "note": "基线中有、本轮未检出：可能为撤稿/更正/检索式漂移，须人工核查，不得静默删除"}
                   for r in base_list if identity(r) not in matched_base]
    new_relevant = [e for e in new if e["relevant"]
                    and e["window_verdict"] in ("in_window", "late_indexed", "date_unknown")]
    # reminder tiers with idempotency keys
    reminders = []
    for e in new + updated + unchanged:
        cls = e["classification"]
        status = str(e.get("status") or "").lower()
        if status in ("retracted", "corrected") or \
           (e.get("new_values", {}).get("status") in ("retracted", "corrected")):
            tier, reason = "immediate", "撤稿/更正须立即提醒"
        elif cls == "new" and e in new_relevant:
            tier, reason = "digest", "本窗新增且相关"
        elif e.get("version_upgrade"):
            tier, reason = "digest", "版本升级（预印本→正式版），合并提醒不重复报新"
        elif cls == "updated":
            tier, reason = "digest", "元数据/状态更新"
        else:
            tier, reason = "suppressed", f"{cls}/不相关/窗外，抑制提醒"
        rkey = f"{e['identity']}|{cls}|{ws}"
        if rkey in prev_reminded and tier != "immediate":
            tier, reason = "suppressed", "已提醒过（幂等键命中），不重发"
        e["reminder"] = tier
        reminders.append({"reminder_key": rkey, "identity": e["identity"],
                          "tier": tier, "reason": reason,
                          "previously_reminded": rkey in prev_reminded})
    for d in disappeared:
        rkey = f"{d['identity']}|disappeared|{ws}"
        reminders.append({"reminder_key": rkey, "identity": d["identity"],
                          "tier": "digest", "reason": "消失待核查，汇总提醒不静默删除",
                          "previously_reminded": rkey in prev_reminded})
    incoming_n = len(data.get("incoming", []))
    reconciled = (incoming_n == len(new) + len(updated) + len(unchanged) + len(dup_incoming)
                  and len(base_list) == len(updated) + len(unchanged) + len(disappeared))
    log = {"run_date": data.get("run_date"), "since": data.get("since") or ws,
           "window_start": ws, "window_end": we,
           "timezone": data.get("timezone"),
           "watermark_before": data.get("watermark_before"),
           "watermark_after": we,
           "uncovered_interval": ({"from": data.get("watermark_before"), "to": ws}
                                  if data.get("watermark_before") and ws
                                  and data["watermark_before"] < ws else None),
           "sources": data.get("sources", []),
           "baseline_count": len(base_list), "incoming_count": incoming_n,
           "duplicate_in_incoming": dup_incoming,
           "counts": {"new": len(new), "new_relevant_fresh": len(new_relevant),
                      "updated": len(updated), "unchanged": len(unchanged),
                      "disappeared": len(disappeared),
                      "duplicate_in_batch": len(dup_incoming),
                      "version_upgrades": sum(1 for v in version_chain
                                              if v["verdict"] == "version_upgrade")},
           "counts_reconciled": reconciled,
           "empty_window": len(new_relevant) == 0,
           "rule_version": RULE_VERSION}
    return {"log": log, "new": new, "new_relevant_fresh": new_relevant,
            "updated": updated, "unchanged": unchanged,
            "unchanged_ids": [e["id"] for e in unchanged],
            "disappeared": disappeared, "version_chain": version_chain,
            "reminders": reminders}

def self_test():
    data = {"run_date": "2026-12-19", "since": "2026-12-01",
            "window_start": "2026-12-01", "window_end": "2026-12-19",
            "timezone": "Asia/Shanghai", "watermark_before": "2026-12-01",
            "topic": {"keywords": [{"term": "battery", "weight": 2},
                                   {"term": "lithium", "weight": 1}], "threshold": 3},
            "baseline": [
                {"id": "B1", "doi": "10.1/a", "title": "Battery study", "year": 2026},
                {"id": "B2", "doi": "10.1/b", "title": "Old paper", "status": "published"},
                {"id": "B3", "doi": "10.1/c", "title": "Gone paper"},
                {"id": "B4", "doi": "10.48550/arxiv.2511.0001", "arxiv_id": "2511.0001v1",
                 "title": "Solid battery preprint", "status": "preprint"}],
            "incoming": [
                {"id": "N1", "doi": "10.1/a", "title": "Battery study", "year": 2026},
                {"id": "N2", "doi": "10.1/b", "title": "Old paper", "status": "retracted"},
                {"id": "N3", "doi": "10.1/d", "title": "Lithium battery advances",
                 "abstract": "new lithium results", "published_date": "2026-12-10",
                 "authors": ["X"], "journal": "J", "version": "published"},
                {"id": "N4", "doi": "10.1/e", "title": "Unrelated cooking",
                 "published_date": "2026-12-11"},
                {"id": "N5", "doi": "10.1/f", "title": "Battery review",
                 "published_date": "2026-10-01"},
                {"id": "N6", "doi": "10.1/g", "arxiv_id": "2511.0001v2",
                 "title": "Solid battery preprint", "status": "published",
                 "published_date": "2026-12-05"},
                {"id": "N7", "doi": "10.1/h", "title": "Lithium battery old but indexed",
                 "published_date": "2026-09-01", "indexed_date": "2026-12-15"},
                {"id": "N3dup", "doi": "https://doi.org/10.1/D", "title": "Lithium battery advances"}]}
    out = track(data)
    c = out["log"]["counts"]
    assert c["new"] == 4 and c["updated"] == 2 and c["unchanged"] == 1 \
        and c["disappeared"] == 1 and c["duplicate_in_batch"] == 1, c
    assert c["version_upgrades"] == 1 and out["log"]["counts_reconciled"], out["log"]
    assert [e["id"] for e in out["new_relevant_fresh"]] == ["N3", "N7"]
    n6 = [e for e in out["updated"] if e["id"] == "N6"][0]
    assert n6["version_upgrade"] and n6["reminder"] == "digest"
    n2 = [e for e in out["updated"] if e["id"] == "N2"][0]
    assert n2["reminder"] == "immediate"
    stale = [e for e in out["new"] if e["id"] == "N5"][0]
    assert stale["stale_before_since"] and stale["window_verdict"] == "stale"
    assert out["disappeared"][0]["id"] == "B3"
    # idempotency: re-run with previous reminder keys suppresses digest repeats
    data2 = dict(data, previously_reminded=[r["reminder_key"] for r in out["reminders"]])
    out2 = track(data2)
    assert all(r["tier"] != "digest" or r["identity"].endswith("10.1/c")
               for r in out2["reminders"]), out2["reminders"]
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
