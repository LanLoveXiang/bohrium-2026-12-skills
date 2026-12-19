#!/usr/bin/env python3
"""PRISMA-style flow accounting checker. Stage counts must close exactly;
discrepancies are reported with deltas, never auto-adjusted. Stdlib only.
Usage: prisma_flow.py --input flow.json [--output check.json] [--markdown flow.md]
       prisma_flow.py --self-test
Input counts: identified_databases, identified_registers, identified_provided
 (records handed over as a fixed source set, NOT a database search hit count),
 duplicates_removed,
 automation_excluded, other_removed, screened, screening_excluded, sought,
 not_retrieved, assessed, eligibility_exclusions{reason:count},
 included_reports, included_studies
Optional records: [{"id","disposition","reason"?,"study_id"?}] with disposition
 in duplicate|automation_excluded|other_removed|screening_excluded|
 not_retrieved|eligibility_excluded|included
"""
import argparse, json, sys
from collections import Counter
from pathlib import Path

RULE_VERSION = "prisma-flow-v1"
COUNT_FIELDS = ["identified_databases", "identified_registers", "identified_provided",
                "duplicates_removed",
                "automation_excluded", "other_removed", "screened",
                "screening_excluded", "sought", "not_retrieved", "assessed",
                "included_reports", "included_studies"]


def check(data):
    c = {f: data.get(f) for f in COUNT_FIELDS}
    errors, warnings = [], []
    for f, v in c.items():
        if v is None:
            if f in ("identified_databases", "identified_registers",
                     "identified_provided",
                     "automation_excluded", "other_removed"):
                c[f] = 0
            else:
                errors.append(f"missing_count:{f}")
        elif not isinstance(v, int) or v < 0:
            errors.append(f"invalid_count:{f}={v}")
    if errors:
        return {"rule_version": RULE_VERSION, "status": "blocked",
                "errors": errors, "warnings": warnings, "equations": []}
    identified = (c["identified_databases"] + c["identified_registers"]
                  + c["identified_provided"])
    reasons = data.get("eligibility_exclusions") or {}
    for r, n in reasons.items():
        if not isinstance(n, int) or n < 0:
            errors.append(f"invalid_reason_count:{r}={n}")
    excl_total = sum(reasons.values())
    equations = [
        ("identification_to_screening",
         identified - c["duplicates_removed"] - c["automation_excluded"]
         - c["other_removed"], c["screened"]),
        ("screening_to_sought", c["screened"] - c["screening_excluded"], c["sought"]),
        ("sought_to_assessed", c["sought"] - c["not_retrieved"], c["assessed"]),
        ("assessed_to_included", c["assessed"] - excl_total, c["included_reports"]),
    ]
    eq_out = []
    for name, expected, actual in equations:
        delta = actual - expected
        eq_out.append({"stage": name, "expected": expected, "actual": actual,
                       "delta": delta, "closed": delta == 0})
        if delta != 0:
            errors.append(f"flow_not_closed:{name} expected={expected} "
                          f"actual={actual} delta={delta:+d}")
    if c["included_studies"] > c["included_reports"]:
        errors.append("included_studies_exceeds_reports")
    if c["included_reports"] > 0 and not reasons and c["assessed"] > c["included_reports"]:
        warnings.append("eligibility_exclusions_missing_reasons")
    # record-level cross-check
    records = data.get("records") or []
    if records:
        ids = [r.get("id") for r in records]
        dup_ids = [i for i, n in Counter(ids).items() if n > 1]
        if dup_ids:
            errors.append(f"duplicate_record_ids:{dup_ids[:10]}")
        disp = Counter(r.get("disposition") for r in records)
        expect = {"duplicate": c["duplicates_removed"],
                  "automation_excluded": c["automation_excluded"],
                  "other_removed": c["other_removed"],
                  "screening_excluded": c["screening_excluded"],
                  "not_retrieved": c["not_retrieved"],
                  "eligibility_excluded": excl_total,
                  "included": c["included_reports"]}
        for d, n in expect.items():
            if disp.get(d, 0) != n:
                errors.append(f"record_count_mismatch:{d} records={disp.get(d,0)} flow={n}")
        if len(records) != identified:
            errors.append(f"record_total_mismatch:records={len(records)} identified={identified}")
        for r in records:
            if r.get("disposition") == "eligibility_excluded" and not r.get("reason"):
                errors.append(f"exclusion_without_reason:{r.get('id')}")
            if r.get("disposition") == "included" and not r.get("study_id"):
                warnings.append(f"included_without_study_id:{r.get('id')}")
        studies = {r.get("study_id") for r in records
                   if r.get("disposition") == "included" and r.get("study_id")}
        if studies and len(studies) != c["included_studies"]:
            errors.append(f"study_count_mismatch:records={len(studies)} "
                          f"flow={c['included_studies']}")
        reason_counts = Counter(r.get("reason") for r in records
                                if r.get("disposition") == "eligibility_excluded")
        for r, n in reasons.items():
            if reason_counts.get(r, 0) != n:
                errors.append(f"reason_count_mismatch:{r} records={reason_counts.get(r,0)} flow={n}")
    return {"rule_version": RULE_VERSION,
            "status": "pass" if not errors else "blocked",
            "identified_total": identified, "eligibility_excluded_total": excl_total,
            "equations": eq_out, "errors": errors, "warnings": warnings,
            "note": "on mismatch, audit the record list; never edit totals to force closure"}


def to_markdown(data, res):
    lines = ["# PRISMA 式流程核对", "",
             f"检索识别合计 {res.get('identified_total')}，全文排除合计 "
             f"{res.get('eligibility_excluded_total')}，状态 {res['status']}", "",
             "| 阶段 | 应为 | 实际 | 差额 |", "|---|---|---|---|"]
    for e in res["equations"]:
        lines.append(f"| {e['stage']} | {e['expected']} | {e['actual']} | {e['delta']:+d} |")
    lines += ["", "全文排除理由：" + json.dumps(data.get("eligibility_exclusions") or {},
                                                 ensure_ascii=False)]
    if res["errors"] or res["warnings"]:
        lines += ["", "## 问题"] + [f"- ERROR {e}" for e in res["errors"]] \
                 + [f"- WARN {w}" for w in res["warnings"]]
    return "\n".join(lines) + "\n"


def self_test():
    p = Path(__file__).resolve().parent.parent / "examples" / "input.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    res = check(data)
    assert res["status"] == "pass" and all(e["closed"] for e in res["equations"]), res
    bad = dict(data, screened=data["screened"] + 1)
    r2 = check(bad)
    assert r2["status"] == "blocked"
    assert any("identification_to_screening" in e for e in r2["errors"])
    # record-level: build a tiny closed set
    tiny = {"identified_databases": 5, "duplicates_removed": 1, "screened": 4,
            "screening_excluded": 1, "sought": 3, "not_retrieved": 0, "assessed": 3,
            "eligibility_exclusions": {"对象不符": 1},
            "included_reports": 2, "included_studies": 1,
            "records": [
                {"id": "r1", "disposition": "duplicate"},
                {"id": "r2", "disposition": "screening_excluded"},
                {"id": "r3", "disposition": "eligibility_excluded", "reason": "对象不符"},
                {"id": "r4", "disposition": "included", "study_id": "S1"},
                {"id": "r5", "disposition": "included", "study_id": "S1"}]}
    assert check(tiny)["status"] == "pass", check(tiny)
    # fixed provided source set: no database search was executed
    provided = dict(tiny, identified_provided=5)
    del provided["identified_databases"]
    assert check(provided)["status"] == "pass", check(provided)
    assert check(provided)["identified_total"] == 5
    tiny["records"][2] = {"id": "r3", "disposition": "eligibility_excluded"}
    assert any("exclusion_without_reason" in e for e in check(tiny)["errors"])
    print("OK prisma_flow self-test")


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
    print(json.dumps({"status": res["status"], "errors": res["errors"]}, ensure_ascii=False))
    return 0 if res["status"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
