#!/usr/bin/env python3
"""图表选型决策 + 标准库生成可编辑 SVG(柱状/折线/散点,含误差线)。
用法: python3 chart_svg.py --input examples/input.json --svg-out chart.svg
输入: {"question":{"x_type":"categorical|continuous|time","y_type":"continuous|count|proportion",
        "groups":2,"n_points":30,"show_uncertainty":true},
       "chart":{"type":"bar|line|scatter","title":"...","x_label":"...","y_label":"...",
        "categories":["A","B"],"values":[1.2,2.3],"errors":[0.2,0.3],   # bar
        "x":[...],"y":[...],"y_err":[...]}}                              # line/scatter
SVG 为文本可编辑: 坐标轴/刻度/误差线/数值标签齐全;柱状图纵轴强制从 0 起。
"""
import argparse, json, math, sys
from xml.sax.saxutils import escape

RULES_VERSION = "viz-rules-1.0"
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
        parts.append(f'<text x="{cx:.1f}" y="{H-MB+20}" text-anchor="middle" font-size="12" font-family="sans-serif">{escape(str(c))}</text>')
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
    parts.append(f'<!-- rules {RULES_VERSION}; n={len(xs)} -->'); parts.append("</svg>")
    return "\n".join(parts)

def run(data):
    out={"rules_version":RULES_VERSION}
    if "question" in data: out["selection"]=choose_chart(data["question"])
    svg=None
    if "chart" in data:
        spec=data["chart"]; kind=spec.get("type","bar")
        svg=bar_svg(spec) if kind=="bar" else xy_svg(spec,kind)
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
