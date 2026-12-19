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
    target=int(data.get("slide_count_target") or 0)
    if target and len(pages)!=target:
        warnings.append(f"页数{len(pages)}与固定页数要求{target}不符,须增删页至恰好{target}页(备份页另计并标注)")
    heads=" ".join(s.get("heading","") for s in secs)
    mandatory=[k for k in ("引言","背景","方法","结果","讨论","结论","局限") if k in heads]
    missing=[k for k in ("方法","结果","结论") if k not in heads]
    if missing: warnings.append(f"主线必需部分缺失: {missing},大纲不得宣称覆盖全文主线")
    known_figs=set()
    for s_ in secs:
        for f in (s_.get("figures") or []): known_figs.add(str(f).split()[0])
    cited=set()
    for s_ in secs:
        cited.update(re.findall(r"[图表]\s*\d+|Fig\.?\s*\d+|Table\s*\d+", s_.get("text","") or ""))
    unknown=sorted(c for c in cited if c.replace(" ","") not in {k.replace(" ","") for k in known_figs})
    if unknown: warnings.append(f"正文引用但图表清单无此编号: {unknown},逐一核对,不得引用不存在的图/表")
    for i,s_ in enumerate(secs,1):
        if len(s_.get("text","") or "")>1200: warnings.append(f"第{i}页来源文本过长,须拆页或把细节移入备注/备份页")
    fig_inv=[]; num_inv=[]
    for i,s_ in enumerate(secs,1):
        for f in (s_.get("figures") or []):
            fig_inv.append({"figure":str(f),"section":s_.get("heading",""),"page":i})
        nums=re.findall(r"\d+(?:\.\d+)?\s*(?:%|‰|倍|小时|分钟|天|mg|g|kg|mL|L|mol|K|℃|°C|nm|μm|mm|cm)?",
                        s_.get("text","") or "")
        if nums: num_inv.append({"page":i,"section":s_.get("heading",""),"numeric_tokens":nums[:20]})
        if not (s_.get("text") or "").strip():
            warnings.append(f"第{i}页来源章节『{s_.get('heading','')}』正文为空,不得据标题编造主张")
        if "结果" in (s_.get("heading","")) and not nums:
            warnings.append(f"第{i}页结果章节无数值 token,主张须降强度或回原文补数值/样本量/统计方法")
    fig_keys=[str(f["figure"]).split()[0] for f in fig_inv]
    dups=sorted({k for k in fig_keys if fig_keys.count(k)>1})
    if dups: warnings.append(f"图表清单编号重复: {dups},逐一核对是否同一图被两节引用")
    for pg,ni in zip(pages,[next((x for x in num_inv if x["page"]==pg["page"]),None) for pg in pages]):
        pg["numeric_tokens"]=ni["numeric_tokens"] if ni else []
    return {"paper_title":data.get("paper_title",""),"audience":data.get("audience",""),
      "talk_minutes":total,"talk_minutes_assumed":assumed,"allocated_minutes":alloc,
      "deviation_pct":round(abs(alloc-total)/total*100,2) if total else None,
      "pages":pages,"no_figure_result_pages":no_evidence,"warnings":warnings,
      "slide_count":len(pages),"slide_count_target":int(data.get("slide_count_target") or 0) or None,
      "mandatory_parts_present":mandatory,"mandatory_parts_missing":missing,
      "known_figures":sorted(known_figs),"figure_inventory":fig_inv,
      "numeric_inventory":num_inv,"cited_figures_unknown":unknown,
      "evidence_coverage":round(sum(1 for pg in pages if pg["evidence"])/len(pages),3) if pages else 0}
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
    assert r["figure_inventory"]==[{"figure":"图2","section":"结果","page":2}]
    assert "41%" in r["numeric_inventory"][0]["numeric_tokens"]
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
