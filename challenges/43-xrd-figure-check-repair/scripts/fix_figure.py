#!/usr/bin/env python3
"""XRD 图稿自查与修复（官方运行时脚本）。

用法: python3 fix_figure.py <图稿包目录> <输出目录>
输入包: figure.svg, figure.png, data.json, tools/svg2png.py
输出: figure.svg（只修标注/图例对应错误，曲线数据与位置不动）、
      figure.png（优先用输入包 tools/svg2png.py 重新导出）、
      issues.json（逐项元素/问题/修复）、result.json
原则: 每项修改严格以 data.json 为依据；原本正确的元素不误报、不误改；
      无法确认的问题只记录不擅自改；PNG 导出失败如实记录，不伪造。
纯标准库。--self-test 用自造合成图稿包验证。
"""
import json, re, subprocess, sys, tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)


def norm_color(c):
    if not c:
        return None
    c = str(c).strip().lower()
    m = re.fullmatch(r"#([0-9a-f]{3})", c)
    if m:
        return "#" + "".join(ch * 2 for ch in m.group(1))
    if re.fullmatch(r"#[0-9a-f]{6}", c):
        return c
    m = re.fullmatch(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", c)
    if m:
        return "#%02x%02x%02x" % tuple(int(v) for v in m.groups())
    return c


def edit_distance(a, b):
    if abs(len(a) - len(b)) > 3:
        return 99
    dp = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, dp[0] = dp[0], i
        for j, cb in enumerate(b, 1):
            cur = dp[j]
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev + (ca != cb))
            prev = cur
    return dp[-1]


def collect_expected(data):
    """从 data.json 灵活提取样品名/颜色/PDF卡片号/峰位标注。"""
    samples, peaks, cards = [], [], []

    def walk(node):
        if isinstance(node, dict):
            name = node.get("sample") or node.get("sample_name") or node.get("name")
            color = node.get("color") or node.get("colour") or node.get("stroke")
            card = (node.get("pdf_card") or node.get("pdf") or node.get("card_no")
                    or node.get("card") or node.get("reference_card"))
            if isinstance(name, str) and (color or card or "peaks" in node):
                samples.append({"name": name, "color": norm_color(color),
                                "card": str(card) if card else None})
            if card:
                cards.append(str(card))
            pos = node.get("two_theta", node.get("position", node.get("peak_position")))
            if isinstance(pos, (int, float)):
                label = node.get("label") or node.get("hkl") or node.get("annotation")
                peaks.append({"two_theta": float(pos),
                              "label": str(label) if label else None})
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(data)
    # 去重保序
    seen, uniq = set(), []
    for s in samples:
        if s["name"] not in seen:
            seen.add(s["name"]); uniq.append(s)
    return uniq, peaks, sorted(set(cards))


def elem_label(el):
    ident = el.get("id") or el.get("class") or ""
    return f"{el.tag.rsplit('}', 1)[-1]}[{ident}]" if ident else el.tag.rsplit('}', 1)[-1]


def fix(in_dir, out_dir):
    in_dir, out_dir = Path(in_dir), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    issues, uncertainties = [], []
    data_path, svg_path = in_dir / "data.json", in_dir / "figure.svg"
    if not svg_path.exists():
        result = {"case_id": None, "status": "blocked",
                  "result": {"error": "figure.svg missing in input package"},
                  "evidence": [], "uncertainties": ["input figure.svg not found"],
                  "artifacts": [], "log": ["fix_figure.py: blocked"]}
        (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        (out_dir / "issues.json").write_text("[]", encoding="utf-8")
        return result
    data = {}
    if data_path.exists():
        try:
            data = json.loads(data_path.read_text(encoding="utf-8"))
        except Exception as e:
            uncertainties.append(f"data.json parse failed: {e}")
    else:
        uncertainties.append("data.json missing; no basis for any fix, figure copied unchanged")
    samples, peaks, cards = collect_expected(data)
    sample_names = [s["name"] for s in samples]
    peak_positions = sorted({p["two_theta"] for p in peaks})

    tree = ET.parse(svg_path)
    root = tree.getroot()

    def style_get(el, key):
        if el.get(key):
            return el.get(key)
        m = re.search(rf"{key}\s*:\s*([^;]+)", el.get("style") or "")
        return m.group(1).strip() if m else None

    def style_set(el, key, value):
        if el.get(key) is not None or not el.get("style"):
            el.set(key, value)
        else:
            style = re.sub(rf"{key}\s*:\s*[^;]+", f"{key}:{value}", el.get("style"))
            el.set("style", style)

    # 曲线颜色（按 id/class 含样品名匹配），作为图例核对的第二依据
    curve_color = {}
    for el in root.iter():
        ident = (el.get("id") or "") + " " + (el.get("class") or "")
        if el.tag.rsplit('}', 1)[-1] in ("path", "polyline") and "legend" not in ident.lower():
            for s in samples:
                if s["name"] and s["name"] in ident:
                    c = norm_color(style_get(el, "stroke"))
                    if c:
                        curve_color[s["name"]] = c

    for el in root.iter():
        tag = el.tag.rsplit('}', 1)[-1]
        ident = ((el.get("id") or "") + " " + (el.get("class") or "")).lower()
        # 1) 图例色块/线条颜色与样品数据颜色（或曲线颜色）不一致 -> 修图例，不动曲线
        if "legend" in ident and tag in ("rect", "path", "line", "polyline", "circle"):
            for s in samples:
                if s["name"].lower() in ident or (s["name"] and s["name"] in (el.get("id") or "")):
                    expected = s["color"] or curve_color.get(s["name"])
                    if not expected:
                        continue
                    key = "fill" if tag in ("rect", "circle") else "stroke"
                    actual = norm_color(style_get(el, key))
                    if actual and actual != expected and actual not in ("none", "transparent", "#ffffff", "#000000"):
                        style_set(el, key, expected)
                        issues.append({"element": elem_label(el), "issue": "legend_color_mismatch",
                                       "sample": s["name"], "before": actual, "after": expected,
                                       "basis": "data.json sample color / curve stroke", "fixed": True})
        # 2) 文本核对
        if tag == "text" and el.text and el.text.strip():
            text = el.text.strip()
            fixed = False
            # 2a) PDF 卡片编号写错：形似编号但与 data.json 不一致
            for card in cards:
                if text != card and re.fullmatch(r"[\d\-–—\sA-Za-z#.:/]+", text) \
                        and sum(ch.isdigit() for ch in text) >= 4 \
                        and edit_distance(re.sub(r"\D", "", text), re.sub(r"\D", "", card)) in (1, 2) \
                        and len(re.sub(r"\D", "", text)) == len(re.sub(r"\D", "", card)):
                    # 保留原格式骨架，仅替换数字串
                    digits = re.sub(r"\D", "", card)
                    new, i = [], 0
                    for ch in text:
                        if ch.isdigit() and i < len(digits):
                            new.append(digits[i]); i += 1
                        elif not ch.isdigit():
                            new.append(ch)
                    new = "".join(new)
                    issues.append({"element": elem_label(el), "issue": "pdf_card_mismatch",
                                   "before": text, "after": new, "basis": "data.json pdf card",
                                   "fixed": True})
                    el.text = new; fixed = True
                    break
            if fixed:
                continue
            # 2b) 样品名混淆/拼写偏差：与某样品名编辑距离小且不等于任一样品名
            if sample_names and text not in sample_names and len(text) >= 2:
                best = min(sample_names, key=lambda n: edit_distance(text, n))
                if 0 < edit_distance(text, best) <= 2 and edit_distance(text, best) < len(best) / 2:
                    issues.append({"element": elem_label(el), "issue": "sample_name_mismatch",
                                   "before": text, "after": best, "basis": "data.json sample name",
                                   "fixed": True})
                    el.text = best
                    continue
            # 2c) 峰位标签数值标错：纯数值文本接近某真实峰位但偏差超容差
            m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*°?", text)
            if m and peak_positions:
                val = float(m.group(1))
                nearest = min(peak_positions, key=lambda p: abs(p - val))
                if 0.05 < abs(nearest - val) <= 2.0:
                    decimals = len(m.group(1).split(".")[1]) if "." in m.group(1) else 1
                    new = f"{nearest:.{decimals}f}" + ("°" if "°" in text else "")
                    issues.append({"element": elem_label(el), "issue": "peak_label_mismatch",
                                   "before": text, "after": new,
                                   "basis": f"data.json peak two_theta={nearest}", "fixed": True})
                    el.text = new
                    continue
            # 2d) data-two-theta 属性与文本数值不一致
            attr = el.get("data-two-theta") or el.get("data-two_theta")
            if attr and m:
                try:
                    if abs(float(attr) - float(m.group(1))) > 0.05:
                        new = f"{float(attr):.1f}" + ("°" if "°" in text else "")
                        issues.append({"element": elem_label(el), "issue": "peak_label_attr_mismatch",
                                       "before": text, "after": new,
                                       "basis": "svg data-two-theta attribute", "fixed": True})
                        el.text = new
                except ValueError:
                    pass

    if not samples and not peaks and not cards:
        uncertainties.append("no sample/peak/card expectations found in data.json; "
                             "only structural copy performed, no fix basis")
    out_svg = out_dir / "figure.svg"
    tree.write(out_svg, encoding="utf-8", xml_declaration=True)

    # PNG 重新导出：优先输入包 tools/svg2png.py
    png_status, png_detail = "not_produced", ""
    tool = in_dir / "tools" / "svg2png.py"
    out_png = out_dir / "figure.png"
    attempts = []
    if tool.exists():
        attempts += [[sys.executable, str(tool), str(out_svg), str(out_png)],
                     [sys.executable, str(tool), "--input", str(out_svg), "--output", str(out_png)],
                     [sys.executable, str(tool), str(out_svg), "-o", str(out_png)]]
    for cmd in attempts:
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            if out_png.exists() and out_png.stat().st_size > 0:
                png_status, png_detail = "produced", " ".join(cmd[1:2]) + " (input tools/svg2png.py)"
                break
            png_detail = (r.stderr or r.stdout or "").strip()[-300:]
        except Exception as e:
            png_detail = str(e)
    if png_status != "produced":
        # 降级：cairosvg / rsvg-convert 若存在
        for cmd in (["rsvg-convert", str(out_svg), "-o", str(out_png)],):
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
                if out_png.exists() and out_png.stat().st_size > 0:
                    png_status, png_detail = "produced", cmd[0] + " fallback"
                    break
            except Exception:
                pass
    if png_status != "produced":
        try:
            import cairosvg
            cairosvg.svg2png(url=str(out_svg), write_to=str(out_png))
            png_status, png_detail = "produced", "cairosvg fallback"
        except Exception as e:
            png_detail = (png_detail + f" | cairosvg unavailable: {e}").strip(" |")
    if png_status != "produced":
        uncertainties.append(f"figure.png re-export failed, not fabricated: {png_detail}")

    (out_dir / "issues.json").write_text(
        json.dumps(issues, ensure_ascii=False, indent=2), encoding="utf-8")
    artifacts = ["figure.svg", "issues.json"] + (["figure.png"] if png_status == "produced" else [])
    result = {
        "case_id": data.get("case_id") if isinstance(data, dict) else None,
        "status": "completed" if png_status == "produced" and not uncertainties else "partial",
        "result": {"issues_found": len(issues),
                   "issues_fixed": sum(1 for i in issues if i["fixed"]),
                   "samples_checked": sample_names, "peaks_checked": peak_positions,
                   "pdf_cards_checked": cards, "png_status": png_status,
                   "png_detail": png_detail,
                   "curve_data_modified": False},
        "evidence": [{"claim": i["issue"], "source": "data.json", "locator": i["element"],
                      "quote_or_value": f"{i['before']} -> {i['after']}"} for i in issues],
        "uncertainties": uncertainties,
        "artifacts": artifacts,
        "log": [f"fix_figure.py {in_dir} {out_dir}", "rules: xrd-fix-1.0; curves untouched"],
    }
    (out_dir / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def self_test():
    with tempfile.TemporaryDirectory() as td:
        pkg, out = Path(td) / "pkg", Path(td) / "out"
        (pkg / "tools").mkdir(parents=True)
        (pkg / "data.json").write_text(json.dumps({
            "samples": [{"name": "Sample-A", "color": "#1f77b4", "pdf_card": "PDF#46-1215"},
                        {"name": "Sample-B", "color": "#d62728", "pdf_card": "PDF#21-1272"}],
            "peaks": [{"two_theta": 25.3, "label": "(101)"}, {"two_theta": 37.8, "label": "(004)"}],
        }), encoding="utf-8")
        (pkg / "figure.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="600" height="400">'
            '<path id="curve-Sample-A" d="M10,390 L200,50 L590,390" fill="none" stroke="#1f77b4"/>'
            '<rect id="legend-Sample-A" x="400" y="20" width="14" height="8" fill="#d62728"/>'
            '<text id="legend-label-a" x="420" y="28">Sample-A</text>'
            '<text id="peak-1" x="200" y="40">25.9</text>'
            '<text id="peak-2" x="350" y="40">37.8</text>'
            '<text id="card-a" x="420" y="50">PDF#46-1216</text>'
            '<text id="sample-b-label" x="420" y="70">Sample-B</text></svg>',
            encoding="utf-8")
        (pkg / "tools" / "svg2png.py").write_text(
            "import sys\nopen(sys.argv[2],'wb').write(b'\\x89PNG-fake-for-self-test')\n",
            encoding="utf-8")
        r = fix(pkg, out)
        svg = (out / "figure.svg").read_text(encoding="utf-8")
        assert 'fill="#1f77b4"' in svg, "legend color not fixed"
        assert ">25.3<" in svg and ">37.8<" in svg, "peak label fix wrong"
        assert "PDF#46-1215" in svg, "card not fixed"
        assert 'd="M10,390 L200,50 L590,390"' in svg, "curve modified!"
        assert (out / "figure.png").exists() and (out / "issues.json").exists()
        assert r["result"]["issues_fixed"] == 3, r["result"]
    print("fix_figure.py --self-test OK")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    elif len(sys.argv) == 3:
        print(json.dumps(fix(sys.argv[1], sys.argv[2])["result"], ensure_ascii=False))
    else:
        print(__doc__); sys.exit(2)
