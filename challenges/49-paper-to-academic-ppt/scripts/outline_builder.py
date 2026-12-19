#!/usr/bin/env python3
"""论文章节 -> 学术幻灯大纲: 章节映射/主张证据/时长分配检查. 标准库."""
import argparse, json, re, sys
WEIGHT={"引言":0.8,"背景":0.8,"方法":1.2,"结果":1.8,"讨论":1.4,"结论":1.0}
def weight_of(heading):
    for k,v in WEIGHT.items():
        if k in heading: return v
    return 1.2
def first_claim(text):
    s=re.split(r"[。.;；]",text.strip())
    s=[x.strip() for x in s if x.strip()]
    return (s[0][:60] if s else "")
def build(data):
    secs=data.get("sections",[]); total=float(data.get("talk_minutes",0) or 0)
    assumed=False
    if total<=0:
        total=round(len(secs)*1.5,1); assumed=True
    weights=[weight_of(s.get("heading","")) for s in secs]
    wsum=sum(weights) or 1
    pages=[]; no_evidence=[]
    for i,(s,w) in enumerate(zip(secs,weights),1):
        figs=s.get("figures",[]) or []
        evidence=figs if figs else ([f"段落定位:{s.get('heading','')}首句"] if s.get("text") else [])
        if not figs and "结果" in s.get("heading",""):
            no_evidence.append(i)
        pages.append({"page":i,"source_section":s.get("heading",""),
          "title_claim_draft":first_claim(s.get("text","")),
          "evidence":evidence,"minutes":round(total*w/wsum,2),
          "notes":"标题改写为结论句;数值与原文逐一核对"})
    alloc=round(sum(p["minutes"] for p in pages),2)
    warnings=[]
    for p in pages:
        if p["minutes"]>3: warnings.append(f"第{p['page']}页{p['minutes']}分钟>3,建议拆页")
        if p["minutes"]<0.4: warnings.append(f"第{p['page']}页{p['minutes']}分钟<0.4,建议合并")
    if no_evidence: warnings.append(f"结果页无图表证据: {no_evidence},须补数值/样本量/统计方法")
    return {"paper_title":data.get("paper_title",""),"audience":data.get("audience",""),
      "talk_minutes":total,"talk_minutes_assumed":assumed,"allocated_minutes":alloc,
      "deviation_pct":round(abs(alloc-total)/total*100,2) if total else None,
      "pages":pages,"no_figure_result_pages":no_evidence,"warnings":warnings}
def self_test():
    d={"talk_minutes":12,"sections":[
      {"heading":"引言","text":"问题重要。缺口明显。","figures":[]},
      {"heading":"结果","text":"转化率由41%提高到64%。","figures":["图2"]},
      {"heading":"结论","text":"策略有效。","figures":[]}]}
    r=build(d)
    assert len(r["pages"])==3 and abs(r["allocated_minutes"]-12)<0.05
    assert r["pages"][1]["evidence"]==["图2"] and r["no_figure_result_pages"]==[]
    r2=build({"sections":[{"heading":"结果","text":"x。","figures":[]}]})
    assert r2["talk_minutes_assumed"] and r2["no_figure_result_pages"]==[1]
    print("OK outline_builder self-test")
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("input",nargs="?"); ap.add_argument("-o","--output")
    ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    if a.self_test: self_test(); return
    if not a.input: ap.error("需要输入JSON路径")
    data=json.load(open(a.input,encoding="utf-8")); out=json.dumps(build(data),ensure_ascii=False,indent=2)
    if a.output: open(a.output,"w",encoding="utf-8").write(out+"\n")
    else: print(out)
if __name__=="__main__": main()
