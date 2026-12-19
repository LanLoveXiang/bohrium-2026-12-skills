#!/usr/bin/env python3
"""文献知识图谱校验：实体/关系去重、方向(domain/range)、证据句定位、孤立节点 + 图谱统计。
标准库 only，不联网。输入结构见 examples/input.json。
用法: python3 kg_validate.py input.json [-o report.json] [--md graph_report.md]
      python3 kg_validate.py --self-test
"""
import argparse, json, re, sys
from collections import Counter, defaultdict

RULES_VERSION = "rules-v1"


def norm_name(s):
    return re.sub(r"[^a-z0-9一-鿿]+", "", str(s or "").lower())


def validate(data):
    entities = data.get("entities") or []
    relations = data.get("relations") or []
    schema = data.get("schema") or {}  # {predicate: {domain:[], range:[], symmetric:bool}}
    issues = []

    by_id, id_dup = {}, []
    for e in entities:
        if e.get("id") in by_id:
            id_dup.append(e.get("id"))
        by_id[e.get("id")] = e
    if id_dup:
        issues.append({"type": "duplicate_entity_id", "items": sorted(set(id_dup))})

    name_groups = defaultdict(list)
    for e in entities:
        name_groups[(norm_name(e.get("name")), e.get("type"))].append(e.get("id"))
    suspected = [{"name_key": k[0], "type": k[1], "ids": v}
                 for k, v in name_groups.items() if len(v) > 1 and k[0]]
    if suspected:
        issues.append({"type": "suspected_duplicate_entity", "items": suspected})

    alias_owner = {}
    alias_conflicts = []
    for e in entities:
        for a in e.get("aliases") or []:
            key = norm_name(a)
            if key in alias_owner and alias_owner[key] != e.get("id"):
                alias_conflicts.append({"alias": a, "ids": [alias_owner[key], e.get("id")]})
            alias_owner.setdefault(key, e.get("id"))
    main_names = {norm_name(e.get("name")): e.get("id") for e in entities}
    for e in entities:
        for a in e.get("aliases") or []:
            owner = main_names.get(norm_name(a))
            if owner and owner != e.get("id"):
                alias_conflicts.append({"alias": a, "ids": [owner, e.get("id")],
                                        "note": "别名与另一实体主名相撞"})
    if alias_conflicts:
        issues.append({"type": "alias_conflict", "items": alias_conflicts})

    def mentions(entity, sentence):
        if not entity or not sentence:
            return False
        low = sentence.lower()
        names = [entity.get("name", "")] + list(entity.get("aliases") or [])
        return any(n and n.lower() in low for n in names)

    seen, dup_edges, direction_errors, weak, missing_ev, dangling, self_loops = {}, [], [], [], [], [], []
    degree = Counter()
    adjacency = defaultdict(set)
    for i, r in enumerate(relations):
        s, p, o = r.get("subject"), r.get("predicate"), r.get("object")
        if not r.get("evidence_sentence") or not r.get("source") or not r.get("locator"):
            missing_ev.append({"index": i, "triple": [s, p, o],
                               "missing": [k for k in ("evidence_sentence", "source", "locator") if not r.get(k)]})
        if s not in by_id or o not in by_id:
            dangling.append({"index": i, "subject": s, "object": o})
            continue
        if s == o:
            self_loops.append({"index": i, "entity": s, "predicate": p})
        sym = bool((schema.get(p) or {}).get("symmetric"))
        key = (s, p, o)
        rev = (o, p, s)
        if key in seen:
            dup_edges.append({"index": i, "duplicate_of": seen[key], "triple": list(key)})
        elif sym and rev in seen:
            dup_edges.append({"index": i, "duplicate_of": seen[rev], "triple": list(key),
                              "note": "对称关系反向重复"})
        else:
            seen[key] = i
        spec = schema.get(p) or {}
        dom, rng = spec.get("domain"), spec.get("range")
        st, ot = by_id[s].get("type"), by_id[o].get("type")
        if dom and st not in dom:
            direction_errors.append({"index": i, "predicate": p, "side": "subject",
                                     "expected_domain": dom, "actual_type": st})
        if rng and ot not in rng:
            direction_errors.append({"index": i, "predicate": p, "side": "object",
                                     "expected_range": rng, "actual_type": ot})
        ev = r.get("evidence_sentence")
        if ev and r.get("source") and r.get("locator") \
                and not (mentions(by_id[s], ev) and mentions(by_id[o], ev)):
            weak.append({"index": i, "triple": [s, p, o],
                         "note": "证据句中找不到主/客体名称或别名，查代词指代/缩写/抽取错误"})
        degree[s] += 1; degree[o] += 1
        adjacency[s].add(o); adjacency[o].add(s)

    for typ, items in (("duplicate_relation", dup_edges), ("direction_error", direction_errors),
                       ("evidence_missing", missing_ev), ("evidence_weak", weak),
                       ("dangling_relation", dangling), ("self_loop", self_loops)):
        if items:
            issues.append({"type": typ, "items": items})

    orphans = [e.get("id") for e in entities if degree[e.get("id")] == 0]
    # 连通分量（无向）
    visited, components = set(), []
    for e in entities:
        eid = e.get("id")
        if eid in visited:
            continue
        stack, comp = [eid], []
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur); comp.append(cur)
            stack.extend(adjacency[cur] - visited)
        components.append(sorted(comp))
    n, m = len(entities), len(relations)
    stats = {"node_count": n, "edge_count": m,
             "entity_type_distribution": dict(Counter(e.get("type") for e in entities)),
             "predicate_distribution": dict(Counter(r.get("predicate") for r in relations)),
             "average_degree": round(2 * m / n, 3) if n else 0,
             "top_degree_nodes": degree.most_common(5),
             "density_directed": round(m / (n * (n - 1)), 4) if n > 1 else 0,
             "component_count": len(components),
             "largest_component_size": max((len(c) for c in components), default=0),
             "orphan_nodes": orphans,
             "note": "统计仅描述本图谱，不外推为领域重要性结论"}
    return {"rules_version": RULES_VERSION, "stats": stats, "issues": issues,
            "components": components}


def to_markdown(rep):
    s = rep["stats"]
    lines = ["# 图谱校验与统计报告", "",
             f"- 节点 {s['node_count']} / 边 {s['edge_count']} / 平均度 {s['average_degree']} / 密度(有向) {s['density_directed']}",
             f"- 连通分量 {s['component_count']}，最大分量 {s['largest_component_size']} 节点",
             f"- 孤立节点: {s['orphan_nodes'] or '无'}",
             f"- 实体类型分布: {s['entity_type_distribution']}",
             f"- 谓语分布: {s['predicate_distribution']}",
             f"- 度 Top: {s['top_degree_nodes']}", "", "## 校验问题"]
    if not rep["issues"]:
        lines.append("- 无")
    for iss in rep["issues"]:
        lines.append(f"- {iss['type']}: {len(iss['items'])} 项 → {iss['items']}")
    lines += ["", f"> {s['note']}"]
    return "\n".join(lines) + "\n"


def self_test():
    data = {"schema": {"treats": {"domain": ["Drug"], "range": ["Disease"]},
                       "interacts_with": {"symmetric": True}},
            "entities": [{"id": "d1", "name": "DrugA", "type": "Drug", "aliases": ["DA"]},
                         {"id": "d2", "name": "druga", "type": "Drug"},
                         {"id": "dis1", "name": "DiseaseB", "type": "Disease"},
                         {"id": "g1", "name": "GeneC", "type": "Gene"},
                         {"id": "orphan", "name": "Lonely", "type": "Gene"}],
            "relations": [
                {"subject": "d1", "predicate": "treats", "object": "dis1",
                 "evidence_sentence": "DA treats DiseaseB in trials.", "source": "paper1", "locator": "p.2"},
                {"subject": "d1", "predicate": "treats", "object": "dis1",
                 "evidence_sentence": "DrugA treats DiseaseB.", "source": "paper1", "locator": "p.3"},
                {"subject": "dis1", "predicate": "treats", "object": "d1",
                 "evidence_sentence": "DiseaseB was treated.", "source": "paper1", "locator": "p.4"},
                {"subject": "d1", "predicate": "interacts_with", "object": "g1",
                 "evidence_sentence": "It binds the target.", "source": "paper2", "locator": "p.1"},
                {"subject": "g1", "predicate": "interacts_with", "object": "d1",
                 "evidence_sentence": "GeneC interacts with DrugA.", "source": "paper2", "locator": "p.2"},
                {"subject": "g1", "predicate": "interacts_with", "object": "ghost"}]}
    rep = validate(data)
    types = {i["type"] for i in rep["issues"]}
    assert {"suspected_duplicate_entity", "duplicate_relation", "direction_error",
            "evidence_weak", "evidence_missing", "dangling_relation"} <= types, types
    assert "orphan" in rep["stats"]["orphan_nodes"]
    assert rep["stats"]["node_count"] == 5 and rep["stats"]["component_count"] >= 2
    assert "孤立节点" in to_markdown(rep)
    print("OK kg_validate self-test passed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", nargs="?"); ap.add_argument("-o", "--output")
    ap.add_argument("--md"); ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return 0
    if not a.input:
        ap.error("需要 input.json 或 --self-test")
    rep = validate(json.load(open(a.input, encoding="utf-8")))
    out = json.dumps(rep, ensure_ascii=False, indent=2)
    if a.output:
        open(a.output, "w", encoding="utf-8").write(out + "\n")
    else:
        print(out)
    if a.md:
        open(a.md, "w", encoding="utf-8").write(to_markdown(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
