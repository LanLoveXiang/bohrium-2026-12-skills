#!/usr/bin/env python3
"""Two-paper literature knowledge graph: provenance validation + executed queries.

Pure standard library. Input graph JSON (built by the agent from the actual
papers, never from memory):

{
 "sources":[{"source_id":"primary","doi":"...","title":"..."}],
 "entities":[{"id":"e1","name":"...","type":"Method","aliases":["..."],
   "mentions":[{"source_id":"primary","paragraph_id":"p012",
                "quote":"verbatim short quote","surface":"as printed",
                "attribution":"author_claim|reported_other|background"}]}],
 "relations":[{"id":"r1","subject":"e1","predicate":"uses","object":"e2",
   "conditions":"as stated in the paper","evidence_strength":"direct|reported|inferred|weak",
   "attribution":"author_claim|reported_other",
   "evidence":[{"source_id":"primary","paragraph_id":"p012","quote":"..."}]}],
 "merge_decisions":[{"candidate":"term X in both papers",
   "decision":"merged|kept_separate|undecided","entity_ids":["e1","e9"],
   "basis":"why same object","conflicts":"why not / differing sample, model, conditions"}],
 "queries":[{"id":"q1","question":"...","type":"neighbors","entity":"e1"},
            {"id":"q2","question":"...","type":"relation","predicate":"uses"},
            {"id":"q3","question":"...","type":"path","from":"e1","to":"e2","max_depth":3},
            {"id":"q4","question":"...","type":"entity_search","term":"..."}]
}

paragraph_id is the organiser JATS paragraph id, NOT a PDF page number.
Usage: kg_query.py graph.json --out-dir /app/output | --self-test
Writes graph.json, nodes.csv, edges.csv, query_results.json,
merge_ledger.json, graph_report.md into --out-dir.
"""
import argparse, csv, json, re, sys
from collections import defaultdict, deque
from pathlib import Path

RULES_VERSION = "kg-query-2.0"
ENTITY_TYPES = {"Researcher", "Material", "Method", "Task", "Metric",
                "Conclusion", "Dataset", "Model", "Sample", "Other"}


def provenance_issues(kind, item_id, ev_list, source_ids):
    issues = []
    if not ev_list:
        issues.append({"type": "provenance_missing", "item": item_id,
                       "note": f"{kind} has no source_id/paragraph_id/quote evidence"})
        return issues
    for ev in ev_list:
        missing = [k for k in ("source_id", "paragraph_id", "quote") if not ev.get(k)]
        if missing:
            issues.append({"type": "provenance_incomplete", "item": item_id,
                           "missing": missing, "evidence": ev})
        if ev.get("source_id") and source_ids and ev["source_id"] not in source_ids:
            issues.append({"type": "unknown_source_id", "item": item_id,
                           "source_id": ev["source_id"]})
        pid = str(ev.get("paragraph_id", ""))
        if re.search(r"(?i)\b(page|pdf\s*p\.?)\s*\d+", pid):
            issues.append({"type": "page_locator_not_paragraph_id", "item": item_id,
                           "paragraph_id": pid,
                           "note": "location is a JATS paragraph id; no PDF page exists in this package"})
    return issues


def validate(data):
    sources = data.get("sources") or []
    source_ids = {s.get("source_id") for s in sources if s.get("source_id")}
    entities = data.get("entities") or []
    relations = data.get("relations") or []
    issues = []
    if len(source_ids) < 2:
        issues.append({"type": "fewer_than_two_sources", "source_ids": sorted(x for x in source_ids if x),
                       "note": "this case has two independent papers; same-paper formats are not two sources"})
    by_id = {}
    for e in entities:
        if e.get("id") in by_id:
            issues.append({"type": "duplicate_entity_id", "item": e.get("id")})
        by_id[e.get("id")] = e
        issues += provenance_issues("entity", e.get("id"), e.get("mentions"), source_ids)
        if e.get("type") and e["type"] not in ENTITY_TYPES:
            issues.append({"type": "entity_type_outside_schema", "item": e.get("id"),
                           "type_value": e["type"], "allowed": sorted(ENTITY_TYPES)})
    for r in relations:
        issues += provenance_issues("relation", r.get("id"), r.get("evidence"), source_ids)
        for side in ("subject", "object"):
            if r.get(side) not in by_id:
                issues.append({"type": "dangling_relation", "item": r.get("id"), side: r.get(side)})
        ev_sources = {ev.get("source_id") for ev in r.get("evidence") or []}
        if len(ev_sources) > 1 and not r.get("cross_source_basis"):
            issues.append({"type": "cross_source_edge_without_basis", "item": r.get("id"),
                           "source_ids": sorted(x for x in ev_sources if x),
                           "note": "do not synthesise one conclusion from two papers' conditions/samples/values"})
        if not r.get("conditions"):
            issues.append({"type": "relation_conditions_unstated", "item": r.get("id"),
                           "note": "record conditions as stated, or 'not reported in source'"})
        if r.get("evidence_strength") in (None, ""):
            issues.append({"type": "evidence_strength_missing", "item": r.get("id")})
    for m in data.get("merge_decisions") or []:
        d = m.get("decision")
        if d == "merged" and not m.get("basis"):
            issues.append({"type": "merge_without_basis", "candidate": m.get("candidate")})
        if d == "kept_separate" and not (m.get("conflicts") or m.get("basis")):
            issues.append({"type": "kept_separate_without_reason", "candidate": m.get("candidate")})
        if d not in ("merged", "kept_separate", "undecided"):
            issues.append({"type": "merge_decision_invalid", "candidate": m.get("candidate"), "decision": d})
    # same surface term in both papers but no merge decision recorded
    decided = {tuple(sorted(m.get("entity_ids") or [])) for m in data.get("merge_decisions") or []}
    surface = defaultdict(set)
    for e in entities:
        names = [e.get("name", "")] + list(e.get("aliases") or [])
        srcs = {m.get("source_id") for m in e.get("mentions") or []}
        for n in names:
            if n:
                surface[re.sub(r"\W+", "", n.lower())].add(e.get("id"))
        e["_source_ids"] = sorted(x for x in srcs if x)
    for key, ids in surface.items():
        ids = sorted(ids)
        if len(ids) > 1 and tuple(ids) not in decided:
            issues.append({"type": "cross_paper_candidate_undecided", "surface_key": key,
                           "entity_ids": ids,
                           "note": "record merged/kept_separate/undecided with basis or conflicts; do not force merge"})
    return issues, by_id


def edge_view(r, by_id):
    return {"id": r.get("id"), "subject": r.get("subject"),
            "subject_name": (by_id.get(r.get("subject")) or {}).get("name"),
            "predicate": r.get("predicate"), "object": r.get("object"),
            "object_name": (by_id.get(r.get("object")) or {}).get("name"),
            "conditions": r.get("conditions"), "evidence_strength": r.get("evidence_strength"),
            "attribution": r.get("attribution"), "evidence": r.get("evidence") or []}


def run_queries(data, by_id):
    relations = data.get("relations") or []
    adj = defaultdict(list)
    for r in relations:
        adj[r.get("subject")].append(r)
        adj[r.get("object")].append(r)
    undecided = [m for m in data.get("merge_decisions") or [] if m.get("decision") == "undecided"]
    results = []
    for q in data.get("queries") or []:
        typ, edges, nodes, note = q.get("type"), [], set(), ""
        if typ == "neighbors":
            e = q.get("entity")
            edges = adj.get(e, [])
            nodes = {e} | {r.get("subject") for r in edges} | {r.get("object") for r in edges}
        elif typ == "relation":
            edges = [r for r in relations if r.get("predicate") == q.get("predicate")]
            nodes = {r.get("subject") for r in edges} | {r.get("object") for r in edges}
        elif typ == "entity_search":
            term = str(q.get("term", "")).lower()
            hits = [e for e in data.get("entities") or []
                    if term in str(e.get("name", "")).lower()
                    or any(term in str(a).lower() for a in e.get("aliases") or [])]
            nodes = {e.get("id") for e in hits}
            edges = [r for r in relations if r.get("subject") in nodes or r.get("object") in nodes]
            nodes |= {r.get("subject") for r in edges} | {r.get("object") for r in edges}
        elif typ == "path":
            src, dst, maxd = q.get("from"), q.get("to"), int(q.get("max_depth", 3))
            prev, dq, seen = {}, deque([(src, 0)]), {src}
            while dq:
                cur, depth = dq.popleft()
                if cur == dst or depth >= maxd:
                    continue
                for r in adj.get(cur, []):
                    nxt = r.get("object") if r.get("subject") == cur else r.get("subject")
                    if nxt not in seen:
                        seen.add(nxt); prev[nxt] = (cur, r); dq.append((nxt, depth + 1))
            if dst in prev or src == dst:
                cur = dst
                while cur != src and cur in prev:
                    p, r = prev[cur]; edges.append(r); nodes.add(cur); cur = p
                nodes.add(src); edges.reverse()
            else:
                note = f"no path within depth {maxd}; reported as undetermined, not as 'no relation exists'"
                nodes = {src, dst}
        else:
            note = f"unknown query type {typ!r}; not executed"
        weak = [r.get("id") for r in edges if r.get("evidence_strength") in ("weak", "inferred")]
        touching = [m for m in undecided if set(m.get("entity_ids") or []) & nodes]
        results.append({"id": q.get("id"), "question": q.get("question"), "type": typ,
                        "executed": typ in ("neighbors", "relation", "path", "entity_search"),
                        "result_nodes": sorted(n for n in nodes if n),
                        "result_edges": [edge_view(r, by_id) for r in edges],
                        "undetermined": {"weak_or_inferred_edges": weak,
                                         "undecided_merges_touching_result": touching,
                                         "note": note}})
    return results


def build(data, out_dir):
    issues, by_id = validate(data)
    queries = run_queries(data, by_id)
    if len([q for q in queries if q["executed"]]) < 3:
        issues.append({"type": "fewer_than_3_executed_queries",
                       "executed": len([q for q in queries if q["executed"]])})
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    entities = [{k: v for k, v in e.items() if not k.startswith("_")}
                for e in data.get("entities") or []]
    graph = {"rules_version": RULES_VERSION, "sources": data.get("sources") or [],
             "entities": entities, "relations": data.get("relations") or [],
             "merge_decisions": data.get("merge_decisions") or [],
             "validation_issues": issues}
    (out / "graph.json").write_text(json.dumps(graph, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "query_results.json").write_text(json.dumps(
        {"rules_version": RULES_VERSION, "queries": queries}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "merge_ledger.json").write_text(json.dumps(
        {"merge_decisions": data.get("merge_decisions") or []}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with open(out / "nodes.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["id", "name", "type", "aliases", "source_ids", "paragraph_ids", "quotes"])
        for e in data.get("entities") or []:
            ms = e.get("mentions") or []
            w.writerow([e.get("id"), e.get("name"), e.get("type"), ";".join(e.get("aliases") or []),
                        ";".join(sorted({m.get("source_id", "") for m in ms})),
                        ";".join(m.get("paragraph_id", "") for m in ms),
                        " | ".join(m.get("quote", "") for m in ms)])
    with open(out / "edges.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "subject", "predicate", "object", "conditions", "evidence_strength",
                    "attribution", "source_ids", "paragraph_ids", "quotes"])
        for r in data.get("relations") or []:
            ev = r.get("evidence") or []
            w.writerow([r.get("id"), r.get("subject"), r.get("predicate"), r.get("object"),
                        r.get("conditions"), r.get("evidence_strength"), r.get("attribution"),
                        ";".join(sorted({e.get("source_id", "") for e in ev})),
                        ";".join(e.get("paragraph_id", "") for e in ev),
                        " | ".join(e.get("quote", "") for e in ev)])
    lines = ["# Literature knowledge graph report", "",
             f"- sources: {[s.get('source_id') for s in data.get('sources') or []]}",
             f"- nodes {len(entities)} / edges {len(data.get('relations') or [])}",
             f"- executed queries: {len([q for q in queries if q['executed']])}",
             f"- validation issues: {len(issues)}", "", "## Queries"]
    for q in queries:
        lines.append(f"- {q['id']} [{q['type']}] {q['question']} -> nodes {q['result_nodes']}, "
                     f"edges {[e['id'] for e in q['result_edges']]}; undetermined: {q['undetermined']}")
    lines += ["", "## Merge decisions"]
    for m in data.get("merge_decisions") or []:
        lines.append(f"- {m.get('candidate')}: {m.get('decision')} basis={m.get('basis')!r} conflicts={m.get('conflicts')!r}")
    lines += ["", "## Validation issues"] + [f"- {i}" for i in issues]
    (out / "graph_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"issues": issues, "queries": queries,
            "node_count": len(entities), "edge_count": len(data.get("relations") or [])}


def self_test():
    import tempfile
    def ev(s, p, q): return [{"source_id": s, "paragraph_id": p, "quote": q}]
    data = {"sources": [{"source_id": "primary", "doi": "10.0000/a"},
                        {"source_id": "secondary", "doi": "10.0000/b"}],
            "entities": [
                {"id": "m1", "name": "Method X", "type": "Method", "aliases": ["MX"],
                 "mentions": ev("primary", "p003", "we used Method X")},
                {"id": "mat1", "name": "Sample A", "type": "Sample",
                 "mentions": ev("primary", "p004", "Sample A was prepared")},
                {"id": "m2", "name": "Method X", "type": "Method",
                 "mentions": ev("secondary", "p010", "Method X was applied to cohort B")},
                {"id": "c1", "name": "Accuracy improved", "type": "Conclusion",
                 "mentions": ev("secondary", "p020", "accuracy improved under condition B")}],
            "relations": [
                {"id": "r1", "subject": "m1", "predicate": "uses", "object": "mat1",
                 "conditions": "primary paper conditions", "evidence_strength": "direct",
                 "attribution": "author_claim", "evidence": ev("primary", "p003", "Method X on Sample A")},
                {"id": "r2", "subject": "m2", "predicate": "supports", "object": "c1",
                 "conditions": "secondary cohort B only", "evidence_strength": "direct",
                 "attribution": "author_claim", "evidence": ev("secondary", "p020", "accuracy improved")},
                {"id": "r3", "subject": "m1", "predicate": "supports", "object": "c1",
                 "conditions": "", "evidence_strength": "inferred",
                 "evidence": ev("primary", "page 1", "cross-paper guess")}],
            "merge_decisions": [{"candidate": "Method X in both papers", "decision": "kept_separate",
                                 "entity_ids": ["m1", "m2"], "basis": "same generic method term",
                                 "conflicts": "different sample/cohort and conditions; same term != same instance"}],
            "queries": [
                {"id": "q1", "question": "What does primary Method X use?", "type": "neighbors", "entity": "m1"},
                {"id": "q2", "question": "Which uses edges exist?", "type": "relation", "predicate": "uses"},
                {"id": "q3", "question": "Path Sample A to conclusion?", "type": "path",
                 "from": "mat1", "to": "c1", "max_depth": 3},
                {"id": "q4", "question": "Search Method", "type": "entity_search", "term": "Method"}]}
    with tempfile.TemporaryDirectory() as td:
        rep = build(data, td)
        types = {i["type"] for i in rep["issues"]}
        assert "page_locator_not_paragraph_id" in types, types
        assert "relation_conditions_unstated" in types
        assert "cross_paper_candidate_undecided" not in types  # decision recorded
        assert len(rep["queries"]) == 4 and all(q["executed"] for q in rep["queries"])
        assert rep["queries"][2]["result_edges"], "path query must return edges with evidence"
        assert (Path(td) / "nodes.csv").exists() and (Path(td) / "query_results.json").exists()
    print("OK kg_query self-test passed")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", nargs="?"); ap.add_argument("--out-dir", default="/app/output")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return 0
    if not a.input:
        ap.error("need graph.json or --self-test")
    data = json.loads(Path(a.input).read_text(encoding="utf-8"))
    rep = build(data, a.out_dir)
    print(json.dumps({"node_count": rep["node_count"], "edge_count": rep["edge_count"],
                      "executed_queries": len([q for q in rep["queries"] if q["executed"]]),
                      "issue_types": sorted({i["type"] for i in rep["issues"]})}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
