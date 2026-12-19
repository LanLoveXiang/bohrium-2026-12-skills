#!/usr/bin/env python3
"""Figure export specification checker. Stdlib only.

Input JSON manifest:
{
  "target": {"medium": "print", "single_column_mm": 85, "double_column_mm": 175,
             "min_dpi_photo": 300, "min_dpi_lineart": 600, "min_font_pt": 7},
  "figures": [
    {"filename": "Fig1_overview.svg", "kind": "lineart", "width_mm": 170,
     "height_mm": 110, "dpi": null, "color_mode": "RGB",
     "fonts_embedded": true, "min_font_pt": 8}
  ]
}
Optional --svg FILE additionally inspects a real SVG text file (size attrs,
text elements, embedded raster images). Outputs report.json + report.md.
Checks are pass/warn/fail with the measured value; nothing is auto-fixed.
"""
import argparse, json, math, re, sys
from pathlib import Path
from xml.etree import ElementTree

RULES_VERSION = "figure-export-rules-1.0"
NAME_RE = re.compile(r"^Fig\d+[A-Za-z]?(_[A-Za-z0-9][A-Za-z0-9-]*)?\.(svg|pdf|eps|tiff?|png|jpg|jpeg)$")
VECTOR_EXT = {"svg", "pdf", "eps"}
RASTER_EXT = {"tif", "tiff", "png", "jpg", "jpeg"}


def mm_to_px(mm, dpi):
    return mm / 25.4 * dpi


def check_figure(fig, target):
    checks = []
    def add(name, status, detail):
        checks.append({"check": name, "status": status, "detail": detail})
    fn = str(fig.get("filename") or "")
    ext = fn.rsplit(".", 1)[-1].lower() if "." in fn else ""
    if NAME_RE.match(fn):
        add("filename", "pass", f"{fn} matches FigN[_label].ext convention")
    else:
        add("filename", "fail", f"{fn!r} does not match FigN[_label].(svg|pdf|eps|tiff|png|jpg); "
                                "no spaces, no version words like final2")
    kind = fig.get("kind", "mixed")
    if kind not in ("lineart", "photo", "mixed"):
        add("kind", "fail", f"kind must be lineart|photo|mixed, got {kind!r}")
    w, h = fig.get("width_mm"), fig.get("height_mm")
    single = target.get("single_column_mm", 85); double = target.get("double_column_mm", 175)
    if not (isinstance(w, (int, float)) and w > 0 and isinstance(h, (int, float)) and h > 0):
        add("size_mm", "fail", "width_mm/height_mm missing: export size cannot be verified")
    else:
        if w <= single * 1.06:
            add("size_mm", "pass", f"width {w} mm fits single column ({single} mm)")
        elif w <= double * 1.03:
            add("size_mm", "pass", f"width {w} mm fits double column ({double} mm), not single")
        else:
            add("size_mm", "fail", f"width {w} mm exceeds double column {double} mm: "
                                   "will be shrunk, fonts/lines shrink with it")
        if h > 240:
            add("height_mm", "warn", f"height {h} mm > 240 mm: may exceed page text height")
    dpi = fig.get("dpi")
    if ext in VECTOR_EXT:
        add("format", "pass", f"{ext} is vector: resolution-independent for lines/text")
        if kind == "photo":
            add("format_kind", "warn", "photo content in a vector container: check embedded raster DPI inside")
    elif ext in RASTER_EXT:
        need = target.get("min_dpi_lineart", 600) if kind == "lineart" else target.get("min_dpi_photo", 300)
        if not isinstance(dpi, (int, float)):
            add("dpi", "fail", f"raster {ext} without declared dpi: cannot verify against {need} dpi requirement")
        elif dpi < need:
            add("dpi", "fail", f"{dpi} dpi < required {need} dpi for {kind}")
        else:
            px = f"{mm_to_px(w, dpi):.0f}x{mm_to_px(h, dpi):.0f} px" if isinstance(w, (int, float)) else "px unknown"
            add("dpi", "pass", f"{dpi} dpi >= {need} dpi for {kind} ({px} at declared size)")
        if kind == "lineart":
            add("format_kind", "warn", "line art as raster: prefer vector (PDF/SVG/EPS) if the venue allows")
    else:
        add("format", "fail", f"extension {ext!r} not in accepted list")
    medium = target.get("medium", "print")
    cm = (fig.get("color_mode") or "").upper()
    if not cm:
        add("color_mode", "warn", "color_mode not declared (RGB/CMYK/grayscale unknown)")
    elif medium == "print" and cm == "RGB":
        add("color_mode", "warn", "RGB for print target: convert to CMYK at export and proof saturated colours")
    elif medium == "screen" and cm == "CMYK":
        add("color_mode", "warn", "CMYK for screen target: colours will look dull; export sRGB")
    else:
        add("color_mode", "pass", f"{cm} matches {medium} target")
    fe = fig.get("fonts_embedded")
    if ext in RASTER_EXT:
        add("fonts", "pass", "raster: fonts are pixels, embedding not applicable (check legibility instead)")
    elif fe is True:
        add("fonts", "pass", "fonts declared embedded/outlined")
    elif fe is False:
        add("fonts", "fail", "fonts not embedded: text may substitute on another machine; embed or outline")
    else:
        add("fonts", "warn", "fonts_embedded unknown: verify in the exported file before submission")
    mfp, need_pt = fig.get("min_font_pt"), target.get("min_font_pt", 7)
    if isinstance(mfp, (int, float)):
        add("min_font_pt", "pass" if mfp >= need_pt else "fail",
            f"smallest text {mfp} pt vs minimum {need_pt} pt at final printed size")
    else:
        add("min_font_pt", "warn", "min_font_pt not declared: measure smallest label at final size")
    return {"filename": fn, "kind": kind, "checks": checks,
            "verdict": "fail" if any(c["status"] == "fail" for c in checks)
                       else "warn" if any(c["status"] == "warn" for c in checks) else "pass"}


def inspect_svg(path):
    text = Path(path).read_text(encoding="utf-8")
    root = ElementTree.fromstring(text)
    def local(tag): return tag.rsplit("}", 1)[-1]
    texts = [e for e in root.iter() if local(e.tag) == "text"]
    images = [e for e in root.iter() if local(e.tag) == "image"]
    fonts = sorted({e.get("font-family") for e in root.iter() if e.get("font-family")})
    embedded_raster = [e.get("{http://www.w3.org/1999/xlink}href") or e.get("href") or ""
                       for e in images]
    return {"file": str(path), "width_attr": root.get("width"), "height_attr": root.get("height"),
            "viewBox": root.get("viewBox"), "text_elements": len(texts),
            "font_families_declared": fonts, "image_elements": len(images),
            "embedded_raster_data_uri": sum(1 for h in embedded_raster if h.startswith("data:")),
            "external_image_refs": [h for h in embedded_raster if h and not h.startswith("data:")],
            "note": "SVG text stays editable; font embedding must be verified in the final "
                    "PDF/EPS export, SVG alone does not embed fonts by default."}


def analyse(data, svg_path=None):
    target = data.get("target") or {}
    figs = data.get("figures") or []
    if not figs:
        raise ValueError("figures list is empty")
    names = [f.get("filename") for f in figs]
    results = [check_figure(f, target) for f in figs]
    warnings = []
    if len(names) != len(set(names)):
        warnings.append("duplicate filenames in manifest")
    summary = {v: sum(1 for r in results if r["verdict"] == v) for v in ("pass", "warn", "fail")}
    out = {"target": target, "figures": results, "summary": summary,
           "warnings": warnings, "rules_version": RULES_VERSION}
    if svg_path:
        out["svg_inspection"] = inspect_svg(svg_path)
    return out


def report_md(result):
    lines = ["# Figure export check", "",
             f"Summary: pass {result['summary']['pass']}, warn {result['summary']['warn']}, "
             f"fail {result['summary']['fail']} (rules {result['rules_version']})", ""]
    for f in result["figures"]:
        lines.append(f"## {f['filename']} — {f['verdict'].upper()}")
        for c in f["checks"]:
            lines.append(f"- [{c['status']}] {c['check']}: {c['detail']}")
        lines.append("")
    for w in result["warnings"]:
        lines.append(f"- [warn] manifest: {w}")
    if "svg_inspection" in result:
        s = result["svg_inspection"]
        lines += ["## SVG inspection", f"- file: {s['file']}, width={s['width_attr']}, "
                  f"height={s['height_attr']}, viewBox={s['viewBox']}",
                  f"- text elements: {s['text_elements']}, fonts: {s['font_families_declared']}",
                  f"- image elements: {s['image_elements']} "
                  f"(embedded data URI: {s['embedded_raster_data_uri']}, external refs: {s['external_image_refs']})",
                  f"- {s['note']}"]
    return "\n".join(lines) + "\n"


def run(data, out_dir, svg_path=None):
    result = analyse(data, svg_path)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "report.md").write_text(report_md(result), encoding="utf-8")
    return result


def self_test():
    assert abs(mm_to_px(25.4, 300) - 300) < 1e-9
    data = {"target": {"medium": "print"},
            "figures": [
                {"filename": "Fig1_overview.svg", "kind": "lineart", "width_mm": 170, "height_mm": 110,
                 "color_mode": "CMYK", "fonts_embedded": True, "min_font_pt": 8},
                {"filename": "final figure 2.png", "kind": "lineart", "width_mm": 200, "height_mm": 100,
                 "dpi": 150, "color_mode": "RGB", "fonts_embedded": None, "min_font_pt": 5}]}
    r = analyse(data)
    assert r["figures"][0]["verdict"] == "pass", r["figures"][0]
    bad = r["figures"][1]
    assert bad["verdict"] == "fail"
    fails = {c["check"] for c in bad["checks"] if c["status"] == "fail"}
    assert {"filename", "size_mm", "dpi", "min_font_pt"} <= fails, fails
    import tempfile, os
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "t.svg")
        Path(p).write_text('<svg xmlns="http://www.w3.org/2000/svg" width="170mm" height="110mm" '
                           'viewBox="0 0 170 110" font-family="Arial"><text x="1" y="2">a</text></svg>',
                           encoding="utf-8")
        info = inspect_svg(p)
        assert info["text_elements"] == 1 and info["width_attr"] == "170mm"
    print("OK figure_export_check self-test: naming/size/dpi/font checks, SVG inspection, report")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input"); ap.add_argument("--out-dir", default="output")
    ap.add_argument("--svg"); ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if not a.input:
        ap.error("--input is required unless --self-test")
    data = json.loads(Path(a.input).read_text(encoding="utf-8"))
    r = run(data, a.out_dir, a.svg)
    print(json.dumps({"summary": r["summary"], "warnings": r["warnings"], "out_dir": a.out_dir},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
