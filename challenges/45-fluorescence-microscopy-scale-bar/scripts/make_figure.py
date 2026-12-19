#!/usr/bin/env python3
"""荧光显微组图与比例尺（官方运行时脚本）。

用法: python3 make_figure.py <输入目录> <输出目录>
输入: figure.json 组图要求 + 多页16位灰度 TIFF + 同名 JSON / OME-XML 元数据
      （物理像素尺寸、位深、通道）。
输出: figure.svg（显微图为位图、文字可编辑）、figure.pdf、figure.png(300dpi)、
      figure_info.json（像素尺寸/位深/显示范围/比例尺实测记录）、result.json。
规则: 同一通道跨样品统一显示范围；伪彩按通道颜色；Merge 由单通道合成；
      比例尺严格按物理像素尺寸计算；不裁剪视野、不非等比拉伸、
      不用生图模型重绘。PIL 缺失或 TIFF 无法读取时生成带比例尺的布局 SVG
      并如实记录限制，绝不伪造显微图像。
--self-test 用自造合成 TIFF+元数据验证（无 PIL 时验证降级路径）。
"""
import base64, io, json, math, re, sys, tempfile
from pathlib import Path
from xml.sax.saxutils import escape

CHANNEL_COLORS = {"dapi": (0, 90, 255), "hoechst": (0, 90, 255), "gfp": (0, 220, 0),
                  "fitc": (0, 220, 0), "rfp": (255, 40, 40), "mcherry": (255, 40, 40),
                  "cy5": (255, 0, 200), "tritc": (255, 140, 0), "yfp": (255, 230, 0)}
NAMED = {"blue": (0, 90, 255), "green": (0, 220, 0), "red": (255, 40, 40),
         "magenta": (255, 0, 200), "cyan": (0, 220, 220), "yellow": (255, 230, 0),
         "orange": (255, 140, 0), "white": (255, 255, 255), "gray": (200, 200, 200)}


def find(node, patterns):
    if isinstance(node, dict):
        for k, v in node.items():
            if any(re.search(p, str(k), re.I) for p in patterns) and not isinstance(v, (dict, list)):
                return v
        for v in node.values():
            r = find(v, patterns)
            if r is not None:
                return r
    return None


def pixel_size_um(meta):
    """从元数据提取物理像素尺寸并换算为 µm/px。"""
    v = find(meta, [r"physical.*pixel.*size", r"pixel.*size", r"像素尺寸", r"um_per_pixel",
                    r"microns?_per_pixel"])
    if v is None:
        return None, None
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None, None
    unit = str(find(meta, [r"pixel.*unit", r"physical.*unit", r"像素.*单位", r"^unit$"]) or "um").lower()
    factor = {"nm": 0.001, "um": 1.0, "µm": 1.0, "micron": 1.0, "mm": 1000.0}.get(unit, 1.0)
    return v * factor, unit


def choose_scale_bar(panel_width_px, um_per_px, requested=None):
    if requested:
        return float(requested)
    target = panel_width_px * um_per_px * 0.2
    best = None
    for exp in range(-3, 5):
        for m in (1, 2, 5):
            cand = m * 10 ** exp
            if cand <= target:
                best = cand
    return best or target


def fmt_um(v):
    if v >= 1000:
        return f"{v/1000:g} mm"
    if v < 1:
        return f"{v*1000:g} nm"
    return f"{v:g} µm"


def load_panels(in_dir, cfg):
    """返回 panels: [{sample, channel, file, page, color, meta}]。"""
    panels = []
    raw = cfg.get("panels") or cfg.get("images") or cfg.get("entries")
    samples = cfg.get("samples")
    channels = cfg.get("channels")
    if isinstance(raw, list):
        for p in raw:
            if isinstance(p, dict):
                panels.append({"sample": str(p.get("sample") or p.get("sample_name") or ""),
                               "channel": str(p.get("channel") or p.get("label") or ""),
                               "file": p.get("file") or p.get("path") or p.get("image"),
                               "page": int(p.get("page") or p.get("channel_index") or 0),
                               "color": p.get("color")})
    elif isinstance(samples, list) and isinstance(channels, list):
        for s in samples:
            sname = s.get("name") if isinstance(s, dict) else str(s)
            sfile = s.get("file") if isinstance(s, dict) else None
            for i, ch in enumerate(channels):
                cname = ch.get("name") if isinstance(ch, dict) else str(ch)
                panels.append({"sample": str(sname), "channel": str(cname),
                               "file": (s.get("files", {}).get(cname) if isinstance(s, dict)
                                        and isinstance(s.get("files"), dict) else sfile),
                               "page": i,
                               "color": ch.get("color") if isinstance(ch, dict) else None})
    if not panels:
        # 兜底：目录内每个 TIFF 一面板
        for t in sorted(in_dir.glob("*.tif*")):
            panels.append({"sample": t.stem, "channel": "", "file": t.name, "page": 0, "color": None})
    return panels


def channel_rgb(panel):
    c = panel.get("color")
    if isinstance(c, str):
        if c.lower() in NAMED:
            return NAMED[c.lower()]
        m = re.fullmatch(r"#([0-9a-fA-F]{6})", c.strip())
        if m:
            h = m.group(1)
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    return CHANNEL_COLORS.get(panel["channel"].lower(), (255, 255, 255))


def run(in_dir, out_dir):
    in_dir, out_dir = Path(in_dir), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    uncertainties = []
    cfg = {}
    for name in ("figure.json", "config.json", "requirements.json"):
        if (in_dir / name).exists():
            try:
                cfg = json.loads((in_dir / name).read_text(encoding="utf-8"))
            except Exception as e:
                uncertainties.append(f"{name} parse failed: {e}")
            break
    panels = load_panels(in_dir, cfg)
    columns = int(find(cfg, [r"columns?", r"cols", r"列数"]) or 0) or \
        max(1, len({p["channel"] for p in panels}) or int(math.ceil(math.sqrt(len(panels) or 1))))
    requested_bar = find(cfg, [r"scale.*bar.*(um|length|µm)", r"比例尺.*长度", r"scale_bar"])
    display_cfg = cfg.get("display_ranges") or cfg.get("display_range") or {}

    # 元数据：同名 JSON 优先，其次 figure.json 内嵌
    for p in panels:
        meta = {}
        if p["file"]:
            stem = Path(p["file"]).with_suffix("")
            for cand in (in_dir / f"{stem.name}.json", in_dir / p["file"].replace(".tiff", ".json").replace(".tif", ".json")):
                if cand.exists() and cand.name != "figure.json":
                    try:
                        meta = json.loads(cand.read_text(encoding="utf-8"))
                    except Exception:
                        pass
                    break
        p["meta"] = meta
        um, unit = pixel_size_um(meta) if meta else (None, None)
        if um is None:
            um, unit = pixel_size_um(cfg)
        p["pixel_size_um"] = um
        p["pixel_size_unit_raw"] = unit
        p["bit_depth"] = find(meta, [r"bit.*depth", r"位深"]) or find(cfg, [r"bit.*depth", r"位深"])
        if um is None:
            uncertainties.append(f"panel {p['sample']}/{p['channel']}: physical pixel size "
                                 "not found in metadata; scale bar omitted, not guessed")

    # 读图（PIL 可选增强）
    pil_ok, Image = False, None
    try:
        from PIL import Image as _Image
        Image, pil_ok = _Image, True
    except Exception as e:
        uncertainties.append(f"Pillow unavailable ({e}); layout SVG only, no image rendering")
    gray = {}  # id(panel) -> (w,h,list-of-rows or PIL image 'F')
    if pil_ok:
        for p in panels:
            if not p["file"]:
                continue
            path = in_dir / p["file"]
            if not path.exists():
                uncertainties.append(f"image file missing: {p['file']}")
                continue
            try:
                im = Image.open(path)
                if getattr(im, "n_frames", 1) > p["page"]:
                    im.seek(p["page"])
                im.load()
                gray[id(p)] = im.convert("F") if im.mode not in ("F", "I;16", "I") else im.convert("F")
                p["image_size_px"] = list(im.size)
                if p["bit_depth"] is None:
                    p["bit_depth"] = 16 if im.mode in ("I;16", "I") else 8
            except Exception as e:
                uncertainties.append(f"cannot read {p['file']} page {p['page']}: {e}")

    # 同一通道统一显示范围：配置优先，否则该通道全部样品像素的 0.1%–99.9% 分位
    ranges = {}
    for p in panels:
        ch = p["channel"]
        if ch in ranges:
            continue
        cfg_range = display_cfg.get(ch) if isinstance(display_cfg, dict) else None
        if isinstance(cfg_range, (list, tuple)) and len(cfg_range) == 2:
            ranges[ch] = [float(cfg_range[0]), float(cfg_range[1])]
        elif pil_ok:
            vals = []
            for q in panels:
                if q["channel"] == ch and id(q) in gray:
                    small = gray[id(q)].resize((min(128, gray[id(q)].width),
                                                min(128, gray[id(q)].height)))
                    vals.extend(small.getdata())
            if vals:
                vals.sort()
                ranges[ch] = [vals[int(len(vals) * 0.001)], vals[min(len(vals) - 1, int(len(vals) * 0.999))]]
            else:
                ranges[ch] = None
        else:
            ranges[ch] = None
    for p in panels:
        p["display_range"] = ranges.get(p["channel"])

    # 版面：面板显示宽 260px，等比缩放不裁剪
    panel_w, label_h, gap = 260, 22, 10
    rows = int(math.ceil(len(panels) / columns)) if panels else 1
    heights = []
    for p in panels:
        w, h = p.get("image_size_px", [panel_w, panel_w])
        heights.append(panel_w * h / w if w else panel_w)
    row_h = [max(heights[r * columns:(r + 1) * columns] or [panel_w]) for r in range(rows)]
    W = columns * panel_w + (columns + 1) * gap
    H = sum(row_h) + rows * (label_h + gap) + gap

    def panel_xy(i):
        r, c = divmod(i, columns)
        return gap + c * (panel_w + gap), gap + sum(row_h[:r]) + r * (label_h + gap)

    # 合成 PNG（300dpi）与 SVG 内嵌位图
    composed = None
    if pil_ok and gray:
        composed = Image.new("RGB", (int(W), int(H)), (0, 0, 0))
        from PIL import ImageDraw
        draw = ImageDraw.Draw(composed)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.0f}" height="{H:.0f}" '
           f'viewBox="0 0 {W:.0f} {H:.0f}" font-family="sans-serif" font-size="13">',
           f'<rect width="{W:.0f}" height="{H:.0f}" fill="black"/>']
    infos = []
    for i, p in enumerate(panels):
        x, y = panel_xy(i)
        ph = heights[i]
        label = " ".join(v for v in (p["sample"], p["channel"]) if v) or f"panel {i+1}"
        bar_um = bar_px = None
        if p["pixel_size_um"]:
            img_w = p.get("image_size_px", [panel_w])[0]
            bar_um = choose_scale_bar(img_w, p["pixel_size_um"],
                                      float(requested_bar) if requested_bar else None)
            bar_px = bar_um / p["pixel_size_um"] * (panel_w / img_w)
        info = {"sample": p["sample"], "channel": p["channel"], "file": p["file"],
                "page": p["page"], "image_size_px": p.get("image_size_px"),
                "pixel_size_um": p["pixel_size_um"], "bit_depth": p["bit_depth"],
                "display_range": p["display_range"],
                "scale_bar_um": bar_um, "scale_bar_display_px": bar_px}
        infos.append(info)
        # 位图渲染
        if pil_ok and id(p) in gray and composed is not None:
            g = gray[id(p)]
            lo, hi = p["display_range"] or [0.0, 65535.0]
            span = (hi - lo) or 1.0
            lut = [max(0, min(255, int((v - lo) / span * 255))) for v in range(256)]
            # 16位先按范围线性映射到8位（用 point 的等价逐像素处理小图/缩略后处理）
            small = g.resize((panel_w, int(ph)))
            data = [max(0, min(255, int((v - lo) / span * 255))) for v in small.getdata()]
            rgb = channel_rgb(p)
            color_data = [(v * rgb[0] // 255, v * rgb[1] // 255, v * rgb[2] // 255) for v in data]
            tile = Image.new("RGB", small.size)
            tile.putdata(color_data)
            composed.paste(tile, (int(x), int(y)))
            buf = io.BytesIO(); tile.save(buf, format="PNG")
            b64 = base64.b64encode(buf.getvalue()).decode()
            svg.append(f'<image x="{x:.0f}" y="{y:.0f}" width="{panel_w}" height="{ph:.0f}" '
                       f'href="data:image/png;base64,{b64}"/>')
        else:
            svg.append(f'<rect x="{x:.0f}" y="{y:.0f}" width="{panel_w}" height="{ph:.0f}" '
                       f'fill="#222222" stroke="#888888"/>'
                       f'<text x="{x+panel_w/2:.0f}" y="{y+ph/2:.0f}" fill="#cccccc" '
                       f'text-anchor="middle">image not rendered (see result.json)</text>')
        svg.append(f'<text x="{x:.0f}" y="{y+ph+16:.0f}" fill="white">{escape(label)}</text>')
        if bar_px:
            bx, by = x + panel_w - bar_px - 10, y + ph - 14
            svg.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_px:.1f}" height="4" fill="white"/>'
                       f'<text x="{bx+bar_px/2:.1f}" y="{by-4:.1f}" fill="white" '
                       f'text-anchor="middle">{escape(fmt_um(bar_um))}</text>')
            if composed is not None:
                draw.rectangle([bx, by, bx + bar_px, by + 4], fill=(255, 255, 255))
                draw.text((bx, by - 12), fmt_um(bar_um), fill=(255, 255, 255))
        if composed is not None:
            draw.text((x, y + ph + 4), label, fill=(255, 255, 255))
    svg.append("</svg>")
    (out_dir / "figure.svg").write_text("\n".join(svg), encoding="utf-8")

    artifacts = ["figure.svg", "figure_info.json"]
    if composed is not None:
        composed.save(out_dir / "figure.png", dpi=(300, 300))
        artifacts.append("figure.png")
        try:
            composed.save(out_dir / "figure.pdf", resolution=300.0)
            artifacts.append("figure.pdf")
            uncertainties.append("figure.pdf rendered from composed raster; editable text is in figure.svg")
        except Exception as e:
            uncertainties.append(f"figure.pdf export failed, not fabricated: {e}")
    else:
        uncertainties.append("figure.png/figure.pdf not produced (no readable image data); not fabricated")

    info_doc = {"panels": infos, "columns": columns, "display_ranges_by_channel": ranges,
                "notes": "same channel shares one display range across samples; "
                         "scale bar px = bar_um / pixel_size_um * display_scale"}
    (out_dir / "figure_info.json").write_text(
        json.dumps(info_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    result = {"case_id": cfg.get("case_id"), "status": "completed" if not uncertainties else "partial",
              "result": {"panels": infos, "columns": columns,
                         "display_ranges_by_channel": ranges},
              "evidence": [{"claim": "scale bar from physical pixel size", "source": "metadata JSON",
                            "locator": f"{p['sample']}/{p['channel']}",
                            "quote_or_value": f"pixel_size_um={p['pixel_size_um']}"} for p in panels],
              "uncertainties": uncertainties, "artifacts": artifacts,
              "log": [f"make_figure.py {in_dir} {out_dir}", "rules: fluorescence-figure-1.0"]}
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def self_test():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td); inp, out = td / "in", td / "out"; inp.mkdir()
        try:
            from PIL import Image
            for name, base in (("ctrl", 1000), ("treat", 3000)):
                pages = []
                for ch in range(2):
                    im = Image.new("I;16", (64, 64))
                    im.putdata([base + ch * 500 + (i % 64) * 10 for i in range(64 * 64)])
                    pages.append(im)
                pages[0].save(inp / f"{name}.tiff", save_all=True, append_images=pages[1:])
                (inp / f"{name}.json").write_text(json.dumps(
                    {"physical_pixel_size": 108, "pixel_unit": "nm", "bit_depth": 16}),
                    encoding="utf-8")
            have_pil = True
        except Exception:
            have_pil = False
            (inp / "ctrl.json").write_text(json.dumps(
                {"physical_pixel_size": 0.108, "pixel_unit": "um", "bit_depth": 16}), encoding="utf-8")
        (inp / "figure.json").write_text(json.dumps({
            "samples": [{"name": "Ctrl", "file": "ctrl.tiff"}, {"name": "Treat", "file": "treat.tiff"}],
            "channels": [{"name": "DAPI", "color": "blue"}, {"name": "GFP", "color": "green"}],
            "scale_bar_um": 2}), encoding="utf-8")
        r = run(inp, out)
        assert (out / "figure.svg").exists() and (out / "figure_info.json").exists()
        infos = r["result"]["panels"]
        assert len(infos) == 4, infos
        assert abs(infos[0]["pixel_size_um"] - 0.108) < 1e-9, infos[0]
        # 2µm / 0.108µm/px = 18.52 原始像素；显示缩放 260/64
        assert abs(infos[0]["scale_bar_display_px"] - 2 / 0.108 * 260 / 64) < 0.01
        rng = r["result"]["display_ranges_by_channel"]
        assert rng["DAPI"] is not None
        if have_pil:
            assert (out / "figure.png").exists() and (out / "figure.pdf").exists()
            svg = (out / "figure.svg").read_text(encoding="utf-8")
            assert "<text" in svg and "2 µm" in svg
    print("make_figure.py --self-test OK")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    elif len(sys.argv) == 3:
        print(json.dumps(run(sys.argv[1], sys.argv[2])["result"]["columns"]))
    else:
        print(__doc__); sys.exit(2)
