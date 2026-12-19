#!/usr/bin/env python3
"""Topic innovation assessment: weighted rubric, veto gates, overlap-checklist
completeness, novelty cap on high overlap, +-1 sensitivity / rank stability.
Scores record structured judgement; they do not prove novelty. Stdlib only.
Usage: topic_assessment.py --input in.json [--output out.json] [--markdown out.md]
       topic_assessment.py --self-test
Input: {"weights":{"novelty","feasibility","value","risk"},
 "topics":[{"id","title","scores":{...1-5},"score_evidence":{dim:str},
   "overlap":{"databases":[],"search_query","search_date",
     "closest_works":[{"title","year","differences":{"question","population",
        "method","data","outcome"}}]},
   "blockers":["ethics"|"data_access"|"timeline"]}]}
"""
import argparse, json, sys
from pathlib import Path

RULE_VERSION = "topic-assessment-v2"
DIMS = ["novelty", "feasibility", "value", "risk"]
DEFAULT_W = {"novelty": 0.35, "feasibility": 0.30, "value": 0.25, "risk": 0.10}
DIFF_DIMS = ["question", "population", "method", "data", "outcome"]


def checklist(topic):
    ov = topic.get("overlap") or {}
    items = {
        "databases": bool(ov.get("databases")),
        "search_query": bool(ov.get("search_query")),
        "search_date": bool(ov.get("search_date")),
        "closest_works": bool(ov.get("closest_works")),
        "differences_complete": bool(ov.get("closest_works")) and all(
            all(w.get("differences", {}).get(d) for d in DIFF_DIMS)
            for w in ov["closest_works"]),
        "score_evidence": all((topic.get("score_evidence") or {}).get(d) for d in DIMS),
    }
    missing = [k for k, ok in items.items() if not ok]
    return items, missing


def max_overlap(topic):
    """Most similar closest work: count of dims not marked 不同."""
    worst = 0
    for w in (topic.get("overlap") or {}).get("closest_works", []):
        diffs = w.get("differences", {})
        similar = sum(1 for d in DIFF_DIMS if diffs.get(d) and diffs[d] != "不同")
        worst = max(worst, similar)
    return worst


def total(scores, weights):
    return round(sum(weights[d] * ((6 - scores[d]) if d == "risk" else scores[d])
                     for d in DIMS), 4)



QD_FIELDS = ["object", "variables", "baseline", "expected_conclusion",
             "falsification"]
CLAIM_TYPES = {"method", "data", "scenario", "conclusion"}

def deliverable_check(topic):
    """四项交付/六类完整性核查：返回 completeness 与未锚定判断清单。

    缺字段如实标 missing，不推断补齐；创新陈述无 evidence_locator、
    可行性前提 basis=source 却无 locator，均列入 unanchored。"""
    qd = topic.get("question_definition") or {}
    sp = topic.get("search_protocol") or {}
    claims = topic.get("innovation_claims") or []
    conflicts = topic.get("conflicts") or []
    premises = topic.get("feasibility_premises") or []
    ov = topic.get("overlap") or {}
    unanchored = []
    for i, c in enumerate(claims):
        if not c.get("evidence_locator"):
            unanchored.append(f"innovation_claims[{i}] 无 evidence_locator")
        if c.get("type") not in CLAIM_TYPES:
            unanchored.append(f"innovation_claims[{i}] type 未按"
                              " method/data/scenario/conclusion 分类")
        if c.get("verdict") in ("covered", "partial") and not c.get("covered_by"):
            unanchored.append(f"innovation_claims[{i}] 判被覆盖却未指明 covered_by")
    for i, pr in enumerate(premises):
        if pr.get("basis") == "source" and not pr.get("locator"):
            unanchored.append(f"feasibility_premises[{i}] 声称有来源却无 locator")
        if pr.get("basis") not in ("source", "assumption"):
            unanchored.append(f"feasibility_premises[{i}] basis 未标 source/assumption")
    for i, cf in enumerate(conflicts):
        if not (cf.get("supporting") and cf.get("opposing")):
            unanchored.append(f"conflicts[{i}] 支持/反对证据未双登记")
    completeness = {
        "question_decomposition": all(qd.get(f) for f in QD_FIELDS),
        "search_coverage": bool(sp.get("databases") and sp.get("query")
                                and sp.get("inclusion") and sp.get("exclusion")),
        "evidence_linkage": bool(ov.get("closest_works")) and not unanchored,
        "conflict_evidence": bool(conflicts) or bool(
            topic.get("no_conflict_found_note")),
        "synthesis_conclusion": bool(topic.get("synthesis_conclusion")),
        "research_gap": bool(topic.get("research_gap")),
    }
    return {
        "completeness": completeness,
        "completeness_ratio": f"{sum(completeness.values())}/6",
        "question_definition_missing": [f for f in QD_FIELDS if not qd.get(f)],
        "innovation_claims": len(claims),
        "claims_covered": sum(1 for c in claims
                              if c.get("verdict") == "covered"),
        "feasibility_assumptions": sum(1 for pr in premises
                                       if pr.get("basis") == "assumption"),
        "feasibility_unmet": [pr.get("premise") for pr in premises
                              if pr.get("status") == "unmet"],
        "unanchored_judgments": unanchored,
    }


def assess(data):
    weights = {**DEFAULT_W, **(data.get("weights") or {})}
    wsum = sum(weights.values())
    weights = {d: round(weights[d] / wsum, 4) for d in DIMS}
    out = []
    for t in data.get("topics", []):
        scores = {d: t["scores"][d] for d in DIMS}
        for d, v in scores.items():
            if not (1 <= v <= 5):
                raise ValueError(f"{t['id']} score {d}={v} outside 1-5")
        items, missing = checklist(t)
        overlap_similar = max_overlap(t)
        effective = dict(scores)
        vetoes, notes = [], []
        if overlap_similar >= 4 and scores["novelty"] >= 4:
            effective["novelty"] = 2
            vetoes.append("high_overlap_no_substantive_difference: novelty capped at 2; "
                          "解除条件：提出至少两维实质差异并论证，或改题")
            notes.append(f"novelty self-rated {scores['novelty']} capped to 2 "
                         f"(closest work similar on {overlap_similar}/5 dims)")
        if scores["feasibility"] <= 2:
            vetoes.append("feasibility_too_low: 解除条件：落实数据/设备/周期补救路径后重评")
        for b in t.get("blockers", []):
            vetoes.append(f"blocker:{b}: 解除条件：取得批件/授权或调整周期后重评")
        out.append({"id": t["id"], "title": t.get("title"),
                    "scores": scores, "effective_scores": effective,
                    "total": total(effective, weights),
                    "vetoes": vetoes, "notes": notes,
                    "checklist_missing": missing,
                    "checklist_completeness": f"{len(items)-len(missing)}/{len(items)}",
                    "provisional": bool(missing),
                    "closest_work_similar_dims": overlap_similar,
                    **deliverable_check(t)})
    ranked = sorted(out, key=lambda x: -x["total"])
    for i, r in enumerate(ranked, 1):
        r["rank"] = i
    # sensitivity: +-1 on any single dimension (effective scores) flipping order
    unstable_pairs = []
    for i, a in enumerate(ranked):
        for b in ranked[i + 1:]:
            if abs(a["total"] - b["total"]) < 0.2:
                unstable_pairs.append({"pair": [a["id"], b["id"]],
                                       "reason": "total gap < 0.2 (tie band)"})
                continue
            flipped = False
            for topic, sign in ((a, -1), (b, +1)):
                for d in DIMS:
                    s = dict(topic["effective_scores"])
                    s[d] = min(5, max(1, s[d] + (sign if d != "risk" else -sign)))
                    if topic is a and total(s, weights) < b["total"]:
                        flipped = True
                    if topic is b and total(s, weights) > a["total"]:
                        flipped = True
            if flipped:
                unstable_pairs.append({"pair": [a["id"], b["id"]],
                                       "reason": "single-dimension +-1 flips order"})
    return {"rule_version": RULE_VERSION, "weights": weights,
            "topics": ranked, "unstable_pairs": unstable_pairs,
            "recommended_order": [r["id"] for r in ranked if not r["vetoes"]],
            "vetoed": [r["id"] for r in ranked if r["vetoes"]],
            "note": "scores record structured judgement, not proof of novelty; "
                    "provisional topics need checklist completion before final ranking"}


def to_markdown(res):
    lines = ["# 选题评估", "", f"权重 {res['weights']}", "",
             "| 名次 | id | 选题 | 总分 | 创新/可行/价值/风险(有效分) | 否决 | 暂定缺项 |",
             "|---|---|---|---|---|---|---|"]
    for r in res["topics"]:
        e = r["effective_scores"]
        lines.append(f"| {r['rank']} | {r['id']} | {r['title']} | {r['total']} | "
                     f"{e['novelty']}/{e['feasibility']}/{e['value']}/{e['risk']} | "
                     f"{'; '.join(r['vetoes']) or '-'} | "
                     f"{','.join(r['checklist_missing']) or '-'} |")
    lines += ["", f"推荐序（无否决）：{res['recommended_order']}",
              f"排名不稳对：{res['unstable_pairs']}", "",
              "## 四项交付完整性（六类）", "",
              "| id | 完整度 | 问题定义缺项 | 创新陈述(被覆盖/总数) | "
              "可行性假设数 | 未锚定判断 |",
              "|---|---|---|---|---|---|"]
    for r in res["topics"]:
        lines.append(
            f"| {r['id']} | {r['completeness_ratio']} | "
            f"{','.join(r['question_definition_missing']) or '-'} | "
            f"{r['claims_covered']}/{r['innovation_claims']} | "
            f"{r['feasibility_assumptions']} | "
            f"{'; '.join(r['unanchored_judgments']) or '-'} |")
    return "\n".join(lines) + "\n"


def self_test():
    p = Path(__file__).resolve().parent.parent / "examples" / "input.json"
    res = assess(json.loads(p.read_text(encoding="utf-8")))
    by_id = {r["id"]: r for r in res["topics"]}
    assert by_id["A"]["total"] == 4.0 and not by_id["A"]["vetoes"]
    assert by_id["B"]["effective_scores"]["novelty"] == 2 and by_id["B"]["vetoes"]
    assert by_id["C"]["provisional"] and "databases" in by_id["C"]["checklist_missing"]
    assert res["recommended_order"] == ["A", "C"], res["recommended_order"]
    assert any(set(u["pair"]) == {"A", "C"} for u in res["unstable_pairs"])
    # feasibility veto
    low = assess({"topics": [{"id": "Z", "title": "z",
                              "scores": {"novelty": 5, "feasibility": 1, "value": 5, "risk": 1},
                              "score_evidence": {d: "x" for d in DIMS},
                              "overlap": {"databases": ["d"], "search_query": "q",
                                          "search_date": "2026-01-01",
                                          "closest_works": [{"title": "w", "year": 2020,
                                              "differences": {d: "不同" for d in DIFF_DIMS}}]},
                              "blockers": []}]})
    assert low["vetoed"] == ["Z"] and low["recommended_order"] == []
    # 完整性核查：齐全=6/6，未锚定判断被列出
    full = {"topics": [{"id": "F", "title": "f",
             "scores": {d: 4 for d in DIMS},
             "score_evidence": {d: "x" for d in DIMS},
             "overlap": {"databases": ["d"], "search_query": "q",
                         "search_date": "2026-01-01",
                         "closest_works": [{"title": "w", "year": 2020,
                             "differences": {d: "不同" for d in DIFF_DIMS}}]},
             "blockers": [],
             "question_definition": {f: "x" for f in QD_FIELDS},
             "search_protocol": {"databases": ["d"], "query": "q",
                                 "inclusion": "i", "exclusion": "e"},
             "innovation_claims": [{"claim": "c", "type": "method",
                                    "verdict": "not_covered",
                                    "evidence_locator": "src1 p.2"}],
             "conflicts": [{"claim": "c", "supporting": "s1",
                            "opposing": "s2", "resolution": "r"}],
             "feasibility_premises": [{"premise": "数据可得",
                                       "basis": "assumption",
                                       "status": "unknown"}],
             "synthesis_conclusion": "有条件推荐", "research_gap": "空白"}]}
    fr = assess(full)["topics"][0]
    assert fr["completeness_ratio"] == "6/6", fr["completeness"]
    assert fr["feasibility_assumptions"] == 1 and not fr["unanchored_judgments"]
    full["topics"][0]["innovation_claims"][0].pop("evidence_locator")
    assert assess(full)["topics"][0]["unanchored_judgments"]
    print("OK topic_assessment self-test")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input"); ap.add_argument("--output"); ap.add_argument("--markdown")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return 0
    if not a.input:
        ap.error("need --input")
    res = assess(json.loads(Path(a.input).read_text(encoding="utf-8")))
    if a.output:
        Path(a.output).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.markdown:
        Path(a.markdown).write_text(to_markdown(res), encoding="utf-8")
    print(json.dumps({"recommended_order": res["recommended_order"],
                      "vetoed": res["vetoed"],
                      "unstable_pairs": res["unstable_pairs"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
