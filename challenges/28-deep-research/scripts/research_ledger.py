#!/usr/bin/env python3
"""Deep-research evidence ledger checker: subquestion coverage, source grading,
claim-evidence mapping completeness, certainty caps, contradiction flags.
Stdlib only. Usage: research_ledger.py --input ledger.json [--output check.json]
[--markdown ledger.md] | --self-test
Input: {"main_question","subquestions":[{"id","question","depends_on":[]}],
 "sources":[{"id","title","type","date","origin","locator","tier"?}],
 "claims":[{"id","text","subquestion_id","evidence_source_ids":[],
             "stance":"support|refute|qualify","certainty":"high|medium|low",
             "synthesis_note"?, "claim_type"?: fact|inference|unknown,
             "excerpt"?/"locator"? (fact 必填), "inference_basis"? (inference 必填)}],
 "screening"?: [{"record_id","decision": include|exclude|uncertain,"reason","source_id"?}],
 "gaps"?: [{"id","gap_type","searched_scope"}],
 "proposals"?: [{"id","text","constraints":[],"evidence_source_ids":[]}],
 "search_protocol"?: {"stop_rule", ...}}
"""
import argparse, json, sys
from collections import Counter, defaultdict
from pathlib import Path

RULE_VERSION = "deep-research-ledger-v2"
TIER_BY_TYPE = {
    "official_statistics": "A", "primary_data": "A", "regulation": "A",
    "financial_report": "A", "peer_reviewed": "B", "institutional_report": "B",
    "preprint": "C", "industry_report": "C", "white_paper": "C",
    "news": "D", "social_media": "D", "encyclopedia": "D", "forum": "D",
}
CERT_CAP = {"A": "high", "B": "high", "C": "medium", "D": "low"}
CERT_RANK = {"low": 0, "medium": 1, "high": 2}


def tier_of(src):
    return src.get("tier") or TIER_BY_TYPE.get(src.get("type"), "D")


def check(data):
    subs = {s["id"]: s for s in data.get("subquestions", [])}
    sources = {s["id"]: s for s in data.get("sources", [])}
    claims = data.get("claims", [])
    errors, warnings = [], []
    # dependency sanity: unknown deps and cycles
    for s in subs.values():
        for d in s.get("depends_on", []):
            if d not in subs:
                errors.append(f"unknown_dependency:{s['id']}->{d}")
    visiting, done = set(), set()
    def visit(n, path):
        if n in done:
            return
        if n in visiting:
            errors.append("dependency_cycle:" + "->".join(path + [n])); return
        visiting.add(n)
        for d in subs.get(n, {}).get("depends_on", []):
            if d in subs:
                visit(d, path + [n])
        visiting.discard(n); done.add(n)
    for n in subs:
        visit(n, [])
    used_sources = set()
    claims_by_sub = defaultdict(list)
    for c in claims:
        claims_by_sub[c.get("subquestion_id")].append(c)
        if c.get("subquestion_id") not in subs:
            errors.append(f"claim_unknown_subquestion:{c['id']}")
        ev = c.get("evidence_source_ids") or []
        if not ev:
            errors.append(f"unsupported_claim:{c['id']}")
            continue
        tiers = []
        for sid in ev:
            if sid not in sources:
                errors.append(f"claim_unknown_source:{c['id']}->{sid}")
            else:
                used_sources.add(sid)
                tiers.append(tier_of(sources[sid]))
        if tiers:
            best = min(tiers)  # A < B < C < D lexicographically
            cap = CERT_CAP[best]
            if len(ev) == 1 and best == "B":
                cap = "medium"
            if CERT_RANK.get(c.get("certainty"), 1) > CERT_RANK[cap]:
                errors.append(f"certainty_exceeds_evidence:{c['id']} "
                              f"certainty={c.get('certainty')} cap={cap} best_tier={best}")
    for qid in subs:
        if not claims_by_sub.get(qid):
            errors.append(f"subquestion_uncovered:{qid}")
        stances = {c.get("stance") for c in claims_by_sub.get(qid, [])}
        if "support" in stances and "refute" in stances:
            if not any(c.get("synthesis_note") for c in claims_by_sub[qid]):
                warnings.append(f"contradiction_unresolved:{qid}")
        ev_tiers = [tier_of(sources[sid]) for c in claims_by_sub.get(qid, [])
                    for sid in c.get("evidence_source_ids", []) if sid in sources]
        if ev_tiers and min(ev_tiers) in ("C", "D"):
            warnings.append(f"subquestion_weak_evidence:{qid} best={min(ev_tiers)}")
    for sid in sources:
        if sid not in used_sources:
            warnings.append(f"orphan_source:{sid}")
        if not sources[sid].get("locator"):
            warnings.append(f"source_missing_locator:{sid}")
        if not sources[sid].get("date"):
            warnings.append(f"source_missing_date:{sid}")

    # --- v2: screening / claim typing / exact-source / gaps / constraints ---
    screening = data.get("screening", [])
    scr_counts = Counter()
    for rec in screening:
        dec = rec.get("decision")
        scr_counts[dec or "missing"] += 1
        if dec not in ("include", "exclude", "uncertain"):
            errors.append(f"screening_bad_decision:{rec.get('record_id')}:{dec}")
        if not rec.get("reason"):
            errors.append(f"screening_missing_reason:{rec.get('record_id')}")
        if dec == "include" and not rec.get("source_id"):
            warnings.append(f"screening_include_without_source:{rec.get('record_id')}")
    for c in claims:
        ct = c.get("claim_type")
        if ct is not None and ct not in ("fact", "inference", "unknown"):
            errors.append(f"claim_bad_type:{c['id']}:{ct}")
        if ct == "fact" and not (c.get("excerpt") or c.get("locator")):
            errors.append(f"fact_claim_without_exact_locator:{c['id']}")
        if ct == "inference" and not c.get("inference_basis"):
            errors.append(f"inference_without_basis:{c['id']}")
        if ct == "unknown" and c.get("certainty") == "high":
            errors.append(f"unknown_claim_high_certainty:{c['id']}")
    gaps = data.get("gaps", [])
    for g in gaps:
        if g.get("gap_type") not in ("no_evidence", "conflicting", "outdated",
                                     "inaccessible", "out_of_scope", None):
            warnings.append(f"gap_bad_type:{g.get('id')}:{g.get('gap_type')}")
        if not g.get("searched_scope"):
            warnings.append(f"gap_without_searched_scope:{g.get('id')}")
    for pr in data.get("proposals", []):
        if not pr.get("constraints"):
            errors.append(f"proposal_without_constraints:{pr.get('id')}")
        if not pr.get("evidence_source_ids"):
            warnings.append(f"proposal_without_evidence:{pr.get('id')}")
    if data.get("search_protocol") and not data["search_protocol"].get("stop_rule"):
        warnings.append("search_protocol_missing_stop_rule")
    origins = {s.get("origin") or s["id"] for s in sources.values()}
    summary = {"subquestions": len(subs), "sources": len(sources),
               "independent_origins": len(origins),
               "tier_counts": dict(Counter(tier_of(s) for s in sources.values())),
               "claims": len(claims),
               "covered_subquestions": sum(1 for q in subs if claims_by_sub.get(q)),
               "screening_counts": dict(scr_counts),
               "claim_types": dict(Counter(c.get("claim_type") or "untyped" for c in claims)),
               "gaps": len(gaps), "proposals": len(data.get("proposals", []))}
    return {"rule_version": RULE_VERSION, "summary": summary,
            "errors": errors, "warnings": warnings,
            "status": "pass" if not errors else "blocked"}


def to_markdown(data, res):
    lines = [f"# 证据台账：{data.get('main_question','')}", "",
             f"子问题 {res['summary']['subquestions']}，来源 {res['summary']['sources']}"
             f"（独立出处 {res['summary']['independent_origins']}，等级 {res['summary']['tier_counts']}），"
             f"结论 {res['summary']['claims']}，检查 {res['status']}", "",
             "## 来源", "", "| id | 题名 | 等级 | 日期 | 定位 |", "|---|---|---|---|---|"]
    for s in data.get("sources", []):
        lines.append(f"| {s['id']} | {s.get('title','')} | {tier_of(s)} | "
                     f"{s.get('date','')} | {s.get('locator','')} |")
    if data.get("screening"):
        lines += ["", "## 筛选记录", "", "| record | 决定 | 理由 | source |",
                  "|---|---|---|---|"]
        for rec in data["screening"]:
            lines.append(f"| {rec.get('record_id','')} | {rec.get('decision','')} | "
                         f"{rec.get('reason','')} | {rec.get('source_id','')} |")
    lines += ["", "## 结论-证据映射", "", "| id | 子问题 | 类型 | 结论 | 证据 | 确定性 |",
              "|---|---|---|---|---|---|"]
    for c in data.get("claims", []):
        lines.append(f"| {c['id']} | {c.get('subquestion_id')} | {c.get('claim_type','')} | {c.get('text','')} | "
                     f"{','.join(c.get('evidence_source_ids') or []) or '无'} | {c.get('certainty')} |")
    if res["errors"] or res["warnings"]:
        lines += ["", "## 检查问题"] + [f"- ERROR {e}" for e in res["errors"]] \
                 + [f"- WARN {w}" for w in res["warnings"]]
    return "\n".join(lines) + "\n"


def self_test():
    p = Path(__file__).resolve().parent.parent / "examples" / "input.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    res = check(data)
    assert res["status"] == "blocked"
    assert any(e.startswith("unsupported_claim:C3") for e in res["errors"]), res["errors"]
    assert any(e.startswith("certainty_exceeds_evidence:C2") for e in res["errors"])
    assert res["summary"]["covered_subquestions"] == 2
    assert res["summary"]["tier_counts"] == {"A": 1, "B": 1, "D": 1}
    # reprint independence: same origin counts once
    dup = json.loads(json.dumps(data))
    dup["sources"].append({"id": "S4", "title": "转载", "type": "news",
                            "date": "2026-03-02", "origin": "统计局年报", "locator": "全文"})
    assert check(dup)["summary"]["independent_origins"] == 3
    # clean ledger passes
    clean = json.loads(json.dumps(data))
    clean["claims"] = [clean["claims"][0],
                       dict(clean["claims"][1], evidence_source_ids=["S2"], certainty="medium")]
    assert check(clean)["status"] == "pass", check(clean)
    # v2 checks: screening reason, fact locator, inference basis, proposal constraints
    v2 = json.loads(json.dumps(clean))
    v2["screening"] = [{"record_id": "R1", "decision": "include", "source_id": "S1"},
                       {"record_id": "R2", "decision": "exclude", "reason": "超出时间范围"}]
    v2["claims"][0]["claim_type"] = "fact"  # no excerpt/locator -> error
    v2["claims"][1].update(claim_type="inference")  # no basis -> error
    v2["proposals"] = [{"id": "P1", "text": "方案", "evidence_source_ids": ["S1"]}]
    res2 = check(v2)
    assert any(e.startswith("screening_missing_reason:R1") for e in res2["errors"]), res2
    assert any(e.startswith("fact_claim_without_exact_locator") for e in res2["errors"])
    assert any(e.startswith("inference_without_basis") for e in res2["errors"])
    assert any(e.startswith("proposal_without_constraints") for e in res2["errors"])
    assert res2["summary"]["screening_counts"] == {"include": 1, "exclude": 1}
    print("OK research_ledger self-test")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input"); ap.add_argument("--output"); ap.add_argument("--markdown")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return 0
    if not a.input:
        ap.error("need --input")
    data = json.loads(Path(a.input).read_text(encoding="utf-8"))
    res = check(data)
    if a.output:
        Path(a.output).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.markdown:
        Path(a.markdown).write_text(to_markdown(data, res), encoding="utf-8")
    print(json.dumps({"status": res["status"], **res["summary"],
                      "errors": res["errors"]}, ensure_ascii=False))
    return 0 if res["status"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
