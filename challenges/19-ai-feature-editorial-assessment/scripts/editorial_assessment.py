#!/usr/bin/env python3
"""编辑问题评估量表：AI 特征 ≠ 编辑问题。逐项以证据打分，无证据不得定级。标准库 only。
用法: python3 editorial_assessment.py --input input.json
      python3 editorial_assessment.py --self-test
输入: {"features_observed":["套话密度高",...],
       "items":[{"dimension":"factual_error","evidence":"原文引文或核查记录",
                  "locator":"第3段","severity":0-3,"verified":true}]}
维度: factual_error 虚构/错误事实, fabricated_citation 虚构引用, data_integrity 数据完整性,
      author_voice 作者声音/原创性, disclosure 披露合规, language_quality 语言质量,
      plagiarism 抄袭/重复发表。severity: 0无 1轻微 2明确 3严重。
规则: verified=false 的条目只记为“待核查”，不计入定级；仅有文体特征而无实质维度证据时，
      结论上限为 minor_language_revision。"""
import argparse, json

DIMENSIONS = {
    "factual_error": {"label": "事实错误", "weight": 3, "substantive": True},
    "fabricated_citation": {"label": "虚构引用", "weight": 3, "substantive": True},
    "data_integrity": {"label": "数据完整性", "weight": 3, "substantive": True},
    "plagiarism": {"label": "抄袭/重复发表", "weight": 3, "substantive": True},
    "disclosure": {"label": "披露合规", "weight": 2, "substantive": True},
    "author_voice": {"label": "作者声音/原创性", "weight": 1, "substantive": False},
    "language_quality": {"label": "语言质量", "weight": 1, "substantive": False},
}


def assess(data):
    items = data.get("items", [])
    rows, unverified, invalid = [], [], []
    per_dim = {d: 0 for d in DIMENSIONS}
    for it in items:
        dim = it.get("dimension")
        if dim not in DIMENSIONS:
            invalid.append(it)
            continue
        sev = it.get("severity", 0)
        if sev not in (0, 1, 2, 3):
            invalid.append(it)
            continue
        has_evidence = bool(str(it.get("evidence", "")).strip()) and bool(str(it.get("locator", "")).strip())
        verified = bool(it.get("verified")) and has_evidence
        row = {"dimension": dim, "label": DIMENSIONS[dim]["label"], "severity": sev,
               "evidence": it.get("evidence", ""), "locator": it.get("locator", ""),
               "counted": verified,
               "reason_not_counted": None if verified else
               ("缺证据引文或定位" if not has_evidence else "未完成核查(verified=false)")}
        rows.append(row)
        if verified:
            per_dim[dim] = max(per_dim[dim], sev)
        elif sev > 0:
            unverified.append(row)

    weighted = sum(per_dim[d] * DIMENSIONS[d]["weight"] for d in DIMENSIONS)
    substantive_max = max((per_dim[d] for d in DIMENSIONS if DIMENSIONS[d]["substantive"]), default=0)
    features = data.get("features_observed", [])

    if substantive_max >= 3 or weighted >= 12:
        verdict, action = "major_editorial_issue", "退回作者逐项回应并提供原始记录/数据；按期刊政策决定是否送伦理审查"
    elif substantive_max == 2 or weighted >= 6:
        verdict, action = "moderate_editorial_issue", "大修：逐项修正并附证据，复审时核对修改点"
    elif weighted >= 2 or per_dim["language_quality"] >= 2 or per_dim["author_voice"] >= 2:
        verdict, action = "minor_language_revision", "语言/表达层面的小修，不上升为学术诚信问题"
    elif unverified:
        verdict, action = "insufficient_evidence", "先完成待核查项的核查，再定级；不得凭文体特征定性"
    else:
        verdict, action = "no_editorial_issue_found", "未见编辑问题；文体特征本身不构成问题"

    caps = []
    if features and substantive_max == 0 and verdict in ("major_editorial_issue", "moderate_editorial_issue"):
        caps.append("仅有文体特征、无实质维度证据，定级已封顶为语言小修")
    return {"features_observed": features,
            "feature_note": "AI 特征(套话/句式/连接词)只是筛查信号，不是编辑问题的证据。",
            "items": rows, "per_dimension_max_severity": per_dim,
            "weighted_score": weighted, "substantive_max_severity": substantive_max,
            "unverified_items": unverified, "invalid_items": invalid,
            "verdict": verdict, "recommended_action": action, "caps_applied": caps,
            "next_checks": [f"核查 {r['label']} @ {r['locator'] or '未定位'}" for r in unverified]}


def self_test():
    # 只有文体特征、无实质证据 -> 不得定性为重大问题
    r = assess({"features_observed": ["套话密度高", "三段式排比多"],
                "items": [{"dimension": "language_quality", "evidence": "“综上所述”出现6次",
                           "locator": "全文", "severity": 2, "verified": True}]})
    assert r["verdict"] == "minor_language_revision", r
    # 虚构引用已核实 severity 3 -> 重大
    r2 = assess({"features_observed": [],
                 "items": [{"dimension": "fabricated_citation",
                            "evidence": "DOI 10.0000/fake 在 Crossref 无记录",
                            "locator": "参考文献[7]", "severity": 3, "verified": True}]})
    assert r2["verdict"] == "major_editorial_issue", r2
    # 未核实 -> 待核查不定级
    r3 = assess({"items": [{"dimension": "factual_error", "evidence": "疑似数值对不上",
                            "locator": "表2", "severity": 3, "verified": False}]})
    assert r3["verdict"] == "insufficient_evidence" and r3["weighted_score"] == 0, r3
    # 缺证据不计数
    r4 = assess({"items": [{"dimension": "plagiarism", "evidence": "", "locator": "",
                            "severity": 3, "verified": True}]})
    assert r4["weighted_score"] == 0 and r4["unverified_items"], r4
    print("OK editorial_assessment self-test passed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input"); ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return
    if not a.input:
        ap.error("需要 --input 或 --self-test")
    with open(a.input, encoding="utf-8") as f:
        print(json.dumps(assess(json.load(f)), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
