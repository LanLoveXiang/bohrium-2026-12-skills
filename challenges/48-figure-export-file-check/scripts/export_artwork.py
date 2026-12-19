#!/usr/bin/env python3
"""科研图规范导出与文件检查（官方运行时脚本）。

用法: python3 export_artwork.py <要求.json> <作图脚本.py> <输出目录>
作图脚本提供 make_figure() 返回 matplotlib Figure。
输出: 按要求 file_name 导出的图文件（TIFF/PDF/EPS 等）、
      preflight.json（逐项 required/measured/pass + all_pass，实测真实文件）、
      result.json。
规则: 按物理尺寸/dpi/透明/压缩/颜色模式导出；预检数值来自对生成文件的
      实测读取（PIL 读栅格、解析 PDF MediaBox/字体、EPS BoundingBox）；
      无法实测的指标如实标 measured=null、pass=null，不谎报；
      matplotlib 缺失时如实记录 blocked，不伪造文件。
--self-test 用自造作图脚本+要求验证 TIFF 与 PDF 两条路径。
"""
import importlib.util, json, re, sys, tempfile
from pathlib import Path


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


def parse_req(req):
    file_name = str(find(req, [r"file_?name", r"文件名", r"output.*file"]) or "figure.tiff")
    fmt = str(find(req, [r"^format$", r"格式", r"file.*type"]) or Path(file_name).suffix.lstrip(".")).lower()
    fmt = {"jpg": "jpeg", "tif": "tiff"}.get(fmt, fmt)

    def dim(which):
        for unit, factor in (("mm", 1 / 25.4), ("cm", 1 / 2.54), ("inch", 1.0), ("in", 1.0)):
            v = find(req, [rf"{which}.*{unit}", rf"{unit}.*{which}"])
            if v is not None:
                try:
                    return float(v) * factor
                except (TypeError, ValueError):
                    pass
        v = find(req, [rf"^{which}$", rf"{which}.*size", rf"{'宽' if which=='width' else '高'}"])
        if v is not None:
            try:
                v = float(v)
                return v / 25.4 if v > 30 else v  # >30 视为 mm，否则英寸
            except (TypeError, ValueError):
                pass
        return None

    size = req.get("size") or req.get("dimensions") or req.get("physical_size")
    w_in = h_in = None
    if isinstance(size, (list, tuple)) and len(size) == 2:
        unit = str(find(req, [r"size.*unit", r"尺寸.*单位"]) or "mm").lower()
        f = {"mm": 1 / 25.4, "cm": 1 / 2.54, "inch": 1.0, "in": 1.0}.get(unit, 1 / 25.4)
        w_in, h_in = float(size[0]) * f, float(size[1]) * f
    else:
        w_in, h_in = dim("width"), dim("height")
    dpi = find(req, [r"^dpi$", r"resolution", r"分辨率"])
    return {"file_name": file_name, "format": fmt, "width_in": w_in, "height_in": h_in,
            "dpi": float(dpi) if dpi else None,
            "color_mode": str(find(req, [r"color.*mode", r"colour", r"颜色模式", r"色彩"]) or "").upper() or None,
            "compression": find(req, [r"compression", r"压缩"]),
            "transparent": find(req, [r"transparent", r"transparency", r"透明"]),
            "font": find(req, [r"font.*family", r"^font$", r"字体"]),
            "max_file_size_kb": find(req, [r"max.*file.*size", r"文件大小.*(上限|限制)", r"size.*limit"]),
            "min_line_width_pt": find(req, [r"min.*line.*width", r"最小线宽", r"line.*width"])}


def load_make_figure(script_path):
    spec = importlib.util.spec_from_file_location("artwork_script", script_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, "make_figure"):
        raise AttributeError("作图脚本未提供 make_figure()")
    return mod.make_figure


def measure(path, fmt):
    """实测生成文件。返回 dict，未知项为 None。"""
    m = {"exists": path.exists(), "file_size_bytes": path.stat().st_size if path.exists() else None,
         "format": None, "width_px": None, "height_px": None, "dpi": None,
         "color_mode": None, "width_mm": None, "height_mm": None,
         "fonts": None, "compression": None, "has_alpha": None}
    if not path.exists():
        return m
    head = path.read_bytes()[:4096]
    if fmt in ("tiff", "png", "jpeg"):
        try:
            from PIL import Image
            im = Image.open(path); im.load()
            m["format"] = (im.format or "").lower().replace("jpg", "jpeg")
            m["width_px"], m["height_px"] = im.size
            dpi = im.info.get("dpi")
            if dpi:
                m["dpi"] = round(float(dpi[0]), 1)
            m["color_mode"] = {"RGB": "RGB", "RGBA": "RGBA", "CMYK": "CMYK",
                               "L": "GRAYSCALE", "LA": "GRAYSCALE+ALPHA"}.get(im.mode, im.mode)
            m["has_alpha"] = im.mode in ("RGBA", "LA", "PA")
            m["compression"] = im.info.get("compression")
            if m["dpi"]:
                m["width_mm"] = round(im.size[0] / m["dpi"] * 25.4, 2)
                m["height_mm"] = round(im.size[1] / m["dpi"] * 25.4, 2)
        except Exception as e:
            m["measure_error"] = str(e)
    elif fmt == "pdf":
        m["format"] = "pdf" if head.startswith(b"%PDF") else None
        raw = path.read_bytes()
        mb = re.search(rb"MediaBox\s*\[\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*\]", raw)
        if mb:
            x0, y0, x1, y1 = (float(v) for v in mb.groups())
            m["width_mm"] = round((x1 - x0) / 72 * 25.4, 2)
            m["height_mm"] = round((y1 - y0) / 72 * 25.4, 2)
        fonts = sorted({f.decode("latin-1") for f in
                        re.findall(rb"/BaseFont\s*/([A-Za-z0-9+\-,]+)", raw)})
        m["fonts"] = fonts or None
        m["color_mode"] = "CMYK" if b"DeviceCMYK" in raw else ("RGB" if b"DeviceRGB" in raw else None)
    elif fmt in ("eps", "ps"):
        m["format"] = "eps" if head.startswith(b"%!PS") else None
        bb = re.search(rb"%%BoundingBox:\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", head)
        if bb:
            x0, y0, x1, y1 = (float(v) for v in bb.groups())
            m["width_mm"] = round((x1 - x0) / 72 * 25.4, 2)
            m["height_mm"] = round((y1 - y0) / 72 * 25.4, 2)
        raw = path.read_bytes()
        fonts = re.findall(rb"%%DocumentFonts:\s*(.+)", raw)
        fonts += re.findall(rb"/FontName\s*/([A-Za-z0-9+\-,]+)", raw)
        names = sorted({f.decode("latin-1").strip() for f in fonts if f.strip()})
        m["fonts"] = names or None
    return m


def run(req_path, script_path, out_dir):
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    req_raw = json.loads(Path(req_path).read_text(encoding="utf-8"))
    req = parse_req(req_raw)
    uncertainties, checks = [], []

    def check(name, required, measured, passed):
        checks.append({"item": name, "required": required, "measured": measured, "pass": passed})

    out_path = out_dir / req["file_name"]
    exported, export_error = False, None
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        if req["font"]:
            matplotlib.rcParams["font.family"] = str(req["font"])
        # 矢量字体保留为文本（Type42），便于核查字体信息
        matplotlib.rcParams["pdf.fonttype"] = 42
        matplotlib.rcParams["ps.fonttype"] = 42
        fig = load_make_figure(script_path)()
        if req["width_in"] and req["height_in"]:
            fig.set_size_inches(req["width_in"], req["height_in"])
        save_kw = {"format": req["format"]}
        if req["dpi"]:
            save_kw["dpi"] = req["dpi"]
        if req["transparent"] is not None:
            save_kw["transparent"] = bool(req["transparent"]) and \
                str(req["transparent"]).lower() not in ("false", "no", "0")
        if req["format"] == "tiff" and req["compression"]:
            comp = str(req["compression"]).lower()
            save_kw["pil_kwargs"] = {"compression": {"lzw": "tiff_lzw", "zip": "tiff_deflate",
                                                     "deflate": "tiff_deflate",
                                                     "none": "raw"}.get(comp, comp)}
        fig.savefig(out_path, **save_kw)
        plt.close(fig)
        exported = out_path.exists()
        # CMYK TIFF：matplotlib 输出 RGB，需 PIL 转换并如实记录
        if exported and req["format"] == "tiff" and req["color_mode"] == "CMYK":
            try:
                from PIL import Image
                im = Image.open(out_path)
                if im.mode != "CMYK":
                    dpi = im.info.get("dpi")
                    im.convert("CMYK").save(out_path, dpi=dpi,
                                            compression=save_kw.get("pil_kwargs", {}).get("compression", "raw"))
                    uncertainties.append("CMYK TIFF produced by PIL RGB->CMYK conversion after export")
            except Exception as e:
                uncertainties.append(f"CMYK conversion failed: {e}")
    except Exception as e:
        export_error = f"{type(e).__name__}: {e}"
        uncertainties.append(f"export failed, no file fabricated: {export_error}")

    m = measure(out_path, req["format"])
    check("file_exists", True, m["exists"], bool(m["exists"]))
    check("format", req["format"], m["format"],
          None if m["format"] is None else m["format"] == req["format"])
    if req["width_in"]:
        req_mm = round(req["width_in"] * 25.4, 2)
        check("width_mm", req_mm, m["width_mm"],
              None if m["width_mm"] is None else abs(m["width_mm"] - req_mm) <= 1.0)
    if req["height_in"]:
        req_mm = round(req["height_in"] * 25.4, 2)
        check("height_mm", req_mm, m["height_mm"],
              None if m["height_mm"] is None else abs(m["height_mm"] - req_mm) <= 1.0)
    if req["dpi"] and req["format"] in ("tiff", "png", "jpeg"):
        check("dpi", req["dpi"], m["dpi"],
              None if m["dpi"] is None else abs(m["dpi"] - req["dpi"]) <= 1.0)
    if req["color_mode"]:
        check("color_mode", req["color_mode"], m["color_mode"],
              None if m["color_mode"] is None else req["color_mode"] in str(m["color_mode"]))
    if req["compression"] and req["format"] == "tiff":
        check("compression", str(req["compression"]), m["compression"],
              None if m["compression"] is None else
              str(req["compression"]).lower() in str(m["compression"]).lower())
    if req["max_file_size_kb"]:
        limit = float(req["max_file_size_kb"]) * 1024
        check("file_size_bytes_max", limit, m["file_size_bytes"],
              None if m["file_size_bytes"] is None else m["file_size_bytes"] <= limit)
    if req["format"] in ("pdf", "eps"):
        check("fonts_present", "embedded/referenced font info", m["fonts"],
              None if m["fonts"] is None else len(m["fonts"]) > 0)
    if req["min_line_width_pt"] is not None:
        check("min_line_width_pt", req["min_line_width_pt"], None, None)
        uncertainties.append("min line width not measurable from exported file alone; "
                             "reported as unmeasured, not passed")
    all_pass = all(c["pass"] is True for c in checks) and exported
    preflight = {"file": req["file_name"], "checks": checks, "all_pass": all_pass,
                 "measured": m, "export_error": export_error}
    (out_dir / "preflight.json").write_text(
        json.dumps(preflight, ensure_ascii=False, indent=2), encoding="utf-8")
    result = {"case_id": req_raw.get("case_id"),
              "status": "completed" if all_pass else ("partial" if exported else "blocked"),
              "result": {"file": req["file_name"], "all_pass": all_pass,
                         "checks": checks, "measured": m},
              "evidence": [{"claim": "preflight values measured from generated file",
                            "source": req["file_name"], "locator": "preflight.json",
                            "quote_or_value": json.dumps(m, ensure_ascii=False)[:300]}],
              "uncertainties": uncertainties,
              "artifacts": ([req["file_name"]] if exported else []) + ["preflight.json"],
              "log": [f"export_artwork.py {req_path} {script_path} {out_dir}",
                      "rules: export-preflight-1.0"]}
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def self_test():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "art.py").write_text(
            "import matplotlib.pyplot as plt\n"
            "def make_figure():\n"
            "    fig, ax = plt.subplots()\n"
            "    ax.plot([0, 1, 2], [0, 1, 0.5], lw=1.5)\n"
            "    ax.set_xlabel('x'); ax.set_ylabel('y'); ax.set_title('Demo')\n"
            "    return fig\n", encoding="utf-8")
        try:
            import matplotlib  # noqa
            have_mpl = True
        except Exception:
            have_mpl = False
        (td / "req.json").write_text(json.dumps({
            "file_name": "figure.tiff", "format": "tiff", "width_mm": 85, "height_mm": 64,
            "dpi": 300, "color_mode": "RGB", "compression": "lzw"}), encoding="utf-8")
        r = run(td / "req.json", td / "art.py", td / "out")
        assert (td / "out" / "preflight.json").exists()
        if have_mpl:
            assert (td / "out" / "figure.tiff").exists(), r
            checks = {c["item"]: c for c in r["result"]["checks"]}
            assert checks["format"]["pass"] is True, checks
            assert checks["dpi"]["pass"] is True, checks
            assert checks["width_mm"]["pass"] is True, checks
            (td / "req2.json").write_text(json.dumps({
                "file_name": "figure.pdf", "format": "pdf",
                "width_mm": 170, "height_mm": 120}), encoding="utf-8")
            r2 = run(td / "req2.json", td / "art.py", td / "out2")
            assert (td / "out2" / "figure.pdf").exists()
            c2 = {c["item"]: c for c in r2["result"]["checks"]}
            assert c2["width_mm"]["pass"] is True, c2
        else:
            assert r["status"] == "blocked"
    print("export_artwork.py --self-test OK")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    elif len(sys.argv) == 4:
        print(json.dumps(run(sys.argv[1], sys.argv[2], sys.argv[3])["result"]["all_pass"]))
    else:
        print(__doc__); sys.exit(2)
