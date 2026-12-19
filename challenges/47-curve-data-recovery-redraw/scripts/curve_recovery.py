#!/usr/bin/env python3
"""Recover data values from digitised curve pixel coordinates. Stdlib only.

Two-point axis calibration per axis (linear or log10). Input JSON:
{
  "x_axis": {"label": "Time (h)", "scale": "linear",
             "p1_px": 100, "p1_value": 0, "p2_px": 500, "p2_value": 10},
  "y_axis": {"label": "Signal", "scale": "log10",
             "p1_px": 400, "p1_value": 1, "p2_px": 100, "p2_value": 1000},
  "pixel_uncertainty": 1.5,
  "points_px": [[100, 400], [300, 250], [500, 100]]
}
Outputs recovered.csv (value + propagated reading error per point),
recovery.json (calibration, flags), redraw.svg.
Recovered values are estimates from an image, never original raw data.
"""
import argparse, csv, json, math, sys
from pathlib import Path
from xml.sax.saxutils import escape

RULES_VERSION = "curve-recovery-rules-1.0"


class Axis:
    def __init__(self, spec, name):
        self.name = name
        self.label = spec.get("label", name)
        self.scale = spec.get("scale", "linear")
        if self.scale not in ("linear", "log10"):
            raise ValueError(f"{name}: scale must be linear|log10")
        self.p1, self.v1 = float(spec["p1_px"]), float(spec["p1_value"])
        self.p2, self.v2 = float(spec["p2_px"]), float(spec["p2_value"])
        if self.p1 == self.p2:
            raise ValueError(f"{name}: calibration pixels coincide; two distinct points required")
        if self.scale == "log10" and (self.v1 <= 0 or self.v2 <= 0):
            raise ValueError(f"{name}: log10 axis calibration values must be > 0")
        t1 = math.log10(self.v1) if self.scale == "log10" else self.v1
        t2 = math.log10(self.v2) if self.scale == "log10" else self.v2
        if t1 == t2:
            raise ValueError(f"{name}: calibration values coincide")
        self.slope = (t2 - t1) / (self.p2 - self.p1)  # transformed units per px
        self.t1 = t1

    def convert(self, px, sigma_px):
        t = self.t1 + self.slope * (px - self.p1)
        sigma_t = abs(self.slope) * sigma_px
        if self.scale == "linear":
            return t, sigma_t
        value = 10 ** t
        # first-order propagation: dv/v = ln(10) * dt
        return value, value * math.log(10) * sigma_t

    def in_range(self, px):
        lo, hi = min(self.p1, self.p2), max(self.p1, self.p2)
        return lo <= px <= hi


def recover(data):
    xa, ya = Axis(data["x_axis"], "x_axis"), Axis(data["y_axis"], "y_axis")
    sigma = float(data.get("pixel_uncertainty", 1.5))
    if sigma <= 0:
        raise ValueError("pixel_uncertainty must be > 0 (state line width / picking error)")
    pts = data.get("points_px") or []
    if len(pts) < 2:
        raise ValueError("points_px needs at least 2 digitised points")
    rows, warnings = [], []
    for i, p in enumerate(pts):
        if not (isinstance(p, (list, tuple)) and len(p) == 2):
            raise ValueError(f"point {i}: expected [x_px, y_px]")
        px, py = float(p[0]), float(p[1])
        x, xerr = xa.convert(px, sigma)
        y, yerr = ya.convert(py, sigma)
        flags = []
        if not xa.in_range(px):
            flags.append("x extrapolated beyond calibration points")
        if not ya.in_range(py):
            flags.append("y extrapolated beyond calibration points")
        rows.append({"index": i, "x_px": px, "y_px": py, "x": x, "x_err": xerr,
                     "y": y, "y_err": yerr, "flags": flags})
    xs = [r["x"] for r in rows]
    if xs != sorted(xs) and xs != sorted(xs, reverse=True):
        warnings.append("recovered x is not monotonic: check point order / picking along the curve")
    dup = len(xs) - len(set(round(v, 12) for v in xs))
    if dup:
        warnings.append(f"{dup} duplicate x value(s): vertical segments or repeated picks")
    rel_y = [r["y_err"] / abs(r["y"]) * 100 for r in rows if r["y"]]
    return {"x_label": xa.label, "y_label": ya.label, "x_scale": xa.scale, "y_scale": ya.scale,
            "pixel_uncertainty": sigma,
            "calibration": {"x": {"p1_px": xa.p1, "p1_value": xa.v1, "p2_px": xa.p2, "p2_value": xa.v2},
                            "y": {"p1_px": ya.p1, "p1_value": ya.v1, "p2_px": ya.p2, "p2_value": ya.v2}},
            "rows": rows, "warnings": warnings,
            "median_y_relative_error_pct": round(sorted(rel_y)[len(rel_y) // 2], 4) if rel_y else None,
            "note": "Recovered estimates digitised from a figure image; not original raw data. "
                    "Errors cover pixel reading only, not axis-print distortion or curve overlap.",
            "rules_version": RULES_VERSION}


def make_svg(result):
    rows = result["rows"]
    W, H, x0, y0, pw, ph = 760, 500, 100, 60, 560, 340
    def tx(v): return math.log10(v) if result["x_scale"] == "log10" and v > 0 else v
    def ty(v): return math.log10(v) if result["y_scale"] == "log10" and v > 0 else v
    xs = [tx(r["x"]) for r in rows]; ys = [ty(r["y"]) for r in rows]
    xlo, xhi, ylo, yhi = min(xs), max(xs), min(ys), max(ys)
    if xlo == xhi: xhi = xlo + 1
    if ylo == yhi: yhi = ylo + 1
    def X(v): return x0 + (tx(v) - xlo) / (xhi - xlo) * pw
    def Y(v): return y0 + ph - (ty(v) - ylo) / (yhi - ylo) * ph
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
             'font-family="sans-serif">',
             f'<text x="{W/2}" y="30" text-anchor="middle" font-size="15">Redrawn from recovered points '
             f'(estimates, ±{result["pixel_uncertainty"]:g} px reading error)</text>',
             f'<rect x="{x0}" y="{y0}" width="{pw}" height="{ph}" fill="white" stroke="black"/>',
             f'<text x="{x0+pw/2}" y="{y0+ph+40}" text-anchor="middle" font-size="13">{escape(result["x_label"])}</text>',
             f'<text x="34" y="{y0+ph/2}" text-anchor="middle" font-size="13" '
             f'transform="rotate(-90 34 {y0+ph/2})">{escape(result["y_label"])}</text>']
    for i in range(5):
        xv = xlo + (xhi - xlo) * i / 4; yv = ylo + (yhi - ylo) * i / 4
        xlab = 10 ** xv if result["x_scale"] == "log10" else xv
        ylab = 10 ** yv if result["y_scale"] == "log10" else yv
        parts.append(f'<text x="{x0+pw*i/4:.1f}" y="{y0+ph+20}" text-anchor="middle" font-size="11">{xlab:.4g}</text>')
        parts.append(f'<text x="{x0-6}" y="{y0+ph-ph*i/4+4:.1f}" text-anchor="end" font-size="11">{ylab:.4g}</text>')
    pl = " ".join(f"{X(r['x']):.1f},{Y(r['y']):.1f}" for r in rows)
    parts.append(f'<polyline points="{pl}" fill="none" stroke="#1b6ac9" stroke-width="2"/>')
    for r in rows:
        cx, cy = X(r["x"]), Y(r["y"])
        ytop, ybot = Y(r["y"] + r["y_err"]), Y(max(r["y"] - r["y_err"], 1e-12))
        parts.append(f'<line x1="{cx:.1f}" y1="{ytop:.1f}" x2="{cx:.1f}" y2="{ybot:.1f}" stroke="#c0392b"/>')
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4" fill="white" stroke="#1b6ac9" stroke-width="2">'
                     f'<title>x={r["x"]:.6g}±{r["x_err"]:.3g}, y={r["y"]:.6g}±{r["y_err"]:.3g}'
                     f'{"; " + "; ".join(r["flags"]) if r["flags"] else ""}</title></circle>')
    parts.append(f'<text x="{x0}" y="{H-16}" font-size="11">Red ticks: propagated y reading error. '
                 'Recovered estimates, not original raw data.</text>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def run(data, out_dir):
    result = recover(data)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    with (out / "recovered.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["index", "x_px", "y_px", "x", "x_err", "y", "y_err", "flags"])
        for r in result["rows"]:
            w.writerow([r["index"], r["x_px"], r["y_px"], f'{r["x"]:.8g}', f'{r["x_err"]:.4g}',
                        f'{r["y"]:.8g}', f'{r["y_err"]:.4g}', "; ".join(r["flags"])])
    meta = {k: v for k, v in result.items() if k != "rows"}
    meta["n_points"] = len(result["rows"])
    (out / "recovery.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "redraw.svg").write_text(make_svg(result), encoding="utf-8")
    return result


def self_test():
    data = {"x_axis": {"label": "Time (h)", "scale": "linear", "p1_px": 100, "p1_value": 0,
                       "p2_px": 500, "p2_value": 10},
            "y_axis": {"label": "Signal", "scale": "log10", "p1_px": 400, "p1_value": 1,
                       "p2_px": 100, "p2_value": 1000},
            "pixel_uncertainty": 2.0,
            "points_px": [[100, 400], [300, 250], [500, 100], [540, 80]]}
    r = recover(data)
    rows = r["rows"]
    assert abs(rows[0]["x"]) < 1e-12 and abs(rows[0]["y"] - 1) < 1e-9
    assert abs(rows[1]["x"] - 5.0) < 1e-9
    assert abs(rows[1]["y"] - 10 ** 1.5) < 1e-6  # halfway in log space
    assert abs(rows[0]["x_err"] - 0.05) < 1e-12   # 10 units / 400 px * 2 px
    expected_rel = math.log(10) * (3 / 300) * 2   # 3 decades / 300 px * 2 px
    assert abs(rows[1]["y_err"] / rows[1]["y"] - expected_rel) < 1e-9
    assert rows[3]["flags"], "extrapolation not flagged"
    svg = make_svg(r)
    assert "not original raw data" in svg and svg.startswith("<svg")
    try:
        recover({**data, "x_axis": {**data["x_axis"], "p2_px": 100}})
        raise AssertionError("coincident calibration not rejected")
    except ValueError:
        pass
    print("OK curve_recovery self-test: linear+log calibration, error propagation, extrapolation flag, SVG")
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
    print(json.dumps({"n_points": len(r["rows"]), "warnings": r["warnings"],
                      "median_y_relative_error_pct": r["median_y_relative_error_pct"],
                      "out_dir": a.out_dir}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
