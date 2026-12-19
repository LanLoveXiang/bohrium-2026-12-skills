#!/usr/bin/env python3
"""Battery cycling analysis + editable SVG. Stdlib only, no network.

Input JSON:
{
  "cell_id": "cell-A", "capacity_unit": "mAh/g",
  "ce_convention": "discharge_over_charge",
  "reference_cycle": 2,
  "voltage_range_v": [2.5, 4.3],
  "cycles": [
    {"cycle": 1, "charge_capacity": 165.0, "discharge_capacity": 148.5,
     "charge_curve": [[0,3.0],[80,3.7],[165,4.3]],
     "discharge_curve": [[0,4.2],[70,3.8],[148.5,2.6]]}
  ]
}
Outputs metrics.json, metrics.csv, cycling.svg in --out-dir.
CE and retention are recomputed from raw capacities; anomalies are flagged,
never deleted or smoothed.
"""
import argparse, csv, json, math, sys
from pathlib import Path
from xml.sax.saxutils import escape

RULES_VERSION = "battery-rules-1.0"


def analyse(data):
    cycles = data.get("cycles") or []
    if not cycles:
        raise ValueError("cycles is empty: no cycling data to plot")
    conv = data.get("ce_convention", "discharge_over_charge")
    if conv not in ("discharge_over_charge", "charge_over_discharge"):
        raise ValueError(f"unknown ce_convention: {conv}")
    rows, seen = [], set()
    for c in cycles:
        n = c.get("cycle")
        if not isinstance(n, int) or n <= 0:
            raise ValueError(f"cycle must be a positive int, got {n!r}")
        if n in seen:
            raise ValueError(f"duplicate cycle number {n}")
        seen.add(n)
        ch, dis = c.get("charge_capacity"), c.get("discharge_capacity")
        for name, v in (("charge_capacity", ch), ("discharge_capacity", dis)):
            if v is not None and (not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0):
                raise ValueError(f"cycle {n}: {name} must be a finite number >= 0, got {v!r}")
        ce = None
        if ch and dis is not None:
            ce = (dis / ch * 100.0) if conv == "discharge_over_charge" else (ch / dis * 100.0 if dis else None)
        rows.append({"cycle": n, "charge_capacity": ch, "discharge_capacity": dis,
                     "coulombic_efficiency_pct": None if ce is None else round(ce, 4),
                     "flags": []})
    rows.sort(key=lambda r: r["cycle"])
    ref_n = data.get("reference_cycle", rows[0]["cycle"])
    ref = next((r for r in rows if r["cycle"] == ref_n), None)
    if ref is None or not ref["discharge_capacity"]:
        raise ValueError(f"reference_cycle {ref_n} missing or has no discharge capacity")
    vr = data.get("voltage_range_v")
    prev = None
    for r, c in zip(rows, sorted(cycles, key=lambda x: x["cycle"])):
        r["retention_pct"] = (None if r["discharge_capacity"] is None
                              else round(r["discharge_capacity"] / ref["discharge_capacity"] * 100.0, 4))
        ce = r["coulombic_efficiency_pct"]
        if ce is not None and ce > 100.5:
            r["flags"].append(f"CE {ce:.2f}% > 100.5%: check convention, rest step, or capacity pairing")
        if ce is not None and ce < 80.0:
            r["flags"].append(f"CE {ce:.2f}% < 80%: possible side reaction, short, or truncated step")
        if r["retention_pct"] is not None and r["retention_pct"] > 102.0:
            r["flags"].append(f"retention {r['retention_pct']:.2f}% > 102% vs cycle {ref_n}: activation or reference choice")
        if prev is not None and prev["discharge_capacity"] and r["discharge_capacity"]:
            jump = (r["discharge_capacity"] - prev["discharge_capacity"]) / prev["discharge_capacity"] * 100.0
            if abs(jump) > 10.0:
                r["flags"].append(f"discharge capacity jump {jump:+.2f}% vs previous cycle (>10%)")
        if r["charge_capacity"] is None or r["discharge_capacity"] is None:
            r["flags"].append("missing charge or discharge capacity: CE/retention not computable")
        if vr:
            for key in ("charge_curve", "discharge_curve"):
                for cap, volt in c.get(key) or []:
                    if volt < vr[0] - 1e-9 or volt > vr[1] + 1e-9:
                        r["flags"].append(f"{key} voltage {volt} V outside declared range {vr}")
                        break
        prev = r
    gaps = [n for n in range(rows[0]["cycle"], rows[-1]["cycle"] + 1) if n not in seen]
    return {"cell_id": data.get("cell_id"), "capacity_unit": data.get("capacity_unit", "mAh/g"),
            "ce_convention": conv, "reference_cycle": ref_n,
            "reference_discharge_capacity": ref["discharge_capacity"],
            "missing_cycle_numbers": gaps, "rows": rows, "rules_version": RULES_VERSION}


def _scale(v, lo, hi, a, b):
    return a if hi == lo else a + (v - lo) / (hi - lo) * (b - a)


def _panel(x0, y0, w, h, xs, ys, xlabel, ylabel, title):
    xlo, xhi = min(xs), max(xs); ylo, yhi = min(ys), max(ys)
    if xlo == xhi: xhi = xlo + 1
    if ylo == yhi: yhi = ylo + 1
    pad_y = (yhi - ylo) * 0.08; ylo -= pad_y; yhi += pad_y
    s = [f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" fill="white" stroke="black"/>',
         f'<text x="{x0+w/2:.1f}" y="{y0-8}" text-anchor="middle" font-size="13">{escape(title)}</text>',
         f'<text x="{x0+w/2:.1f}" y="{y0+h+32}" text-anchor="middle" font-size="12">{escape(xlabel)}</text>',
         f'<text x="{x0-42}" y="{y0+h/2:.1f}" text-anchor="middle" font-size="12" '
         f'transform="rotate(-90 {x0-42} {y0+h/2:.1f})">{escape(ylabel)}</text>']
    for i in range(5):
        xv = xlo + (xhi - xlo) * i / 4; px = _scale(xv, xlo, xhi, x0, x0 + w)
        yv = ylo + (yhi - ylo) * i / 4; py = _scale(yv, ylo, yhi, y0 + h, y0)
        s.append(f'<text x="{px:.1f}" y="{y0+h+16}" text-anchor="middle" font-size="10">{xv:.4g}</text>')
        s.append(f'<text x="{x0-4}" y="{py+3:.1f}" text-anchor="end" font-size="10">{yv:.4g}</text>')
        s.append(f'<line x1="{px:.1f}" y1="{y0}" x2="{px:.1f}" y2="{y0+h}" stroke="#dddddd"/>')
        s.append(f'<line x1="{x0}" y1="{py:.1f}" x2="{x0+w}" y2="{py:.1f}" stroke="#dddddd"/>')
    return s, (xlo, xhi, ylo, yhi)


def make_svg(data, result):
    unit = result["capacity_unit"]
    curves = []
    for c in sorted(data["cycles"], key=lambda x: x["cycle"]):
        for key, dash in (("charge_curve", ""), ("discharge_curve", ' stroke-dasharray="5,3"')):
            pts = c.get(key) or []
            if len(pts) >= 2:
                curves.append((c["cycle"], key, pts, dash))
    rows = [r for r in result["rows"] if r["retention_pct"] is not None]
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="920" height="420" viewBox="0 0 920 420" '
             'font-family="sans-serif">',
             f'<text x="460" y="24" text-anchor="middle" font-size="15">'
             f'{escape(str(result["cell_id"] or "battery cycling"))} '
             f'(retention vs cycle {result["reference_cycle"]}, CE = {escape(result["ce_convention"])})</text>']
    # Left: capacity-voltage
    if curves:
        xs = [p[0] for _, _, pts, _ in curves for p in pts]
        ys = [p[1] for _, _, pts, _ in curves for p in pts]
        s, (xlo, xhi, ylo, yhi) = _panel(80, 60, 340, 290, xs, ys,
                                         f"Capacity ({unit})", "Voltage (V)", "Charge / discharge curves")
        parts += s
        colors = ["#1b6ac9", "#c0392b", "#229954", "#7d3c98", "#b7950b", "#117a65"]
        cyc_list = sorted({c for c, _, _, _ in curves})
        for cyc, key, pts, dash in curves:
            col = colors[cyc_list.index(cyc) % len(colors)]
            pl = " ".join(f"{_scale(p[0],xlo,xhi,80,420):.1f},{_scale(p[1],ylo,yhi,350,60):.1f}" for p in pts)
            parts.append(f'<polyline points="{pl}" fill="none" stroke="{col}" stroke-width="1.8"{dash}>'
                         f'<title>cycle {cyc} {key}</title></polyline>')
        for i, cyc in enumerate(cyc_list):
            parts.append(f'<text x="88" y="{78+i*16}" font-size="11" fill="{colors[i%len(colors)]}">'
                         f'cycle {cyc} (solid charge, dashed discharge)</text>')
    else:
        parts.append('<text x="250" y="200" text-anchor="middle" font-size="12">'
                     'No capacity-voltage curve points supplied</text>')
    # Right: retention + CE vs cycle
    xs = [r["cycle"] for r in rows]
    ys = [r["retention_pct"] for r in rows] + [r["coulombic_efficiency_pct"] for r in rows
                                               if r["coulombic_efficiency_pct"] is not None]
    s, (xlo, xhi, ylo, yhi) = _panel(540, 60, 320, 290, xs, ys,
                                     "Cycle number", "Percent (%)", "Retention and coulombic efficiency")
    parts += s
    for key, col, label in (("retention_pct", "#1b6ac9", "retention"), ("coulombic_efficiency_pct", "#c0392b", "CE")):
        pts = [(r["cycle"], r[key]) for r in rows if r[key] is not None]
        pl = " ".join(f"{_scale(p[0],xlo,xhi,540,860):.1f},{_scale(p[1],ylo,yhi,350,60):.1f}" for p in pts)
        parts.append(f'<polyline points="{pl}" fill="none" stroke="{col}" stroke-width="1.8">'
                     f'<title>{label}</title></polyline>')
        for r in rows:
            if r[key] is None:
                continue
            cx, cy = _scale(r["cycle"], xlo, xhi, 540, 860), _scale(r[key], ylo, yhi, 350, 60)
            mark = ' stroke="black" stroke-width="2"' if r["flags"] else ""
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4" fill="{col}"{mark}>'
                         f'<title>cycle {r["cycle"]} {label} {r[key]:.2f}%'
                         f'{"; " + "; ".join(r["flags"]) if r["flags"] else ""}</title></circle>')
    parts.append('<text x="548" y="78" font-size="11" fill="#1b6ac9">retention</text>')
    parts.append('<text x="548" y="94" font-size="11" fill="#c0392b">coulombic efficiency</text>')
    parts.append('<text x="548" y="110" font-size="11">black outline = flagged cycle (see metrics.json)</text>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def run(data, out_dir):
    result = analyse(data)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    with (out / "metrics.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["cycle", "charge_capacity", "discharge_capacity", "coulombic_efficiency_pct",
                    "retention_pct", "flags"])
        for r in result["rows"]:
            w.writerow([r["cycle"], r["charge_capacity"], r["discharge_capacity"],
                        r["coulombic_efficiency_pct"], r["retention_pct"], "; ".join(r["flags"])])
    (out / "cycling.svg").write_text(make_svg(data, result), encoding="utf-8")
    return result


def self_test():
    data = {"cell_id": "self-test-cell", "capacity_unit": "mAh/g", "reference_cycle": 2,
            "voltage_range_v": [2.5, 4.3],
            "cycles": [
                {"cycle": 1, "charge_capacity": 200.0, "discharge_capacity": 180.0,
                 "charge_curve": [[0, 3.0], [200, 4.3]], "discharge_curve": [[0, 4.2], [180, 2.6]]},
                {"cycle": 2, "charge_capacity": 185.0, "discharge_capacity": 180.0,
                 "charge_curve": [[0, 3.0], [185, 4.3]], "discharge_curve": [[0, 4.2], [180, 2.6]]},
                {"cycle": 3, "charge_capacity": 170.0, "discharge_capacity": 175.0}]}
    r = analyse(data)
    assert abs(r["rows"][0]["coulombic_efficiency_pct"] - 90.0) < 1e-9
    assert abs(r["rows"][1]["retention_pct"] - 100.0) < 1e-9
    assert abs(r["rows"][2]["retention_pct"] - 175.0 / 180.0 * 100) < 1e-3
    assert any("100.5" in f for f in r["rows"][2]["flags"]), r["rows"][2]
    svg = make_svg(data, r)
    assert svg.startswith("<svg") and "retention" in svg and "cycle 1" in svg
    try:
        analyse({"cycles": [{"cycle": 1, "charge_capacity": 1, "discharge_capacity": 1},
                            {"cycle": 1, "charge_capacity": 1, "discharge_capacity": 1}]})
        raise AssertionError("duplicate cycle not rejected")
    except ValueError:
        pass
    print("OK battery_plot self-test: CE/retention recomputed, anomaly flagged, SVG generated")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input"); ap.add_argument("--out-dir", default="output")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if not a.input:
        ap.error("--input is required unless --self-test")
    data = json.loads(Path(a.input).read_text(encoding="utf-8"))
    r = run(data, a.out_dir)
    flagged = [x["cycle"] for x in r["rows"] if x["flags"]]
    print(json.dumps({"cell_id": r["cell_id"], "cycles": len(r["rows"]),
                      "flagged_cycles": flagged, "missing_cycle_numbers": r["missing_cycle_numbers"],
                      "out_dir": a.out_dir}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
