#!/usr/bin/env python3
"""逐页内容 -> 自包含可编辑HTML幻灯 + 内容密度检查. 标准库."""
import argparse, html, json
THEMES={"light":("--bg:#ffffff;--fg:#1a1a1a;--accent:#1a3a5c"),
        "dark":("--bg:#14181d;--fg:#e8ecf1;--accent:#7fb3e0"),
        "serif":("--bg:#fdfaf3;--fg:#26221a;--accent:#7a3b1e")}
LIMITS={"chars":220,"bullets":6,"bullet_len":45,"title_len":30,"figure_chars":120}
def density(slides):
    rows=[]; over=[]
    for i,s in enumerate(slides,1):
        bullets=s.get("bullets",[]) or []
        chars=len(s.get("title",""))+sum(len(b) for b in bullets)
        limit=LIMITS["figure_chars"] if s.get("figure_caption") else LIMITS["chars"]
        issues=[]
        if chars>limit: issues.append(f"可见字数{chars}>{limit}")
        if len(bullets)>LIMITS["bullets"]: issues.append(f"要点{len(bullets)}条>{LIMITS['bullets']}")
        for b in bullets:
            if len(b)>LIMITS["bullet_len"]: issues.append(f"单条{len(b)}字>{LIMITS['bullet_len']}: {b[:20]}")
        if len(s.get("title",""))>LIMITS["title_len"]: issues.append("标题过长")
        if not bullets: issues.append("空要点页")
        rows.append({"page":i,"chars":chars,"bullets":len(bullets),"issues":issues})
        if issues: over.append(i)
    return {"limits":LIMITS,"pages":rows,"overdense_pages":over}
def render(data):
    slides=data.get("slides",[]); theme=data.get("theme","light")
    if theme not in THEMES: theme="light"
    aspect=data.get("aspect","16:9"); ratio="16/9" if aspect=="16:9" else "4/3"
    n=len(slides); secs=[]
    for i,s in enumerate(slides,1):
        lis="".join(f"<li>{html.escape(b)}</li>" for b in s.get("bullets",[]) or [])
        fig=f"<figure><figcaption>{html.escape(s['figure_caption'])}</figcaption></figure>" if s.get("figure_caption") else ""
        secs.append(f"<section class='slide'><h2>{html.escape(s.get('title',''))}</h2><ul>{lis}</ul>{fig}"
          f"<aside class='notes'>{html.escape(s.get('notes',''))}</aside>"
          f"<footer>{html.escape(data.get('footer',''))} <span class='pageno'>{i} / {n}</span></footer></section>")
    css=(f":root{{{THEMES[theme]}}}body{{background:var(--bg);color:var(--fg);font-family:sans-serif}}"
      f".slide{{aspect-ratio:{ratio};padding:4%;box-sizing:border-box;border-bottom:2px solid var(--accent);position:relative}}"
      "h2{color:var(--accent);font-size:32px}li{font-size:22px;margin:.4em 0}"
      ".notes{border-top:1px dashed #888;color:#666;font-size:15px;margin-top:1em;padding-top:.5em}"
      "footer{position:absolute;bottom:2%;left:4%;right:4%;font-size:13px;color:#888}.pageno{float:right}"
      "@media print{.slide{page-break-after:always}}")
    js="document.addEventListener('keydown',e=>{const s=[...document.querySelectorAll('.slide')];let i=s.findIndex(x=>x.getBoundingClientRect().top>=-10);if(e.key==='ArrowRight'&&s[i+1])s[i+1].scrollIntoView();if(e.key==='ArrowLeft'&&s[i-1])s[i-1].scrollIntoView();});"
    return ("<!DOCTYPE html>\n<html lang='zh'><head><meta charset='utf-8'>"
      f"<title>slides</title><style>{css}</style></head><body>"+"".join(secs)+
      f"<script>{js}</script></body></html>\n")
def self_test():
    d={"theme":"dark","slides":[{"title":"结论句标题","bullets":["要点一","要点二"],"notes":"讲稿"}]}
    h=render(d); assert "1 / 1" in h and "讲稿" in h and "#14181d" in h
    big={"slides":[{"title":"x","bullets":["长"*50]*7}]}
    r=density(big["slides"]); assert r["overdense_pages"]==[1]
    esc=render({"slides":[{"title":"<b>注入</b>","bullets":[]}]})
    assert "<b>注入</b>" not in esc
    print("OK html_slides self-test")
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("input",nargs="?"); ap.add_argument("-o","--output")
    ap.add_argument("--check",action="store_true",help="只输出密度报告JSON")
    ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    if a.self_test: self_test(); return
    if not a.input: ap.error("需要输入JSON路径")
    data=json.load(open(a.input,encoding="utf-8"))
    out=json.dumps(density(data.get("slides",[])),ensure_ascii=False,indent=2) if a.check else render(data)
    if a.output: open(a.output,"w",encoding="utf-8").write(out if out.endswith("\n") else out+"\n")
    else: print(out)
if __name__=="__main__": main()
