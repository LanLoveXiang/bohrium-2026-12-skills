#!/usr/bin/env python3
"""个人科研插件: 文献收件箱分类 + 阅读队列 + 周报Markdown. 一条命令跑通, 标准库, 本地运行.
用法: python3 research_inbox.py input.json -o out_dir
"""
import argparse, json, os, re
def norm_title(t):
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+","",(t or "").lower())
def classify(item,topics):
    text=" ".join([item.get("title",""),item.get("abstract",""),
                   " ".join(item.get("keywords",[]) or [])]).lower()
    best=None; best_hits=[]
    for topic in topics:
        hits=[k for k in topic.get("keywords",[]) if k.lower() in text]
        if len(hits)>len(best_hits): best,best_hits=topic["name"],hits
    return best,best_hits
def priority(item,hits,today_year):
    relevance=min(len(hits),4)*2
    year=item.get("year")
    recency=max(0,3-(today_year-year)) if isinstance(year,int) and today_year else 0
    source_w=float(item.get("source_weight",0) or 0)
    return {"relevance":relevance,"recency":recency,"source_weight":source_w,
            "score":round(relevance+recency+source_w,2)}
def run(data):
    topics=data.get("topics",[]) or []
    today=str(data.get("today","")); today_year=int(today[:4]) if today[:4].isdigit() else None
    seen={}; duplicates=0; items=[]
    for raw in data.get("inbox",[]) or []:
        key=norm_title(raw.get("title",""))
        if key in seen:
            duplicates+=1
            keep=seen[key]
            if len(str(raw))>len(str(keep)): seen[key]=raw
            continue
        seen[key]=raw
    read_titles={norm_title(r.get("title","")) for r in data.get("read",[]) or []}
    for raw in seen.values():
        cat,hits=classify(raw,topics)
        p=priority(raw,hits,today_year)
        items.append({"title":raw.get("title",""),"authors":raw.get("authors",""),
          "year":raw.get("year"),"source":raw.get("source",""),
          "category":cat or "未分类","matched_keywords":hits,
          "confidence":"low" if (cat and not raw.get("abstract") and not raw.get("keywords")) else "normal",
          "already_read":norm_title(raw.get("title","")) in read_titles,**p})
    items.sort(key=lambda x:-x["score"])
    queue=[x for x in items if not x["already_read"]]
    return items,queue,duplicates
def queue_md(queue):
    lines=["# 阅读队列(按优先级)",""]
    for i,x in enumerate(queue,1):
        lines.append(f"{i}. [{x['category']}] {x['title']} ({x.get('year') or '年份未知'}) "
                     f"score={x['score']} 相关性{x['relevance']}+新近度{x['recency']}+来源{x['source_weight']} "
                     f"命中:{','.join(x['matched_keywords']) or '无'}")
    if not queue: lines.append("队列为空。")
    return "\n".join(lines)+"\n"
def weekly_md(data,queue):
    lines=[f"# 科研周报({data.get('today','日期未提供')})","","## 本周完成"]
    lines+= [f"- {x}" for x in data.get("done",[]) or []] or ["- 本周无记录"]
    lines+=["","## 阅读收获"]
    read=data.get("read",[]) or []
    lines+= [f"- {r.get('title','')}: {r.get('takeaway') or '(待补一句话收获)'}" for r in read] or ["- 本周无记录"]
    lines+=["","## 卡点与需要的支持"]
    lines+= [f"- {x}" for x in data.get("blockers",[]) or []] or ["- 无"]
    lines+=["","## 下周阅读队列(前五)"]
    lines+= [f"- [{x['category']}] {x['title']} (score={x['score']})" for x in queue[:5]] or ["- 队列为空"]
    return "\n".join(lines)+"\n"
def self_test():
    data={"today":"2026-12-19",
      "topics":[{"name":"催化","keywords":["催化","转化率"]}],
      "inbox":[{"title":"催化活性研究","year":2026,"keywords":["催化"]},
               {"title":"催化活性研究","year":2026,"keywords":["催化","转化率"]},
               {"title":"园艺笔记","year":2020,"keywords":["园艺"]}],
      "done":["完成制备"],"read":[],"blockers":[]}
    items,queue,dup=run(data)
    assert dup==1 and len(items)==2
    assert queue[0]["category"]=="催化" and queue[-1]["category"]=="未分类"
    assert "完成制备" in weekly_md(data,queue)
    print("OK research_inbox self-test")
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("input",nargs="?")
    ap.add_argument("-o","--out-dir",default="out")
    ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    if a.self_test: self_test(); return
    if not a.input: ap.error("需要输入JSON路径")
    data=json.load(open(a.input,encoding="utf-8"))
    items,queue,dup=run(data)
    os.makedirs(a.out_dir,exist_ok=True)
    summary={"inbox_unique":len(items),"duplicates_merged":dup,
      "classified":sum(1 for x in items if x["category"]!="未分类"),
      "unclassified":sum(1 for x in items if x["category"]=="未分类"),"items":items}
    open(os.path.join(a.out_dir,"classified_inbox.json"),"w",encoding="utf-8").write(
        json.dumps(summary,ensure_ascii=False,indent=2)+"\n")
    open(os.path.join(a.out_dir,"reading_queue.md"),"w",encoding="utf-8").write(queue_md(queue))
    open(os.path.join(a.out_dir,"weekly_report.md"),"w",encoding="utf-8").write(weekly_md(data,queue))
    print(json.dumps({k:summary[k] for k in ("inbox_unique","duplicates_merged","classified","unclassified")},
                     ensure_ascii=False))
if __name__=="__main__": main()
