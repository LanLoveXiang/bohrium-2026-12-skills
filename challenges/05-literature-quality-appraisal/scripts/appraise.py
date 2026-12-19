#!/usr/bin/env python3
"""Literature quality appraisal: domain rubric with evidence-location gate.

Iron rule: an item without an evidence locator (page/section/table/figure/
line/field) AND a quote-or-value receives NO score -- it is recorded as
unscored_no_evidence, however plausible the rating looks. Ratings are
yes / no / unclear per item; the output is a domain profile, not a single
summed score that lets strengths mask a fatal flaw.
Overall: high_concern if any critical item = no; some_concerns if any item
= unclear or non-critical no; low_concern only if every item scored yes;
insufficient_evidence if any critical item is unscored.
Input JSON:
{"rubric":[{"domain":"selection","items":[{"id":"S1","question":"...",
             "critical":true}]}],
 "studies":[{"id":"ST1","design":"RCT","answers":{
   "S1":{"rating":"yes","locator":"p.3, Methods para 2","quote":"..."}}}]}
If rubric omitted, a generic 5-domain rubric is used and named in output.
Usage: appraise.py input.json [output.json] | --self-test
"""
import json, re, sys

DEFAULT_RUBRIC = [
    {"domain": "selection", "items": [
        {"id": "SEL1", "question": "纳入/排除标准是否预先明确且可复现", "critical": True},
        {"id": "SEL2", "question": "样本来源与招募方式是否交代清楚", "critical": False}]},
    {"domain": "measurement", "items": [
        {"id": "MEA1", "question": "暴露/干预与结局的测量方法是否有效且一致", "critical": True},
        {"id": "MEA2", "question": "结局评估是否盲法或客观指标", "critical": False}]},
    {"domain": "confounding", "items": [
        {"id": "CON1", "question": "关键混杂因素是否识别并控制（设计或分析）", "critical": True}]},
    {"domain": "attrition_missing", "items": [
        {"id": "ATT1", "question": "失访/缺失比例与处理方式是否报告", "critical": False}]},
    {"domain": "reporting_analysis", "items": [
        {"id": "REP1", "question": "主要结局是否与预注册/方案一致，有无选择性报告迹象", "critical": True},
        {"id": "REP2", "question": "统计方法与数据结构是否匹配，效应量与不确定性是否完整报告", "critical": False}]},
]
LOCATOR_RE = re.compile(r"(p\.?\s*\d|page|页|section|§|para|段|table|表\s*\d|figure|fig\.?|图\s*\d|line|行|appendix|附录|methods|results|字段|field)", re.I)

def appraise_study(study, rubric):
    answers = study.get("answers", {})
    domains, unscored, flags = [], [], []
    any_critical_no = any_critical_unscored = any_concern = False
    total_items = scored_items = 0
    for dom in rubric:
        items_out = []
        for item in dom["items"]:
            total_items += 1
            a = answers.get(item["id"], {})
            rating = str(a.get("rating", "")).lower()
            locator, quote = a.get("locator"), a.get("quote")
            has_evidence = bool(locator and quote and LOCATOR_RE.search(str(locator)))
            if rating not in ("yes", "no", "unclear"):
                status, scored = "unscored_no_rating", False
            elif not has_evidence:
                status, scored = "unscored_no_evidence", False
                flags.append(f"{item['id']} 给出评级 {rating} 但无合格证据定位，按规则不计分")
            else:
                status, scored = "scored", True
                scored_items += 1
            if not scored:
                unscored.append(item["id"])
                if item.get("critical"):
                    any_critical_unscored = True
            else:
                if rating == "no" and item.get("critical"):
                    any_critical_no = True
                elif rating in ("no", "unclear"):
                    any_concern = True
            items_out.append({"item_id": item["id"], "question": item["question"],
                              "critical": bool(item.get("critical")),
                              "rating": rating or None, "status": status,
                              "locator": locator, "quote": quote})
        scored_ratings = [i["rating"] for i in items_out if i["status"] == "scored"]
        if any(i["status"] != "scored" and i["critical"] for i in items_out):
            verdict = "insufficient_evidence"
        elif any(i["rating"] == "no" and i["critical"] for i in items_out if i["status"] == "scored"):
            verdict = "high_concern"
        elif any(r in ("no", "unclear") for r in scored_ratings) or len(scored_ratings) < len(items_out):
            verdict = "some_concerns"
        else:
            verdict = "low_concern"
        domains.append({"domain": dom["domain"], "verdict": verdict, "items": items_out})
    if any_critical_unscored:
        overall = "insufficient_evidence"
    elif any_critical_no:
        overall = "high_concern"
    elif any_concern or unscored:
        overall = "some_concerns"
    else:
        overall = "low_concern"
    return {"study_id": study.get("id"), "design": study.get("design"),
            "overall": overall, "domain_profile": domains,
            "completeness": {"scored": scored_items, "total": total_items,
                             "ratio": round(scored_items / total_items, 4) if total_items else None},
            "unscored_items": unscored, "flags": flags,
            "note": "不输出单一总分：总分会掩盖关键域的致命缺陷，以域剖面为准"}

def appraise(data):
    rubric = data.get("rubric") or DEFAULT_RUBRIC
    return {"rubric_source": "input" if data.get("rubric") else "default_generic_5_domain",
            "studies": [appraise_study(s, rubric) for s in data.get("studies", [])]}

def self_test():
    good = {"rating": "yes", "locator": "p.3 Methods", "quote": "consecutive patients enrolled"}
    studies = [
        {"id": "OK1", "design": "cohort", "answers": {
            k: dict(good) for k in ["SEL1", "SEL2", "MEA1", "MEA2", "CON1", "ATT1", "REP1", "REP2"]}},
        {"id": "NOEV", "design": "RCT", "answers": {
            "SEL1": {"rating": "yes"},  # no locator: must not score
            "MEA1": dict(good), "CON1": dict(good), "REP1": dict(good)}},
        {"id": "FATAL", "design": "cohort", "answers": {
            "SEL1": dict(good), "MEA1": dict(good),
            "CON1": {"rating": "no", "locator": "Table 2", "quote": "no adjustment performed"},
            "REP1": dict(good)}}]
    out = appraise({"studies": studies})
    by = {s["study_id"]: s for s in out["studies"]}
    assert by["OK1"]["overall"] == "low_concern" and by["OK1"]["completeness"]["ratio"] == 1.0
    assert by["NOEV"]["overall"] == "insufficient_evidence"
    assert "SEL1" in by["NOEV"]["unscored_items"] and by["NOEV"]["flags"]
    assert by["FATAL"]["overall"] == "high_concern"
    conf = [d for d in by["FATAL"]["domain_profile"] if d["domain"] == "confounding"][0]
    assert conf["verdict"] == "high_concern"
    print("OK appraise self-test passed")

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    elif len(sys.argv) >= 2:
        with open(sys.argv[1], encoding="utf-8") as f:
            out = appraise(json.load(f))
        text = json.dumps(out, ensure_ascii=False, indent=2)
        if len(sys.argv) >= 3:
            with open(sys.argv[2], "w", encoding="utf-8") as f:
                f.write(text + "\n")
        else:
            print(text)
    else:
        print(__doc__); sys.exit(2)
