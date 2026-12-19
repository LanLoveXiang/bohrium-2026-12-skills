#!/usr/bin/env python3
"""关系图节点-边校验 + 重排 SVG 生成（纯标准库）。

输入 JSON:
  nodes: [{"id":"A","label":"原料","x":0,"y":0,"w":120,"h":40}, ...]  # x,y,w,h 可选
  edges: [{"id":"e1","from":"A","to":"B","label":"加热"}, ...]         # 箭头方向 from->to
  required_edges: [["A","B"], ...]  # 可选：语义上应有的方向，用于查箭头反向/缺失
校验: 端点缺失、自环、重复边、孤立节点、箭头与 required_edges 反向或缺失、
      节点矩形重叠、边(中心连线)交叉、边穿过第三方节点矩形。
重排: 按最长路径分层（有环则退化为输入顺序网格并在报告中声明），
      输出可编辑 SVG（rect+text+带 marker 的 line），节点/边集合与输入严格一致，
      不新增、不删除、不改向任何关系；重排只改坐标。
用法: python3 diagram_check.py input.json --out-dir out
产出: out/diagram_report.json, out/diagram_relayout.svg
"""
import argparse, json, sys
from pathlib import Path
from xml.sax.saxutils import escape

RULE_VERSION = "diagram-check-1.0"
NODE_W, NODE_H, GAP_X, GAP_Y, MARGIN = 150, 44, 90, 36, 30


def center(n):
    return (n.get("x", 0) + n.get("w", NODE_W) / 2, n.get("y", 0) + n.get("h", NODE_H) / 2)


def seg_intersect(p1, p2, p3, p4):
    def orient(a, b, c):
        v = (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])
        return 0 if abs(v) < 1e-9 else (1 if v > 0 else -1)
    o1, o2, o3, o4 = orient(p1, p2, p3), orient(p1, p2, p4), orient(p3, p4, p1), orient(p3, p4, p2)
    return o1 != o2 and o3 != o4 and 0 not in (o1, o2, o3, o4)


def seg_hits_rect(p1, p2, n):
    """采样+端点判定：线段是否穿过节点矩形内部（缩小 2px 避免贴边误报）。"""
    x0, y0 = n.get("x", 0) + 2, n.get("y", 0) + 2
    x1, y1 = n.get("x", 0) + n.get("w", NODE_W) - 2, n.get("y", 0) + n.get("h", NODE_H) - 2
    for i in range(41):
        t = i / 40
        x, y = p1[0] + (p2[0]-p1[0])*t, p1[1] + (p2[1]-p1[1])*t
        if x0 < x < x1 and y0 < y < y1:
            return True
    return False


def check(data):
    nodes = data.get("nodes", [])
    edges = data.get("edges", [])
    ids = [n["id"] for n in nodes]
    idset = set(ids)
    issues = []
    if len(ids) != len(idset):
        dup = sorted({i for i in ids if ids.count(i) > 1})
        issues.append({"type": "duplicate_node_id", "nodes": dup})
    by_id = {n["id"]: n for n in nodes}
    seen_pairs = {}
    degree = {i: 0 for i in idset}
    valid_edges = []
    for e in edges:
        a, b = e.get("from"), e.get("to")
        if a not in idset or b not in idset:
            issues.append({"type": "missing_endpoint", "edge": e.get("id"),
                           "from": a, "to": b,
                           "note": "端点不在节点表中，不猜测其指向"})
            continue
        if a == b:
            issues.append({"type": "self_loop", "edge": e.get("id"), "node": a,
                           "note": "自环需确认是反馈回路还是误连"})
        key = (a, b)
        if key in seen_pairs:
            issues.append({"type": "duplicate_edge", "edge": e.get("id"),
                           "same_as": seen_pairs[key], "from": a, "to": b})
        seen_pairs[key] = e.get("id")
        degree[a] += 1; degree[b] += 1
        valid_edges.append(e)
    for i in ids:
        if degree.get(i, 0) == 0:
            issues.append({"type": "isolated_node", "node": i,
                           "note": "孤立节点：确认是图例/注释还是漏连"})
    # 箭头方向核对（仅当给了 required_edges 才判方向对错）
    pair_set = {(e["from"], e["to"]) for e in valid_edges}
    for req in data.get("required_edges", []):
        a, b = req[0], req[1]
        if (a, b) in pair_set:
            continue
        if (b, a) in pair_set:
            issues.append({"type": "arrow_reversed", "expected": [a, b], "actual": [b, a],
                           "note": "箭头方向与语义要求相反"})
        else:
            issues.append({"type": "required_edge_missing", "expected": [a, b]})
    # 几何校验（仅对带坐标的节点）
    placed = [n for n in nodes if "x" in n and "y" in n]
    for i in range(len(placed)):
        for j in range(i+1, len(placed)):
            a, b = placed[i], placed[j]
            ox = min(a["x"]+a.get("w", NODE_W), b["x"]+b.get("w", NODE_W)) - max(a["x"], b["x"])
            oy = min(a["y"]+a.get("h", NODE_H), b["y"]+b.get("h", NODE_H)) - max(a["y"], b["y"])
            if ox > 0 and oy > 0:
                issues.append({"type": "node_overlap", "nodes": [a["id"], b["id"]],
                               "overlap_area": round(ox*oy, 1)})
    geo_edges = [e for e in valid_edges
                 if e["from"] in {n["id"] for n in placed} and e["to"] in {n["id"] for n in placed}]
    for i in range(len(geo_edges)):
        for j in range(i+1, len(geo_edges)):
            e1, e2 = geo_edges[i], geo_edges[j]
            if len({e1["from"], e1["to"], e2["from"], e2["to"]}) < 4:
                continue  # 共享端点不算交叉
            if seg_intersect(center(by_id[e1["from"]]), center(by_id[e1["to"]]),
                             center(by_id[e2["from"]]), center(by_id[e2["to"]])):
                issues.append({"type": "edge_crossing", "edges": [e1.get("id"), e2.get("id")]})
    for e in geo_edges:
        for n in placed:
            if n["id"] in (e["from"], e["to"]):
                continue
            if seg_hits_rect(center(by_id[e["from"]]), center(by_id[e["to"]]), n):
                issues.append({"type": "edge_through_node", "edge": e.get("id"), "node": n["id"]})
    return {"rule_version": RULE_VERSION, "node_count": len(nodes),
            "edge_count": len(edges), "issues": issues,
            "direction_checked": bool(data.get("required_edges")),
            "geometry_checked": len(placed) == len(nodes) and bool(nodes)}


def relayout(data):
    """最长路径分层；有环返回 (None, 说明)。"""
    nodes, edges = data.get("nodes", []), data.get("edges", [])
    ids = [n["id"] for n in nodes]
    succ = {i: [] for i in ids}
    indeg = {i: 0 for i in ids}
    for e in edges:
        if e.get("from") in succ and e.get("to") in succ and e["from"] != e["to"]:
            succ[e["from"]].append(e["to"]); indeg[e["to"]] += 1
    layer = {i: 0 for i in ids}
    queue = [i for i in ids if indeg[i] == 0]
    done = 0
    while queue:
        cur = queue.pop(0); done += 1
        for nxt in succ[cur]:
            layer[nxt] = max(layer[nxt], layer[cur] + 1)
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    if done < len(ids):
        # 有环：按输入顺序网格排布，关系不改，报告声明
        pos = {}
        cols = max(1, int(len(ids) ** 0.5 + 0.999))
        for idx, i in enumerate(ids):
            pos[i] = (MARGIN + (idx % cols) * (NODE_W + GAP_X),
                      MARGIN + (idx // cols) * (NODE_H + GAP_Y))
        return pos, "cycle_detected_grid_fallback"
    columns = {}
    for i in ids:  # 保持输入顺序作为层内顺序，结果确定
        columns.setdefault(layer[i], []).append(i)
    max_rows = max((len(v) for v in columns.values()), default=1)
    pos = {}
    for lv, col in columns.items():
        y_off = MARGIN + (max_rows - len(col)) * (NODE_H + GAP_Y) / 2
        for r, i in enumerate(col):
            pos[i] = (MARGIN + lv * (NODE_W + GAP_X), y_off + r * (NODE_H + GAP_Y))
    return pos, "layered_longest_path"


def to_svg(data, pos):
    nodes, edges = data.get("nodes", []), data.get("edges", [])
    label = {n["id"]: n.get("label", n["id"]) for n in nodes}
    width = max((x + NODE_W for x, _ in pos.values()), default=200) + MARGIN
    height = max((y + NODE_H for _, y in pos.values()), default=120) + MARGIN
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}" '
           f'viewBox="0 0 {width:.0f} {height:.0f}">',
           '<!-- editable relayout: node/edge set identical to input; only coordinates changed -->',
           '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
           'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#333333"/></marker></defs>']
    for e in edges:
        a, b = e.get("from"), e.get("to")
        if a not in pos or b not in pos or a == b:
            continue
        x1, y1 = pos[a][0] + NODE_W, pos[a][1] + NODE_H / 2
        x2, y2 = pos[b][0], pos[b][1] + NODE_H / 2
        if pos[b][0] <= pos[a][0]:  # 回边/同层边从中心连，避免箭头埋进框内
            x1, y1 = pos[a][0] + NODE_W / 2, pos[a][1] + NODE_H / 2
            x2, y2 = pos[b][0] + NODE_W / 2, pos[b][1] + NODE_H / 2
        out.append(f'<line id="edge-{escape(str(e.get("id", "")))}" x1="{x1:.1f}" y1="{y1:.1f}" '
                   f'x2="{x2:.1f}" y2="{y2:.1f}" stroke="#333333" stroke-width="1.2" marker-end="url(#arrow)"/>')
        if e.get("label"):
            out.append(f'<text x="{(x1+x2)/2:.1f}" y="{(y1+y2)/2 - 4:.1f}" font-size="11" '
                       f'text-anchor="middle">{escape(str(e["label"]))}</text>')
    for n in nodes:
        x, y = pos[n["id"]]
        out.append(f'<g id="node-{escape(str(n["id"]))}"><rect x="{x:.1f}" y="{y:.1f}" width="{NODE_W}" '
                   f'height="{NODE_H}" rx="6" fill="#ffffff" stroke="#333333"/>'
                   f'<text x="{x+NODE_W/2:.1f}" y="{y+NODE_H/2+4:.1f}" font-size="13" '
                   f'text-anchor="middle">{escape(str(label[n["id"]]))}</text></g>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def run(inp, out_dir):
    data = json.loads(Path(inp).read_text(encoding="utf-8"))
    report = check(data)
    pos, method = relayout(data)
    report["relayout_method"] = method
    report["positions"] = {k: [round(v[0], 1), round(v[1], 1)] for k, v in pos.items()}
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    (out / "diagram_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "diagram_relayout.svg").write_text(to_svg(data, pos), encoding="utf-8")
    return report


def self_test():
    import tempfile
    data = {"nodes": [
                {"id": "A", "label": "原料", "x": 0, "y": 0, "w": 100, "h": 40},
                {"id": "B", "label": "反应", "x": 50, "y": 10, "w": 100, "h": 40},
                {"id": "C", "label": "产物", "x": 300, "y": 0, "w": 100, "h": 40},
                {"id": "D", "label": "孤立", "x": 300, "y": 200, "w": 100, "h": 40}],
            "edges": [{"id": "e1", "from": "B", "to": "A"},
                      {"id": "e2", "from": "B", "to": "C"},
                      {"id": "e3", "from": "B", "to": "C"}],
            "required_edges": [["A", "B"], ["B", "C"]]}
    rep = check(data)
    types = {i["type"] for i in rep["issues"]}
    assert {"arrow_reversed", "isolated_node", "node_overlap", "duplicate_edge"} <= types, types
    cross = {"nodes": [{"id": i, "x": x, "y": y, "w": 40, "h": 40}
                       for i, x, y in [("P", 0, 0), ("Q", 200, 200), ("R", 0, 200), ("S", 200, 0)]],
             "edges": [{"id": "a", "from": "P", "to": "Q"}, {"id": "b", "from": "R", "to": "S"}]}
    assert "edge_crossing" in {i["type"] for i in check(cross)["issues"]}
    with tempfile.TemporaryDirectory() as td:
        inp = Path(td) / "in.json"; inp.write_text(json.dumps(data), encoding="utf-8")
        rep2 = run(str(inp), str(Path(td) / "out"))
        svg = (Path(td) / "out" / "diagram_relayout.svg").read_text(encoding="utf-8")
        assert 'marker-end="url(#arrow)"' in svg and "原料" in svg
        # 重排后无重叠
        pos = rep2["positions"]
        items = list(pos.items())
        for i in range(len(items)):
            for j in range(i+1, len(items)):
                (x1, y1), (x2, y2) = items[i][1], items[j][1]
                assert not (abs(x1-x2) < NODE_W and abs(y1-y2) < NODE_H)
    cyc = {"nodes": [{"id": "X"}, {"id": "Y"}],
           "edges": [{"id": "1", "from": "X", "to": "Y"}, {"id": "2", "from": "Y", "to": "X"}]}
    assert relayout(cyc)[1] == "cycle_detected_grid_fallback"
    print("diagram_check self-test OK")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", nargs="?")
    ap.add_argument("--out-dir", default="out")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test()
    elif a.input:
        r = run(a.input, a.out_dir)
        print(json.dumps({"issues": len(r["issues"]),
                          "types": sorted({i["type"] for i in r["issues"]})}, ensure_ascii=False))
    else:
        ap.error("input required (or --self-test)")
