#!/usr/bin/env python3
"""Deterministic local figure edit + continuous-version protection.

Raster path needs Pillow (optional enhancement); SVG path is stdlib-only.
If Pillow is missing the raster commands fail loudly with that fact --
they never fabricate an image. The agent then uses the image-model route
in SKILL.md and verifies the result with `compare` once Pillow exists,
or records the missing verification honestly.

Subcommands
  edit spec.json [--report report.json]
    spec: {"source_image":"/app/work/v1.png","output_image":"/app/output/figure.png",
           "base_version":"v1","round":2,"ledger_path":"/app/output/version_ledger.json",
           "target":{"bbox":[x0,y0,x1,y1],"operation":"recolor|fill|paste|shape",
                     "from_color":"#3366cc","to_color":"#cc3333","tolerance":24,
                     "replacement_image":"/input/replacement.png","fit":"cover|contain",
                     "shape":"rectangle|ellipse|line","fill":"#cc3333","outline":"#111111",
                     "width":3,"points":[[x,y],[x,y]]},
           "protected_bboxes":[[x0,y0,x1,y1]]}
    Only pixels inside target.bbox may change; every outside pixel and every
    protected-bbox pixel is verified identical and counted in the report.
    Appends a hash-chained entry to ledger_path.
  compare before.png after.png --allowed-bbox x0,y0,x1,y1 [--report r.json]
    Counts differing pixels inside vs outside the allowed box (exit 2 if
    any outside pixel differs). Use this to audit image-model edits too:
    pass the union box of all target regions as --allowed-bbox.
  contact-sheet before.png after.png out.png
    Side-by-side before/after comparison image (same height, grey gap).
  svg-edit spec.json [--report r.json]
    spec: {"source_svg":...,"output_svg":...,"element_id":"obj1",
           "set_attributes":{"fill":"#cc3333"},"set_text":"new label",
           "base_version":"v1","round":1,"ledger_path":...}
    Only the line containing id="element_id" may change; all other lines
    are verified byte-identical.
  --self-test
"""
import argparse, hashlib, json, re, sys
from pathlib import Path

RULE_VERSION = "local-edit-2.0"


def sha256_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def hex_rgb(s):
    s = str(s).lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def append_ledger(ledger_path, entry):
    if not ledger_path:
        return None
    p = Path(ledger_path)
    ledger = []
    if p.exists():
        try:
            ledger = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(ledger, dict):
                ledger = ledger.get("versions", [])
        except Exception:
            ledger = []
    prev = ledger[-1] if ledger else None
    entry = dict(entry)
    entry["parent_output_sha256"] = prev.get("output_sha256") if prev else None
    entry["base_matches_previous_output"] = (
        None if prev is None else entry.get("base_sha256") == prev.get("output_sha256"))
    ledger.append(entry)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"rule_version": RULE_VERSION, "versions": ledger},
                            ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return entry


def load_pil():
    try:
        from PIL import Image, ImageDraw
        return Image, ImageDraw
    except Exception as e:  # honest degradation, never fabricate pixels
        raise SystemExit(f"Pillow unavailable ({e}); raster edit/compare cannot run. "
                         "Use the image-model route in SKILL.md and record this "
                         "missing pixel verification in result.json uncertainties.")


def diff_stats(before, after, bbox):
    """bbox = allowed-change box [x0,y0,x1,y1] inclusive-exclusive like PIL crop."""
    if before.size != after.size:
        return {"size_before": before.size, "size_after": after.size,
                "size_changed": True, "inside_diff": None, "outside_diff": None}
    bp, ap = before.load(), after.load()
    w, h = before.size
    x0, y0, x1, y1 = bbox
    inside = outside = 0
    diff_bbox = None
    for y in range(h):
        for x in range(w):
            if bp[x, y] != ap[x, y]:
                if x0 <= x < x1 and y0 <= y < y1:
                    inside += 1
                else:
                    outside += 1
                if diff_bbox is None:
                    diff_bbox = [x, y, x + 1, y + 1]
                else:
                    diff_bbox[0] = min(diff_bbox[0], x); diff_bbox[1] = min(diff_bbox[1], y)
                    diff_bbox[2] = max(diff_bbox[2], x + 1); diff_bbox[3] = max(diff_bbox[3], y + 1)
    return {"size_before": before.size, "size_after": after.size, "size_changed": False,
            "inside_diff_pixels": inside, "outside_diff_pixels": outside,
            "diff_bbox": diff_bbox}


def raster_edit(spec):
    Image, ImageDraw = load_pil()
    src, out = spec["source_image"], spec["output_image"]
    target = spec["target"]; bbox = [int(v) for v in target["bbox"]]
    before = Image.open(src).convert("RGB")
    img = before.copy()
    op = target.get("operation", "recolor")
    x0, y0, x1, y1 = bbox
    if op == "recolor":
        frm, to = hex_rgb(target["from_color"]), hex_rgb(target["to_color"])
        tol = int(target.get("tolerance", 24))
        px = img.load(); changed = 0
        for y in range(max(0, y0), min(img.height, y1)):
            for x in range(max(0, x0), min(img.width, x1)):
                r, g, b = px[x, y][:3]
                if abs(r - frm[0]) <= tol and abs(g - frm[1]) <= tol and abs(b - frm[2]) <= tol:
                    px[x, y] = to; changed += 1
        if changed == 0:
            raise SystemExit("recolor matched 0 pixels: check bbox/from_color/tolerance "
                             "against the actual base image; do not deliver an unchanged copy as edited")
    elif op == "fill":
        ImageDraw.Draw(img).rectangle([x0, y0, x1 - 1, y1 - 1], fill=hex_rgb(target["fill"]))
    elif op == "shape":
        d = ImageDraw.Draw(img); shape = target.get("shape", "rectangle")
        fill = hex_rgb(target["fill"]) if target.get("fill") else None
        outline = hex_rgb(target["outline"]) if target.get("outline") else None
        width = int(target.get("width", 3))
        if shape == "ellipse":
            d.ellipse([x0, y0, x1 - 1, y1 - 1], fill=fill, outline=outline, width=width)
        elif shape == "line":
            pts = [tuple(p) for p in target.get("points") or [[x0, y0], [x1, y1]]]
            d.line(pts, fill=outline or fill, width=width)
        else:
            d.rectangle([x0, y0, x1 - 1, y1 - 1], fill=fill, outline=outline, width=width)
    elif op == "paste":
        rep = Image.open(target["replacement_image"]).convert("RGB")
        bw, bh = x1 - x0, y1 - y0
        if target.get("fit", "cover") == "contain":
            rep.thumbnail((bw, bh))
            canvas = Image.new("RGB", (bw, bh), hex_rgb(target.get("bg", "#ffffff")))
            canvas.paste(rep, ((bw - rep.width) // 2, (bh - rep.height) // 2)); rep = canvas
        else:
            scale = max(bw / rep.width, bh / rep.height)
            rep = rep.resize((max(bw, int(rep.width * scale)), max(bh, int(rep.height * scale))))
            left, top = (rep.width - bw) // 2, (rep.height - bh) // 2
            rep = rep.crop((left, top, left + bw, top + bh))
        img.paste(rep, (x0, y0))
    else:
        raise SystemExit(f"unknown operation {op!r} (recolor|fill|paste|shape)")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    stats = diff_stats(before, img, bbox)
    protected = []
    for pb in spec.get("protected_bboxes") or []:
        pb = [int(v) for v in pb]
        overlap = not (pb[2] <= x0 or pb[0] >= x1 or pb[3] <= y0 or pb[1] >= y1)
        region_same = before.crop(tuple(pb)).tobytes() == img.crop(tuple(pb)).tobytes()
        protected.append({"bbox": pb, "overlaps_target": overlap, "pixel_identical": region_same})
    report = {"rule_version": RULE_VERSION, "base_version": spec.get("base_version"),
              "round": spec.get("round"), "source_image": src, "output_image": out,
              "base_sha256": sha256_file(src), "output_sha256": sha256_file(out),
              "target": target, **stats, "protected_bboxes": protected,
              "protected_ok": stats.get("outside_diff_pixels") == 0
              and all(p["pixel_identical"] for p in protected)}
    entry = append_ledger(spec.get("ledger_path"),
                          {k: report[k] for k in ("base_version", "round", "source_image",
                                                  "output_image", "base_sha256", "output_sha256",
                                                  "target", "inside_diff_pixels",
                                                  "outside_diff_pixels", "protected_ok")})
    if entry:
        report["ledger_entry"] = entry
    return report


def svg_edit(spec):
    src, out = spec["source_svg"], spec["output_svg"]
    lines = Path(src).read_text(encoding="utf-8").splitlines(keepends=True)
    eid = spec["element_id"]; hits = [i for i, ln in enumerate(lines) if f'id="{eid}"' in ln]
    if len(hits) != 1:
        raise SystemExit(f"element id {eid!r} found on {len(hits)} lines (need exactly 1); "
                         "inspect the SVG structure instead of guessing")
    i = hits[0]; line = lines[i]
    for attr, val in (spec.get("set_attributes") or {}).items():
        if re.search(rf'\b{re.escape(attr)}="[^"]*"', line):
            line = re.sub(rf'\b{re.escape(attr)}="[^"]*"', f'{attr}="{val}"', line, count=1)
        else:
            line = line.replace(f'id="{eid}"', f'id="{eid}" {attr}="{val}"', 1)
    if spec.get("set_text") is not None:
        line2 = re.sub(r">[^<]*<", f">{spec['set_text']}<", line, count=1)
        if line2 == line and spec["set_text"] not in line:
            raise SystemExit("set_text found no text node on the element line; inspect SVG")
        line = line2
    new_lines = list(lines); new_lines[i] = line
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text("".join(new_lines), encoding="utf-8")
    others_same = all(a == b for j, (a, b) in enumerate(zip(lines, new_lines)) if j != i)
    report = {"rule_version": RULE_VERSION, "base_version": spec.get("base_version"),
              "round": spec.get("round"), "source_image": src, "output_image": out,
              "base_sha256": sha256_file(src), "output_sha256": sha256_file(out),
              "element_id": eid, "changed_line": i + 1, "before_line": lines[i].strip(),
              "after_line": line.strip(), "other_lines_byte_identical": others_same,
              "inside_diff_pixels": None, "outside_diff_pixels": 0 if others_same else None,
              "protected_ok": others_same and line != lines[i]}
    entry = append_ledger(spec.get("ledger_path"),
                          {k: report.get(k) for k in ("base_version", "round", "source_image",
                                                      "output_image", "base_sha256", "output_sha256",
                                                      "element_id", "protected_ok")})
    if entry:
        report["ledger_entry"] = entry
    return report


def contact_sheet(before_path, after_path, out_path):
    Image, _ = load_pil()
    b = Image.open(before_path).convert("RGB"); a = Image.open(after_path).convert("RGB")
    h = max(b.height, a.height)
    def fit(im):
        return im.resize((max(1, int(im.width * h / im.height)), h)) if im.height != h else im
    b, a = fit(b), fit(a)
    sheet = Image.new("RGB", (b.width + 12 + a.width, h), (128, 128, 128))
    sheet.paste(b, (0, 0)); sheet.paste(a, (b.width + 12, 0))
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    return {"contact_sheet": out_path, "size": sheet.size,
            "before_size": b.size, "after_size": a.size}


def self_test():
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        # SVG path (stdlib only, always runs)
        (td / "v0.svg").write_text(
            '<svg>\n<rect id="obj1" fill="#3366cc"/>\n<rect id="obj2" fill="#33cc66"/>\n</svg>\n',
            encoding="utf-8")
        rep = svg_edit({"source_svg": str(td / "v0.svg"), "output_svg": str(td / "v1.svg"),
                        "element_id": "obj1", "set_attributes": {"fill": "#cc3333"},
                        "base_version": "v0", "round": 1,
                        "ledger_path": str(td / "ledger.json")})
        assert rep["protected_ok"] and rep["other_lines_byte_identical"], rep
        assert "#33cc66" in (td / "v1.svg").read_text(encoding="utf-8")
        try:
            Image, ImageDraw = load_pil()
        except SystemExit:
            print("OK local_edit self-test (SVG only; Pillow unavailable)"); return
        # round 1: recolor blue square -> red, green square protected
        img = Image.new("RGB", (60, 30), (255, 255, 255)); d = ImageDraw.Draw(img)
        d.rectangle([2, 2, 20, 20], fill=(51, 102, 204))
        d.rectangle([35, 2, 55, 20], fill=(51, 204, 102))
        img.save(td / "v0.png")
        r1 = raster_edit({"source_image": str(td / "v0.png"), "output_image": str(td / "v1.png"),
                          "base_version": "v0", "round": 1,
                          "ledger_path": str(td / "ledger.json"),
                          "target": {"bbox": [0, 0, 28, 30], "operation": "recolor",
                                     "from_color": "#3366cc", "to_color": "#cc3333", "tolerance": 8},
                          "protected_bboxes": [[30, 0, 60, 30]]})
        assert r1["protected_ok"] and r1["outside_diff_pixels"] == 0 and r1["inside_diff_pixels"] > 0, r1
        # round 2 must build on v1 (red preserved) and only touch green square
        r2 = raster_edit({"source_image": str(td / "v1.png"), "output_image": str(td / "v2.png"),
                          "base_version": "v1", "round": 2,
                          "ledger_path": str(td / "ledger.json"),
                          "target": {"bbox": [30, 0, 60, 30], "operation": "shape", "shape": "ellipse",
                                     "fill": "#333333"},
                          "protected_bboxes": [[0, 0, 28, 30]]})
        assert r2["protected_ok"], r2
        assert r2["ledger_entry"]["base_matches_previous_output"] is True, r2["ledger_entry"]
        v2 = Image.open(td / "v2.png").convert("RGB")
        assert v2.getpixel((10, 10)) == (204, 51, 51), "round-1 confirmed edit lost in round 2"
        stats = diff_stats(Image.open(td / "v1.png").convert("RGB"), v2, [30, 0, 60, 30])
        assert stats["outside_diff_pixels"] == 0 and stats["inside_diff_pixels"] > 0
        sheet = contact_sheet(str(td / "v0.png"), str(td / "v2.png"), str(td / "sheet.png"))
        assert Path(sheet["contact_sheet"]).exists()
    print("OK local_edit self-test passed")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd")
    e = sub.add_parser("edit"); e.add_argument("spec"); e.add_argument("--report", default="")
    s = sub.add_parser("svg-edit"); s.add_argument("spec"); s.add_argument("--report", default="")
    c = sub.add_parser("compare"); c.add_argument("before"); c.add_argument("after")
    c.add_argument("--allowed-bbox", required=True); c.add_argument("--report", default="")
    k = sub.add_parser("contact-sheet"); k.add_argument("before"); k.add_argument("after"); k.add_argument("out")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return 0
    if a.cmd in ("edit", "svg-edit"):
        spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
        rep = raster_edit(spec) if a.cmd == "edit" else svg_edit(spec)
        if a.report:
            Path(a.report).write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"protected_ok": rep["protected_ok"],
                          "inside_diff_pixels": rep.get("inside_diff_pixels"),
                          "outside_diff_pixels": rep.get("outside_diff_pixels"),
                          "output_image": rep["output_image"]}, ensure_ascii=False))
        return 0 if rep["protected_ok"] else 2
    if a.cmd == "compare":
        Image, _ = load_pil()
        bbox = [int(v) for v in a.allowed_bbox.split(",")]
        stats = diff_stats(Image.open(a.before).convert("RGB"),
                           Image.open(a.after).convert("RGB"), bbox)
        stats["protected_ok"] = stats.get("outside_diff_pixels") == 0
        if a.report:
            Path(a.report).write_text(json.dumps(stats, ensure_ascii=False, indent=2, default=str) + "\n",
                                      encoding="utf-8")
        print(json.dumps(stats, ensure_ascii=False, default=str))
        return 0 if stats["protected_ok"] else 2
    if a.cmd == "contact-sheet":
        print(json.dumps(contact_sheet(a.before, a.after, a.out), ensure_ascii=False, default=str))
        return 0
    ap.error("subcommand required (or --self-test)")


if __name__ == "__main__":
    sys.exit(main())
