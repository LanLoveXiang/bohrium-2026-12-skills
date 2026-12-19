#!/usr/bin/env python3
"""曲线图片数据恢复与可编辑重绘（官方运行时脚本）。

用法: python3 digitize.py <图片> <meta.json> <输出目录>
输出: data.csv（表头固定 series,x,y）、figure.svg（文字可编辑、曲线/竖棒为
      真实矢量图元，绝不嵌入原位图）、result.json。
方法: meta.json 给坐标刻度/轴类型/轴名/系列名颜色类型；有 PIL 时在坐标框内
      按系列颜色距离提取像素，逐列取中位像素行，像素->数值标定（线性/对数/
      按坐标框高度比例）后重绘。无 PIL 或坐标框无法确定时只生成坐标骨架 SVG
      并在 result.json 如实标注曲线未恢复，data.csv 只有表头，不编造数据。
恢复值是估读，不等于原始测量记录。
--self-test 用自造合成曲线图验证颜色提取与标定。
"""
import csv, json, math, re, sys, tempfile
from pathlib import Path
from xml.sax.saxutils import escape

NAMED = {"red": (255, 0, 0), "blue": (0, 0, 255), "green": (0, 160, 0),
         "black": (0, 0, 0), "orange": (255, 140, 0), "purple": (140, 0, 200),
         "magenta": (255, 0, 200), "cyan": (0, 180, 200), "brown": (150, 80, 30),
         "gray": (128, 128, 128), "grey": (128, 128, 128)}


def parse_color(c):
    if isinstance(c, (list, tuple)) and len(c) == 3:
        return tuple(int(v) for v in c)
    if isinstance(c, str):
        s = c.strip().lower()
        if s in NAMED:
            return NAMED[s]
        m = re.fullmatch(r"#([0-9a-f]{6})", s)
        if m:
            h = m.group(1)
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
        m = re.fullmatch(r"rgb\((\d+),(\d+),(\d+)\)", s.replace(" ", ""))
        if m:
            return tuple(int(v) for v in m.groups())
    return None


def axis_cfg(meta, which):
    ax = {}
    for key in (f"{which}_axis", f"{which}Axis", which):
        if isinstance(meta.get(key), dict):
            ax = meta[key]; break
    ticks = ax.get("ticks") or ax.get("tick_values") or meta.get(f"{which}_ticks") or []
    rng = ax.get("range") or ax.get("limits") or meta.get(f"{which}_range")
    if not rng and ticks:
        rng = [min(ticks), max(ticks)]
    scale = str(ax.get("scale") or ax.get("type") or meta.get(f"{which}_scale") or "linear").lower()
    label = ax.get("label") or ax.get("name") or meta.get(f"{which}_label") or which
    return {"range": [float(rng[0]), float(rng[1])] if rng else None,
            "ticks": [float(t) for t in ticks], "scale": scale, "label": str(label)}


def plot_area(meta, img_w, img_h):
    for key in ("plot_area", "axes_bbox", "bbox", "plot_bbox", "axes_box"):
        v = meta.get(key)
        if isinstance(v, dict):
            try:
                return (float(v.get("left", v.get("x0"))), float(v.get("top", v.get("y0"))),
                        float(v.get("right", v.get("x1"))), float(v.get("bottom", v.get("y1"))))
            except (TypeError, ValueError):
                pass
        if isinstance(v, (list, tuple)) and len(v) == 4:
            return tuple(float(x) for x in v)
    # 标定点形式: calibration {x: [[px,val],[px,val]], y: [...]}
    cal = meta.get("calibration") or {}
    try:
        xs = sorted(p[0] for p in cal["x"]); ys = sorted(p[0] for p in cal["y"])
        return xs[0], ys[0], xs[-1], ys[-1]
    except Exception:
        return None


def detect_axes(img):
    """无 meta 坐标框时：找最长水平/垂直深色线作为轴线估计坐标框。"""
    w, h = img.size
    px = img.load()
    def dark(x, y):
        r, g, b = px[x, y][:3]
        return r < 90 and g < 90 and b < 90
    best_row, best_row_len = None, 0
    for y in range(h):
        run = 0
        for x in range(w):
            run = run + 1 if dark(x, y) else 0
            if run > best_row_len:
                best_row_len, best_row = run, y
    best_col, best_col_len = None, 0
    for x in range(w):
        run = 0
        for y in range(h):
            run = run + 1 if dark(x, y) else 0
            if run > best_col_len:
                best_col_len, best_col = run, x
    if best_row is None or best_col is None or best_row_len < w * 0.3 or best_col_len < h * 0.3:
        return None
    return float(best_col), 0.0, float(w - 1), float(best_row)


def map_value(frac, rng, scale):
    """frac: 0=轴最小端,1=最大端。"""
    lo, hi = rng
    if "log" in scale:
        return 10 ** (math.log10(lo) + frac * (math.log10(hi) - math.log10(lo)))
    return lo + frac * (hi - lo)


def extract_series(img, area, color, threshold=110):
    """逐列提取与系列颜色接近的像素行中位数 -> [(x_px, y_px)]。"""
    x0, y0, x1, y1 = [int(v) for v in area]
    px = img.load()
    pts = []
    for x in range(x0, x1 + 1):
        rows = []
        for y in range(y0, y1 + 1):
            r, g, b = px[x, y][:3]
            d = math.sqrt((r - color[0]) ** 2 + (g - color[1]) ** 2 + (b - color[2]) ** 2)
            if d < threshold:
                rows.append(y)
        if rows:
            rows.sort()
            pts.append((x, rows[len(rows) // 2]))
    # 抽稀到约 200 点，保留形状
    if len(pts) > 200:
        step = len(pts) / 200
        pts = [pts[int(i * step)] for i in range(200)]
    return pts


def run(image_path, meta_path, out_dir):
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    meta = json.loads(Path(meta_path).read_text(encoding="utf-8"))
    x_ax, y_ax = axis_cfg(meta, "x"), axis_cfg(meta, "y")
    series_cfg = meta.get("series") or meta.get("curves") or []
    if isinstance(series_cfg, dict):
        series_cfg = [{"name": k, **(v if isinstance(v, dict) else {"color": v})}
                      for k, v in series_cfg.items()]
    uncertainties, recovered = [], {}

    img, pil_ok = None, False
    try:
        from PIL import Image
        img = Image.open(image_path).convert("RGB")
        pil_ok = True
    except Exception as e:
        uncertainties.append(f"image cannot be opened / Pillow unavailable: {e}; "
                             "curve data NOT recovered, skeleton only")
    area = None
    if img is not None:
        area = plot_area(meta, img.width, img.height)
        if area is None:
            area = detect_axes(img)
            if area:
                uncertainties.append("plot area not in meta.json; estimated from axis lines, "
                                     "calibration approximate")
            else:
                uncertainties.append("plot area unknown and axis detection failed; "
                                     "curve data NOT recovered")
    if x_ax["range"] is None or y_ax["range"] is None:
        uncertainties.append("axis range/ticks missing in meta.json; values cannot be calibrated")
        area = None

    if img is not None and area and series_cfg:
        x0, y0, x1, y1 = area
        for s in series_cfg:
            name = str(s.get("name") or s.get("label") or "series")
            color = parse_color(s.get("color") or s.get("colour"))
            if color is None:
                uncertainties.append(f"series {name}: color missing/unparseable; skipped")
                continue
            pts_px = extract_series(img, area, color,
                                    threshold=float(s.get("color_threshold") or 110))
            if not pts_px:
                uncertainties.append(f"series {name}: no pixels matched color {color} in plot area")
                continue
            data_pts = []
            for px_x, px_y in pts_px:
                fx = (px_x - x0) / (x1 - x0) if x1 > x0 else 0
                fy = (y1 - px_y) / (y1 - y0) if y1 > y0 else 0
                if "proportion" in y_ax["scale"] or "ratio" in y_ax["scale"]:
                    yv = fy  # 按坐标框高度比例
                else:
                    yv = map_value(fy, y_ax["range"], y_ax["scale"])
                data_pts.append((map_value(fx, x_ax["range"], x_ax["scale"]), yv))
            recovered[name] = {"type": str(s.get("type") or s.get("chart_type") or "line").lower(),
                               "color": s.get("color"), "points": data_pts}

    with open(out_dir / "data.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["series", "x", "y"])
        for name, s in recovered.items():
            for x, y in s["points"]:
                w.writerow([name, f"{x:.6g}", f"{y:.6g}"])

    # 可编辑 SVG 重绘（真实矢量图元 + 文本，不嵌位图）
    W, H, pad = 720, 480, 64
    xr = x_ax["range"] or [0, 1]
    yr = y_ax["range"] or [0, 1]
    if "proportion" in y_ax["scale"]:
        yr = [0, 1]
    def X(v):
        if "log" in x_ax["scale"]:
            f = (math.log10(max(v, xr[0])) - math.log10(xr[0])) / (math.log10(xr[1]) - math.log10(xr[0]))
        else:
            f = (v - xr[0]) / (xr[1] - xr[0])
        return pad + f * (W - pad * 2)
    def Y(v):
        if "log" in y_ax["scale"]:
            f = (math.log10(max(v, yr[0])) - math.log10(yr[0])) / (math.log10(yr[1]) - math.log10(yr[0]))
        else:
            f = (v - yr[0]) / (yr[1] - yr[0])
        return H - pad - f * (H - pad * 2)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
           f'font-family="sans-serif" font-size="13">', f'<rect width="{W}" height="{H}" fill="white"/>',
           f'<rect x="{pad}" y="{pad}" width="{W-pad*2}" height="{H-pad*2}" fill="none" stroke="black"/>',
           f'<text x="{W/2}" y="{H-16}" text-anchor="middle">{escape(x_ax["label"])}</text>',
           f'<text x="18" y="{H/2}" text-anchor="middle" transform="rotate(-90 18 {H/2})">'
           f'{escape(y_ax["label"])}</text>']
    for t in (x_ax["ticks"] or [xr[0], (xr[0] + xr[1]) / 2, xr[1]]):
        svg.append(f'<text x="{X(t):.1f}" y="{H-pad+18}" text-anchor="middle">{t:g}</text>'
                   f'<line x1="{X(t):.1f}" y1="{H-pad}" x2="{X(t):.1f}" y2="{H-pad+5}" stroke="black"/>')
    for t in (y_ax["ticks"] or [yr[0], (yr[0] + yr[1]) / 2, yr[1]]):
        svg.append(f'<text x="{pad-6}" y="{Y(t)+4:.1f}" text-anchor="end">{t:g}</text>'
                   f'<line x1="{pad-5}" y1="{Y(t):.1f}" x2="{pad}" y2="{Y(t):.1f}" stroke="black"/>')
    ly = pad + 16
    for name, s in recovered.items():
        color = s["color"] if isinstance(s["color"], str) else "#333333"
        if "bar" in s["type"]:
            for x, y in s["points"][::max(1, len(s["points"]) // 40)]:
                svg.append(f'<rect x="{X(x)-2:.1f}" y="{Y(y):.1f}" width="4" '
                           f'height="{Y(yr[0])-Y(y):.1f}" fill="{escape(str(color))}"/>')
        else:
            d = " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in s["points"])
            svg.append(f'<polyline points="{d}" fill="none" stroke="{escape(str(color))}" stroke-width="2"/>')
        svg.append(f'<line x1="{W-pad-130}" y1="{ly}" x2="{W-pad-108}" y2="{ly}" '
                   f'stroke="{escape(str(color))}" stroke-width="2.4"/>'
                   f'<text x="{W-pad-102}" y="{ly+4}">{escape(name)}</text>')
        ly += 18
    if not recovered:
        svg.append(f'<text x="{W/2}" y="{H/2}" text-anchor="middle" fill="#888888">'
                   f'axes skeleton only — curve not recovered (see result.json)</text>')
    svg.append("</svg>")
    (out_dir / "figure.svg").write_text("\n".join(svg), encoding="utf-8")

    result = {"case_id": meta.get("case_id"),
              "status": "completed" if recovered and not uncertainties else "partial",
              "result": {"series_recovered": {k: len(v["points"]) for k, v in recovered.items()},
                         "plot_area_px": list(area) if area else None,
                         "x_axis": x_ax, "y_axis": y_ax,
                         "note": "recovered values are visual estimates, not original measurements"},
              "evidence": [{"claim": "pixel-to-value calibration from meta.json axes",
                            "source": str(meta_path), "locator": "x_axis/y_axis/series",
                            "quote_or_value": f"x{xr} y{yr} area={area}"}],
              "uncertainties": uncertainties, "artifacts": ["data.csv", "figure.svg"],
              "log": [f"digitize.py {image_path} {meta_path} {out_dir}", "rules: digitize-1.0"]}
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def self_test():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        try:
            from PIL import Image, ImageDraw
            img = Image.new("RGB", (400, 300), "white")
            d = ImageDraw.Draw(img)
            d.rectangle([50, 30, 370, 260], outline="black")
            # y = x/10, x in [0,10], y in [0,1]: 像素线从 (50,260) 到 (370,30)
            d.line([50, 260, 370, 30], fill=(255, 0, 0), width=3)
            img.save(td / "fig.png")
            have_pil = True
        except Exception:
            have_pil = False
            (td / "fig.png").write_bytes(b"not-an-image")
        (td / "meta.json").write_text(json.dumps({
            "x_axis": {"label": "Time (h)", "range": [0, 10], "ticks": [0, 5, 10], "scale": "linear"},
            "y_axis": {"label": "Signal", "range": [0, 1], "ticks": [0, 0.5, 1], "scale": "linear"},
            "plot_area": [50, 30, 370, 260],
            "series": [{"name": "treated", "color": "#ff0000", "type": "line"}]}), encoding="utf-8")
        r = run(td / "fig.png", td / "meta.json", td / "out")
        rows = list(csv.DictReader(open(td / "out" / "data.csv", encoding="utf-8")))
        svg = (td / "out" / "figure.svg").read_text(encoding="utf-8")
        assert "<text" in svg and "data:image" not in svg
        if have_pil:
            assert len(rows) > 50, len(rows)
            mid = min(rows, key=lambda row: abs(float(row["x"]) - 5))
            assert abs(float(mid["y"]) - 0.5) < 0.05, mid
            assert "<polyline" in svg
        else:
            assert rows == [] and r["status"] == "partial"
    print("digitize.py --self-test OK")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    elif len(sys.argv) == 4:
        print(json.dumps(run(sys.argv[1], sys.argv[2], sys.argv[3])["result"]["series_recovered"]))
    else:
        print(__doc__); sys.exit(2)
