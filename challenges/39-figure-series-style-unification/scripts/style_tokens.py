#!/usr/bin/env python3
"""系列图风格令牌一致性检查 + 统一 SVG 样式表生成（纯标准库）。

输入 JSON 两种来源，可混用：
  1) figures: [{"id": "fig1", "tokens": {"palette": ["#1f77b4", ...],
        "font_family": "Arial", "font_size_pt": 9, "line_width_pt": 1.0,
        "axis_line_width_pt": 0.8, "marker": "o", "marker_size_pt": 5}}]
  2) svg_files: [{"id": "fig2", "path": "fig2.svg"}]  # 从可编辑 SVG 文本提取
        fill/stroke 颜色、font-family、font-size、stroke-width 实际取值
可选 target: 期望统一到的令牌字典；缺省时以各令牌的众数（并列取首次出现）为基准。
数值令牌容差 tolerance_pt（默认 0.05）。颜色先归一化（#rgb/#rrggbb/rgb()）再比较，
并报告与基准色的 RGB 欧氏距离，距离>0 即记偏差，不擅自把相近色判为相同。

用法:
  python3 style_tokens.py input.json --out-dir out
产出: out/style_report.json, out/unified_style.svg（可编辑样式表/色板）, out/unified_tokens.json
只检查与生成样式表，不改动任何原始图文件，不生成或伪造图片数据。
"""
import argparse, json, math, re, sys
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape

NUM_KEYS = ["font_size_pt", "line_width_pt", "axis_line_width_pt", "marker_size_pt"]
STR_KEYS = ["font_family", "marker"]
RULE_VERSION = "style-tokens-1.0"


def norm_color(c):
    c = str(c).strip().lower()
    m = re.fullmatch(r"#([0-9a-f]{3})", c)
    if m:
        return "#" + "".join(ch * 2 for ch in m.group(1))
    m = re.fullmatch(r"#([0-9a-f]{6})", c)
    if m:
        return "#" + m.group(1)
    m = re.fullmatch(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", c)
    if m:
        return "#%02x%02x%02x" % tuple(min(255, int(v)) for v in m.groups())
    return c  # 命名色等原样保留，小写比较


def color_dist(a, b):
    if not (re.fullmatch(r"#[0-9a-f]{6}", a) and re.fullmatch(r"#[0-9a-f]{6}", b)):
        return None
    return round(math.sqrt(sum((int(a[i:i+2], 16) - int(b[i:i+2], 16)) ** 2
                               for i in (1, 3, 5))), 2)


def extract_svg_tokens(text):
    """从 SVG 文本提取实际用到的风格取值（去重保序）。"""
    def uniq(vals):
        seen, out = set(), []
        for v in vals:
            if v not in seen:
                seen.add(v); out.append(v)
        return out
    colors = [norm_color(c) for c in re.findall(
        r'(?:fill|stroke)\s*[:=]\s*["\']?\s*(#[0-9a-fA-F]{3,6}|rgb\([^)]*\))', text)]
    colors = [c for c in colors if c not in ("#ffffff", "#000000")]  # 底色/默认黑单列不算系列色
    fams = uniq([f.strip().strip("'\"") for f in re.findall(
        r'font-family\s*[:=]\s*["\']?([^;"\']+)', text)])
    sizes = uniq([float(v) for v in re.findall(r'font-size\s*[:=]\s*["\']?([\d.]+)', text)])
    widths = uniq([float(v) for v in re.findall(r'stroke-width\s*[:=]\s*["\']?([\d.]+)', text)])
    return {"palette": uniq(colors), "font_families_seen": fams,
            "font_sizes_seen": sizes, "stroke_widths_seen": widths}


def mode_of(values):
    cnt = Counter(values)
    best = max(cnt.values())
    for v in values:  # 并列取首次出现，保证确定性
        if cnt[v] == best:
            return v
    return None


def check(data, base_dir="."):
    figs = []
    for f in data.get("figures", []):
        t = dict(f.get("tokens", {}))
        if "palette" in t:
            t["palette"] = [norm_color(c) for c in t["palette"]]
        figs.append({"id": f["id"], "source": "declared", "tokens": t})
    for f in data.get("svg_files", []):
        p = Path(base_dir) / f["path"]
        seen = extract_svg_tokens(p.read_text(encoding="utf-8"))
        t = {"palette": seen["palette"]}
        if len(seen["font_families_seen"]) == 1:
            t["font_family"] = seen["font_families_seen"][0]
        if len(seen["font_sizes_seen"]) == 1:
            t["font_size_pt"] = seen["font_sizes_seen"][0]
        if len(seen["stroke_widths_seen"]) == 1:
            t["line_width_pt"] = seen["stroke_widths_seen"][0]
        figs.append({"id": f["id"], "source": f"svg:{f['path']}", "tokens": t, "seen": seen})
    if not figs:
        raise ValueError("input must contain figures and/or svg_files")
    tol = float(data.get("tolerance_pt", 0.05))
    target = dict(data.get("target", {}))
    if "palette" in target:
        target["palette"] = [norm_color(c) for c in target["palette"]]

    # 基准：target 优先，否则众数
    baseline = {}
    for k in STR_KEYS + NUM_KEYS:
        if k in target:
            baseline[k] = target[k]
        else:
            vals = [f["tokens"][k] for f in figs if k in f["tokens"]]
            if vals:
                baseline[k] = mode_of(vals)
    if "palette" in target:
        baseline["palette"] = target["palette"]
    else:
        pals = [tuple(f["tokens"]["palette"]) for f in figs if f["tokens"].get("palette")]
        if pals:
            baseline["palette"] = list(mode_of(pals))

    deviations, missing = [], []
    for f in figs:
        t = f["tokens"]
        for k in STR_KEYS:
            if k not in t:
                if k in baseline:
                    missing.append({"figure": f["id"], "key": k,
                                    "note": "未声明/无法从SVG唯一提取，不假设其取值"})
            elif k in baseline and str(t[k]).strip().lower() != str(baseline[k]).strip().lower():
                deviations.append({"figure": f["id"], "key": k,
                                   "actual": t[k], "baseline": baseline[k]})
        for k in NUM_KEYS:
            if k not in t:
                if k in baseline:
                    missing.append({"figure": f["id"], "key": k,
                                    "note": "未声明/无法从SVG唯一提取，不假设其取值"})
            elif k in baseline and abs(float(t[k]) - float(baseline[k])) > tol:
                deviations.append({"figure": f["id"], "key": k, "actual": t[k],
                                   "baseline": baseline[k],
                                   "delta": round(float(t[k]) - float(baseline[k]), 4)})
        if "palette" in baseline:
            pal = t.get("palette", [])
            if not pal:
                missing.append({"figure": f["id"], "key": "palette", "note": "无系列色记录"})
            else:
                for i, base_c in enumerate(baseline["palette"]):
                    if i >= len(pal):
                        deviations.append({"figure": f["id"], "key": f"palette[{i}]",
                                           "actual": None, "baseline": base_c,
                                           "note": "系列色数量少于基准"})
                    elif pal[i] != base_c:
                        deviations.append({"figure": f["id"], "key": f"palette[{i}]",
                                           "actual": pal[i], "baseline": base_c,
                                           "rgb_distance": color_dist(pal[i], base_c)})
                for i in range(len(baseline["palette"]), len(pal)):
                    deviations.append({"figure": f["id"], "key": f"palette[{i}]",
                                       "actual": pal[i], "baseline": None,
                                       "note": "多出基准外系列色，确认是否为新增数据系列"})
        # SVG 内多字体/多字号本身即不一致信号
        seen = f.get("seen", {})
        for key, label in [("font_families_seen", "font_family"),
                           ("font_sizes_seen", "font_size_pt"),
                           ("stroke_widths_seen", "stroke_width")]:
            if len(seen.get(key, [])) > 1:
                deviations.append({"figure": f["id"], "key": label + "(within-svg)",
                                   "actual": seen[key], "baseline": baseline.get(label),
                                   "note": "单图内部出现多个取值，需逐元素核对是刻意分级还是漂移"})
    return {"rule_version": RULE_VERSION, "tolerance_pt": tol, "baseline": baseline,
            "figures_checked": [f["id"] for f in figs],
            "deviations": deviations, "missing": missing,
            "consistent": not deviations}


def stylesheet_svg(baseline):
    pal = baseline.get("palette", [])
    fam = escape(str(baseline.get("font_family", "sans-serif")))
    fs = float(baseline.get("font_size_pt", 9))
    lw = float(baseline.get("line_width_pt", 1.0))
    marker = escape(str(baseline.get("marker", "o")))
    rows = []
    y = 30
    rows.append(f'<text x="16" y="{y}" font-family="{fam}" font-size="14">Unified figure style sheet</text>')
    y += 14
    for i, c in enumerate(pal):
        y += 26
        rows.append(f'<rect x="16" y="{y-14}" width="34" height="16" fill="{escape(c)}"/>'
                    f'<line x1="60" y1="{y-6}" x2="130" y2="{y-6}" stroke="{escape(c)}" stroke-width="{lw}"/>'
                    f'<text x="140" y="{y}" font-family="{fam}" font-size="{fs}">series {i+1}: {escape(c)} marker={marker}</text>')
    y += 30
    spec = (f'font={baseline.get("font_family")} size={baseline.get("font_size_pt")}pt '
            f'line={baseline.get("line_width_pt")}pt axis={baseline.get("axis_line_width_pt")}pt '
            f'marker={baseline.get("marker")} marker_size={baseline.get("marker_size_pt")}pt')
    rows.append(f'<text x="16" y="{y}" font-family="{fam}" font-size="{fs}">{escape(spec)}</text>')
    h = y + 24
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<svg xmlns="http://www.w3.org/2000/svg" width="640" height="{h}" viewBox="0 0 640 {h}">\n'
            '<!-- editable style sheet generated from declared/extracted tokens; not figure data -->\n'
            + "\n".join(rows) + "\n</svg>\n")


def run(inp, out_dir):
    data = json.loads(Path(inp).read_text(encoding="utf-8"))
    report = check(data, base_dir=str(Path(inp).resolve().parent))
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    (out / "style_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "unified_tokens.json").write_text(
        json.dumps(report["baseline"], ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "unified_style.svg").write_text(stylesheet_svg(report["baseline"]), encoding="utf-8")
    return report


def self_test():
    import tempfile
    assert norm_color("#F00") == "#ff0000" and norm_color("rgb(31,119,180)") == "#1f77b4"
    assert color_dist("#ff0000", "#ff0000") == 0
    data = {"figures": [
        {"id": "fig1", "tokens": {"palette": ["#1f77b4", "#d62728"], "font_family": "Arial",
                                  "font_size_pt": 9, "line_width_pt": 1.0, "marker": "o"}},
        {"id": "fig2", "tokens": {"palette": ["#1F77B4", "#e377c2"], "font_family": "Times New Roman",
                                  "font_size_pt": 10.5, "line_width_pt": 1.02, "marker": "o"}},
        {"id": "fig3", "tokens": {"palette": ["#1f77b4", "#d62728"], "font_family": "Arial",
                                  "font_size_pt": 9, "line_width_pt": 1.0, "marker": "s"}}]}
    rep = check(data)
    keys = {(d["figure"], d["key"]) for d in rep["deviations"]}
    assert ("fig2", "palette[1]") in keys and ("fig2", "font_family") in keys
    assert ("fig2", "font_size_pt") in keys and ("fig3", "marker") in keys
    assert ("fig2", "line_width_pt") not in keys  # 容差内
    assert rep["baseline"]["font_family"] == "Arial" and not rep["consistent"]
    with tempfile.TemporaryDirectory() as td:
        svg = Path(td) / "a.svg"
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg">'
                       '<path stroke="#1f77b4" stroke-width="1.0" fill="none"/>'
                       '<text font-family="Arial" font-size="9">x</text></svg>', encoding="utf-8")
        inp = Path(td) / "in.json"
        inp.write_text(json.dumps({"svg_files": [{"id": "a", "path": "a.svg"}],
                                   "target": {"palette": ["#1f77b4"], "font_family": "Arial",
                                              "font_size_pt": 9, "line_width_pt": 1.0}}), encoding="utf-8")
        rep2 = run(str(inp), str(Path(td) / "out"))
        assert rep2["consistent"], rep2
        sheet = (Path(td) / "out" / "unified_style.svg").read_text(encoding="utf-8")
        assert "#1f77b4" in sheet and "Arial" in sheet
    print("style_tokens self-test OK")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", nargs="?")
    ap.add_argument("--out-dir", default="out")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test()
    elif a.input:
        r = run(a.input, a.out_dir)
        print(json.dumps({"consistent": r["consistent"],
                          "deviations": len(r["deviations"]),
                          "missing": len(r["missing"])}, ensure_ascii=False))
    else:
        ap.error("input required (or --self-test)")
