#!/usr/bin/env python3
"""生物实验样本计数与误差线（官方运行时脚本）。

用法: python3 make_plot.py <raw.csv> <design.json> <输出目录>
输出: figure.svg（个体点+中心值+误差线，文字可编辑）、figure.png(600dpi，
      matplotlib 可用时)、caption.txt（英文图注）、result.json。
统计口径服从 design.json：技术重复先聚合到独立个体；配对设计缺任一条件
的个体整体剔除；线性口径算术均值，对数口径 log10 尺度聚合统计后换回
原单位（几何均值、非对称误差）；误差线类型 SD/SEM/95%CI 按设计。
不额外做显著性检验。纯标准库 + matplotlib 可选。
--self-test 用自造合成 raw.csv+design.json 验证。
"""
import csv, json, math, re, statistics, sys, tempfile
from pathlib import Path
from xml.sax.saxutils import escape

T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365,
       8: 2.306, 9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145,
       15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086,
       21: 2.080, 22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060, 26: 2.056,
       27: 2.052, 28: 2.048, 29: 2.045, 30: 2.042}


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


def pick(fields, patterns):
    for pat in patterns:
        for f in fields:
            if re.search(pat, f, re.I):
                return f
    return None


def parse_design(design):
    groups = design.get("groups") or design.get("conditions") or design.get("group_order")
    if isinstance(groups, list):
        groups = [str(g.get("name") if isinstance(g, dict) else g) for g in groups]
    paired = find(design, [r"paired", r"配对"])
    err = str(find(design, [r"error.*bar", r"误差线", r"error.*type"]) or "sd").lower()
    if "sem" in err:
        err = "sem"
    elif "ci" in err or "confidence" in err:
        err = "ci95"
    else:
        err = "sd"
    scale = str(find(design, [r"scale", r"对数|log", r"口径"]) or "linear").lower()
    log_scale = "log" in scale or "对数" in scale or "geometric" in scale
    measure = str(find(design, [r"measure", r"measurement", r"指标", r"ylabel", r"y_label"]) or "Value")
    unit = str(find(design, [r"^unit$", r"单位"]) or "")
    cols = design.get("columns") if isinstance(design.get("columns"), dict) else {}
    return {"groups": groups, "paired": bool(paired) and str(paired).lower() not in ("false", "no", "0"),
            "error_bar": err, "log_scale": log_scale, "measure": measure, "unit": unit,
            "columns": cols}


def read_raw(csv_path, design):
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        sample = f.read(4096); f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",\t;")
        except csv.Error:
            dialect = csv.excel
        rows = list(csv.DictReader(f, dialect=dialect))
    if not rows:
        return [], []
    fields = list(rows[0].keys())
    cols = design["columns"]
    c_group = cols.get("group") or pick(fields, [r"group", r"condition", r"treatment", r"组别", r"条件"])
    c_subj = cols.get("subject") or pick(fields, [r"subject", r"individual", r"animal", r"sample.*id",
                                                  r"独立个体", r"个体", r"样本.*id", r"^id$"])
    c_tech = cols.get("technical_replicate") or pick(fields, [r"technical", r"tech.*rep", r"技术重复", r"replicate"])
    c_val = cols.get("value") or pick(fields, [r"^value", r"count", r"measurement", r"数值", r"计数", r"result"])
    if c_val is None:  # 兜底：最后一个可转数值的列
        for f in reversed(fields):
            if f not in (c_group, c_subj, c_tech):
                try:
                    float(rows[0][f]); c_val = f; break
                except (TypeError, ValueError):
                    continue
    records = []
    for i, r in enumerate(rows):
        try:
            v = float(str(r.get(c_val)).replace(",", ""))
        except (TypeError, ValueError):
            continue
        records.append({"group": str(r.get(c_group)) if c_group else "All",
                        "subject": str(r.get(c_subj)) if c_subj else f"row{i+1}",
                        "tech": str(r.get(c_tech)) if c_tech else "1", "value": v})
    return records, fields


def aggregate(records, design):
    """技术重复先聚合（对数口径在 log10 尺度），再按组统计。"""
    log_scale = design["log_scale"]
    per_subject = {}  # (group, subject) -> [values in working scale]
    dropped_nonpositive = 0
    for r in records:
        v = r["value"]
        if log_scale:
            if v <= 0:
                dropped_nonpositive += 1
                continue
            v = math.log10(v)
        per_subject.setdefault((r["group"], r["subject"]), []).append(v)
    subject_value = {k: statistics.fmean(vs) for k, vs in per_subject.items()}
    tech_counts = {k: len(vs) for k, vs in per_subject.items()}

    groups = design["groups"] or sorted({g for g, _ in subject_value})
    excluded_paired = []
    if design["paired"]:
        subjects = sorted({s for _, s in subject_value})
        keep = []
        for s in subjects:
            if all((g, s) in subject_value for g in groups):
                keep.append(s)
            else:
                excluded_paired.append(s)
        subject_value = {k: v for k, v in subject_value.items() if k[1] in keep}

    stats = []
    for g in groups:
        vals = [(s, subject_value[(g, s)]) for s in sorted({s for gg, s in subject_value if gg == g})]
        xs = [v for _, v in vals]
        n = len(xs)
        if n == 0:
            stats.append({"group": g, "n": 0, "subjects": [], "center": None,
                          "error_low": None, "error_high": None, "sd": None, "sem": None})
            continue
        mean = statistics.fmean(xs)
        sd = statistics.stdev(xs) if n > 1 else 0.0
        sem = sd / math.sqrt(n) if n > 1 else 0.0
        if design["error_bar"] == "sem":
            half = sem
        elif design["error_bar"] == "ci95":
            half = T95.get(n - 1, 1.96) * sem if n > 1 else 0.0
        else:
            half = sd
        if log_scale:
            center, lo, hi = 10 ** mean, 10 ** (mean - half), 10 ** (mean + half)
            points = [{"subject": s, "value": 10 ** v} for s, v in vals]
        else:
            center, lo, hi = mean, mean - half, mean + half
            points = [{"subject": s, "value": v} for s, v in vals]
        stats.append({"group": g, "n": n, "subjects": [s for s, _ in vals],
                      "points": points, "center": center, "error_low": lo, "error_high": hi,
                      "error_half_working_scale": half, "sd_working_scale": sd,
                      "sem_working_scale": sem,
                      "technical_replicates_per_subject":
                          {s: tech_counts.get((g, s), 1) for s, _ in vals}})
    return stats, excluded_paired, dropped_nonpositive


def svg_plot(stats, design):
    W, H, pad = 640, 420, 56
    vals = [p["value"] for s in stats for p in s.get("points", [])] + \
           [s["error_high"] for s in stats if s["error_high"] is not None]
    ymax = (max(vals) * 1.15) if vals else 1.0
    ymin = 0.0
    if design["log_scale"] and vals:
        ymin = min([p["value"] for s in stats for p in s.get("points", [])] +
                   [s["error_low"] for s in stats if s["error_low"]]) / 1.5
    def Y(v):
        if design["log_scale"]:
            lo, hi = math.log10(ymin), math.log10(ymax)
            return H - pad - (math.log10(max(v, ymin)) - lo) / (hi - lo) * (H - pad * 2)
        return H - pad - (v - ymin) / (ymax - ymin) * (H - pad * 2)
    slot = (W - pad * 2) / max(1, len(stats))
    ylabel = design["measure"] + (f" ({design['unit']})" if design["unit"] else "")
    err_label = {"sd": "mean ± SD", "sem": "mean ± SEM", "ci95": "mean ± 95% CI"}[design["error_bar"]]
    if design["log_scale"]:
        err_label = err_label.replace("mean", "geometric mean")
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
           f'font-family="sans-serif" font-size="12">', f'<rect width="{W}" height="{H}" fill="white"/>',
           f'<text x="{W/2}" y="20" text-anchor="middle" font-weight="bold">{escape(err_label)}</text>',
           f'<line x1="{pad}" y1="{H-pad}" x2="{W-pad}" y2="{H-pad}" stroke="black"/>',
           f'<line x1="{pad}" y1="{pad-10}" x2="{pad}" y2="{H-pad}" stroke="black"/>',
           f'<text x="16" y="{H/2}" text-anchor="middle" transform="rotate(-90 16 {H/2})">{escape(ylabel)}</text>']
    for frac in (0, 0.5, 1.0):
        if design["log_scale"]:
            v = 10 ** (math.log10(ymin) + frac * (math.log10(ymax) - math.log10(ymin)))
        else:
            v = ymin + frac * (ymax - ymin)
        out.append(f'<text x="{pad-5}" y="{Y(v)+4:.1f}" text-anchor="end">{v:.3g}</text>'
                   f'<line x1="{pad}" y1="{Y(v):.1f}" x2="{W-pad}" y2="{Y(v):.1f}" stroke="#dddddd"/>')
    centers = {}
    for i, s in enumerate(stats):
        cx = pad + slot * (i + 0.5)
        centers[s["group"]] = cx
        if s["center"] is not None:
            out.append(f'<line x1="{cx-slot*0.22:.1f}" y1="{Y(s["center"]):.1f}" '
                       f'x2="{cx+slot*0.22:.1f}" y2="{Y(s["center"]):.1f}" stroke="black" stroke-width="2.4"/>')
            out.append(f'<line x1="{cx:.1f}" y1="{Y(s["error_low"]):.1f}" x2="{cx:.1f}" '
                       f'y2="{Y(s["error_high"]):.1f}" stroke="black" stroke-width="1.6"/>')
            for cap in (s["error_low"], s["error_high"]):
                out.append(f'<line x1="{cx-9:.1f}" y1="{Y(cap):.1f}" x2="{cx+9:.1f}" '
                           f'y2="{Y(cap):.1f}" stroke="black" stroke-width="1.6"/>')
        for j, p in enumerate(s.get("points", [])):
            jitter = ((j % 5) - 2) * 7
            out.append(f'<circle cx="{cx+jitter:.1f}" cy="{Y(p["value"]):.1f}" r="4" '
                       f'fill="#1f77b4" fill-opacity="0.75"><title>{escape(p["subject"])}: '
                       f'{p["value"]:.4g}</title></circle>')
        out.append(f'<text x="{cx:.1f}" y="{H-pad+18}" text-anchor="middle">{escape(s["group"])}</text>')
        out.append(f'<text x="{cx:.1f}" y="{H-pad+34}" text-anchor="middle">n = {s["n"]}</text>')
    if design["paired"] and len(stats) >= 2:
        by_subject = {}
        for s in stats:
            for p in s.get("points", []):
                by_subject.setdefault(p["subject"], []).append((centers[s["group"]], p["value"]))
        for subj, pts in by_subject.items():
            if len(pts) >= 2:
                d = " ".join(f"{x:.1f},{Y(v):.1f}" for x, v in pts)
                out.append(f'<polyline points="{d}" fill="none" stroke="#999999" stroke-width="0.8"/>')
    out.append("</svg>")
    return "\n".join(out)


def run(csv_path, design_path, out_dir):
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    design_raw = json.loads(Path(design_path).read_text(encoding="utf-8"))
    design = parse_design(design_raw)
    records, fields = read_raw(csv_path, design)
    uncertainties = []
    if not records:
        uncertainties.append(f"no numeric records parsed from raw.csv fields {fields}")
    stats, excluded, dropped_np = aggregate(records, design)
    if excluded:
        uncertainties.append(f"paired design: subjects excluded for missing a condition: {excluded}")
    if dropped_np:
        uncertainties.append(f"log scale: {dropped_np} non-positive values excluded (log undefined)")
    for s in stats:
        if s["n"] == 1:
            uncertainties.append(f"group {s['group']}: n=1, error bar is zero-width by definition")
        if s["n"] == 0:
            uncertainties.append(f"group {s['group']}: no valid subjects")

    (out_dir / "figure.svg").write_text(svg_plot(stats, design), encoding="utf-8")
    artifacts = ["figure.svg", "caption.txt"]
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(6.4, 4.2))
        for i, s in enumerate(stats):
            if s["center"] is None:
                continue
            ax.errorbar(i, s["center"],
                        yerr=[[s["center"] - s["error_low"]], [s["error_high"] - s["center"]]],
                        fmt="none", ecolor="black", capsize=5, lw=1.6)
            ax.plot([i - 0.22, i + 0.22], [s["center"]] * 2, color="black", lw=2.4)
            for j, p in enumerate(s["points"]):
                ax.plot(i + ((j % 5) - 2) * 0.035, p["value"], "o", color="#1f77b4", alpha=0.75)
        if design["paired"]:
            by_subject = {}
            for i, s in enumerate(stats):
                for p in s.get("points", []):
                    by_subject.setdefault(p["subject"], []).append((i, p["value"]))
            for pts in by_subject.values():
                if len(pts) >= 2:
                    ax.plot([p[0] for p in pts], [p[1] for p in pts], color="#999999", lw=0.8)
        ax.set_xticks(range(len(stats)))
        ax.set_xticklabels([f"{s['group']}\nn = {s['n']}" for s in stats])
        ax.set_ylabel(design["measure"] + (f" ({design['unit']})" if design["unit"] else ""))
        if design["log_scale"]:
            ax.set_yscale("log")
        fig.tight_layout()
        fig.savefig(out_dir / "figure.png", dpi=600)
        plt.close(fig)
        artifacts.append("figure.png")
    except Exception as e:
        uncertainties.append(f"figure.png (600 dpi) not produced, matplotlib unavailable/failed: {e}")

    err_text = {"sd": "standard deviation (SD)", "sem": "standard error of the mean (SEM)",
                "ci95": "95% confidence interval"}[design["error_bar"]]
    center_text = "geometric mean" if design["log_scale"] else "arithmetic mean"
    ns = ", ".join(f"{s['group']}: n = {s['n']}" for s in stats)
    caption = (f"{design['measure']}"
               + (f" ({design['unit']})" if design["unit"] else "")
               + f" by group. Points show individual biological replicates "
                 f"(technical replicates were averaged within each individual before analysis); "
                 f"horizontal bars show the {center_text} and error bars show the {err_text}"
               + (" computed on the log10 scale and back-transformed to original units"
                  if design["log_scale"] else "")
               + f". Sample sizes ({ns}) count independent individuals"
               + ("; lines connect paired measurements from the same individual, and individuals "
                  "missing any condition were excluded" if design["paired"] else "")
               + ".\n")
    (out_dir / "caption.txt").write_text(caption, encoding="utf-8")

    result = {"case_id": design_raw.get("case_id"), "status": "completed" if not uncertainties else "partial",
              "result": {"design": {k: design[k] for k in ("paired", "error_bar", "log_scale",
                                                            "measure", "unit")},
                         "groups": stats, "excluded_paired_subjects": excluded,
                         "caption": caption.strip()},
              "evidence": [{"claim": "n counts independent individuals after technical-replicate aggregation",
                            "source": str(csv_path), "locator": "raw.csv",
                            "quote_or_value": ns}],
              "uncertainties": uncertainties, "artifacts": artifacts,
              "log": [f"make_plot.py {csv_path} {design_path} {out_dir}", "rules: bio-counting-1.0"]}
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def self_test():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "raw.csv").write_text(
            "group,subject,technical_replicate,value\n"
            "Control,A,1,10\nControl,A,2,12\nControl,B,1,14\nControl,C,1,16\n"
            "Treated,A,1,20\nTreated,A,2,22\nTreated,B,1,24\n", encoding="utf-8")
        (td / "design.json").write_text(json.dumps({
            "groups": ["Control", "Treated"], "paired": True, "error_bar": "sd",
            "scale": "linear", "measure": "Positive cells", "unit": "cells/field"}),
            encoding="utf-8")
        r = run(td / "raw.csv", td / "design.json", td / "out")
        g = {s["group"]: s for s in r["result"]["groups"]}
        # 配对剔除 C；A 技术重复先平均: Control A=11,B=14 -> mean 12.5
        assert g["Control"]["n"] == 2 and abs(g["Control"]["center"] - 12.5) < 1e-9, g
        assert abs(g["Treated"]["center"] - 22.5) < 1e-9
        assert r["result"]["excluded_paired_subjects"] == ["C"]
        assert "n = 2" in (td / "out" / "caption.txt").read_text(encoding="utf-8")
        assert "<svg" in (td / "out" / "figure.svg").read_text(encoding="utf-8")
        # 对数口径：几何均值
        (td / "raw2.csv").write_text(
            "group,subject,value\nG,a,10\nG,b,100\nG,c,1000\n", encoding="utf-8")
        (td / "design2.json").write_text(json.dumps(
            {"groups": ["G"], "error_bar": "sd", "scale": "log10"}), encoding="utf-8")
        r2 = run(td / "raw2.csv", td / "design2.json", td / "out2")
        assert abs(r2["result"]["groups"][0]["center"] - 100.0) < 1e-9
    print("make_plot.py --self-test OK")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    elif len(sys.argv) == 4:
        print(json.dumps([s["group"] for s in run(sys.argv[1], sys.argv[2], sys.argv[3])["result"]["groups"]]))
    else:
        print(__doc__); sys.exit(2)
