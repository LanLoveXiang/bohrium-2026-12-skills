#!/usr/bin/env python3
"""Deterministic figure-label replacement on a raster figure (Pillow).

Use when the source is a raster image and label locations are known, or as
the repair path when an image-generation model mangles exact text: only the
declared label boxes are patched/redrawn, every pixel outside those boxes is
copied unchanged (verified and reported), so non-target graphics, colours
and relations are preserved by construction.

Spec JSON:
{"source_image":"/input/figure.png","output_image":"/app/output/figure.png",
 "labels":[{"id":"axis_x","bbox":[x0,y0,x1,y1],"text":"Reaction temperature (°C)",
            "font_size":28,"min_font_size":18,"align":"center","color":"#111111",
            "bg":"auto","bold":false}]}
- text may contain "\\n" for explicit bilingual two-line layout (zh line, en line).
- Without explicit breaks, text is wrapped to the box width (word wrap for
  Latin, per-character wrap for CJK); font shrinks stepwise to min_font_size
  before wrapping is allowed to exceed the box height -- overflow is reported,
  never silently clipped, and text is never shortened/edited to fit.
- bg "auto" samples the median colour of the box border ring; or give a hex.
Writes <output_dir>/label_check.json next to the image (or --report path).
Usage: figure_text_replace.py spec.json [--report label_check.json] | --self-test
"""
import argparse, json, os, re, sys
from pathlib import Path

RULE_VERSION = "figure-text-replace-1.0"
CJK = re.compile(r"[一-鿿぀-ヿ가-힯]")
FONT_GLOBS = ["**/NotoSansCJK-Regular.ttc", "**/NotoSansCJK*.ttc",
              "**/wqy*.ttc", "**/DejaVuSans.ttf", "**/LiberationSans-Regular.ttf"]


def find_font(bold=False):
    env = os.environ.get("FIGURE_FONT")
    if env and Path(env).exists():
        return env
    pats = (["**/NotoSansCJK-Bold.ttc"] if bold else []) + FONT_GLOBS
    for pat in pats:
        hits = sorted(Path("/usr/share/fonts").glob(pat))
        if hits:
            return str(hits[0])
    return None


def wrap(draw, text, font, max_w):
    lines = []
    for para in str(text).split("\n"):
        if draw.textlength(para, font=font) <= max_w or not para:
            lines.append(para)
            continue
        tokens = re.findall(r"[A-Za-z0-9°±µΩα-ω]+|[^\sA-Za-z0-9°±µΩα-ω]|\s+", para)
        cur = ""
        for tok in tokens:
            trial = cur + tok
            if cur and draw.textlength(trial.strip(), font=font) > max_w:
                lines.append(cur.strip())
                cur = tok.lstrip()
            else:
                cur = trial
        if cur.strip():
            lines.append(cur.strip())
    return lines or [""]


def layout(draw, text, box_w, box_h, start_size, min_size, font_path):
    from PIL import ImageFont
    size = int(start_size)
    while True:
        font = ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default()
        lines = wrap(draw, text, font, box_w)
        line_h = int(size * 1.25)
        widths = [draw.textlength(l, font=font) for l in lines]
        fits = max(widths or [0]) <= box_w and line_h * len(lines) <= box_h
        if fits or size <= int(min_size):
            return font, lines, size, fits
        size -= 1


def median_border(img, bbox):
    x0, y0, x1, y1 = [int(v) for v in bbox]
    px = img.load()
    pts = []
    for x in range(max(0, x0), min(img.width, x1)):
        for y in (max(0, y0), min(img.height - 1, y1 - 1)):
            pts.append(px[x, y][:3])
    for y in range(max(0, y0), min(img.height, y1)):
        for x in (max(0, x0), min(img.width - 1, x1 - 1)):
            pts.append(px[x, y][:3])
    if not pts:
        return (255, 255, 255)
    return tuple(sorted(p[i] for p in pts)[len(pts) // 2] for i in range(3))


def run(spec_path, report_path=None):
    from PIL import Image, ImageDraw
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    src = Image.open(spec["source_image"]).convert("RGB")
    out = src.copy()
    draw = ImageDraw.Draw(out)
    checks = []
    for lab in spec.get("labels", []):
        bbox = [int(v) for v in lab["bbox"]]
        x0, y0, x1, y1 = bbox
        bg = lab.get("bg", "auto")
        bg_rgb = median_border(src, bbox) if bg == "auto" else tuple(
            int(bg.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        draw.rectangle([x0, y0, x1 - 1, y1 - 1], fill=bg_rgb)
        font_path = lab.get("font") or find_font(bool(lab.get("bold")))
        font, lines, size, fits = layout(
            draw, lab["text"], max(1, x1 - x0 - 4), max(1, y1 - y0 - 2),
            lab.get("font_size", 24), lab.get("min_font_size", 12), font_path)
        line_h = int(size * 1.25)
        ty = y0 + max(0, (y1 - y0 - line_h * len(lines)) // 2)
        for line in lines:
            w = draw.textlength(line, font=font)
            align = lab.get("align", "center")
            tx = x0 + 2 if align == "left" else x1 - 2 - w if align == "right" \
                else x0 + (x1 - x0 - w) / 2
            draw.text((tx, ty), line, font=font, fill=lab.get("color", "#111111"))
            ty += line_h
        checks.append({"id": lab.get("id"), "bbox": bbox, "text_written": lab["text"],
                       "lines": lines, "font_size_used": size, "font": font_path,
                       "fits_box": fits,
                       "overflow": None if fits else
                       "text does not fit box at min_font_size; widen box/move label, do not shorten text"})
    # verify non-target preservation: pixels outside all label boxes identical
    mask = Image.new("L", src.size, 0)
    md = ImageDraw.Draw(mask)
    for lab in spec.get("labels", []):
        md.rectangle([int(v) for v in lab["bbox"]], fill=255)
    sp, op, mp = src.load(), out.load(), mask.load()
    outside_diff = sum(1 for y in range(src.height) for x in range(src.width)
                       if mp[x, y] == 0 and sp[x, y] != op[x, y])
    out_path = Path(spec["output_image"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out.save(out_path)
    report = {"rule_version": RULE_VERSION, "source_image": spec["source_image"],
              "output_image": str(out_path), "image_size": list(src.size),
              "size_unchanged": True, "labels": checks,
              "outside_label_boxes_changed_pixels": outside_diff,
              "all_fit": all(c["fits_box"] for c in checks)}
    rp = Path(report_path) if report_path else out_path.parent / "label_check.json"
    rp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def self_test():
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        print("SKIP figure_text_replace self-test: Pillow not installed")
        return
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        img = Image.new("RGB", (600, 300), "white")
        d = ImageDraw.Draw(img)
        d.rectangle([50, 50, 550, 220], outline="black", width=2)
        d.line([50, 220, 550, 80], fill="red", width=3)
        d.text((200, 245), "WRONG LABLE 12 C", fill="black")
        img.save(td / "in.png")
        spec = {"source_image": str(td / "in.png"), "output_image": str(td / "out" / "figure.png"),
                "labels": [{"id": "axis_x", "bbox": [120, 238, 480, 285],
                            "text": "反应温度\nReaction temperature (°C)",
                            "font_size": 20, "min_font_size": 12}]}
        (td / "spec.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        rep = run(str(td / "spec.json"))
        assert rep["outside_label_boxes_changed_pixels"] == 0, rep
        assert rep["labels"][0]["lines"] == ["反应温度", "Reaction temperature (°C)"], rep
        assert rep["labels"][0]["fits_box"], rep
        assert (td / "out" / "figure.png").stat().st_size > 0
        assert (td / "out" / "label_check.json").exists()
        # long label wraps instead of clipping/shortening
        spec["labels"][0]["text"] = "Initial reaction temperature before heating (°C)"
        spec["labels"][0]["bbox"] = [200, 238, 400, 292]
        (td / "spec.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        rep2 = run(str(td / "spec.json"))
        assert len(rep2["labels"][0]["lines"]) >= 2, rep2
        assert "Initial" in " ".join(rep2["labels"][0]["lines"])
    print("figure_text_replace self-test OK")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("spec", nargs="?")
    ap.add_argument("--report")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test()
    elif a.spec:
        r = run(a.spec, a.report)
        print(json.dumps({"labels": len(r["labels"]), "all_fit": r["all_fit"],
                          "outside_diff_pixels": r["outside_label_boxes_changed_pixels"]},
                         ensure_ascii=False))
    else:
        ap.error("spec required (or --self-test)")
