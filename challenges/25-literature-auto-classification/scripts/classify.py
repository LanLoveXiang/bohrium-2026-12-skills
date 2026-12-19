#!/usr/bin/env python3
"""Rule-engine literature classifier: keyword + metadata scoring, multi-label,
confidence tiers, human-review queue. Stdlib only, no network.
Usage: classify.py --input in.json [--output out.json] [--markdown out.md]
       classify.py --self-test
Input: {"taxonomy_version":str,
        "taxonomy":[{"label":str,"keywords":[str|{"term","weight"}],
                     "exclude":[str],"venues":[str],"doc_types":[str]}],
        "documents":[{"id","title","abstract","keywords":[],"venue","doc_type"}],
        "params":{"abs_threshold":3.0,"ratio":0.55}}
"""
import argparse, json, re, sys
from collections import Counter
from pathlib import Path

RULE_VERSION = "classify-v1"
FIELD_W = {"title": 3.0, "keywords": 2.5, "abstract": 1.0}
NEG = ["不涉及", "未涉及", "排除", "不是", "并非", "不含", "无", "非", "not ", "no ", "without "]


def field_text(doc, field):
    v = doc.get(field)
    if isinstance(v, list):
        return "；".join(str(x) for x in v)
    return str(v or "")


def negated(text, idx):
    window = text[max(0, idx - 8):idx].lower()
    return any(n in window for n in NEG)


def score_doc(doc, taxonomy):
    results = []
    for cat in taxonomy:
        score, evidence, meta_score = 0.0, [], 0.0
        for kw in cat.get("keywords", []):
            term, w = (kw, 1.0) if isinstance(kw, str) else (kw["term"], float(kw.get("weight", 1.0)))
            for field, fw in FIELD_W.items():
                text = field_text(doc, field)
                idx = text.lower().find(term.lower())
                if idx < 0:
                    continue
                if negated(text, idx):
                    evidence.append({"term": term, "field": field, "negated": True, "points": 0})
                    continue
                pts = round(w * fw, 2)
                score += pts
                evidence.append({"term": term, "field": field, "points": pts})
        for ex in cat.get("exclude", []):
            for field in FIELD_W:
                if ex.lower() in field_text(doc, field).lower():
                    score -= 3.0
                    evidence.append({"term": ex, "field": field, "exclude": True, "points": -3.0})
                    break
        venue = str(doc.get("venue") or "")
        if venue and any(v.lower() in venue.lower() for v in cat.get("venues", [])):
            meta_score += 2.0
            evidence.append({"term": venue, "field": "venue", "points": 2.0})
        dtype = str(doc.get("doc_type") or "")
        if dtype and dtype in cat.get("doc_types", []):
            meta_score += 1.5
            evidence.append({"term": dtype, "field": "doc_type", "points": 1.5})
        results.append({"label": cat["label"], "score": round(score + meta_score, 2),
                        "text_score": round(score, 2), "metadata_score": meta_score,
                        "evidence": evidence})
    return sorted(results, key=lambda r: -r["score"])


def classify(doc, taxonomy, params):
    ranked = score_doc(doc, taxonomy)
    abs_t = float(params.get("abs_threshold", 3.0))
    ratio = float(params.get("ratio", 0.55))
    top = ranked[0]["score"] if ranked else 0.0
    second = ranked[1]["score"] if len(ranked) > 1 else 0.0
    labels = [r for r in ranked if r["score"] >= abs_t and top > 0 and r["score"] >= ratio * top]
    strong_fields = any(e["field"] in ("title", "keywords") and e["points"] > 0
                        for e in (ranked[0]["evidence"] if ranked else []))
    if top >= 8 and top - second >= 3 and strong_fields:
        conf = "high"
    elif top >= 4 and top - second >= 1.5:
        conf = "medium"
    elif top >= 8 and second >= 8:  # genuine dual-high multi-label
        conf = "medium"
    else:
        conf = "low"
    if not doc.get("abstract") and conf == "high":
        conf = "medium"  # no-abstract cap
    reasons = []
    if top <= 0:
        reasons.append("no_hit")
    if 0 < top < 4:
        reasons.append("low_score")
    if top >= 4 and top - second < 1.5 and not (top >= 8 and second >= 8):
        reasons.append("small_margin")
    hits = [e for e in (ranked[0]["evidence"] if ranked else []) if e["points"] > 0]
    if len(hits) == 1 and hits[0]["field"] == "abstract":
        reasons.append("single_weak_evidence")
    if not doc.get("title") and not doc.get("abstract"):
        reasons.append("missing_fields")
    meta_top = max(ranked, key=lambda r: r["metadata_score"]) if ranked else None
    if (meta_top and meta_top["metadata_score"] > 0 and ranked
            and meta_top["label"] != ranked[0]["label"] and top - second < 3):
        reasons.append("metadata_conflict")
    needs_human = conf == "low" or bool(reasons)
    return {"id": doc.get("id"), "title": doc.get("title"),
            "labels": [] if needs_human and conf == "low" else
                      [{"label": r["label"], "score": r["score"], "evidence": r["evidence"]}
                       for r in labels],
            "candidate_labels": [{"label": r["label"], "score": r["score"]} for r in labels],
            "confidence": conf, "needs_human": needs_human,
            "queue_reasons": reasons, "ranked": ranked}


def run(data):
    params = data.get("params", {})
    docs = data.get("documents", [])
    out = [classify(d, data.get("taxonomy", []), params) for d in docs]
    label_counts = Counter(l["label"] for o in out for l in o["labels"])
    summary = {"total": len(docs), "classified": sum(1 for o in out if o["labels"]),
               "multi_label": sum(1 for o in out if len(o["labels"]) > 1),
               "needs_human": sum(1 for o in out if o["needs_human"]),
               "unclassified": sum(1 for o in out if not o["labels"]),
               "label_counts": dict(label_counts),
               "queue_reason_counts": dict(Counter(r for o in out for r in o["queue_reasons"]))}
    return {"rule_version": RULE_VERSION,
            "taxonomy_version": data.get("taxonomy_version"),
            "params": {"abs_threshold": params.get("abs_threshold", 3.0),
                       "ratio": params.get("ratio", 0.55)},
            "summary": summary, "results": out}


def to_markdown(res):
    s = res["summary"]
    lines = ["# 分类结果", "",
             f"总数 {s['total']}，已分类 {s['classified']}，多标签 {s['multi_label']}，"
             f"待人工 {s['needs_human']}，未分类 {s['unclassified']}",
             f"每类计数：{s['label_counts']}", f"队列原因：{s['queue_reason_counts']}", "",
             "| id | 标签 | 置信度 | 待人工原因 |", "|---|---|---|---|"]
    for o in res["results"]:
        labs = ",".join(f"{l['label']}({l['score']})" for l in o["labels"]) or \
               ("候选:" + ",".join(c["label"] for c in o["candidate_labels"]) if o["candidate_labels"] else "-")
        lines.append(f"| {o['id']} | {labs} | {o['confidence']} | {','.join(o['queue_reasons']) or '-'} |")
    return "\n".join(lines) + "\n"


def self_test():
    data = json.loads(Path(__file__).resolve().parent.parent.joinpath(
        "examples/input.json").read_text(encoding="utf-8")) \
        if Path(__file__).resolve().parent.parent.joinpath("examples/input.json").exists() else None
    if data is None:
        data = {"taxonomy": [{"label": "ML", "keywords": [{"term": "神经网络", "weight": 2}]}],
                "documents": [{"id": "x", "title": "神经网络研究", "keywords": ["神经网络"],
                               "abstract": "神经网络"}]}
    res = run(data)
    by_id = {o["id"]: o for o in res["results"]}
    assert res["summary"]["total"] == len(data["documents"])
    if "A" in by_id:
        assert by_id["A"]["labels"] and by_id["A"]["labels"][0]["label"] == "机器学习方法"
        assert len(by_id["B"]["labels"]) == 2, by_id["B"]
        assert by_id["C"]["needs_human"] and "low_score" in by_id["C"]["queue_reasons"]
        assert by_id["D"]["needs_human"] and "no_hit" in by_id["D"]["queue_reasons"]
        assert not by_id["D"]["labels"]
    # negation: term under negation must not score
    neg = run({"taxonomy": [{"label": "临床", "keywords": [{"term": "临床试验", "weight": 2}]}],
               "documents": [{"id": "n", "title": "本研究不涉及临床试验", "abstract": "", "keywords": []}]})
    assert neg["results"][0]["ranked"][0]["score"] == 0
    print("OK classify self-test")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input"); ap.add_argument("--output"); ap.add_argument("--markdown")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return 0
    if not a.input:
        ap.error("need --input")
    res = run(json.loads(Path(a.input).read_text(encoding="utf-8")))
    if a.output:
        Path(a.output).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.markdown:
        Path(a.markdown).write_text(to_markdown(res), encoding="utf-8")
    print(json.dumps(res["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
