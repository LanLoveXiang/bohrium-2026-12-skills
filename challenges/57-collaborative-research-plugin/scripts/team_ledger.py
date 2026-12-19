#!/usr/bin/env python3
"""科研协作插件: 课题组任务/文献/进度台账汇总 + 周会纪要模板. 标准库, 本地运行.
用法: python3 team_ledger.py input.json -o out_dir
"""
import argparse, csv, io, json, os
from datetime import date
STATES={"todo","doing","done","blocked"}
def parse_day(s):
    try: return date.fromisoformat(str(s))
    except Exception: return None
def summarize(data):
    today=parse_day(data.get("today"))
    members=data.get("members",[]) or []
    tasks=data.get("tasks",[]) or []
    overdue=[]; blocked=[]; unowned=[]; invalid=[]; due_soon=[]
    by_member={}; by_project={}
    for t in tasks:
        st=t.get("status"); due=parse_day(t.get("due"))
        if st not in STATES: invalid.append({"id":t.get("id"),"field":"status","value":st})
        if t.get("due") and due is None: invalid.append({"id":t.get("id"),"field":"due","value":t.get("due")})
        owner=t.get("assignee") or ""
        if not owner or (members and owner not in members):
            unowned.append({"id":t.get("id"),"title":t.get("title"),"assignee":owner})
        if today and due and st!="done" and due<today:
            overdue.append({**t,"overdue_days":(today-due).days})
        elif today and due and st!="done" and 0<=(due-today).days<=3:
            due_soon.append({**t,"days_left":(due-today).days})
        if st=="blocked": blocked.append(t)
        for bucket,key in ((by_member,owner or "(无主)"),(by_project,t.get("project") or "(未分项目)")):
            b=bucket.setdefault(key,{"total":0,"done":0,"overdue":0,"blocked":0})
            b["total"]+=1
            if st=="done": b["done"]+=1
            if st=="blocked": b["blocked"]+=1
    overdue_ids={t.get("id") for t in overdue}
    for t in tasks:
        if t.get("id") in overdue_ids:
            by_member[t.get("assignee") or "(无主)"]["overdue"]+=1
            by_project[t.get("project") or "(未分项目)"]["overdue"]+=1
    overdue.sort(key=lambda t:-t["overdue_days"])
    done=sum(1 for t in tasks if t.get("status")=="done")
    return {"today":data.get("today"),"task_count":len(tasks),"done":done,
      "completion_rate":round(done/len(tasks),3) if tasks else None,
      "overdue":overdue,"due_soon":due_soon,"blocked":blocked,
      "unowned":unowned,"invalid":invalid,
      "by_member":by_member,"by_project":by_project,
      "papers":data.get("papers",[]) or []}
def summary_md(s):
    lines=["# 课题组台账汇总","",
      f"- 基准日期: {s['today'] or '未提供(逾期判定未做)'}",
      f"- 任务总数: {s['task_count']}  已完成: {s['done']}  完成率: {s['completion_rate']}",
      f"- 逾期: {len(s['overdue'])}  阻塞: {len(s['blocked'])}  无主: {len(s['unowned'])}  非法字段: {len(s['invalid'])}",
      "","## 按成员","| 成员 | 总数 | 完成 | 逾期 | 阻塞 |","|---|---|---|---|---|"]
    for k,v in s["by_member"].items():
        lines.append(f"| {k} | {v['total']} | {v['done']} | {v['overdue']} | {v['blocked']} |")
    lines+=["","## 按项目","| 项目 | 总数 | 完成 | 逾期 | 阻塞 |","|---|---|---|---|---|"]
    for k,v in s["by_project"].items():
        lines.append(f"| {k} | {v['total']} | {v['done']} | {v['overdue']} | {v['blocked']} |")
    lines+=["","## 逾期清单"]
    lines+=[f"- [{t.get('id')}] {t.get('title')} 责任人:{t.get('assignee')} 截止:{t.get('due')} 逾期{t['overdue_days']}天"
            for t in s["overdue"]] or ["- 无"]
    lines+=["","## 阻塞与无主"]
    lines+=[f"- 阻塞 [{t.get('id')}] {t.get('title')} 责任人:{t.get('assignee')}" for t in s["blocked"]]
    lines+=[f"- 无主 [{t['id']}] {t['title']}" for t in s["unowned"]]
    if not s["blocked"] and not s["unowned"]: lines.append("- 无")
    lines+=["","## 文献分工"]
    lines+=[f"- {p.get('title')} 负责人:{p.get('owner')} 状态:{p.get('status')}" for p in s["papers"]] or ["- 无数据"]
    return "\n".join(lines)+"\n"
def minutes_md(data,s):
    m=data.get("meeting",{}) or {}
    lines=[f"# 周会纪要({m.get('date','日期待填')})","",
      f"参会人: {', '.join(m.get('attendees',[]) or []) or '待填'}","",
      "## 上周行动项回顾(台账自动带入)",
      f"- 完成 {s['done']}/{s['task_count']},逾期 {len(s['overdue'])} 项,阻塞 {len(s['blocked'])} 项"]
    lines+=[f"- 逾期 [{t.get('id')}] {t.get('title')}({t.get('assignee')},逾期{t['overdue_days']}天)" for t in s["overdue"]]
    lines+=["","## 本周决议","- (会上填写,插件不编造决议)","","## 新行动项",
      "| 事项 | 责任人 | 截止 |","|---|---|---|","|  |  |  |","",
      "## 文献分享"]
    lines+=[f"- {p.get('title')}({p.get('owner')},{p.get('status')})" for p in s["papers"]] or ["- 无数据"]
    lines+=["","## 遗留问题","- (会上填写)"]
    return "\n".join(lines)+"\n"
def overdue_csv(s):
    buf=io.StringIO(); w=csv.writer(buf)
    w.writerow(["id","title","assignee","due","status","overdue_days","project"])
    for t in s["overdue"]:
        w.writerow([t.get("id"),t.get("title"),t.get("assignee"),t.get("due"),
                    t.get("status"),t["overdue_days"],t.get("project","")])
    return buf.getvalue()
def self_test():
    data={"today":"2026-12-19","members":["甲","乙"],
      "tasks":[{"id":"T1","title":"a","assignee":"甲","due":"2026-12-18","status":"done","project":"P"},
               {"id":"T2","title":"b","assignee":"乙","due":"2026-12-16","status":"doing","project":"P"},
               {"id":"T3","title":"c","assignee":"","due":"2026-12-20","status":"todo","project":"P"}]}
    s=summarize(data)
    assert s["completion_rate"]==round(1/3,3)
    assert len(s["overdue"])==1 and s["overdue"][0]["overdue_days"]==3
    assert len(s["unowned"])==1 and "新行动项" in minutes_md(data,s)
    print("OK team_ledger self-test")
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("input",nargs="?")
    ap.add_argument("-o","--out-dir",default="out")
    ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    if a.self_test: self_test(); return
    if not a.input: ap.error("需要输入JSON路径")
    data=json.load(open(a.input,encoding="utf-8")); s=summarize(data)
    os.makedirs(a.out_dir,exist_ok=True)
    open(os.path.join(a.out_dir,"ledger_summary.md"),"w",encoding="utf-8").write(summary_md(s))
    open(os.path.join(a.out_dir,"overdue.csv"),"w",encoding="utf-8",newline="").write(overdue_csv(s))
    open(os.path.join(a.out_dir,"meeting_minutes.md"),"w",encoding="utf-8").write(minutes_md(data,s))
    print(json.dumps({"task_count":s["task_count"],"overdue":len(s["overdue"]),
      "completion_rate":s["completion_rate"],"unowned":len(s["unowned"])},ensure_ascii=False))
if __name__=="__main__": main()
