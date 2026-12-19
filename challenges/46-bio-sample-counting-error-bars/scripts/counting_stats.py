#!/usr/bin/env python3
"""Biological replicate counting statistics + SVG bar chart. Stdlib only.

Input JSON:
{
  "measure": "cells per field", "unit": "cells",
  "purpose": "inferential",            // or "descriptive"
  "error_bar": "auto",                 // auto|sd|sem|ci95
  "groups": [{"name": "Control", "values": [12, 15, 11, 14]}]
}
Computes n, mean, sample SD, SEM, 95% CI (t), median, IQR, CV.
Individual points are always plotted; no value is removed as an outlier.
"""
import argparse, json, math, sys
from pathlib import Path
from xml.sax.saxutils import escape

RULES_VERSION = "counting-stats-rules-1.0"
# Two-sided t critical values, alpha=0.05, df 1..30; beyond -> 1.96.
T95 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
       2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
       2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042]


def t_crit(df):
    return T95[df - 1] if 1 <= df <= 30 else 1.96


def quantile(sorted_vals, q):
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    pos = q * (len(sorted_vals) - 1)
    lo, hi = math.floor(pos), math.ceil(pos)
    if lo == hi:
        return float(sorted_vals[int(pos)])
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def choose_error_bar(purpose, requested, min_n):
    if requested not in ("auto", "sd", "sem", "ci95"):
        raise ValueError(f"error_bar must be auto|sd|sem|ci95, got {requested!r}")
    if requested != "auto":
        note = {"sd": "user-specified SD: shows spread of replicates",
                "sem": "user-specified SEM: shows precision of mean only; SD/CI also reported",
                "ci95": "user-specified 95% CI of the mean"}[requested]
        return requested, note
    if purpose == "descriptive":
        return "sd", "descriptive purpose -> SD (spread of the replicates themselves)"
    if purpose == "inferential":
        return "ci95", "inferential purpose -> 95% CI of the mean (SEM alone understates uncertainty at small n)"
    raise ValueError(f"purpose must be descriptive|inferential, got {purpose!r}")


def analyse(data):
    groups = data.get("groups") or []
    if not groups:
        raise ValueError("groups is empty")
    purpose = data.get("purpose", "inferential")
    stats, warnings = [], []
    for g in groups:
        name = str(g.get("name") or "").strip()
        vals = g.get("values")
        if not name:
            raise ValueError("group name missing")
        if not isinstance(vals, list) or not vals:
            raise ValueError(f"group {name}: values must be a non-empty list")
        for v in vals:
            if not isinstance(v, (int, float)) or not math.isfinite(v):
                raise ValueError(f"group {name}: non-numeric value {v!r}")
        n = len(vals); mean = sum(vals) / n
        if n >= 2:
            var = sum((v - mean) ** 2 for v in vals) / (n - 1)
            sd = math.sqrt(var); sem = sd / math.sqrt(n)
            half = t_crit(n - 1) * sem
            ci = [mean - half, mean + half]
        else:
            sd = sem = None; ci = None
            warnings.append(f"group {name}: n=1, SD/SEM/CI undefined; plot the single point, no error bar")
        svals = sorted(vals)
        q1, med, q3 = quantile(svals, 0.25), quantile(svals, 0.5), quantile(svals, 0.75)
        iqr = q3 - q1
        flagged = [v for v in vals if iqr > 0 and (v < q1 - 1.5 * iqr or v > q3 + 1.5 * iqr)]
        gw = []
        if n < 3:
            gw.append(f"n={n} (<3): error bar is fragile; individual points are the primary evidence")
        if flagged:
            gw.append(f"IQR-flagged values {flagged} retained (flag only, never auto-removed)")
        if mean != 0 and sd is not None and abs(sd / mean) > 1:
            gw.append("CV > 100%: check skew; consider median/IQR or log scale and state the choice")
        if any(v < 0 for v in vals) and data.get("counts_only"):
            gw.append("negative value in a counts-only measure: check data entry")
        warnings += [f"group {name}: {x}" for x in gw]
        stats.append({"name": name, "n": n, "values": vals, "mean": round(mean, 6),
                      "sd": None if sd is None else round(sd, 6),
                      "sem": None if sem is None else round(sem, 6),
                      "ci95": None if ci is None else [round(ci[0], 6), round(ci[1], 6)],
                      "median": round(med, 6), "q1": round(q1, 6), "q3": round(q3, 6),
                      "min": min(vals), "max": max(vals),
                      "cv_pct": None if (sd is None or mean == 0) else round(sd / abs(mean) * 100, 4),
                      "iqr_flagged_values": flagged, "warnings": gw})
    kind, rationale = choose_error_bar(purpose, data.get("error_bar", "auto"),
                                       min(s["n"] for s in stats))
    for s in stats:
        if kind == "sd":
            s["error_bar_half_width"] = s["sd"]
        elif kind == "sem":
            s["error_bar_half_width"] = s["sem"]
        else:
            s["error_bar_half_width"] = (None if s["ci95"] is None
                                         else round((s["ci95"][1] - s["ci95"][0]) / 2, 6))
    return {"measure": data.get("measure"), "unit": data.get("unit"), "purpose": purpose,
            "error_bar_kind": kind, "error_bar_rationale": rationale,
            "groups": stats, "warnings": warnings, "rules_version": RULES_VERSION}


def make_svg(result):
    groups = result["groups"]
    tops = []
    for s in groups:
        tops.append(max(s["values"]))
        if s["error_bar_half_width"] is not None:
            tops.append(s["mean"] + s["error_bar_half_width"])
    ymax = max(tops) * 1.15 if tops and max(tops) > 0 else 1.0
    ymin = min(0.0, min(min(s["values"]) for s in groups) * 1.15)
    W, H, x0, y0, pw, ph = 720, 460, 90, 50, 560, 320
    def Y(v): return y0 + ph - (v - ymin) / (ymax - ymin) * ph
    unit = f' ({result["unit"]})' if result["unit"] else ""
    kind_label = {"sd": "mean ± SD", "sem": "mean ± SEM", "ci95": "mean ± 95% CI"}[result["error_bar_kind"]]
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
             'font-family="sans-serif">',
             f'<text x="{W/2}" y="28" text-anchor="middle" font-size="15">'
             f'{escape(str(result["measure"] or "counts"))} — {kind_label}, points = replicates</text>',
             f'<rect x="{x0}" y="{y0}" width="{pw}" height="{ph}" fill="white" stroke="black"/>',
             f'<text x="28" y="{y0+ph/2}" text-anchor="middle" font-size="12" '
             f'transform="rotate(-90 28 {y0+ph/2})">{escape(str(result["measure"] or "value"))}{escape(unit)}</text>']
    for i in range(5):
        v = ymin + (ymax - ymin) * i / 4
        parts.append(f'<text x="{x0-6}" y="{Y(v)+4:.1f}" text-anchor="end" font-size="11">{v:.4g}</text>')
        parts.append(f'<line x1="{x0}" y1="{Y(v):.1f}" x2="{x0+pw}" y2="{Y(v):.1f}" stroke="#dddddd"/>')
    slot = pw / len(groups); bw = min(slot * 0.5, 110)
    colors = ["#7fb3d5", "#f0b27a", "#82c99b", "#c39bd3", "#f1948a", "#85c1c9"]
    for i, s in enumerate(groups):
        cx = x0 + slot * (i + 0.5)
        top, base = Y(max(s["mean"], 0) if ymin < 0 else s["mean"]), Y(0 if ymin < 0 else ymin)
        parts.append(f'<rect x="{cx-bw/2:.1f}" y="{min(top,base):.1f}" width="{bw:.1f}" '
                     f'height="{abs(base-top):.1f}" fill="{colors[i%len(colors)]}" stroke="black">'
                     f'<title>{escape(s["name"])} mean {s["mean"]:.4g}, n={s["n"]}</title></rect>')
        if s["error_bar_half_width"] is not None:
            hi, lo = Y(s["mean"] + s["error_bar_half_width"]), Y(s["mean"] - s["error_bar_half_width"])
            parts.append(f'<line x1="{cx:.1f}" y1="{hi:.1f}" x2="{cx:.1f}" y2="{lo:.1f}" stroke="black" stroke-width="2"/>')
            parts.append(f'<line x1="{cx-14:.1f}" y1="{hi:.1f}" x2="{cx+14:.1f}" y2="{hi:.1f}" stroke="black" stroke-width="2"/>')
            parts.append(f'<line x1="{cx-14:.1f}" y1="{lo:.1f}" x2="{cx+14:.1f}" y2="{lo:.1f}" stroke="black" stroke-width="2"/>')
        # deterministic jitter by index (no RNG): spread points across bar width
        n = s["n"]
        for j, v in enumerate(s["values"]):
            off = 0 if n == 1 else (j / (n - 1) - 0.5) * bw * 0.7
            parts.append(f'<circle cx="{cx+off:.1f}" cy="{Y(v):.1f}" r="4.5" fill="white" stroke="black">'
                         f'<title>{escape(s["name"])} replicate {j+1}: {v}</title></circle>')
        parts.append(f'<text x="{cx:.1f}" y="{y0+ph+22}" text-anchor="middle" font-size="13">{escape(s["name"])}</text>')
        parts.append(f'<text x="{cx:.1f}" y="{y0+ph+42}" text-anchor="middle" font-size="12">n = {s["n"]}</text>')
    parts.append(f'<text x="{x0}" y="{H-12}" font-size="11">Error bars: {kind_label}. '
                 f'{escape(result["error_bar_rationale"])}</text>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def run(data, out_dir):
    result = analyse(data)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    (out / "stats.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "counts.svg").write_text(make_svg(result), encoding="utf-8")
    return result


def self_test():
    data = {"measure": "cells per field", "unit": "cells", "purpose": "inferential",
            "groups": [{"name": "Control", "values": [10, 12, 14]},
                       {"name": "Treated", "values": [20, 22, 24, 26]}]}
    r = analyse(data)
    c = r["groups"][0]
    assert c["mean"] == 12.0 and abs(c["sd"] - 2.0) < 1e-9
    assert abs(c["sem"] - 2 / math.sqrt(3)) < 1e-6
    half = 4.303 * 2 / math.sqrt(3)
    assert abs(c["ci95"][0] - (12 - half)) < 1e-4 and abs(c["ci95"][1] - (12 + half)) < 1e-4
    assert r["error_bar_kind"] == "ci95"
    r2 = analyse({**data, "purpose": "descriptive"})
    assert r2["error_bar_kind"] == "sd"
    svg = make_svg(r)
    assert "n = 3" in svg and "95% CI" in svg and svg.startswith("<svg")
    single = analyse({"groups": [{"name": "Solo", "values": [7]}]})
    assert single["groups"][0]["sd"] is None and single["warnings"]
    print("OK counting_stats self-test: mean/SD/SEM/t-CI, error-bar rule, SVG with points and n")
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
    print(json.dumps({"error_bar_kind": r["error_bar_kind"],
                      "groups": [{"name": g["name"], "n": g["n"], "mean": g["mean"]} for g in r["groups"]],
                      "warnings": r["warnings"], "out_dir": a.out_dir}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
