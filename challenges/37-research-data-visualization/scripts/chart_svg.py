#!/usr/bin/env python3
"""图表选型决策 + 标准库生成可编辑 SVG(柱状/折线/散点/直方图/箱线/热图,含误差线与图例)。
用法: python3 chart_svg.py --input examples/input.json --svg-out chart.svg
输入: {"question":{"x_type":"categorical|continuous|time","y_type":"continuous|count|proportion",
        "groups":2,"n_points":30,"show_uncertainty":true},
       "chart":{"type":"bar|line|scatter|histogram|box|heatmap","title":"...",
        "x_label":"...(含单位)","y_label":"...(含单位)","note":"图注短句(可选,写入图内)",
        "categories":["A","B"],"values":[1.2,2.3],"errors":[0.2,0.3],   # bar
        "ns":[5,5],"error_definition":"SD",                              # bar 每组 n(图内标注)
        "significance":[{"pair":[0,1],"label":"p=0.03"}],                # bar 显著性括号(可选,须为实算检验)
        "x":[...],"y":[...],"y_err":[...],                              # line/scatter 单系列
        "series":[{"label":"组1","x":[...],"y":[...],"y_err":[...]}],   # scatter/line 分组+图例
        "values":[...],"bins":20,                                       # histogram 原始值自动分箱
        "groups":[{"label":"A","values":[...]}],                        # box 原始值算四分位
        "matrix":[[0.1,...]],"row_labels":[...],"col_labels":[...],
        "colorbar_label":"r"}}                                           # heatmap 色标标题含单位
SVG 为文本可编辑: 坐标轴/刻度/误差线/数值标签齐全;柱状图纵轴强制从 0 起。
配色为 Okabe-Ito 色盲友好色板,系列另以线型/标记形状区分,灰度打印可辨。
"""
import argparse, csv, hashlib, json, math, sys
from xml.sax.saxutils import escape

RULES_VERSION = "viz-rules-2.3"
# Okabe-Ito 色盲友好色板(去掉过浅的黄色以保灰度对比)
COLORS = ["#0072B2","#E69F00","#009E73","#D55E00","#56B4E9","#CC79A7","#000000","#7F7F7F"]
DASHES = ["", "7,4", "2,3", "10,3,2,3", "5,3,1,3", "12,4", "3,3", "8,3,3,3"]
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
    ns = spec.get("ns")
    sig = spec.get("significance") or []
    top=max(v+e for v,e in zip(vals,errs)); bot=min(0,min(v-e for v,e in zip(vals,errs)))
    scale_top = top*1.08 if top>0 else top
    if sig:  # 给显著性括号留头顶空间,避免压住数值标签
        scale_top = top + (top-bot)*0.16*(len(sig)) if top>bot else top+1
    lo,hi,ticks=_scale(bot,scale_top)
    if bot>=0: lo=0.0; ticks=[t for t in ticks if t>=0] or [0,hi]
    parts=_frame(spec.get("title",""),spec.get("x_label",""),spec.get("y_label",""))
    Y=_y_axis(parts,lo,hi,ticks)
    pw=W-ML-MR; slot=pw/len(vals); bw=min(90,slot*0.55)
    centers=[]
    for i,(c,v,e) in enumerate(zip(cats,vals,errs)):
        lab = f"{c} (n={ns[i]})" if ns else str(c)
        cx=ML+slot*i+slot/2; centers.append(cx); y0,y1=Y(max(lo,0) if lo<0 else 0),Y(v)
        parts.append(f'<rect x="{cx-bw/2:.1f}" y="{min(y0,y1):.1f}" width="{bw:.1f}" '
                     f'height="{abs(y0-y1):.1f}" fill="{COLORS[i%len(COLORS)]}"/>')
        if e:
            ye1,ye2=Y(v-e),Y(v+e)
            parts.append(f'<line x1="{cx:.1f}" y1="{ye1:.1f}" x2="{cx:.1f}" y2="{ye2:.1f}" stroke="#222" stroke-width="1.6"/>')
            for yy in (ye1,ye2):
                parts.append(f'<line x1="{cx-8:.1f}" y1="{yy:.1f}" x2="{cx+8:.1f}" y2="{yy:.1f}" stroke="#222" stroke-width="1.6"/>')
        parts.append(f'<text x="{cx:.1f}" y="{Y(v+e)-6:.1f}" text-anchor="middle" font-size="12" font-family="sans-serif">{v:g}</text>')
        if len(vals) > 6 or len(lab) > 12:
            parts.append(f'<text x="{cx:.1f}" y="{H-MB+16}" text-anchor="end" font-size="11" font-family="sans-serif" '
                         f'transform="rotate(-35 {cx:.1f} {H-MB+16})">{escape(lab)}</text>')
        else:
            parts.append(f'<text x="{cx:.1f}" y="{H-MB+20}" text-anchor="middle" font-size="12" font-family="sans-serif">{escape(lab)}</text>')
    for k,s in enumerate(sig):  # 显著性括号:label 须含实算检验/p 值,脚本只负责画对位置
        i,j = s["pair"]; yb = Y(top + (top-bot)*0.07*(k+1)) if top>bot else Y(top+0.5)
        x1,x2 = centers[i],centers[j]
        parts.append(f'<path d="M{x1:.1f},{yb+7:.1f} L{x1:.1f},{yb:.1f} L{x2:.1f},{yb:.1f} '
                     f'L{x2:.1f},{yb+7:.1f}" fill="none" stroke="#333" stroke-width="1.2"/>')
        parts.append(f'<text x="{(x1+x2)/2:.1f}" y="{yb-4:.1f}" text-anchor="middle" '
                     f'font-size="11" font-family="sans-serif">{escape(str(s["label"]))}</text>')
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
        parts.append(f'<polyline fill="none" stroke="{COLORS[0]}" stroke-width="2.2" points="'
                     +" ".join(f"{a:.1f},{b:.1f}" for a,b in pts)+'"/>')
    for (px,py),e,y in zip(pts,errs,ys):
        if e:
            parts.append(f'<line x1="{px:.1f}" y1="{Y(y-e):.1f}" x2="{px:.1f}" y2="{Y(y+e):.1f}" stroke="#222"/>')
        parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="{COLORS[0]}" stroke="white"/>')
    _note(parts, spec)
    parts.append(f'<!-- rules {RULES_VERSION}; n={len(xs)} -->'); parts.append("</svg>")
    return "\n".join(parts)

def _note_text(spec):
    """图内注记:note + 误差定义(图脱离图注被单独引用时也不丢定义)。"""
    note = str(spec.get("note") or "").strip()
    err_def = str(spec.get("error_definition") or "").strip()
    if err_def and err_def not in note:
        note = (note + "；" if note else "") + f"误差线：{err_def}"
    return note

def _note(parts, spec):
    note = _note_text(spec)
    if note:
        parts.append(f'<text x="{ML}" y="{H-32}" font-size="11" fill="#444" '
                     f'font-family="sans-serif">{escape(note)}</text>')

def _marker(parts, x, y, idx, col, r=4):
    """按系列序号换标记形状(圆/方/三角/菱形…),灰度下仍可区分系列。"""
    shape = idx % 4
    if shape == 0:
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{col}" fill-opacity="0.8" stroke="white" stroke-width="0.5"/>')
    elif shape == 1:
        parts.append(f'<rect x="{x-r:.1f}" y="{y-r:.1f}" width="{2*r:.1f}" height="{2*r:.1f}" fill="{col}" fill-opacity="0.8" stroke="white" stroke-width="0.5"/>')
    elif shape == 2:
        parts.append(f'<polygon points="{x:.1f},{y-r-1:.1f} {x-r-1:.1f},{y+r:.1f} {x+r+1:.1f},{y+r:.1f}" fill="{col}" fill-opacity="0.8" stroke="white" stroke-width="0.5"/>')
    else:
        parts.append(f'<polygon points="{x:.1f},{y-r-1:.1f} {x+r+1:.1f},{y:.1f} {x:.1f},{y+r+1:.1f} {x-r-1:.1f},{y:.1f}" fill="{col}" fill-opacity="0.8" stroke="white" stroke-width="0.5"/>')

def _legend(parts, labels):
    x = W - MR - 150
    for i, lab in enumerate(labels):
        y = MT + 6 + i * 18
        col = COLORS[i % len(COLORS)]
        dash = DASHES[i % len(DASHES)]
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        parts.append(f'<line x1="{x}" y1="{y-4}" x2="{x+22}" y2="{y-4}" stroke="{col}" '
                     f'stroke-width="2.2"{dash_attr}/>')
        _marker(parts, x+11, y-4, i, col, 3.5)
        parts.append(f'<text x="{x+27}" y="{y}" font-size="12" font-family="sans-serif">{escape(str(lab))}</text>')

def series_xy_svg(spec, kind):
    series = spec["series"]
    xs = [v for sr in series for v in sr["x"]]
    ylo_v = min(y-(sr.get("y_err") or [0]*len(sr["y"]))[k]
                for sr in series for k, y in enumerate(sr["y"]))
    yhi_v = max(y+(sr.get("y_err") or [0]*len(sr["y"]))[k]
                for sr in series for k, y in enumerate(sr["y"]))
    xlo,xhi,xt = _scale(min(xs), max(xs)); ylo,yhi,yt = _scale(ylo_v, yhi_v)
    parts = _frame(spec.get("title",""), spec.get("x_label",""), spec.get("y_label",""))
    Y = _y_axis(parts, ylo, yhi, yt)
    pw = W-ML-MR; X = lambda v: ML+(v-xlo)/(xhi-xlo)*pw
    for t in xt:
        parts.append(f'<text x="{X(t):.1f}" y="{H-MB+20}" text-anchor="middle" font-size="11" font-family="sans-serif">{t:g}</text>')
    for i, sr in enumerate(series):
        col = COLORS[i % len(COLORS)]
        pts = [(X(x), Y(y)) for x, y in zip(sr["x"], sr["y"])]
        if kind == "line":
            dash = DASHES[i % len(DASHES)]
            dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
            parts.append(f'<polyline fill="none" stroke="{col}" stroke-width="2.2"{dash_attr} points="'
                         + " ".join(f"{a:.1f},{b:.1f}" for a,b in pts) + '"/>')
        r = 4 if len(pts) <= 300 else 2.5
        errs = sr.get("y_err") or [0]*len(sr["y"])
        for (px, py), e, y in zip(pts, errs, sr["y"]):
            if e:
                parts.append(f'<line x1="{px:.1f}" y1="{Y(y-e):.1f}" x2="{px:.1f}" y2="{Y(y+e):.1f}" stroke="#222"/>')
            _marker(parts, px, py, i, col, r)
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
        out = [v for v in vs if not (q1-1.5*iqr <= v <= q3+1.5*iqr)]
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
    if spec.get("colorbar_label"):
        parts.append(f'<text x="{W-MR}" y="{MT-10}" text-anchor="end" font-size="11" '
                     f'font-family="sans-serif">{escape(str(spec["colorbar_label"]))}</text>')
    _note(parts, spec)
    parts.append(f'<!-- rules {RULES_VERSION}; heatmap range {vmin:g}..{vmax:g} -->')
    parts.append("</svg>"); return "\n".join(parts)


# ---- 输入校验(viz-rules-2.1):明确报错/警告,绝不静默截断或丢点 ----
def _nums(vals, name):
    if not isinstance(vals, (list, tuple)) or len(vals) == 0:
        raise ValueError(f"{name} 为空或非数组:无数据不出图,先查源数据/筛选条件")
    out = []
    for i, v in enumerate(vals):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"{name}[{i}] 非数值: {v!r}(类型混杂须在清洗阶段解析并计数,不得静默丢弃)")
        if math.isnan(v) or math.isinf(v):
            raise ValueError(f"{name}[{i}] 为 NaN/Inf:须按缺失口径处置并报剔除数,不得直接绘图")
        out.append(float(v))
    return out

def _check_errs(errs, n, name):
    if errs is None: return
    e = _nums(errs, name)
    if len(e) != n:
        raise ValueError(f"{name} 长度 {len(e)} 与数据长度 {n} 不一致:禁止截断/补零对齐")
    if any(v < 0 for v in e):
        raise ValueError(f"{name} 含负误差:误差量(SD/SE/CI 半宽)不得为负")

def validate_spec(spec):
    """返回 warnings 列表;硬错误 raise ValueError。"""
    kind = spec.get("type", "bar"); warns = []
    if kind not in ("bar", "line", "scatter", "histogram", "box", "heatmap"):
        raise ValueError(f"不支持的图型 type={kind!r}:只支持 bar/line/scatter/histogram/box/heatmap,"
                         "不得把其他图型静默画成散点")
    if spec.get("series") and kind not in ("line", "scatter"):
        raise ValueError(f"type={kind} 却给了 series:series 只用于 line/scatter,核对图型与数据结构")
    if not str(spec.get("title") or "").strip(): warns.append("缺标题:表E标题项不合格")
    elif len(str(spec["title"])) > 70: warns.append("标题过长(>70字):缩放到单栏会溢出,细节移入图注")
    for k in ("x_label", "y_label"):
        if len(str(spec.get(k) or "")) > 50:
            warns.append(f"{k} 过长(>50字):轴标目只留变量+单位,细节移入图注")
    for k in ("x_label", "y_label"):
        if kind != "heatmap" and not str(spec.get(k) or "").strip():
            warns.append(f"缺 {k}:轴标目与单位不合格")
    # 单位齐全：连续轴标签须带单位标记（括号/百分号/斜杠等）或本身是计数/比例量；
    # 分类轴（bar/box 的 x）豁免。无单位不是硬错误，但表E单位项不合格，须处置。
    import re as _re
    def _has_unit(label):
        s = str(label or "")
        return bool(_re.search(r"\(|（|\[|%|/|·|每|率|比例|频数|计数|count|n\s*=", s, _re.I))
    if kind != "heatmap" and str(spec.get("y_label") or "").strip() and not _has_unit(spec.get("y_label")):
        warns.append("y_label 未见单位标记:轴标签须含单位（如『评分（分）』），无量纲须在图注声明")
    if kind in ("scatter", "line", "histogram") and str(spec.get("x_label") or "").strip() \
            and not _has_unit(spec.get("x_label")):
        warns.append("x_label 未见单位标记:连续轴标签须含单位，无量纲须在图注声明")
    # 误差定义：带误差线必须声明 SD/SE/95%CI（error_definition 字段或 note 中写明）
    has_err = bool(spec.get("errors") or spec.get("y_err")
                   or any(sr.get("y_err") for sr in spec.get("series") or []
                          if isinstance(sr, dict)))
    err_def = str(spec.get("error_definition") or "")
    note = str(spec.get("note") or "")
    if has_err and not any(t in err_def + note for t in
                           ("SD", "SE", "CI", "标准差", "标准误", "置信区间")):
        warns.append("有误差线但未声明定义:chart_input 须写 error_definition（SD/SE/95%CI 三选一）")
    if err_def and not any(t in err_def for t in ("SD", "SE", "CI", "标准差", "标准误", "置信区间")):
        warns.append(f"error_definition={err_def!r} 不是 SD/SE/95%CI 之一:核对误差口径")
    log = str(spec.get("scale") or spec.get("y_scale") or "").lower() == "log"
    def log_check(vals, name):
        if log and any(v <= 0 for v in vals):
            raise ValueError(f"对数轴但 {name} 含非正值:禁止丢点取对数,改线性轴或声明平移常数")
    if kind == "bar":
        cats, vals = spec.get("categories"), _nums(spec.get("values"), "values")
        if not cats or len(cats) != len(vals):
            raise ValueError(f"categories 长度 {len(cats or [])} 与 values 长度 {len(vals)} 不一致:禁止截断对齐")
        _check_errs(spec.get("errors"), len(vals), "errors"); log_check(vals, "values")
        if len(set(map(str, cats))) != len(cats):
            raise ValueError("类别标签重复:图中元素与表F锚点无法一一对应,先聚合或改名,勿静默合并")
        ns = spec.get("ns")
        if ns is not None:
            if not isinstance(ns, (list, tuple)) or len(ns) != len(vals) \
                    or any(isinstance(n, bool) or not isinstance(n, int) or n <= 0 for n in ns):
                raise ValueError(f"ns 须为与 categories 等长的正整数列表,得到 {ns!r}")
        else:
            warns.append("未给 ns:柱图须标注每组 n(chart_input 写 ns),样本量是表E必备要素")
        for s in spec.get("significance") or []:
            pair = s.get("pair") if isinstance(s, dict) else None
            if not (isinstance(pair, (list, tuple)) and len(pair) == 2
                    and all(isinstance(i, int) and not isinstance(i, bool)
                            and 0 <= i < len(vals) for i in pair) and pair[0] != pair[1]):
                raise ValueError(f"significance.pair 须为两个不同的类别下标,得到 {s!r}")
            if not str(s.get("label") or "").strip():
                raise ValueError("significance 缺 label:须写实算检验与精确 p,禁止只标星号无依据")
        if len(vals) == 1: warns.append("单类别:只报该组分布与 n,不做组间比较表述")
        if all(v == vals[0] for v in vals): warns.append("零方差/常量:误差与轴范围须声明,相关无定义")
        if any(v < 0 for v in vals): warns.append("负值柱图:纵轴须含负区、0 线可见、图注说明负值含义")
    elif kind == "histogram":
        vals = _nums(spec.get("values"), "values"); log_check(vals, "values")
        bins = spec.get("bins")
        if bins is not None and (isinstance(bins, bool) or not isinstance(bins, int)
                                 or not 1 <= bins <= 100):
            raise ValueError(f"bins 须为 1..100 的整数,得到 {bins!r}")
        if bins and bins > len(vals):
            warns.append(f"bins={bins} 多于样本量 n={len(vals)}:多数箱为空,改小分箱并声明口径")
        if len(set(vals)) == 1: warns.append("零方差:直方图退化为单箱,改报常量值与 n")
        if len(vals) > 10000: warns.append(f"超大样本 n={len(vals)}:声明分箱口径,聚合报全量 n")
    elif kind == "box":
        groups = spec.get("groups")
        if not groups: raise ValueError("groups 为空:无分组不出箱线图")
        for g in groups:
            vs = _nums(g.get("values"), f"groups[{g.get('label','?')}].values")
            if len(vs) < 3: warns.append(f"组 {g.get('label','?')} n={len(vs)}<3:只呈现原始点,不画误差/不做检验")
            if len(set(vs)) == 1: warns.append(f"组 {g.get('label','?')} 零方差:箱体退化,须声明")
        labs = [str(g.get("label") or "").strip() for g in groups]
        if any(not lab for lab in labs):
            raise ValueError("box 有分组缺 label:图例/类别与表F锚点无法对应,补 label 后再出图")
        if len(set(labs)) != len(labs):
            raise ValueError("box 分组标签重复:核对重复列/类别映射,图中元素须一一对应")
    elif kind == "heatmap":
        m = spec.get("matrix")
        if not m or not all(isinstance(r, (list, tuple)) and r for r in m):
            raise ValueError("matrix 为空或含空行:无数据不出热图")
        widths = {len(r) for r in m}
        if len(widths) != 1:
            raise ValueError(f"热图矩阵不齐:各行长度 {sorted(widths)},禁止补齐/截断")
        for i, r in enumerate(m): _nums(r, f"matrix[{i}]")
        for key, n in (("row_labels", len(m)), ("col_labels", len(m[0]))):
            if spec.get(key) is not None and len(spec[key]) != n:
                raise ValueError(f"{key} 长度 {len(spec[key])} 与矩阵维度 {n} 不一致")
            if spec.get(key) is None:
                warns.append(f"缺 {key}:热图行列须标变量名,序号标签无法核对")
            elif len(set(map(str, spec[key]))) != n:
                raise ValueError(f"{key} 标签重复:矩阵行列与表F锚点无法一一对应")
        if not str(spec.get("colorbar_label") or "").strip():
            warns.append("缺 colorbar_label:色标须标量名与单位(如 r、相关系数),表E色标项不合格")
        flat = [float(v) for r in m for v in r]
        vmin, vmax = spec.get("vmin"), spec.get("vmax")
        if vmin is not None and vmax is not None and vmin >= vmax:
            raise ValueError(f"色标范围无效 vmin={vmin} >= vmax={vmax}")
        if (vmin is not None and min(flat) < vmin) or (vmax is not None and max(flat) > vmax):
            warns.append("数据超出色标范围将被裁色:声明裁色格数或扩色标(相关矩阵固定 -1..1 除外须注明)")
    elif "series" in spec:
        if not spec["series"]: raise ValueError("series 为空:无系列不出图")
        labels = [str(sr.get("label") or "").strip() for sr in spec["series"]]
        if any(not lab for lab in labels):
            raise ValueError("series 有系列缺 label:图例无法对应分组，补 label 后再出图")
        if len(set(labels)) != len(labels):
            raise ValueError(f"series label 重复 {labels}:图例与分组无法一一对应")
        total = 0
        for sr in spec["series"]:
            xs, ys = _nums(sr.get("x"), "series.x"), _nums(sr.get("y"), "series.y")
            if len(xs) != len(ys):
                raise ValueError(f"系列 {sr.get('label','?')} x/y 长度不一致 {len(xs)}!={len(ys)}:禁止截断对齐")
            _check_errs(sr.get("y_err"), len(ys), f"series[{sr.get('label','?')}].y_err")
            if kind == "line" and any(b <= a for a, b in zip(xs, xs[1:])):
                warns.append(f"系列 {sr.get('label','?')} 折线 x 非严格递增:先按 x 排序,"
                             "重复/乱序 x 会画出回折线误导趋势")
            log_check(ys, "series.y"); total += len(xs)
        if total > 10000: warns.append(f"超大样本点数 {total}:用透明度/小点/密度或抽样并声明种子与抽样率")
    else:
        xs, ys = _nums(spec.get("x"), "x"), _nums(spec.get("y"), "y")
        if len(xs) != len(ys):
            raise ValueError(f"x/y 长度不一致 {len(xs)}!={len(ys)}:禁止截断对齐")
        _check_errs(spec.get("y_err"), len(ys), "y_err"); log_check(ys, "y")
        if kind == "line" and any(b <= a for a, b in zip(xs, xs[1:])):
            warns.append("折线 x 非严格递增:先按 x 排序,重复/乱序 x 会画出回折线误导趋势")
        if len(xs) > 10000: warns.append(f"超大样本点数 {len(xs)}:用透明度/小点/密度或抽样并声明")
    # 轴范围裁点检查(显式 xlim/ylim 时)
    for lim_key, vals_key in (("xlim", "x"), ("ylim", "y")):
        lim = spec.get(lim_key)
        if lim and isinstance(spec.get(vals_key), list):
            lo, hi = lim; out = [v for v in spec[vals_key]
                                  if isinstance(v, (int, float)) and not (lo <= v <= hi)]
            if out: warns.append(f"{lim_key}={lim} 裁掉 {len(out)} 个点:须图内标注裁点数与范围,表D登记")
    return warns

def _evidence(spec, kind, warns):
    ev = {"chart_type": kind, "title": spec.get("title"),
          "x_label": spec.get("x_label"), "y_label": spec.get("y_label"),
          "palette": "Okabe-Ito 色盲友好;系列另以线型/标记形状区分(灰度可辨)",
          "error_definition": spec.get("error_definition"),
          "warnings": warns}
    if kind == "bar":
        ev.update(n_categories=len(spec["values"]), labels=[str(c) for c in spec["categories"]],
                  value_range=[min(spec["values"]), max(spec["values"])],
                  ns=spec.get("ns"), significance=spec.get("significance"),
                  has_errors=bool(spec.get("errors")))
    elif kind == "histogram":
        v = spec["values"]; ev.update(n_points=len(v), value_range=[min(v), max(v)],
                                       bins=spec.get("bins"))
    elif kind == "box":
        ev.update(groups=[{"label": g.get("label"), "n": len(g["values"]),
                           "range": [min(g["values"]), max(g["values"])]} for g in spec["groups"]])
    elif kind == "heatmap":
        flat = [float(v) for r in spec["matrix"] for v in r]
        ev.update(shape=[len(spec["matrix"]), len(spec["matrix"][0])],
                  row_labels=spec.get("row_labels"), col_labels=spec.get("col_labels"),
                  data_range=[min(flat), max(flat)],
                  color_scale=[spec.get("vmin", min(flat)), spec.get("vmax", max(flat))])
    elif "series" in spec:
        xs = [v for sr in spec["series"] for v in sr["x"]]
        ys = [v for sr in spec["series"] for v in sr["y"]]
        ev.update(n_points=len(xs), series_labels=[sr.get("label") for sr in spec["series"]],
                  x_range=[min(xs), max(xs)], y_range=[min(ys), max(ys)])
    else:
        ev.update(n_points=len(spec["x"]), x_range=[min(spec["x"]), max(spec["x"])],
                  y_range=[min(spec["y"]), max(spec["y"])],
                  has_errors=bool(spec.get("y_err")))
    return ev


def _plot_rows(spec, kind):
    """图中数据的逐点行（与 SVG 同源），供写 plot_data.csv 并逐点对账，禁止手抄。"""
    if kind == "bar":
        errs = spec.get("errors") or [None] * len(spec["values"])
        ns = spec.get("ns") or [None] * len(spec["values"])
        return [{"category": str(c), "value": v, "error": e, "n": n}
                for c, v, e, n in zip(spec["categories"], spec["values"], errs, ns)]
    if kind == "histogram":
        vals = [float(v) for v in spec["values"]]
        nb = int(spec.get("bins") or max(5, min(30, round(len(vals) ** 0.5))))
        lo_v, hi_v = min(vals), max(vals)
        if lo_v == hi_v: hi_v = lo_v + 1
        width = (hi_v - lo_v) / nb
        counts = [0] * nb
        for v in vals:
            counts[min(nb - 1, int((v - lo_v) / width))] += 1
        return [{"bin_left": lo_v + width * i, "bin_right": lo_v + width * (i + 1),
                 "count": counts[i]} for i in range(nb)]
    if kind == "box":
        rows = []
        for g in spec["groups"]:
            vs = sorted(float(v) for v in g["values"])
            rows.append({"group": str(g.get("label", "")), "n": len(vs),
                         "min": vs[0], "q1": _quantile(vs, .25), "median": _quantile(vs, .5),
                         "q3": _quantile(vs, .75), "max": vs[-1]})
        return rows
    if kind == "heatmap":
        rows = spec.get("row_labels") or [str(i) for i in range(len(spec["matrix"]))]
        cols = spec.get("col_labels") or [str(i) for i in range(len(spec["matrix"][0]))]
        return [{"row": str(rows[i]), "col": str(cols[j]), "value": v}
                for i, row in enumerate(spec["matrix"]) for j, v in enumerate(row)]
    if "series" in spec:
        return [{"series": str(sr.get("label", "")), "x": x, "y": y, "y_err": e}
                for sr in spec["series"]
                for x, y, e in zip(sr["x"], sr["y"],
                                   sr.get("y_err") or [None] * len(sr["y"]))]
    errs = spec.get("y_err") or [None] * len(spec["y"])
    return [{"x": x, "y": y, "y_err": e} for x, y, e in zip(spec["x"], spec["y"], errs)]

def _checksum(rows):
    canon = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()

def _write_plot_data(rows, path):
    """写出 plot_data.csv 后回读逐点校验，返回 True/False。"""
    if not rows:
        return False
    fields = list(rows[0].keys())
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    with open(path, encoding="utf-8", newline="") as f:
        back = list(csv.DictReader(f))
    if len(back) != len(rows):
        return False
    for orig, got in zip(rows, back):
        for k in fields:
            want = "" if orig[k] is None else str(orig[k])
            if got[k] != want:
                return False
    return True

def verify_svg(svg, spec, kind):
    """SVG 内容核对：标题/轴标签/图例或类别标签/数值标签确实出现在图里。"""
    def present(text):
        return (not str(text or "").strip()) or (escape(str(text)) in svg)
    checks = {"title_present": present(spec.get("title")),
              "x_label_present": present(spec.get("x_label")),
              "y_label_present": present(spec.get("y_label"))}
    if _note_text(spec):
        checks["note_present"] = escape(_note_text(spec)) in svg
    if spec.get("error_definition"):
        checks["error_definition_present"] = \
            escape(str(spec["error_definition"])) in svg
    if "series" in spec:
        checks["legend_labels_present"] = all(
            escape(str(sr.get("label", ""))) in svg for sr in spec["series"])
    if kind == "bar":
        checks["category_labels_present"] = all(
            escape(str(c)) in svg for c in spec["categories"])
        checks["value_labels_present"] = all(
            f">{float(v):g}<" in svg for v in spec["values"])
        if spec.get("ns"):
            checks["n_labels_present"] = all(
                f"(n={n})" in svg for n in spec["ns"])
        if spec.get("significance"):
            checks["significance_labels_present"] = all(
                escape(str(s["label"])) in svg for s in spec["significance"])
    elif kind == "box":
        checks["category_labels_present"] = all(
            escape(str(g.get("label", ""))) in svg for g in spec["groups"])
    elif kind == "heatmap":
        labels = list(spec.get("row_labels") or []) + list(spec.get("col_labels") or [])
        checks["axis_labels_present"] = all(escape(str(x)) in svg for x in labels)
        flat = [float(v) for r in spec["matrix"] for v in r]
        vmin = spec.get("vmin", min(flat)); vmax = spec.get("vmax", max(flat))
        checks["color_scale_present"] = f">{vmax:.2f}<" in svg and f">{vmin:.2f}<" in svg
        if spec.get("colorbar_label"):
            checks["colorbar_label_present"] = \
                escape(str(spec["colorbar_label"])) in svg
    checks["all_present"] = all(checks.values())
    return checks

def run(data, plot_data_out=None):
    out={"rules_version":RULES_VERSION}
    if "question" in data: out["selection"]=choose_chart(data["question"])
    svg=None
    if "chart" in data:
        spec=data["chart"]; kind=spec.get("type","bar")
        warns=validate_spec(spec)
        if kind=="bar": svg=bar_svg(spec)
        elif kind=="histogram": svg=histogram_svg(spec)
        elif kind=="box": svg=box_svg(spec)
        elif kind=="heatmap": svg=heatmap_svg(spec)
        elif "series" in spec: svg=series_xy_svg(spec,kind)
        else: svg=xy_svg(spec,kind)
        rows=_plot_rows(spec,kind)
        verification=verify_svg(svg,spec,kind)
        if not verification["all_present"]:
            warns=warns+[f"svg_verification_failed: {verification}"]
        out["chart_type"]=kind; out["svg_chars"]=len(svg)
        out["evidence"]=_evidence(spec,kind,warns)
        out["evidence"]["plot_rows"]=len(rows)
        out["evidence"]["data_checksum"]=_checksum(rows)
        out["verification"]=verification; out["warnings"]=warns
        if plot_data_out:
            ok=_write_plot_data(rows,plot_data_out)
            out["plot_data_out"]=plot_data_out; out["plot_data_verified"]=ok
            if not ok:
                out["warnings"]=warns+["plot_data 回读逐点校验失败:不得交付，先查写出路径/编码"]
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
    # 系列以标记形状区分(A 圆/B 方,含图例样本),灰度可辨
    assert svg4.count("<circle")==3 and svg4.count("<rect")==4 and ">A<" in svg4 and ">B<" in svg4
    svg5=histogram_svg({"title":"H","x_label":"v","values":[1,1,2,3,3,3,4,9],"bins":4})
    assert "histogram n=8" in svg5 and svg5.count("<rect")>=5
    svg6=box_svg({"title":"B","y_label":"y","groups":[
        {"label":"A","values":[1,2,3,4,100]},{"label":"B","values":[2,3,4,5,6]}]})
    assert "(n=5)" in svg6 and 'stroke="#C0392B"' in svg6  # outlier circled
    svg7=heatmap_svg({"title":"M","matrix":[[1,0.5],[0.5,1]],
                      "row_labels":["a","b"],"col_labels":["a","b"],"vmin":-1,"vmax":1})
    assert ">1.00<" in svg7 and "heatmap range -1..1" in svg7
    # viz-rules-2.1 校验:硬错误必须报错而非静默截断
    for bad in ({"type":"bar","categories":["A"],"values":[]},
                {"type":"bar","categories":["A","B"],"values":[1.0]},
                {"type":"bar","categories":["A"],"values":[float("nan")]},
                {"type":"bar","categories":["A"],"values":[float("inf")]},
                {"type":"bar","categories":["A"],"values":["x"]},
                {"type":"bar","categories":["A","B"],"values":[1,2],"errors":[0.1]},
                {"type":"scatter","x":[1,2],"y":[1]},
                {"type":"heatmap","matrix":[[1,2],[3]]},
                {"type":"box","groups":[{"label":"A","values":[]}]},
                {"type":"bar","categories":["A"],"values":[-1],"scale":"log"}):
        try:
            validate_spec(bad); raise AssertionError(f"应报错未报错: {bad}")
        except ValueError:
            pass
    w=validate_spec({"type":"bar","title":"t","x_label":"x","y_label":"y",
                     "categories":["A"],"values":[-2.0]})
    assert any("单类别" in x for x in w) and any("负值" in x for x in w), w
    out,svg8=run({"chart":{"type":"bar","title":"t","x_label":"x (u)","y_label":"y (u)",
                           "categories":["A","B"],"values":[1.0,2.0],"errors":[0.1,0.2],
                           "ns":[5,6],"error_definition":"SD",
                           "significance":[{"pair":[0,1],"label":"p=0.03"}]}})
    assert "(n=5)" in svg8 and "p=0.03" in svg8 and "误差线：SD" in svg8
    assert out["verification"]["n_labels_present"]
    assert out["verification"]["significance_labels_present"]
    assert out["verification"]["error_definition_present"]
    assert out["evidence"]["n_categories"]==2 and out["evidence"]["value_range"]==[1.0,2.0]
    assert out["evidence"]["labels"]==["A","B"] and out["warnings"]==[]
    # viz-rules-2.2:SVG 内容核对/逐点 plot_data/checksum/单位与误差定义警告/图例硬校验
    assert out["verification"]["all_present"] and out["evidence"]["plot_rows"]==2
    assert len(out["evidence"]["data_checksum"])==64
    rows=_plot_rows({"categories":["A","B"],"values":[1.0,2.0],"errors":[0.1,0.2],
                     "ns":[5,6]},"bar")
    assert rows==[{"category":"A","value":1.0,"error":0.1,"n":5},
                  {"category":"B","value":2.0,"error":0.2,"n":6}]
    import os, tempfile
    with tempfile.TemporaryDirectory() as td:
        assert _write_plot_data(rows, os.path.join(td,"plot_data.csv"))
    w2=validate_spec({"type":"bar","title":"t","x_label":"组","y_label":"均值",
                      "categories":["A","B"],"values":[1.0,2.0],"errors":[0.1,0.2]})
    assert any("单位" in x for x in w2) and any("error_definition" in x for x in w2), w2
    for bad_series in ({"type":"scatter","x_label":"x (u)","y_label":"y (u)",
                        "series":[{"x":[1],"y":[2]}]},
                       {"type":"scatter","x_label":"x (u)","y_label":"y (u)",
                        "series":[{"label":"A","x":[1],"y":[2]},
                                  {"label":"A","x":[1],"y":[3]}]}):
        try:
            validate_spec(bad_series); raise AssertionError(f"应报错未报错: {bad_series}")
        except ValueError:
            pass
    out2,_=run({"chart":{"type":"scatter","title":"s","x_label":"x (u)","y_label":"y (u)",
                         "series":[{"label":"A","x":[1,2],"y":[2,3]},
                                   {"label":"B","x":[1,2],"y":[3,5]}]}})
    assert out2["verification"]["legend_labels_present"] and out2["evidence"]["plot_rows"]==4
    # viz-rules-2.3:未知图型/重名/坏 ns/坏显著性/bins 非法硬报错;series 误差线入图与 plot_data
    for bad23 in ({"type":"pie","categories":["A"],"values":[1]},
                  {"type":"bar","categories":["A","A"],"values":[1,2],"ns":[3,3]},
                  {"type":"bar","categories":["A","B"],"values":[1,2],"ns":[3]},
                  {"type":"bar","categories":["A","B"],"values":[1,2],"ns":[3,0]},
                  {"type":"bar","categories":["A","B"],"values":[1,2],"ns":[3,3],
                   "significance":[{"pair":[0,0],"label":"p=0.1"}]},
                  {"type":"bar","categories":["A","B"],"values":[1,2],"ns":[3,3],
                   "significance":[{"pair":[0,1],"label":""}]},
                  {"type":"histogram","values":[1,2,3],"bins":0},
                  {"type":"box","groups":[{"label":"A","values":[1,2,3]},
                                          {"label":"A","values":[2,3,4]}]},
                  {"type":"heatmap","matrix":[[1,2],[3,4]],
                   "row_labels":["a","a"],"col_labels":["x","y"]},
                  {"type":"scatter","x_label":"x (u)","y_label":"y (u)",
                   "series":[{"label":"A","x":[1,2],"y":[2,3],"y_err":[0.1]}]}):
        try:
            validate_spec(bad23); raise AssertionError(f"应报错未报错: {bad23}")
        except ValueError:
            pass
    out3,svg9=run({"chart":{"type":"line","title":"s","x_label":"x (u)","y_label":"y (u)",
                            "error_definition":"SE",
                            "series":[{"label":"A","x":[1,2],"y":[2,3],"y_err":[0.1,0.2]},
                                      {"label":"B","x":[1,2],"y":[3,5]}]}})
    assert "stroke-dasharray" in svg9 and "误差线：SE" in svg9  # 第二系列虚线,灰度可辨
    srows=_plot_rows({"series":[{"label":"A","x":[1],"y":[2],"y_err":[0.1]}]},"line")
    assert srows==[{"series":"A","x":1,"y":2,"y_err":0.1}]
    w3=validate_spec({"type":"line","title":"t","x_label":"x (u)","y_label":"y (u)",
                      "x":[2,1],"y":[1,2]})
    assert any("非严格递增" in x for x in w3), w3
    out4,svg10=run({"chart":{"type":"heatmap","title":"m","matrix":[[1,0.5],[0.5,1]],
                             "row_labels":["a","b"],"col_labels":["a","b"],
                             "vmin":-1,"vmax":1,"colorbar_label":"r"}})
    assert out4["verification"]["colorbar_label_present"] and out4["warnings"]==[]
    print("OK chart_svg self-test passed")

if __name__=="__main__":
    ap=argparse.ArgumentParser(); ap.add_argument("--input"); ap.add_argument("--svg-out")
    ap.add_argument("--plot-data-out",help="逐点写出 plot_data.csv 并回读校验")
    ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    if a.self_test: self_test(); sys.exit(0)
    if not a.input: ap.error("--input required (or --self-test)")
    with open(a.input,encoding="utf-8") as f: data=json.load(f)
    try:
        result,svg=run(data,plot_data_out=a.plot_data_out)
    except ValueError as e:
        print(json.dumps({"ok":False,"error":str(e)},ensure_ascii=False),file=sys.stderr); sys.exit(2)
    if svg and a.svg_out:
        with open(a.svg_out,"w",encoding="utf-8") as f: f.write(svg+"\n")
        result["svg_out"]=a.svg_out
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if svg and not a.svg_out: print(svg)
