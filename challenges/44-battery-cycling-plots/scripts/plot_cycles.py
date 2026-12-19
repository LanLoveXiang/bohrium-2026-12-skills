#!/usr/bin/env python3
"""电池充放电与循环性能作图（官方运行时脚本）。

用法: python3 plot_cycles.py <数据.csv> <要求.json> <输出目录>
输出: figure.svg（比容量-循环 + 保持率/CE-循环双联，可编辑文本）、
      metrics.csv、result.json（逐循环指标可回溯到原始容量与配置口径）。
口径严格服从要求.json：活性物质量及单位、目标循环、保持率基准、
容量类型、库仑效率定义、目标图宽。缺失数据不补造，缺号/缺值如实列出。
纯标准库。--self-test 用自造合成 CSV+配置验证。
"""
import csv, json, math, re, sys, tempfile
from pathlib import Path
from xml.sax.saxutils import escape


def find_key(node, patterns):
    """在嵌套 dict 中按正则找第一个匹配键的值。"""
    if isinstance(node, dict):
        for k, v in node.items():
            if any(re.search(p, str(k), re.I) for p in patterns) and not isinstance(v, (dict, list)):
                return v
        for v in node.values():
            r = find_key(v, patterns)
            if r is not None:
                return r
    return None


def num(v):
    try:
        if v is None or str(v).strip() in ("", "-", "NA", "N/A", "null"):
            return None
        return float(str(v).replace(",", ""))
    except ValueError:
        return None


COL_PATTERNS = {
    "cycle": [r"cycle", r"循环"],
    "charge_cap": [r"charge.*capac", r"capac.*charge", r"充电.*容量", r"ch[_ ]?cap"],
    "discharge_cap": [r"discharge.*capac", r"capac.*discharge", r"放电.*容量", r"dch[_ ]?cap", r"dis[_ ]?cap"],
    "step": [r"step.*type", r"step$", r"工步", r"phase", r"mode"],
    "capacity": [r"^capac", r"容量", r"^cap\b"],
    "voltage": [r"volt", r"电压"],
}


def pick_col(fieldnames, kind):
    for pat in COL_PATTERNS[kind]:
        for f in fieldnames:
            if re.search(pat, f, re.I):
                return f
    return None


def parse_config(cfg):
    mass = num(find_key(cfg, [r"active.*mass", r"mass", r"活性物质.*质量", r"质量"]))
    mass_unit = str(find_key(cfg, [r"mass.*unit", r"质量.*单位"]) or "mg").lower()
    mass_g = None
    if mass:
        mass_g = mass / 1000.0 if mass_unit.startswith("mg") else mass
        if mass_unit.startswith("kg"):
            mass_g = mass * 1000.0
    target = find_key(cfg, [r"target.*cycle", r"目标循环", r"cycles?_to_plot", r"plot.*cycle"])
    baseline = find_key(cfg, [r"retention.*(base|reference|基准)", r"baseline.*cycle",
                              r"reference.*cycle", r"保持率.*基准", r"基准.*循环"])
    cap_type = str(find_key(cfg, [r"capacity.*type", r"容量类型", r"retention.*capacity"]) or "discharge").lower()
    ce_def = str(find_key(cfg, [r"coulombic", r"\bce\b.*def", r"库仑效率.*定义", r"efficiency.*def"]) or "").lower()
    width_mm = num(find_key(cfg, [r"width.*mm", r"图宽", r"figure.*width", r"^width$"]))
    cap_unit = str(find_key(cfg, [r"capacity.*unit", r"容量.*单位"]) or "").lower()
    return {"mass_g": mass_g, "mass_raw": mass, "mass_unit": mass_unit,
            "target_cycles": target, "baseline_cycle": int(baseline) if num(baseline) else None,
            "capacity_type": "charge" if "charge" in cap_type and "dis" not in cap_type else "discharge",
            "ce_definition": ce_def, "width_mm": width_mm or 170.0, "capacity_unit": cap_unit}


def read_cycles(csv_path):
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        sample = f.read(4096); f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",\t;")
        except csv.Error:
            dialect = csv.excel
        rows = list(csv.DictReader(f, dialect=dialect))
    if not rows:
        return {}, []
    fields = list(rows[0].keys())
    c_cycle = pick_col(fields, "cycle")
    c_ch, c_dis = pick_col(fields, "charge_cap"), pick_col(fields, "discharge_cap")
    c_step, c_cap = pick_col(fields, "step"), pick_col(fields, "capacity")
    cycles = {}
    if c_ch or c_dis:
        for r in rows:
            cyc = num(r.get(c_cycle)) if c_cycle else None
            if cyc is None:
                continue
            e = cycles.setdefault(int(cyc), {"cycle": int(cyc), "charge": None, "discharge": None})
            if c_ch and num(r.get(c_ch)) is not None:
                e["charge"] = num(r.get(c_ch))
            if c_dis and num(r.get(c_dis)) is not None:
                e["discharge"] = num(r.get(c_dis))
    elif c_step and c_cap:
        # 逐工步记录：每循环每方向取容量最大值（工步终点容量）
        for r in rows:
            cyc = num(r.get(c_cycle)) if c_cycle else None
            cap = num(r.get(c_cap))
            if cyc is None or cap is None:
                continue
            step = str(r.get(c_step) or "").lower()
            direction = None
            if re.search(r"discharge|放电|dch", step):
                direction = "discharge"
            elif re.search(r"charge|充电|ch\b", step):
                direction = "charge"
            if not direction:
                continue
            e = cycles.setdefault(int(cyc), {"cycle": int(cyc), "charge": None, "discharge": None})
            if e[direction] is None or cap > e[direction]:
                e[direction] = cap
    return cycles, fields


def svg_plot(metrics, cfg, specific):
    W = int(cfg["width_mm"] / 25.4 * 96)
    H, pad = 360, 46
    pw = (W - pad * 3) / 2
    unit = "mAh/g" if specific else "mAh"
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
           f'viewBox="0 0 {W} {H}" font-family="sans-serif" font-size="11">',
           f'<rect width="{W}" height="{H}" fill="white"/>']

    def panel(x0, title, series, ylabel):
        pts = [p for _, s in series for p in s if p[1] is not None]
        if not pts:
            out.append(f'<text x="{x0+pw/2}" y="{H/2}" text-anchor="middle">{escape(title)}: no data</text>')
            return
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        xmin, xmax = min(xs), max(xs)
        ymin, ymax = min(0.0, min(ys)), max(ys) * 1.08 or 1.0
        if xmax == xmin:
            xmax = xmin + 1
        def X(v): return x0 + (v - xmin) / (xmax - xmin) * pw
        def Y(v): return H - pad - (v - ymin) / (ymax - ymin) * (H - pad * 2)
        out.append(f'<text x="{x0+pw/2}" y="18" text-anchor="middle" font-weight="bold">{escape(title)}</text>')
        out.append(f'<line x1="{x0}" y1="{H-pad}" x2="{x0+pw}" y2="{H-pad}" stroke="black"/>')
        out.append(f'<line x1="{x0}" y1="{pad-14}" x2="{x0}" y2="{H-pad}" stroke="black"/>')
        for frac in (0, 0.5, 1.0):
            v = ymin + frac * (ymax - ymin)
            out.append(f'<text x="{x0-4}" y="{Y(v)+3}" text-anchor="end">{v:.0f}</text>')
            out.append(f'<line x1="{x0}" y1="{Y(v)}" x2="{x0+pw}" y2="{Y(v)}" stroke="#dddddd"/>')
        out.append(f'<text x="{x0}" y="{H-pad+16}">{xmin:g}</text>')
        out.append(f'<text x="{x0+pw}" y="{H-pad+16}" text-anchor="end">{xmax:g}</text>')
        out.append(f'<text x="{x0+pw/2}" y="{H-6}" text-anchor="middle">Cycle</text>')
        out.append(f'<text x="{x0-32}" y="{H/2}" text-anchor="middle" '
                   f'transform="rotate(-90 {x0-32} {H/2})">{escape(ylabel)}</text>')
        ly = pad - 2
        for (label, color), s in series:
            valid = [p for p in s if p[1] is not None]
            if len(valid) >= 2:
                d = " ".join(f"{X(p[0]):.1f},{Y(p[1]):.1f}" for p in valid)
                out.append(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="1.6"/>')
            for p in valid:
                out.append(f'<circle cx="{X(p[0]):.1f}" cy="{Y(p[1]):.1f}" r="2.4" fill="{color}">'
                           f'<title>cycle {p[0]}: {p[1]:.2f}</title></circle>')
            out.append(f'<line x1="{x0+pw-96}" y1="{ly}" x2="{x0+pw-78}" y2="{ly}" stroke="{color}" stroke-width="2"/>'
                       f'<text x="{x0+pw-74}" y="{ly+3}">{escape(label)}</text>')
            ly += 14

    panel(pad, f"Specific capacity ({unit})" if specific else f"Capacity ({unit})",
          [(("Charge", "#1f77b4"), [(m["cycle"], m["charge_specific"]) for m in metrics]),
           (("Discharge", "#d62728"), [(m["cycle"], m["discharge_specific"]) for m in metrics])],
          f"Capacity ({unit})")
    panel(pad * 2 + pw, "Retention & Coulombic efficiency",
          [(("Retention %", "#2ca02c"), [(m["cycle"], m["retention_pct"]) for m in metrics]),
           (("CE %", "#9467bd"), [(m["cycle"], m["ce_pct"]) for m in metrics])],
          "%")
    out.append("</svg>")
    return "\n".join(out)


def run(csv_path, cfg_path, out_dir):
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    cfg_raw = json.loads(Path(cfg_path).read_text(encoding="utf-8"))
    cfg = parse_config(cfg_raw)
    cycles, fields = read_cycles(csv_path)
    uncertainties = []
    already_specific = "mah/g" in cfg["capacity_unit"] or any("mah/g" in f.lower() for f in fields)
    specific = already_specific or cfg["mass_g"] is not None
    if not specific:
        uncertainties.append("active mass not in config and capacity not mAh/g; "
                             "plotting absolute capacity (mAh), not specific capacity")
    if not cycles:
        uncertainties.append(f"no cycle/capacity columns recognized in CSV fields {fields}")

    ordered = [cycles[k] for k in sorted(cycles)]
    # 目标循环过滤（配置指定时）
    target = cfg["target_cycles"]
    if isinstance(target, list) and target:
        keep = {int(t) for t in target if num(t) is not None}
        ordered = [c for c in ordered if c["cycle"] in keep] or ordered
    elif num(target):
        ordered = [c for c in ordered if c["cycle"] <= int(num(target))]

    def spec(v):
        if v is None:
            return None
        if already_specific or cfg["mass_g"] is None:
            return v
        return v / cfg["mass_g"]

    ce_charge_over_discharge = bool(re.search(
        r"charge\s*/\s*discharge|charge_over_discharge|充电\s*/\s*放电", cfg["ce_definition"]))
    ce_label = "charge/discharge" if ce_charge_over_discharge else "discharge/charge"
    if not cfg["ce_definition"]:
        uncertainties.append("CE definition not stated in config; used discharge/charge and labeled it")

    metrics = []
    for c in ordered:
        ch, dis = spec(c["charge"]), spec(c["discharge"])
        ce = None
        if ch and dis:
            ce = (ch / dis * 100) if ce_charge_over_discharge else (dis / ch * 100)
        metrics.append({"cycle": c["cycle"], "charge_raw": c["charge"],
                        "discharge_raw": c["discharge"], "charge_specific": ch,
                        "discharge_specific": dis, "ce_pct": ce, "retention_pct": None})
    cap_key = "charge_specific" if cfg["capacity_type"] == "charge" else "discharge_specific"
    baseline = cfg["baseline_cycle"]
    base_row = next((m for m in metrics if m["cycle"] == baseline and m[cap_key]), None)
    if base_row is None:
        base_row = next((m for m in metrics if m[cap_key]), None)
        if baseline is not None:
            uncertainties.append(f"baseline cycle {baseline} missing/empty; used first valid cycle "
                                 f"{base_row['cycle'] if base_row else None} and labeled it")
    if base_row:
        for m in metrics:
            if m[cap_key] is not None:
                m["retention_pct"] = m[cap_key] / base_row[cap_key] * 100
    present = {m["cycle"] for m in metrics}
    missing = [c for c in range(min(present), max(present) + 1) if c not in present] if present else []
    if missing:
        uncertainties.append(f"missing cycle numbers (not interpolated): {missing}")
    empty = [m["cycle"] for m in metrics if m["charge_raw"] is None or m["discharge_raw"] is None]
    if empty:
        uncertainties.append(f"cycles with missing charge/discharge capacity: {empty}")

    (out_dir / "figure.svg").write_text(svg_plot(metrics, cfg, specific), encoding="utf-8")
    with open(out_dir / "metrics.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["cycle", "charge_raw", "discharge_raw", "charge_specific_mAh_g",
                    "discharge_specific_mAh_g", "ce_pct", "retention_pct"])
        for m in metrics:
            w.writerow([m["cycle"], m["charge_raw"], m["discharge_raw"],
                        None if m["charge_specific"] is None else round(m["charge_specific"], 4),
                        None if m["discharge_specific"] is None else round(m["discharge_specific"], 4),
                        None if m["ce_pct"] is None else round(m["ce_pct"], 4),
                        None if m["retention_pct"] is None else round(m["retention_pct"], 4)])
    result = {
        "case_id": cfg_raw.get("case_id") if isinstance(cfg_raw, dict) else None,
        "status": "completed" if metrics and not uncertainties else "partial",
        "result": {"cycles_plotted": [m["cycle"] for m in metrics],
                   "missing_cycles": missing,
                   "active_mass_g": cfg["mass_g"], "already_specific_capacity": already_specific,
                   "capacity_type_for_retention": cfg["capacity_type"],
                   "baseline_cycle": base_row["cycle"] if base_row else None,
                   "ce_definition": ce_label, "figure_width_mm": cfg["width_mm"],
                   "metrics": metrics},
        "evidence": [{"claim": "per-cycle metrics recomputed from raw capacities",
                      "source": str(csv_path), "locator": "metrics.csv",
                      "quote_or_value": f"mass_g={cfg['mass_g']}, CE={ce_label}, "
                                        f"baseline={base_row['cycle'] if base_row else None}"}],
        "uncertainties": uncertainties,
        "artifacts": ["figure.svg", "metrics.csv"],
        "log": [f"plot_cycles.py {csv_path} {cfg_path} {out_dir}", "rules: battery-plot-1.0"],
    }
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def self_test():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "data.csv").write_text(
            "cycle,charge_capacity_mAh,discharge_capacity_mAh\n"
            "1,1.72,1.50\n2,1.56,1.52\n3,1.54,\n5,1.50,1.45\n", encoding="utf-8")
        (td / "req.json").write_text(json.dumps({
            "active_mass": 10, "active_mass_unit": "mg", "retention_baseline_cycle": 2,
            "capacity_type": "discharge", "coulombic_efficiency_definition": "discharge/charge",
            "figure_width_mm": 85}), encoding="utf-8")
        r = run(td / "data.csv", td / "req.json", td / "out")
        m = {x["cycle"]: x for x in r["result"]["metrics"]}
        assert abs(m[2]["discharge_specific"] - 152.0) < 1e-9, m[2]
        assert abs(m[2]["retention_pct"] - 100.0) < 1e-9
        assert abs(m[5]["retention_pct"] - 145 / 152 * 100) < 1e-9
        assert abs(m[1]["ce_pct"] - 150 / 172 * 100) < 1e-9
        assert r["result"]["missing_cycles"] == [4]
        assert m[3]["discharge_specific"] is None and m[3]["ce_pct"] is None
        assert "<svg" in (td / "out" / "figure.svg").read_text(encoding="utf-8")
    print("plot_cycles.py --self-test OK")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    elif len(sys.argv) == 4:
        print(json.dumps(run(sys.argv[1], sys.argv[2], sys.argv[3])["result"]["cycles_plotted"]))
    else:
        print(__doc__); sys.exit(2)
