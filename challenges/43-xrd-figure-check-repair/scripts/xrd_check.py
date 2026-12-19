#!/usr/bin/env python3
"""XRD 图稿数据自查 + 可编辑 SVG 重绘（纯标准库）。

输入 JSON:
  data: [[2theta, intensity], ...]            # 或 csv_path: "pattern.csv"（两列，可带表头）
  annotations: [{"two_theta": 25.3, "label": "(101)"}, ...]   # 图上已有峰标注
  expected_range: [10, 80]                    # 可选，期望 2θ 范围（度）
  annotation_tolerance_deg: 0.3               # 标注与实测峰位允许偏差
检查:
  2θ 严格递增/重复点、实际范围与期望范围差、步长中位数与均匀性（偏离中位数
  >max(0.2*中位数, 1e-6) 的步逐个列出）、强度负值/非有限值、数据点数；
  峰检测为局部极大+相对突出度（窗口内最高且 ≥ 全局最大值的 peak_min_fraction），
  不平滑、不拟合、不补点；标注逐个与最近实测峰核对，偏差超容差或无对应峰即报告；
  强峰（≥ strong_fraction*最大值）无标注亦报告，但不自动编造晶面指数。
产出: out/xrd_report.json, out/xrd_redraw.svg（折线+坐标轴+标注，未匹配标注红色虚线）
用法: python3 xrd_check.py input.json --out-dir out
"""
import argparse, csv, json, math, statistics, sys
from pathlib import Path
from xml.sax.saxutils import escape

RULE_VERSION = "xrd-check-1.0"


def load_points(data, base_dir="."):
    if data.get("data"):
        return [(float(x), float(y)) for x, y in data["data"]]
    if data.get("csv_path"):
        pts = []
        with open(Path(base_dir) / data["csv_path"], newline="", encoding="utf-8") as fh:
            for row in csv.reader(fh):
                if len(row) < 2:
                    continue
                try:
                    pts.append((float(row[0]), float(row[1])))
                except ValueError:
                    continue  # 表头行跳过并在报告中靠点数体现
        return pts
    raise ValueError("input must contain data or csv_path")


def detect_peaks(pts, min_fraction=0.05, window=3):
    if not pts:
        return []
    ymax = max(y for _, y in pts)
    peaks = []
    for i in range(len(pts)):
        x, y = pts[i]
        if y < min_fraction * ymax:
            continue
        lo, hi = max(0, i - window), min(len(pts), i + window + 1)
        if all(y >= pts[j][1] for j in range(lo, hi)) and \
           (i == 0 or y > pts[i-1][1]) and (i == len(pts)-1 or y > pts[i+1][1]):
            if peaks and abs(x - peaks[-1]["two_theta"]) < 1e-9:
                continue
            peaks.append({"two_theta": x, "intensity": y, "index": i})
    return peaks


def check(data, base_dir="."):
    pts = load_points(data, base_dir)
    issues = []
    if len(pts) < 3:
        issues.append({"type": "too_few_points", "count": len(pts)})
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    for i in range(1, len(xs)):
        if xs[i] == xs[i-1]:
            issues.append({"type": "duplicate_two_theta", "index": i, "two_theta": xs[i]})
        elif xs[i] < xs[i-1]:
            issues.append({"type": "two_theta_not_increasing", "index": i,
                           "prev": xs[i-1], "value": xs[i]})
    steps = [round(xs[i] - xs[i-1], 10) for i in range(1, len(xs))]
    step_stats = {}
    if steps:
        med = statistics.median(steps)
        step_stats = {"median": med, "min": min(steps), "max": max(steps),
                      "stdev": round(statistics.pstdev(steps), 8) if len(steps) > 1 else 0}
        thresh = max(0.2 * abs(med), 1e-6)
        bad = [{"index": i + 1, "from": xs[i], "to": xs[i+1], "step": steps[i]}
               for i in range(len(steps)) if abs(steps[i] - med) > thresh]
        if bad:
            issues.append({"type": "nonuniform_step", "median_step": med,
                           "bad_steps": bad[:50], "bad_count": len(bad),
                           "note": "步长不均可能是拼接/丢点/变步长扫描，须回原始文件确认，不自动插值补齐"})
    neg = [i for i, y in enumerate(ys) if y < 0]
    if neg:
        issues.append({"type": "negative_intensity", "count": len(neg),
                       "first_indices": neg[:20],
                       "note": "扣背底后可为负；若为原始计数则异常，须声明数据处理阶段"})
    nonfinite = [i for i, (x, y) in enumerate(pts) if not (math.isfinite(x) and math.isfinite(y))]
    if nonfinite:
        issues.append({"type": "nonfinite_value", "indices": nonfinite[:20]})
    rng = [min(xs), max(xs)] if xs else None
    exp = data.get("expected_range")
    if exp and rng and (abs(rng[0] - exp[0]) > 1e-6 or abs(rng[1] - exp[1]) > 1e-6):
        issues.append({"type": "range_mismatch", "actual": rng, "expected": exp})
    peaks = detect_peaks(pts, float(data.get("peak_min_fraction", 0.05)),
                         int(data.get("peak_window", 3)))
    tol = float(data.get("annotation_tolerance_deg", 0.3))
    ann_results = []
    matched_peak_idx = set()
    for ann in data.get("annotations", []):
        ax = float(ann["two_theta"])
        nearest = min(peaks, key=lambda p: abs(p["two_theta"] - ax), default=None)
        if nearest is None:
            ann_results.append({"annotation": ann, "status": "no_peak_detected"})
            issues.append({"type": "annotation_without_peak", "annotation": ann})
        else:
            delta = round(ax - nearest["two_theta"], 4)
            ok = abs(delta) <= tol
            if ok:
                matched_peak_idx.add(nearest["index"])
            ann_results.append({"annotation": ann, "nearest_peak_two_theta": nearest["two_theta"],
                                "delta_deg": delta, "status": "matched" if ok else "offset_beyond_tolerance"})
            if not ok:
                issues.append({"type": "annotation_offset", "annotation": ann,
                               "nearest_peak_two_theta": nearest["two_theta"], "delta_deg": delta,
                               "tolerance_deg": tol,
                               "note": "标注位置与数据峰位不符；先核对是标注错位还是数据横轴标定问题，不擅自移动标注掩盖偏差"})
    strong = float(data.get("strong_fraction", 0.3)) * (max(ys) if ys else 0)
    unannotated = [p for p in peaks if p["intensity"] >= strong and p["index"] not in matched_peak_idx]
    if unannotated and data.get("annotations"):
        issues.append({"type": "strong_peak_unannotated",
                       "peaks": [{"two_theta": p["two_theta"], "intensity": p["intensity"]}
                                 for p in unannotated],
                       "note": "强峰无标注：只报告峰位，不编造晶面指数，归属须查标准卡片"})
    return {"rule_version": RULE_VERSION, "point_count": len(pts),
            "two_theta_range": rng, "step_stats": step_stats,
            "intensity_range": [min(ys), max(ys)] if ys else None,
            "detected_peaks": peaks, "annotation_results": ann_results,
            "issues": issues}, pts


def to_svg(pts, annotations, ann_results, width=720, height=460):
    ml, mr, mt, mb = 70, 20, 30, 55
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    x0, x1 = min(xs), max(xs)
    y1 = max(ys) * 1.15 if max(ys) > 0 else 1
    y0 = min(0.0, min(ys))
    def sx(x): return ml + (x - x0) / (x1 - x0 or 1) * (width - ml - mr)
    def sy(y): return height - mb - (y - y0) / (y1 - y0 or 1) * (height - mt - mb)
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
           f'viewBox="0 0 {width} {height}">',
           '<!-- editable redraw from supplied data points only; no smoothing, no added points -->',
           f'<line x1="{ml}" y1="{sy(y0):.1f}" x2="{width-mr}" y2="{sy(y0):.1f}" stroke="#000000"/>',
           f'<line x1="{ml}" y1="{mt}" x2="{ml}" y2="{sy(y0):.1f}" stroke="#000000"/>']
    tick_step = 10 if x1 - x0 > 40 else (5 if x1 - x0 > 15 else 1)
    t = math.ceil(x0 / tick_step) * tick_step
    while t <= x1:
        out.append(f'<line x1="{sx(t):.1f}" y1="{sy(y0):.1f}" x2="{sx(t):.1f}" y2="{sy(y0)+5:.1f}" stroke="#000000"/>'
                   f'<text x="{sx(t):.1f}" y="{sy(y0)+20:.1f}" font-size="12" text-anchor="middle">{t:g}</text>')
        t += tick_step
    out.append(f'<text x="{width/2}" y="{height-8}" font-size="14" text-anchor="middle">2θ (degree)</text>')
    out.append(f'<text x="18" y="{height/2}" font-size="14" text-anchor="middle" '
               f'transform="rotate(-90 18 {height/2})">Intensity (a.u.)</text>')
    poly = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in pts)
    out.append(f'<polyline points="{poly}" fill="none" stroke="#1f77b4" stroke-width="1.2"/>')
    status = {id(r["annotation"]): r["status"] for r in ann_results}
    for ann in annotations:
        ax = float(ann["two_theta"])
        bad = status.get(id(ann)) != "matched"
        color = "#d62728" if bad else "#333333"
        dash = ' stroke-dasharray="4 3"' if bad else ""
        out.append(f'<line x1="{sx(ax):.1f}" y1="{mt+18}" x2="{sx(ax):.1f}" y2="{sy(y0):.1f}" '
                   f'stroke="{color}" stroke-width="0.8"{dash}/>'
                   f'<text x="{sx(ax):.1f}" y="{mt+12}" font-size="12" fill="{color}" '
                   f'text-anchor="middle">{escape(str(ann.get("label", "")))}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def run(inp, out_dir):
    data = json.loads(Path(inp).read_text(encoding="utf-8"))
    report, pts = check(data, base_dir=str(Path(inp).resolve().parent))
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    (out / "xrd_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "xrd_redraw.svg").write_text(
        to_svg(pts, data.get("annotations", []), report["annotation_results"]), encoding="utf-8")
    return report


def self_test():
    import tempfile
    # 自造合成数据（仅自检）：步长0.1，峰在25.0与38.0附近，38处故意标偏
    pts = []
    x = 10.0
    while x <= 60.0 + 1e-9:
        y = 20 + 900 * math.exp(-((x - 25.0) ** 2) / 0.08) + 500 * math.exp(-((x - 38.0) ** 2) / 0.08)
        pts.append([round(x, 2), round(y, 2)])
        x += 0.1
    data = {"data": pts, "expected_range": [10, 60],
            "annotations": [{"two_theta": 25.0, "label": "(101)"},
                            {"two_theta": 39.5, "label": "(004)"}]}
    rep, _ = check(data)
    assert rep["point_count"] == 501 and rep["step_stats"]["median"] == 0.1
    statuses = [r["status"] for r in rep["annotation_results"]]
    assert statuses[0] == "matched" and statuses[1] == "offset_beyond_tolerance", statuses
    broken = {"data": [[10, 5], [10.1, 6], [10.1, 7], [10.5, -1], [10.6, 3]]}
    types = {i["type"] for i in check(broken)[0]["issues"]}
    assert {"duplicate_two_theta", "nonuniform_step", "negative_intensity"} <= types, types
    with tempfile.TemporaryDirectory() as td:
        inp = Path(td) / "in.json"; inp.write_text(json.dumps(data), encoding="utf-8")
        run(str(inp), str(Path(td) / "out"))
        svg = (Path(td) / "out" / "xrd_redraw.svg").read_text(encoding="utf-8")
        assert "<polyline" in svg and "(101)" in svg and "stroke-dasharray" in svg
    print("xrd_check self-test OK")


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
        print(json.dumps({"points": r["point_count"], "peaks": len(r["detected_peaks"]),
                          "issues": len(r["issues"])}, ensure_ascii=False))
    else:
        ap.error("input required (or --self-test)")
