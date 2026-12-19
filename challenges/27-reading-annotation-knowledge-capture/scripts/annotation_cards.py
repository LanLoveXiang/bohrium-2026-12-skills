#!/usr/bin/env python3
"""Annotations -> knowledge cards + review queue.
Three layers kept separate: excerpt (verbatim) / comment (reader's words) /
note (new processing, left for the agent, never back-filled into excerpt).
Stdlib only. Usage: annotation_cards.py --input in.json [--output cards.json]
[--markdown cards.md] | --self-test
Input: {"start_date":"YYYY-MM-DD","daily_cap":20,
 "annotations":[{"id","source","page","highlight","comment","tags":[],
                  "importance":"high|normal"}]}
"""
import argparse, json, re, sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

RULE_VERSION = "annotation-cards-v1"
INTERVALS = [1, 3, 7, 14, 30]
CLASS_MARKERS = [
    ("疑问", ["？", "?", "为什么", "不懂", "存疑", "待查"]),
    ("定义", ["是指", "定义为", "称为", "定义"]),
    ("反例/限定", ["然而", "但是", "例外", "不适用于", "局限"]),
    ("方法", ["采用", "通过", "步骤", "算法", "测量", "抽样", "方法"]),
    ("论点", ["认为", "主张", "表明", "证明", "结论"]),
]


def norm(s):
    return re.sub(r"[\s，。；：、,.!?？！;:\"'“”‘’()（）]", "", str(s or "")).lower()


def classify(ann):
    text = f"{ann.get('highlight') or ''} {ann.get('comment') or ''}"
    hits = [label for label, marks in CLASS_MARKERS if any(m in text for m in marks)]
    if re.search(r"\d", ann.get("highlight") or ""):
        hits.append("证据/数据")
    return hits or ["论点"]


def front_of(ann, classes):
    hl = str(ann.get("highlight") or "").strip()
    if "疑问" in classes:
        return f"待查：{ann.get('comment') or hl[:40]}"
    m = re.match(r"^(.{2,20}?)(是指|定义为|称为)", hl)
    if m:
        return f"什么是{m.group(1)}？"
    return hl[:40] + ("…" if len(hl) > 40 else "")


def build(data):
    anns = data.get("annotations", [])
    start = date.fromisoformat(data.get("start_date") or "2026-01-01")
    cap = int(data.get("daily_cap") or 20)
    groups, order = {}, []
    for a in anns:
        key = (a.get("source"), norm(a.get("highlight")))
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(a)
    cards, orphans, questions = [], [], []
    merged = 0
    for i, key in enumerate(order, 1):
        grp = groups[key]
        merged += len(grp) - 1
        head = grp[0]
        classes = classify(head)
        locator_missing = head.get("page") is None and not head.get("chapter")
        card = {"card_id": f"C{i:03d}", "front": front_of(head, classes),
                "classes": classes, "source": head.get("source"),
                "page": head.get("page"), "chapter": head.get("chapter"),
                "excerpt": head.get("highlight"),
                "comments": [g.get("comment") for g in grp if g.get("comment")],
                "note": "", "tags": sorted({t for g in grp for t in g.get("tags", [])}),
                "importance": "high" if any(g.get("importance") == "high" for g in grp)
                              else "normal",
                "source_annotation_ids": [g.get("id") for g in grp],
                "locator_missing": locator_missing,
                "is_question": "疑问" in classes}
        cards.append(card)
        if locator_missing:
            orphans.append(card["card_id"])
        if card["is_question"]:
            questions.append({"card_id": card["card_id"], "front": card["front"],
                              "status": "unresolved_needs_source"})
    # review queue: questions & high importance first, then normal; orphans last
    def prio(c):
        return (0 if c["is_question"] else 1 if c["importance"] == "high" else 2,
                1 if c["locator_missing"] else 0, c["card_id"])
    queue, per_day = [], Counter()
    for c in sorted(cards, key=prio):
        iv = [max(1, x // 2) for x in INTERVALS] if c["importance"] == "high" else INTERVALS
        dates = []
        for d in iv:
            day = start + timedelta(days=d)
            while per_day[day.isoformat()] >= cap:
                day += timedelta(days=1)
            per_day[day.isoformat()] += 1
            dates.append(day.isoformat())
        queue.append({"card_id": c["card_id"], "review_dates": dates,
                      "priority": prio(c)[0]})
    summary = {"annotations": len(anns), "cards": len(cards), "merged_duplicates": merged,
               "orphans_locator_missing": len(orphans), "questions": len(questions),
               "class_counts": dict(Counter(cl for c in cards for cl in c["classes"]))}
    assert summary["annotations"] == summary["cards"] + merged, "counts must close"
    return {"rule_version": RULE_VERSION, "summary": summary, "cards": cards,
            "questions": questions, "orphan_card_ids": orphans,
            "review_queue": queue, "daily_cap": cap, "start_date": start.isoformat()}


def to_markdown(res):
    s = res["summary"]
    lines = ["# 知识卡片", "",
             f"批注 {s['annotations']} 条 → 卡片 {s['cards']} 张（合并重复 {s['merged_duplicates']}，"
             f"定位缺失 {s['orphans_locator_missing']}，疑问 {s['questions']}）", ""]
    for c in res["cards"]:
        loc = f"p.{c['page']}" if c["page"] is not None else "定位缺失"
        lines += [f"## {c['card_id']} [{'/'.join(c['classes'])}] {c['front']}",
                  f"- 来源：{c['source']} {loc}",
                  f"- 原文摘录：{c['excerpt']}",
                  f"- 我的批注：{'；'.join(c['comments']) or '（无）'}",
                  "- 加工理解：（整理时新写并标注日期）", ""]
    lines += ["# 复习队列", "", "| 卡片 | 复习日期 |", "|---|---|"]
    for q in res["review_queue"]:
        lines.append(f"| {q['card_id']} | {', '.join(q['review_dates'])} |")
    if res["questions"]:
        lines += ["", "# 未解决疑问"] + [f"- {q['card_id']} {q['front']}" for q in res["questions"]]
    return "\n".join(lines) + "\n"


def self_test():
    p = Path(__file__).resolve().parent.parent / "examples" / "input.json"
    res = build(json.loads(p.read_text(encoding="utf-8")))
    s = res["summary"]
    assert s["annotations"] == 5 and s["cards"] == 4 and s["merged_duplicates"] == 1, s
    assert s["orphans_locator_missing"] == 1
    assert s["questions"] >= 1
    merged_card = [c for c in res["cards"] if len(c["source_annotation_ids"]) == 2]
    assert len(merged_card) == 1 and len(merged_card[0]["comments"]) == 2
    assert all(c["note"] == "" for c in res["cards"])  # note never pre-filled
    assert len(res["review_queue"]) == 4
    per_day = Counter(d for q in res["review_queue"] for d in q["review_dates"])
    assert all(v <= res["daily_cap"] for v in per_day.values())
    print("OK annotation_cards self-test")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input"); ap.add_argument("--output"); ap.add_argument("--markdown")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return 0
    if not a.input:
        ap.error("need --input")
    res = build(json.loads(Path(a.input).read_text(encoding="utf-8")))
    if a.output:
        Path(a.output).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.markdown:
        Path(a.markdown).write_text(to_markdown(res), encoding="utf-8")
    print(json.dumps(res["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
