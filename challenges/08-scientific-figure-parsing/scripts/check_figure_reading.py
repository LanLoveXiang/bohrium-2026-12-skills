#!/usr/bin/env python3
"""Check a structured reading of a scientific figure. Stdlib only.

Input JSON schema:
{
  "figure_id": "Fig. 2", "type": "line|scatter|bar|...",
  "caption": str,
  "axes": {"x": {"label": str, "unit": str, "scale": "linear|log",
                 "min": num, "max": num},
           "y": {...}},
  "legend": ["series name", ...],
  "error_bars": {"present": bool, "meaning": "SD|SEM|95% CI|...", "n": int},
  "series": [{"name": str, "points": [
      {"x": num, "y": num, "x_err": num, "y_err": num,
       "reading_uncertainty": num,          // in y units, >=0
       "method": "exact_label|axis_interpolation|pixel_estimate|occluded"}]}]
}
Usage: python3 check_figure_reading.py input.json [--out report.json] [--strict]
       python3 check_figure_reading.py --self-test
"""
import argparse, json, sys
from collections import Counter

METHODS = {"exact_label", "axis_interpolation", "pixel_estimate", "occluded"}
# 相对读数不确定性超过此比例时必须显式标注为估读，不得当精确值使用
REL_UNCERTAINTY_FLAG = 0.05


def issue(level, code, locator, message):
    return {"level": level, "code": code, "locator": locator, "message": message}


def check_axis(axis, name, issues):
    loc = f"axes.{name}"
    if not isinstance(axis, dict):
        issues.append(issue("error", "axis_missing", loc, f"{name} 轴信息缺失")); return
    if not (axis.get("label") or "").strip():
        issues.append(issue("error", "axis_no_label", loc, f"{name} 轴无标签，读数无物理含义"))
    if not (axis.get("unit") or "").strip():
        issues.append(issue("warning", "axis_no_unit", loc,
                            f"{name} 轴无单位（无量纲须显式写 dimensionless，勿留空）"))
    scale = axis.get("scale", "linear")
    if scale not in ("linear", "log"):
        issues.append(issue("error", "axis_bad_scale", loc, f"{name} 轴 scale 无效: {scale!r}"))
    lo, hi = axis.get("min"), axis.get("max")
    if lo is None or hi is None:
        issues.append(issue("warning", "axis_no_range", loc, f"{name} 轴缺刻度范围，无法做越界校验"))
    elif not (isinstance(lo, (int, float)) and isinstance(hi, (int, float))) or lo >= hi:
        issues.append(issue("error", "axis_bad_range", loc, f"{name} 轴范围无效: {lo}..{hi}"))
    elif scale == "log" and lo <= 0:
        issues.append(issue("error", "log_axis_nonpositive", loc,
                            f"{name} 轴为 log 尺度但下限 {lo} <= 0，刻度读取必然有误"))


def validate(fig):
    issues = []
    if not isinstance(fig, dict):
        return {"ok": False, "issues": [issue("error", "not_object", "$", "输入必须是 JSON 对象")],
                "counts": {}, "uncertainty_annotations": []}
    if not fig.get("figure_id"):
        issues.append(issue("error", "missing_figure_id", "$.figure_id", "缺 figure_id"))
    if not (fig.get("caption") or "").strip():
        issues.append(issue("warning", "missing_caption", "$.caption",
                            "缺图注：误差线含义、样本量、统计方法常只在图注中"))
    axes = fig.get("axes") or {}
    for name in ("x", "y"):
        check_axis(axes.get(name), name, issues)

    series = fig.get("series") or []
    if not series:
        issues.append(issue("error", "no_series", "$.series", "未抽取到任何数据系列"))
    legend = [str(x) for x in (fig.get("legend") or [])]
    names = [str(s.get("name")) for s in series if isinstance(s, dict) and s.get("name")]
    for n, c in Counter(names).items():
        if c > 1:
            issues.append(issue("error", "duplicate_series", "$.series", f"系列名重复: {n}"))
    if legend:
        for n in sorted(set(names) - set(legend)):
            issues.append(issue("warning", "series_not_in_legend", "$.legend",
                                f"系列「{n}」不在图例中，核对颜色/线型对应关系"))
        for n in sorted(set(legend) - set(names)):
            issues.append(issue("error", "legend_without_series", "$.legend",
                                f"图例「{n}」无对应数据系列，整条曲线可能漏读"))
    elif len(series) > 1:
        issues.append(issue("warning", "no_legend_multi_series", "$.legend",
                            "多系列但未记录图例，系列归属不可核验"))

    eb = fig.get("error_bars") or {}
    if eb.get("present"):
        if not (eb.get("meaning") or "").strip():
            issues.append(issue("error", "error_bar_meaning_unknown", "$.error_bars",
                                "图中有误差线但含义未记录（SD/SEM/CI 不可互相冒充）"))
        if eb.get("n") is None:
            issues.append(issue("warning", "error_bar_no_n", "$.error_bars",
                                "误差线缺样本量 n，SEM 与 SD 无法换算"))
    annotations, n_points = [], 0
    for si, s in enumerate(series):
        if not isinstance(s, dict):
            issues.append(issue("error", "series_not_object", f"series[{si}]", "系列条目不是对象")); continue
        pts = s.get("points") or []
        if not pts:
            issues.append(issue("warning", "series_no_points", f"series[{si}]",
                                f"系列「{s.get('name')}」无数据点"))
        seen = Counter()
        for pi, pt in enumerate(pts):
            loc = f"series[{si}].points[{pi}]"
            n_points += 1
            if not isinstance(pt, dict) or pt.get("x") is None or pt.get("y") is None:
                issues.append(issue("error", "point_missing_xy", loc, "数据点缺 x 或 y")); continue
            seen[(pt["x"], pt["y"])] += 1
            for ax_name in ("x", "y"):
                ax = axes.get(ax_name) or {}
                v, lo, hi = pt[ax_name], ax.get("min"), ax.get("max")
                if isinstance(v, (int, float)) and lo is not None and hi is not None \
                        and not (lo <= v <= hi):
                    issues.append(issue("error", "point_out_of_range", loc,
                                        f"{ax_name}={v} 超出轴范围 {lo}..{hi}，多为刻度读错或单位换算错"))
                if ax.get("scale") == "log" and isinstance(v, (int, float)) and v <= 0:
                    issues.append(issue("error", "log_point_nonpositive", loc,
                                        f"log 轴上 {ax_name}={v} 不可能出现，检查是否把对数值当原值"))
            method = pt.get("method")
            if method not in METHODS:
                issues.append(issue("warning", "point_no_method", loc,
                                    f"读数方法未标注或无效: {method!r}，应为 {sorted(METHODS)} 之一"))
            unc = pt.get("reading_uncertainty")
            if unc is None:
                if method != "exact_label":
                    issues.append(issue("warning", "point_no_uncertainty", loc,
                                        "非标注读数缺 reading_uncertainty，估读值会被误当精确值"))
            elif not isinstance(unc, (int, float)) or unc < 0:
                issues.append(issue("error", "point_bad_uncertainty", loc,
                                    f"reading_uncertainty 无效: {unc!r}"))
            else:
                rel = unc / abs(pt["y"]) if pt["y"] else None
                flag = bool(rel is not None and rel > REL_UNCERTAINTY_FLAG)
                annotations.append({"locator": loc, "series": s.get("name"),
                                    "x": pt["x"], "y": pt["y"],
                                    "reading_uncertainty": unc,
                                    "relative_uncertainty": round(rel, 4) if rel is not None else None,
                                    "method": method,
                                    "label": "估读-高不确定性" if flag else
                                             ("标注值" if method == "exact_label" else "估读")})
                if flag:
                    issues.append(issue("warning", "high_reading_uncertainty", loc,
                                        f"相对读数不确定性 {rel:.1%} > {REL_UNCERTAINTY_FLAG:.0%}，"
                                        "结论中必须带 ± 区间，不得只报点值"))
            if eb.get("present") and pt.get("y_err") is None and pt.get("x_err") is None:
                issues.append(issue("warning", "point_no_error_value", loc,
                                    "图中有误差线但该点未记录误差值"))
            for k in ("x_err", "y_err"):
                if pt.get(k) is not None and (not isinstance(pt[k], (int, float)) or pt[k] < 0):
                    issues.append(issue("error", "point_bad_error", loc, f"{k} 无效: {pt[k]!r}"))
        for (x, y), c in seen.items():
            if c > 1:
                issues.append(issue("warning", "duplicate_point", f"series[{si}]",
                                    f"系列「{s.get('name')}」有点 ({x}, {y}) 重复 {c} 次"))
    errors = [i for i in issues if i["level"] == "error"]
    return {"ok": not errors,
            "counts": {"series": len(series), "points": n_points,
                       "errors": len(errors), "warnings": len(issues) - len(errors)},
            "issues": issues, "uncertainty_annotations": annotations}


def validate_table(tab, idx):
    issues=[]; loc=f"tables[{idx}]"
    if not isinstance(tab,dict): return [issue("error","table_not_object",loc,"表条目不是对象")]
    if not tab.get("table_id"): issues.append(issue("error","missing_table_id",loc,"缺 table_id(原表编号)"))
    if not (tab.get("caption") or "").strip(): issues.append(issue("warning","table_missing_caption",loc,"缺表题/表注:单位与脚注常只在表注"))
    cols=tab.get("columns") or []
    if not cols: issues.append(issue("error","table_no_columns",loc,"未登记列名(含单位)"))
    rows=tab.get("rows") or []
    if not rows: issues.append(issue("error","table_no_rows",loc,"未转录任何数据行"))
    for ri,row in enumerate(rows):
        if isinstance(row,(list,tuple)) and cols and len(row)!=len(cols):
            issues.append(issue("error","table_ragged_row",f"{loc}.rows[{ri}]",f"行有{len(row)}格,列定义{len(cols)}列,疑漏格/合并单元格未展开"))
        cells=row.values() if isinstance(row,dict) else (row if isinstance(row,(list,tuple)) else [])
        for ci,c in enumerate(cells):
            if c is None or (isinstance(c,str) and c.strip() in ("","?","待填","未填")):
                issues.append(issue("warning","table_empty_cell",f"{loc}.rows[{ri}]",f"第{ci}格为空/占位:原文确为空须写 null 并在脚注说明,不得猜填"))
    if tab.get("footnotes") is None: issues.append(issue("warning","table_no_footnotes_field",loc,"未登记脚注字段(无脚注须显式写 [])"))
    return issues

def validate_payload(data):
    """接受单图对象,或 {figures:[...],tables:[...],missing_figures:[...]}。"""
    if isinstance(data,dict) and ("figures" in data or "tables" in data):
        figs=[validate(f) for f in data.get("figures") or []]
        t_issues=[]
        for i,t in enumerate(data.get("tables") or []): t_issues+=validate_table(t,i)
        if not (data.get("figures") or []): t_issues.append(issue("error","no_figures","$.figures","未解析任何原图"))
        if data.get("tables") is None: t_issues.append(issue("warning","tables_field_absent","$.tables","未交代表格字段:全部原表为必做,无表须显式写 [] 并说明"))
        errors=sum(f["counts"].get("errors",0) for f in figs)+sum(1 for i in t_issues if i["level"]=="error")
        return {"ok":errors==0,"figures":figs,"table_issues":t_issues,
                "counts":{"figures":len(figs),"tables":len(data.get("tables") or []),
                          "points":sum(f["counts"].get("points",0) for f in figs),"errors":errors},
                "missing_figures_declared":data.get("missing_figures") or []}
    return validate(data)

def self_test():
    good = {"figure_id": "Fig. 1", "type": "line", "caption": "c",
            "axes": {"x": {"label": "Time", "unit": "h", "scale": "linear", "min": 0, "max": 10},
                     "y": {"label": "Yield", "unit": "%", "scale": "linear", "min": 0, "max": 100}},
            "legend": ["A"], "error_bars": {"present": True, "meaning": "SD", "n": 3},
            "series": [{"name": "A", "points": [
                {"x": 1, "y": 50, "y_err": 2, "reading_uncertainty": 1,
                 "method": "axis_interpolation"}]}]}
    r = validate(good)
    assert r["ok"] and r["uncertainty_annotations"][0]["label"] == "估读", r
    bad = {"figure_id": "Fig. 2",
           "axes": {"x": {"label": "", "scale": "log", "min": 0, "max": 10},
                    "y": {"label": "Y", "unit": "mg", "min": 0, "max": 10}},
           "legend": ["A", "B"], "error_bars": {"present": True},
           "series": [{"name": "A", "points": [
               {"x": -1, "y": 99, "reading_uncertainty": 20, "method": "pixel_estimate"},
               {"x": 2, "y": 5}]}]}
    codes = {i["code"] for i in validate(bad)["issues"]}
    for expected in ("axis_no_label", "log_axis_nonpositive", "legend_without_series",
                     "error_bar_meaning_unknown", "point_out_of_range",
                     "log_point_nonpositive", "high_reading_uncertainty",
                     "point_no_uncertainty", "point_no_error_value", "missing_caption"):
        assert expected in codes, (expected, codes)
    payload={"figures":[good],"tables":[{"table_id":"Table 1","caption":"基线特征","columns":["组别","n"],
      "rows":[["A",10],["B"]],"footnotes":[]}],"missing_figures":["Fig. 3 仅有图注,未给像素"]}
    pr=validate_payload(payload)
    assert pr["counts"]["tables"]==1 and any(i["code"]=="table_ragged_row" for i in pr["table_issues"]), pr
    assert pr["missing_figures_declared"], pr
    print("self-test OK: check_figure_reading")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", nargs="?", help="图表读数 JSON 路径")
    p.add_argument("--out", help="报告输出 JSON 路径（缺省打印到 stdout）")
    p.add_argument("--strict", action="store_true", help="有 error 时退出码为 1")
    p.add_argument("--self-test", action="store_true")
    a = p.parse_args(argv)
    if a.self_test:
        self_test(); return 0
    if not a.input:
        p.error("需要输入 JSON 路径，或使用 --self-test")
    with open(a.input, encoding="utf-8") as f:
        report = validate_payload(json.load(f))
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    else:
        print(text)
    return 1 if (a.strict and not report["ok"]) else 0


if __name__ == "__main__":
    sys.exit(main())
