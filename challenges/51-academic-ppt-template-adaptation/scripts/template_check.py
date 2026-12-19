#!/usr/bin/env python3
"""模板适配检查: 比例/字体层级/WCAG对比度/溢出估算. 标准库."""
import argparse, json, math
def lum(hexcolor):
    h=hexcolor.lstrip("#"); vals=[int(h[i:i+2],16)/255 for i in (0,2,4)]
    lin=[c/12.92 if c<=0.03928 else ((c+0.055)/1.055)**2.4 for c in vals]
    return 0.2126*lin[0]+0.7152*lin[1]+0.0722*lin[2]
def contrast(fg,bg):
    l1,l2=sorted([lum(fg),lum(bg)],reverse=True)
    return round((l1+0.05)/(l2+0.05),2)
def darken(hexcolor,bg,target=4.5):
    h=hexcolor.lstrip("#"); rgb=[int(h[i:i+2],16) for i in (0,2,4)]
    for step in range(1,21):
        f=1-step*0.05
        cand="#%02X%02X%02X"%tuple(max(0,int(c*f)) for c in rgb)
        if contrast(cand,bg)>=target: return cand,contrast(cand,bg)
    return "#000000",contrast("#000000",bg)
def check(data):
    c=data.get("canvas",{}); w=float(c.get("width_in",13.33)); h=float(c.get("height_in",7.5))
    ratio=round(w/h,3)
    ratio_name="16:9" if abs(ratio-16/9)<0.02 else ("4:3" if abs(ratio-4/3)<0.02 else "custom")
    f=data.get("fonts",{}); title=f.get("title_pt",28); body=f.get("body_pt",18); cap=f.get("caption_pt",12)
    hierarchy={"title_pt":title,"body_pt":body,"caption_pt":cap,
      "title_body_gap":title-body,"body_caption_gap":body-cap,
      "pass":title>body>cap and title-body>=4 and body-cap>=2 and body>=14}
    contrasts=[]
    for col in data.get("colors",[]) or []:
        cr=contrast(col["fg"],col["bg"]); need=3.0 if "title" in col.get("role","") else 4.5
        item={"role":col.get("role",""),"fg":col["fg"],"bg":col["bg"],"contrast":cr,"required":need,"pass":cr>=need}
        if not item["pass"]:
            sug,scr=darken(col["fg"],col["bg"],need)
            item["suggested_fg"]=sug; item["suggested_contrast"]=scr
        contrasts.append(item)
    # 溢出估算: 96dpi, 边距左右各5%, 版心高70%
    usable_w=w*96*0.9; usable_h=h*96*0.7
    chars_per_line=max(5,int(usable_w/(body*1.0)))
    max_lines=max(1,int(usable_h/(body*1.3)))
    overflow=[]
    for i,s in enumerate(data.get("slides",[]) or [],1):
        lines=math.ceil(len(s.get("title",""))/max(5,int(usable_w/(title*1.0)))) if s.get("title") else 0
        for b in s.get("bullets",[]) or []:
            lines+=max(1,math.ceil(len(b)/chars_per_line))
        overflow.append({"page":i,"estimated_lines":lines,"max_lines":max_lines,
          "chars_per_line":chars_per_line,"pass":lines<=max_lines})
    fails=[]
    if not hierarchy["pass"]: fails.append("font_hierarchy")
    fails+=["contrast:"+x["role"] for x in contrasts if not x["pass"]]
    fails+=[f"overflow:page{x['page']}" for x in overflow if not x["pass"]]
    return {"canvas_ratio":ratio,"ratio_name":ratio_name,"font_hierarchy":hierarchy,
      "contrast":contrasts,"overflow":overflow,"fail_items":fails,"pass":not fails}
def self_test():
    assert contrast("#000000","#FFFFFF")==21.0
    assert contrast("#777777","#FFFFFF")<4.5
    r=check({"canvas":{"width_in":13.33,"height_in":7.5},
      "fonts":{"title_pt":28,"body_pt":18,"caption_pt":12},
      "colors":[{"role":"body_text","fg":"#777777","bg":"#FFFFFF"}],
      "slides":[{"title":"t","bullets":["短"]}]})
    assert r["ratio_name"]=="16:9" and not r["pass"]
    assert r["contrast"][0]["suggested_contrast"]>=4.5
    print("OK template_check self-test")
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("input",nargs="?"); ap.add_argument("-o","--output")
    ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    if a.self_test: self_test(); return
    if not a.input: ap.error("需要输入JSON路径")
    out=json.dumps(check(json.load(open(a.input,encoding="utf-8"))),ensure_ascii=False,indent=2)
    if a.output: open(a.output,"w",encoding="utf-8").write(out+"\n")
    else: print(out)
if __name__=="__main__": main()
