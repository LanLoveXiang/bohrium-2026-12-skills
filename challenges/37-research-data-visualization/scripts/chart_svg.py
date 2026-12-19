#!/usr/bin/env python3
"""图表选型决策 + 标准库生成可编辑 SVG(柱状/折线/散点/直方图/箱线/热图,含误差线与图例)。
用法: python3 chart_svg.py --input examples/input.json --svg-out chart.svg
输入: {"question":{"x_type":"categorical|continuous|time","y_type":"continuous|count|proportion",
        "groups":2,"n_points":30,"show_uncertainty":true},
       "chart":{"type":"bar|line|scatter|histogram|box|heatmap","title":"...",
        "x_label":"...(含单位)","y_label":"...(含单位)","note":"图注短句(可选,写入图内)",
        "categories":["A","B"],"values":[1.2,2.3],"errors":[0.2,0.3],   # bar
        "x":[...],"y":[...],"y_err":[...],                              # line/scatter 单系列
        "series":[{"label":"组1","x":[...],"y":[...]}],                 # scatter/line 分组+图例
        "values":[...],"bins":20,                                       # histogram 原始值自动分箱
        "groups":[{"label":"A","values":[...]}],                        # box 原始值算四分位
        "matrix":[[0.1,...]],"row_labels":[...],"col_labels":[...]}}    # heatmap(如相关矩阵)
SVG 为文本可编辑: 坐标轴/刻度/误差线/数值标签齐全;柱状图纵轴强制从 0 起。
"""
import argparse, json, math, sys
from xml.sax.saxutils import escape

RULES_VERSION = "viz-rules-2.0"
COLORS = ["#4C78A8","#F58518","#54A24B","#E45756","#72B7B2","#B279A2","#EECA3B","#9D755D"]
W,H,ML,MR,MT,MB = 720,460,80,30,50,70

def choose_chart(q):
    x,y,g = q.get("x_type"), q.get("y_type"), q.get("groups",1)
    rec, warns = None, []
    if x=="categorical" and y in ("continuous","count","proportion"):
        rec="bar(柱状图,带误差线与原始点或 n 标注)"
        if q.get("n_points",99) <= 30: warns.append("样本小:柱上叠加原始数据点,避免只报均数掩盖分布")
    elif x=="time":
        rec="line(折线图,时间轴等距,缺失点断线不连)"
    elif x=="continuous" and y=="continuous":
        rec="scatter(散点图,可加拟合线并注明模型与 r/CI)"
    elif q.get("purpose")=="distribution" or (x=="continuous" and y in (None,"none")):
        rec="histogram/box(直方图看分布形态;分组比较用箱线+原始点)"
    elif q.get("purpose")=="correlation_matrix":
        rec="heatmap(相关矩阵热图,色标固定 -1..1 并标注 r)"
    elif x=="categorical" and y=="categorical":
        rec="heatmap/mosaic(热图或马赛克图),不用柱状堆叠硬套"
    else:
        rec="无法由决策表判定:补充变量类型后人工选型"
    if y=="proportion": warns.append("比例图须标注分母 n;类别多于 6 个禁用饼图,改横向柱状")
    if q.get("show_uncertainty"): warns.append("误差线须在图注声明是 SD/SE/95%CI,三者不可混用")
    if g and g>4: warns.append("分组>4:考虑分面(facet)而非同图多色堆叠")
    warns.append("柱状图纵轴必须从 0 起;截断轴仅限折线/散点且须显式标注")
    return {"recommended":rec,"warnings":warns,
            "checklist":["标题说明比较对象与单位","轴标签含单位","图注含 n 与误差线定义",
                         "颜色色盲友好且灰度可辨","数据来源与处理(剔除/变换)在图注声明"]}

def _scale(vmin,vmax):
    if vmin==vmax: vmax=vmin+1
    span=vmax-vmin; step=10**math.floor(math.log10(span/5))
    for m in (1,2,2.5,5,10):
        if span/(step*m)<=6: step*=m; break
    lo=math.floor(vmin/step)*step; hi=math.ceil(vmax/step)*step
    ticks=[]; v=lo
    while v<=hi+1e-9: ticks.append(round(v,10)); v+=step
    return lo,hi,ticks

def _frame(title,x_label,y_label):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
            '<rect width="100%" height="100%" fill="white"/>',
            f'<text x="{W/2}" y="28" text-anchor="middle" font-size="17" font-family="sans-serif">{escape(title)}</text>',
            f'<text x="{(ML+W-MR)/2}" y="{H-14}" text-anchor="middle" font-size="13" font-family="sans-serif">{escape(x_label)}</text>',
            f'<text x="20" y="{(MT+H-MB)/2}" text-anchor="middle" font-size="13" font-family="sans-serif" '
            f'transform="rotate(-90 20 {(MT+H-MB)/2})">{escape(y_label)}</text>']

def _y_axis(parts,lo,hi,ticks):
    ph=H-MT-MB
    for t in ticks:
        y=MT+ph-(t-lo)/(hi-lo)*ph
        parts.append(f'<line x1="{ML}" y1="{y:.1f}" x2="{W-MR}" y2="{y:.1f}" stroke="#e5e5e5"/>')
        parts.append(f'<text x="{ML-8}" y="{y+4:.1f}" text-anchor="end" font-size="11" font-family="sans-serif">{t:g}</text>')
    parts.append(f'<line x1="{ML}" y1="{MT}" x2="{ML}" y2="{H-MB}" stroke="#333"/>')
    parts.append(f'<line x1="{ML}" y1="{H-MB}" x2="{W-MR}" y2="{H-MB}" stroke="#333"/>')
    return lambda v: MT+ph-(v-lo)/(hi-lo)*ph

def bar_svg(spec):
    cats,vals = spec["categories"], spec["values"]
    errs = spec.get("errors") or [0]*len(vals)
    top=max(v+e for v,e in zip(vals,errs)); bot=min(0,min(v-e for v,e in zip(vals,errs)))
    lo,hi,ticks=_scale(bot,top*1.08 if top>0 else top)
    if bot>=0: lo=0.0; ticks=[t for t in ticks if t>=0] or [0,hi]
    parts=_frame(spec.get("title",""),spec.get("x_label",""),spec.get("y_label",""))
    Y=_y_axis(parts,lo,hi,ticks)
    pw=W-ML-MR; slot=pw/len(vals); bw=min(90,slot*0.55)
    colors=["#4C78A8","#F58518","#54A24B","#E45756","#72B7B2","#EECA3B"]
    for i,(c,v,e) in enumerate(zip(cats,vals,errs)):
        cx=ML+slot*i+slot/2; y0,y1=Y(max(lo,0) if lo<0 else 0),Y(v)
        parts.append(f'<rect x="{cx-bw/2:.1f}" y="{min(y0,y1):.1f}" width="{bw:.1f}" '
                     f'height="{abs(y0-y1):.1f}" fill="{colors[i%len(colors)]}"/>')
        if e:
            ye1,ye2=Y(v-e),Y(v+e)
            parts.append(f'<line x1="{cx:.1f}" y1="{ye1:.1f}" x2="{cx:.1f}" y2="{ye2:.1f}" stroke="#222" stroke-width="1.6"/>')
            for yy in (ye1,ye2):
                parts.append(f'<line x1="{cx-8:.1f}" y1="{yy:.1f}" x2="{cx+8:.1f}" y2="{yy:.1f}" stroke="#222" stroke-width="1.6"/>')
        parts.append(f'<text x="{cx:.1f}" y="{Y(v+e)-6:.1f}" text-anchor="middle" font-size="12" font-family="sans-serif">{v:g}</text>')
        if len(vals) > 6 or len(str(c)) > 10:
            parts.append(f'<text x="{cx:.1f}" y="{H-MB+16}" text-anchor="end" font-size="11" font-family="sans-serif" '
                         f'transform="rotate(-35 {cx:.1f} {H-MB+16})">{escape(str(c))}</text>')
        else:
            parts.append(f'<text x="{cx:.1f}" y="{H-MB+20}" text-anchor="middle" font-size="12" font-family="sans-serif">{escape(str(c))}</text>')
    _note(parts, spec)
    parts.append(f'<!-- rules {RULES_VERSION}; error bars as supplied; y-axis starts at {lo:g} -->')
    parts.append("</svg>"); return "\n".join(parts)

def xy_svg(spec,kind):
    xs,ys=spec["x"],spec["y"]; errs=spec.get("y_err") or [0]*len(ys)
    xlo,xhi,xt=_scale(min(xs),max(xs))
    ylo,yhi,yt=_scale(min(y-e for y,e in zip(ys,errs)),max(y+e for y,e in zip(ys,errs)))
    parts=_frame(spec.get("title",""),spec.get("x_label",""),spec.get("y_label",""))
    Y=_y_axis(parts,ylo,yhi,yt)
    pw=W-ML-MR; X=lambda v: ML+(v-xlo)/(xhi-xlo)*pw
    for t in xt:
        parts.append(f'<text x="{X(t):.1f}" y="{H-MB+20}" text-anchor="middle" font-size="11" font-family="sans-serif">{t:g}</text>')
    pts=[(X(x),Y(y)) for x,y in zip(xs,ys)]
    if kind=="line":
        parts.append('<polyline fill="none" stroke="#4C78A8" stroke-width="2.2" points="'
                     +" ".join(f"{a:.1f},{b:.1f}" for a,b in pts)+'"/>')
    for (px,py),e,y in zip(pts,errs,ys):
        if e:
            parts.append(f'<line x1="{px:.1f}" y1="{Y(y-e):.1f}" x2="{px:.1f}" y2="{Y(y+e):.1f}" stroke="#222"/>')
        parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="#4C78A8" stroke="white"/>')
    _note(parts, spec)
    parts.append(f'<!-- rules {RULES_VERSION}; n={len(xs)} -->'); parts.append("</svg>")
    return "\n".join(parts)

def _note(parts, spec):
    if spec.get("note"):
        parts.append(f'<text x="{ML}" y="{H-32}" font-size="11" fill="#444" '
                     f'font-family="sans-serif">{escape(str(spec["note"]))}</text>')

def _legend(parts, labels):
    x = W - MR - 150
    for i, lab in enumerate(labels):
        y = MT + 6 + i * 18
        parts.append(f'<rect x="{x}" y="{y-10}" width="12" height="12" fill="{COLORS[i%len(COLORS)]}"/>')
        parts.append(f'<text x="{x+17}" y="{y}" font-size="12" font-family="sans-serif">{escape(str(lab))}</text>')

def series_xy_svg(spec, kind):
    series = spec["series"]
    xs = [v for sr in series for v in sr["x"]]; ys = [v for sr in series for v in sr["y"]]
    xlo,xhi,xt = _scale(min(xs), max(xs)); ylo,yhi,yt = _scale(min(ys), max(ys))
    parts = _frame(spec.get("title",""), spec.get("x_label",""), spec.get("y_label",""))
    Y = _y_axis(parts, ylo, yhi, yt)
    pw = W-ML-MR; X = lambda v: ML+(v-xlo)/(xhi-xlo)*pw
    for t in xt:
        parts.append(f'<text x="{X(t):.1f}" y="{H-MB+20}" text-anchor="middle" font-size="11" font-family="sans-serif">{t:g}</text>')
    for i, sr in enumerate(series):
        col = COLORS[i % len(COLORS)]
        pts = [(X(x), Y(y)) for x, y in zip(sr["x"], sr["y"])]
        if kind == "line":
            parts.append(f'<polyline fill="none" stroke="{col}" stroke-width="2.2" points="'
                         + " ".join(f"{a:.1f},{b:.1f}" for a,b in pts) + '"/>')
        r = 4 if len(pts) <= 300 else 2.5
        for px, py in pts:
            parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{r}" fill="{col}" fill-opacity="0.75" stroke="white" stroke-width="0.5"/>')
    _legend(parts, [sr.get("label", f"series{i+1}") for i, sr in enumerate(series)])
    _note(parts, spec)
    parts.append(f'<!-- rules {RULES_VERSION}; series={len(series)} n={len(xs)} -->')
    parts.append("</svg>"); return "\n".join(parts)

def histogram_svg(spec):
    vals = [float(v) for v in spec["values"]]
    nb = int(spec.get("bins") or max(5, min(30, round(len(vals) ** 0.5))))
    lo_v, hi_v = min(vals), max(vals)
    if lo_v == hi_v: hi_v = lo_v + 1
    width = (hi_v - lo_v) / nb
    counts = [0] * nb
    for v in vals:
        counts[min(nb-1, int((v-lo_v)/width))] += 1
    lo,hi,ticks = _scale(0, max(counts)*1.1)
    parts = _frame(spec.get("title",""), spec.get("x_label",""), spec.get("y_label","Count"))
    Y = _y_axis(parts, 0.0, hi, [t for t in ticks if t >= 0])
    pw = W-ML-MR; slot = pw/nb
    for i, c in enumerate(counts):
        x = ML + slot*i
        parts.append(f'<rect x="{x+1:.1f}" y="{Y(c):.1f}" width="{slot-2:.1f}" '
                     f'height="{Y(0)-Y(c):.1f}" fill="{COLORS[0]}"/>')
        if i % max(1, nb//8) == 0:
            parts.append(f'<text x="{x+slot/2:.1f}" y="{H-MB+20}" text-anchor="middle" font-size="11" '
                         f'font-family="sans-serif">{lo_v+width*i:.4g}</text>')
    _note(parts, spec)
    parts.append(f'<!-- rules {RULES_VERSION}; histogram n={len(vals)} bins={nb} bin_width={width:.6g} counts={counts} -->')
    parts.append("</svg>"); return "\n".join(parts)

def _quantile(sorted_vals, q):
    if not sorted_vals: return float("nan")
    pos = q * (len(sorted_vals)-1); lo_i = int(pos); frac = pos - lo_i
    if lo_i+1 < len(sorted_vals):
        return sorted_vals[lo_i]*(1-frac) + sorted_vals[lo_i+1]*frac
    return sorted_vals[lo_i]

def box_svg(spec):
    groups = spec["groups"]; stats = []
    allv = []
    for g in groups:
        vs = sorted(float(v) for v in g["values"]); allv += vs
        q1, med, q3 = _quantile(vs,.25), _quantile(vs,.5), _quantile(vs,.75)
        iqr = q3-q1
        inside = [v for v in vs if q1-1.5*iqr <= v <= q3+1.5*iqr]
        out = [v for v in vs if v not in inside]
        stats.append((g.get("label",""), len(vs), q1, med, q3, min(inside), max(inside), out))
    lo,hi,ticks = _scale(min(allv), max(allv))
    parts = _frame(spec.get("title",""), spec.get("x_label",""), spec.get("y_label",""))
    Y = _y_axis(parts, lo, hi, ticks)
    pw = W-ML-MR; slot = pw/len(groups); bw = min(90, slot*0.5)
    for i,(lab,n,q1,med,q3,wlo,whi,out) in enumerate(stats):
        cx = ML + slot*i + slot/2; col = COLORS[i % len(COLORS)]
        parts.append(f'<rect x="{cx-bw/2:.1f}" y="{Y(q3):.1f}" width="{bw:.1f}" height="{Y(q1)-Y(q3):.1f}" '
                     f'fill="{col}" fill-opacity="0.55" stroke="#333"/>')
        parts.append(f'<line x1="{cx-bw/2:.1f}" y1="{Y(med):.1f}" x2="{cx+bw/2:.1f}" y2="{Y(med):.1f}" stroke="#111" stroke-width="2"/>')
        for wy in (wlo, whi):
            parts.append(f'<line x1="{cx:.1f}" y1="{Y(med):.1f}" x2="{cx:.1f}" y2="{Y(wy):.1f}" stroke="#333"/>')
            parts.append(f'<line x1="{cx-bw/4:.1f}" y1="{Y(wy):.1f}" x2="{cx+bw/4:.1f}" y2="{Y(wy):.1f}" stroke="#333"/>')
        for v in out:
            parts.append(f'<circle cx="{cx:.1f}" cy="{Y(v):.1f}" r="3" fill="none" stroke="#C0392B"/>')
        parts.append(f'<text x="{cx:.1f}" y="{H-MB+20}" text-anchor="middle" font-size="12" '
                     f'font-family="sans-serif">{escape(str(lab))} (n={n})</text>')
    _note(parts, spec)
    parts.append(f'<!-- rules {RULES_VERSION}; box whiskers=1.5IQR outliers circled -->')
    parts.append("</svg>"); return "\n".join(parts)

def _heat_color(v, vmin, vmax):
    # blue(-) -> white(0) -> red(+), v clipped to [vmin,vmax]
    t = 0.0 if vmax == vmin else max(0.0, min(1.0, (v-vmin)/(vmax-vmin)))
    if t < 0.5:
        r,g,b = int(49+ (247-49)*t*2), int(99+(247-99)*t*2), int(149+(247-149)*t*2)
    else:
        r,g,b = int(247-(247-165)*(t-0.5)*2), int(247-(247-15)*(t-0.5)*2), int(247-(247-21)*(t-0.5)*2)
    return f"rgb({r},{g},{b})"

def heatmap_svg(spec):
    m = spec["matrix"]; rows = spec.get("row_labels") or [str(i) for i in range(len(m))]
    cols = spec.get("col_labels") or [str(i) for i in range(len(m[0]))]
    flat = [float(v) for row in m for v in row]
    vmin, vmax = spec.get("vmin", min(flat)), spec.get("vmax", max(flat))
    parts = _frame(spec.get("title",""), spec.get("x_label",""), spec.get("y_label",""))
    pw, ph = W-ML-MR-70, H-MT-MB
    cw, ch = pw/len(cols), ph/len(rows)
    for i,row in enumerate(m):
        parts.append(f'<text x="{ML-8}" y="{MT+ch*i+ch/2+4:.1f}" text-anchor="end" font-size="11" '
                     f'font-family="sans-serif">{escape(str(rows[i]))}</text>')
        for j,v in enumerate(row):
            parts.append(f'<rect x="{ML+cw*j:.1f}" y="{MT+ch*i:.1f}" width="{cw-1:.1f}" height="{ch-1:.1f}" '
                         f'fill="{_heat_color(float(v),vmin,vmax)}"/>')
            if cw >= 34 and ch >= 16:
                parts.append(f'<text x="{ML+cw*j+cw/2:.1f}" y="{MT+ch*i+ch/2+4:.1f}" text-anchor="middle" '
                             f'font-size="10" font-family="sans-serif">{float(v):.2f}</text>')
    for j,c in enumerate(cols):
        cx = ML+cw*j+cw/2
        parts.append(f'<text x="{cx:.1f}" y="{H-MB+16}" text-anchor="end" font-size="11" font-family="sans-serif" '
                     f'transform="rotate(-35 {cx:.1f} {H-MB+16})">{escape(str(c))}</text>')
    # color scale legend
    lx = W-MR-55
    for k in range(20):
        v = vmin + (vmax-vmin)*k/19
        parts.append(f'<rect x="{lx}" y="{MT+ph-(k+1)*ph/20:.1f}" width="14" height="{ph/20+1:.1f}" fill="{_heat_color(v,vmin,vmax)}"/>')
    parts.append(f'<text x="{lx+18}" y="{MT+10}" font-size="11" font-family="sans-serif">{vmax:.2f}</text>')
    parts.append(f'<text x="{lx+18}" y="{MT+ph}" font-size="11" font-family="sans-serif">{vmin:.2f}</text>')
    _note(parts, spec)
    parts.append(f'<!-- rules {RULES_VERSION}; heatmap range {vmin:g}..{vmax:g} -->')
    parts.append("</svg>"); return "\n".join(parts)


def run(data):
    out={"rules_version":RULES_VERSION}
    if "question" in data: out["selection"]=choose_chart(data["question"])
    svg=None
    if "chart" in data:
        spec=data["chart"]; kind=spec.get("type","bar")
        if kind=="bar": svg=bar_svg(spec)
        elif kind=="histogram": svg=histogram_svg(spec)
        elif kind=="box": svg=box_svg(spec)
        elif kind=="heatmap": svg=heatmap_svg(spec)
        elif "series" in spec: svg=series_xy_svg(spec,kind)
        else: svg=xy_svg(spec,kind)
        out["chart_type"]=kind; out["svg_chars"]=len(svg)
    return out,svg

def self_test():
    sel=choose_chart({"x_type":"categorical","y_type":"continuous","n_points":12,"show_uncertainty":True})
    assert "bar" in sel["recommended"]
    svg=bar_svg({"title":"T<test>","x_label":"组","y_label":"均值","categories":["A","B"],
                 "values":[2.0,3.5],"errors":[0.3,0.4]})
    assert svg.startswith("<svg") and "&lt;test&gt;" in svg and svg.count("<rect")>=3
    svg2=xy_svg({"title":"S","x_label":"x","y_label":"y","x":[1,2,3],"y":[2,3,5],"y_err":[0.2,0.2,0.3]},"scatter")
    assert svg2.count("<circle")==3
    svg3=xy_svg({"title":"L","x_label":"t","y_label":"y","x":[0,1,2],"y":[1,2,1.5]},"line")
    assert "<polyline" in svg3
    svg4=series_xy_svg({"title":"G","x_label":"x","y_label":"y","series":[
        {"label":"A","x":[1,2],"y":[2,3]},{"label":"B","x":[1,2],"y":[3,5]}]},"scatter")
    assert svg4.count("<circle")==4 and ">A<" in svg4 and ">B<" in svg4
    svg5=histogram_svg({"title":"H","x_label":"v","values":[1,1,2,3,3,3,4,9],"bins":4})
    assert "histogram n=8" in svg5 and svg5.count("<rect")>=5
    svg6=box_svg({"title":"B","y_label":"y","groups":[
        {"label":"A","values":[1,2,3,4,100]},{"label":"B","values":[2,3,4,5,6]}]})
    assert "(n=5)" in svg6 and 'stroke="#C0392B"' in svg6  # outlier circled
    svg7=heatmap_svg({"title":"M","matrix":[[1,0.5],[0.5,1]],
                      "row_labels":["a","b"],"col_labels":["a","b"],"vmin":-1,"vmax":1})
    assert ">1.00<" in svg7 and "heatmap range -1..1" in svg7
    print("OK chart_svg self-test passed")

if __name__=="__main__":
    ap=argparse.ArgumentParser(); ap.add_argument("--input"); ap.add_argument("--svg-out")
    ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    if a.self_test: self_test(); sys.exit(0)
    if not a.input: ap.error("--input required (or --self-test)")
    with open(a.input,encoding="utf-8") as f: result,svg=run(json.load(f))
    if svg and a.svg_out:
        with open(a.svg_out,"w",encoding="utf-8") as f: f.write(svg+"\n")
        result["svg_out"]=a.svg_out
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if svg and not a.svg_out: print(svg)
