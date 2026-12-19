#!/usr/bin/env python3
"""Fluorescence panel layout + scale-bar calculator. Stdlib only.

Input JSON:
{
  "columns": 3, "gap_px": 12, "panel_display_width_px": 300,
  "panels": [
    {"id": "A", "channel": "DAPI", "color": "blue", "width_px": 1024,
     "height_px": 1024, "pixel_size_um": 0.108, "scale_bar_um": 20}
  ]
}
pixel_size_um is the calibrated specimen-plane size of one image pixel.
If scale_bar_um is null/absent a 1-2-5 nice length near 20% of panel width
is chosen. Output: scale_bars.json + layout.svg. The SVG contains labelled
panel frames only -- it never fabricates microscopy image content.
"""
import argparse, json, math, sys
from pathlib import Path
from xml.sax.saxutils import escape

RULES_VERSION = "scale-bar-rules-1.0"
NICE = [1, 2, 5]


def nice_length(target_um):
    """Largest 1-2-5 length <= target (target>0), e.g. 37 -> 20, 120 -> 100."""
    if target_um <= 0:
        raise ValueError("target length must be positive")
    exp = math.floor(math.log10(target_um))
    cands = [m * 10 ** e for e in (exp - 1, exp, exp + 1) for m in NICE]
    return max(c for c in cands if c <= target_um)


def analyse(data):
    panels = data.get("panels") or []
    if not panels:
        raise ValueError("panels is empty")
    cols = int(data.get("columns", 3))
    if cols < 1:
        raise ValueError("columns must be >= 1")
    display_w = float(data.get("panel_display_width_px", 300))
    out, warnings = [], []
    seen_ids, seen_channels = set(), {}
    pixel_sizes = set()
    for p in panels:
        pid = str(p.get("id") or "")
        if not pid or pid in seen_ids:
            raise ValueError(f"panel id missing or duplicated: {pid!r}")
        seen_ids.add(pid)
        w, h, ps = p.get("width_px"), p.get("height_px"), p.get("pixel_size_um")
        if not (isinstance(w, (int, float)) and w > 0 and isinstance(h, (int, float)) and h > 0):
            raise ValueError(f"panel {pid}: width_px/height_px must be positive")
        if not (isinstance(ps, (int, float)) and ps > 0):
            raise ValueError(f"panel {pid}: pixel_size_um missing/invalid -- cannot place a scale bar "
                             "without calibration; do not guess from magnification alone")
        pixel_sizes.add(round(float(ps), 9))
        field_w_um = w * ps
        requested = p.get("scale_bar_um")
        bar_um = float(requested) if requested else float(nice_length(0.20 * field_w_um))
        bar_px_exact = bar_um / ps
        bar_px_rounded = round(bar_px_exact)
        if bar_px_rounded < 1:
            raise ValueError(f"panel {pid}: scale bar {bar_um} um is below one pixel")
        represented_um = bar_px_rounded * ps
        rounding_err_pct = (represented_um - bar_um) / bar_um * 100.0
        frac = bar_px_exact / w
        pw = []
        if frac < 0.08:
            pw.append(f"scale bar is {frac*100:.1f}% of panel width (<8%): hard to read, consider longer bar")
        if frac > 0.40:
            pw.append(f"scale bar is {frac*100:.1f}% of panel width (>40%): dominates panel")
        if abs(rounding_err_pct) > 2.0:
            pw.append(f"pixel rounding changes bar to {represented_um:.4g} um ({rounding_err_pct:+.2f}%)")
        channel = (p.get("channel") or "").strip()
        if not channel:
            pw.append("channel label missing")
        elif channel.lower() in seen_channels:
            pw.append(f"channel '{channel}' also used by panel {seen_channels[channel.lower()]}: "
                      "confirm replicate vs mislabel")
        else:
            seen_channels[channel.lower()] = pid
        if not p.get("color"):
            pw.append("display colour not declared: check colour-blind safety and merge consistency")
        if p.get("cropped") and not p.get("crop_note"):
            pw.append("panel marked cropped without crop_note: record crop region and whether "
                      "pixel size is unchanged")
        warnings += [f"panel {pid}: {x}" for x in pw]
        out.append({"id": pid, "channel": channel or None, "color": p.get("color"),
                    "width_px": w, "height_px": h, "pixel_size_um": ps,
                    "field_width_um": round(field_w_um, 6),
                    "field_height_um": round(h * ps, 6),
                    "scale_bar_um_label": bar_um,
                    "scale_bar_px_exact": round(bar_px_exact, 4),
                    "scale_bar_px_rounded": bar_px_rounded,
                    "represented_um_after_rounding": round(represented_um, 6),
                    "rounding_error_pct": round(rounding_err_pct, 4),
                    "bar_fraction_of_panel_width": round(frac, 4),
                    "display_bar_px": round(bar_px_exact / w * display_w, 2),
                    "auto_chosen": not bool(requested), "warnings": pw})
    if len(pixel_sizes) > 1:
        warnings.append(f"panels have {len(pixel_sizes)} different pixel sizes {sorted(pixel_sizes)}: "
                        "each panel needs its own scale bar; one shared bar would be wrong")
    rows = math.ceil(len(out) / cols)
    return {"columns": cols, "rows": rows, "panel_display_width_px": display_w,
            "gap_px": data.get("gap_px", 12), "panels": out, "warnings": warnings,
            "rules_version": RULES_VERSION}


def make_svg(data, result):
    cols, gap, dw = result["columns"], result["gap_px"], result["panel_display_width_px"]
    heights = [dw * p["height_px"] / p["width_px"] for p in result["panels"]]
    row_h = [max(heights[r * cols:(r + 1) * cols]) for r in range(result["rows"])]
    total_w = cols * dw + (cols + 1) * gap
    total_h = sum(row_h) + (result["rows"] + 1) * gap + 28
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w:.0f}" height="{total_h:.0f}" '
             f'viewBox="0 0 {total_w:.0f} {total_h:.0f}" font-family="sans-serif">',
             '<rect width="100%" height="100%" fill="white"/>',
             f'<text x="{total_w/2:.0f}" y="20" text-anchor="middle" font-size="13">'
             'Panel layout frame (place original micrographs; frames are not image data)</text>']
    y = gap + 28
    for r in range(result["rows"]):
        for c in range(cols):
            i = r * cols + c
            if i >= len(result["panels"]):
                break
            p = result["panels"][i]
            x = gap + c * (dw + gap); ph = heights[i]
            parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{dw:.1f}" height="{ph:.1f}" '
                         'fill="#111111" stroke="black"/>')
            parts.append(f'<text x="{x+8:.1f}" y="{y+20:.1f}" font-size="15" fill="white">'
                         f'{escape(p["id"])}</text>')
            label = p["channel"] or "channel?"
            parts.append(f'<text x="{x+dw/2:.1f}" y="{y+22:.1f}" text-anchor="middle" '
                         f'font-size="14" fill="white">{escape(label)}</text>')
            bar = p["display_bar_px"]; bx = x + dw - bar - 14; by = y + ph - 18
            parts.append(f'<line x1="{bx:.1f}" y1="{by:.1f}" x2="{bx+bar:.1f}" y2="{by:.1f}" '
                         'stroke="white" stroke-width="4"/>')
            bar_label = f'{p["scale_bar_um_label"]:g} µm'
            parts.append(f'<text x="{bx+bar/2:.1f}" y="{by-7:.1f}" text-anchor="middle" '
                         f'font-size="12" fill="white">{escape(bar_label)}</text>')
        y += row_h[r] + gap
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def run(data, out_dir):
    result = analyse(data)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    (out / "scale_bars.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "layout.svg").write_text(make_svg(data, result), encoding="utf-8")
    return result


def self_test():
    assert nice_length(37) == 20 and nice_length(120) == 100 and nice_length(9.9) == 5
    data = {"columns": 2, "panels": [
        {"id": "A", "channel": "DAPI", "color": "blue", "width_px": 1024, "height_px": 1024,
         "pixel_size_um": 0.1, "scale_bar_um": 20},
        {"id": "B", "channel": "GFP", "color": "green", "width_px": 1024, "height_px": 512,
         "pixel_size_um": 0.2}]}
    r = analyse(data)
    a, b = r["panels"]
    assert a["scale_bar_px_exact"] == 200.0 and a["rounding_error_pct"] == 0.0
    # B: field 204.8 um, 20% = 40.96 -> nice 20 um -> 100 px
    assert b["scale_bar_um_label"] == 20.0 and b["scale_bar_px_exact"] == 100.0 and b["auto_chosen"]
    assert any("different pixel sizes" in w for w in r["warnings"])
    svg = make_svg(data, r)
    assert "20 µm" in svg and "DAPI" in svg and "not image data" in svg
    try:
        analyse({"panels": [{"id": "X", "width_px": 100, "height_px": 100}]})
        raise AssertionError("missing pixel size not rejected")
    except ValueError:
        pass
    print("OK scale_bar self-test: nice lengths, px conversion, per-panel bars, layout SVG")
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
    print(json.dumps({"panels": len(r["panels"]), "warnings": r["warnings"], "out_dir": a.out_dir},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
