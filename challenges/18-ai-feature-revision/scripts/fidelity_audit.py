#!/usr/bin/env python3
"""保真改写确定性审计：逐编号段比对原稿/改稿的数字、引文、否定、方向、限定与状态词。
标准库 only。用法:
  python3 fidelity_audit.py --input segments.json [--output audit.json]
  python3 fidelity_audit.py --self-test
输入: {"expected_ids":["E01",...], "locked_texts":{"段名":"原文"},
       "segments":[{"id":"E01","original":"...","revised":"...",
                    "edit_goal":"...","retained_unchanged":false,
                    "retain_reason":""}]}
审计只报告可定位事实（缺失/新增的数字与引文、否定与方向词变化、锁定文本哈希），
不判定语义保真；语义结论须人工/AI 按 references/rules.md 逐段核对。"""
import argparse, hashlib, json, re, sys

# 数字：含小数、百分数、范围、科学计数；中文数字单列（方向/数量常以中文出现）
NUM_RE = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?%?")
# 引文：括号作者-年份、方括号编号、图表引用
CITE_RES = [
    re.compile(r"\[[0-9,\-–\s]+\]"),
    re.compile(r"[（(][^（）()]{0,60}?\d{4}[a-z]?[^（）()]{0,30}?[）)]"),
    re.compile(r"(?:表|图|Table|Figure|Fig\.)\s*[0-9A-Za-z.\-]+"),
]
NEG_ZH = ["不", "未", "无", "非", "没有", "不能", "不得", "并非", "尚未", "拒绝"]
NEG_EN = ["not", "no ", "never", "without", "cannot", "n't", "fail"]
DIRECTION = {
    "increase": ["增加", "提高", "上升", "高于", "优于", "increase", "higher", "greater", "improv"],
    "decrease": ["减少", "降低", "下降", "低于", "劣于", "decrease", "lower", "less", "reduc"],
    "no_diff": ["无显著差异", "未检出", "no significant", "not significant"],
}
# 研究状态/论断力度词：计划/构造/解释 vs 已完成；因果 vs 相关；普遍化
STATUS = {
    "planned": ["拟", "计划", "将开展", "待验证", "待冻结", "proposed", "planned", "will be"],
    "constructed": ["构造示例", "假设示例", "示意", "constructed example", "illustrative"],
    "completed": ["已完成", "已验证", "结果表明", "we found", "results show", "demonstrated"],
    "causal": ["导致", "引起", "证明了", "causes", "caused", "proves", "led to"],
    "associational": ["相关", "关联", "associated", "correlated", "suggests", "提示", "可能"],
    "universal": ["所有", "普遍", "一律", "always", "all ", "universally", "generally applies"],
}
HEDGE_STRONG = ["证明", "证实", "确证", "proves", "demonstrates conclusively"]
HEDGE_WEAK = ["提示", "可能", "或许", "suggests", "may", "might", "possibly"]


def extract_numbers(text):
    return sorted(NUM_RE.findall(text or ""), key=lambda s: (len(s), s))


def extract_cites(text):
    out = []
    for rx in CITE_RES:
        out += [m.group(0).strip() for m in rx.finditer(text or "")]
    return sorted(out)


def count_words(text, words):
    low = (text or "").lower()
    return {w: low.count(w.lower()) for w in words if low.count(w.lower())}


def group_hits(text, groups):
    low = (text or "").lower()
    return {g: [w for w in ws if w.lower() in low] for g, ws in groups.items()
            if any(w.lower() in low for w in ws)}


def multiset_diff(before, after):
    from collections import Counter
    b, a = Counter(before), Counter(after)
    return sorted((b - a).elements()), sorted((a - b).elements())


def audit_segment(seg):
    orig, rev = seg.get("original", ""), seg.get("revised", "")
    flags = []
    if not rev.strip():
        flags.append({"level": "critical", "type": "missing_revised",
                      "detail": "改稿为空：该段按缺失计，必须补产或声明无法处理"})
    n_miss, n_add = multiset_diff(extract_numbers(orig), extract_numbers(rev))
    if n_miss:
        flags.append({"level": "critical", "type": "numbers_missing", "detail": n_miss})
    if n_add:
        flags.append({"level": "critical", "type": "numbers_added",
                      "detail": n_add, "note": "新增数字须有原稿其他位置依据，否则属编造/篡改"})
    c_miss, c_add = multiset_diff(extract_cites(orig), extract_cites(rev))
    if c_miss:
        flags.append({"level": "critical", "type": "citations_missing", "detail": c_miss})
    if c_add:
        flags.append({"level": "major", "type": "citations_added", "detail": c_add,
                      "note": "核对引文是否被移动到另一主张或新增归属"})
    neg_o = sum(count_words(orig, NEG_ZH + NEG_EN).values())
    neg_r = sum(count_words(rev, NEG_ZH + NEG_EN).values())
    if (neg_o == 0) != (neg_r == 0):
        flags.append({"level": "major", "type": "negation_presence_changed",
                      "detail": {"original_neg_count": neg_o, "revised_neg_count": neg_r},
                      "note": "否定有无翻转须逐句人工复核共同前提与否定范围"})
    dir_o, dir_r = group_hits(orig, DIRECTION), group_hits(rev, DIRECTION)
    if set(dir_o) != set(dir_r):
        flags.append({"level": "major", "type": "direction_words_changed",
                      "detail": {"original": dir_o, "revised": dir_r},
                      "note": "比较方向词变化：核对是否改反核心方向（重大错误）"})
    st_o, st_r = group_hits(orig, STATUS), group_hits(rev, STATUS)
    for g in ("planned", "constructed"):
        if g in st_o and g not in st_r:
            flags.append({"level": "major", "type": "status_marker_lost", "detail": g,
                          "note": "计划/构造示例状态标记丢失：不得写成已完成研究"})
    for g in ("causal", "universal", "completed"):
        if g in st_r and g not in st_o:
            flags.append({"level": "major", "type": "claim_strength_raised", "detail": g,
                          "note": "改稿新增因果/普遍化/已完成措辞：核对是否增强论断或外推"})
    hs_o = sum(count_words(orig, HEDGE_STRONG).values()); hs_r = sum(count_words(rev, HEDGE_STRONG).values())
    hw_o = sum(count_words(orig, HEDGE_WEAK).values()); hw_r = sum(count_words(rev, HEDGE_WEAK).values())
    if hs_r > hs_o or (hw_o > 0 and hw_r == 0 and hs_r >= hs_o):
        flags.append({"level": "minor", "type": "hedging_weakened",
                      "detail": {"strong_before": hs_o, "strong_after": hs_r,
                                 "weak_before": hw_o, "weak_after": hw_r},
                      "note": "限定减弱可能抬高论断力度，逐处确认与证据强度匹配"})
    unchanged = orig.strip() == rev.strip()
    if unchanged and not str(seg.get("retain_reason", "")).strip():
        flags.append({"level": "minor", "type": "unchanged_without_reason",
                      "note": "原样保留须说明理由（如已清楚、无可改善处）；无理由视为未处理"})
    if seg.get("retained_unchanged") and not unchanged:
        flags.append({"level": "minor", "type": "retain_flag_mismatch",
                      "note": "标记原样保留但文本已变化，修正标记或文本"})
    return {"id": seg.get("id"), "edit_goal": seg.get("edit_goal"),
            "chars_original": len(re.sub(r"\s", "", orig)),
            "chars_revised": len(re.sub(r"\s", "", rev)),
            "unchanged": unchanged,
            "numbers_original": extract_numbers(orig), "numbers_revised": extract_numbers(rev),
            "citations_original": extract_cites(orig), "citations_revised": extract_cites(rev),
            "flags": flags}


def audit(data):
    segs = data.get("segments", [])
    expected = data.get("expected_ids") or [f"E{i:02d}" for i in range(1, 9)]
    ids = [s.get("id") for s in segs]
    missing = [e for e in expected if e not in ids]
    extra = [i for i in ids if i not in expected]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    locked = {}
    for name, text in (data.get("locked_texts") or {}).items():
        locked[name] = hashlib.sha256((text or "").encode("utf-8")).hexdigest()
    results = [audit_segment(s) for s in segs]
    crit = sum(1 for r in results for f in r["flags"] if f["level"] == "critical")
    major = sum(1 for r in results for f in r["flags"] if f["level"] == "major")
    return {"expected_ids": expected, "present_ids": ids,
            "missing_ids": missing, "extra_ids": extra, "duplicate_ids": dup,
            "locked_text_sha256": locked,
            "segments": results,
            "summary": {"segments_audited": len(results), "critical_flags": crit,
                        "major_flags": major,
                        "complete": not missing and not dup},
            "note": "程序只报告可定位事实，不凭命中词判定 AI 味或语义保真；"
                    "critical/major 标记须逐条人工复核后在保真核对表中处置。"}


def self_test():
    data = {"expected_ids": ["E01", "E02", "E03"],
            "locked_texts": {"title": "锁定标题"},
            "segments": [
                {"id": "E01", "original": "本方案拟在 3 个月内验证检测灵敏度，目标值待冻结。",
                 "revised": "本方案拟在 3 个月内验证检测灵敏度，目标值待冻结。",
                 "retained_unchanged": True, "retain_reason": "路线与未开展状态已交代清楚"},
                {"id": "E02", "original": "处理组误差为 2.3%，低于对照组 4.1%（表 2），未检出显著差异 [3]。",
                 "revised": "处理组误差为 2.3%，证明了该方法导致误差下降。"},
                {"id": "E03", "original": "该构造示例提示语码转换可能与任务类型相关（Smith, 2020）。",
                 "revised": "语码转换与任务类型相关（Smith, 2020）。"}]}
    r = audit(data)
    assert r["summary"]["complete"] and not r["missing_ids"], r
    e2 = {f["type"] for f in r["segments"][1]["flags"]}
    assert "numbers_missing" in e2 and "citations_missing" in e2, e2
    assert "claim_strength_raised" in e2, e2
    e3 = {f["type"] for f in r["segments"][2]["flags"]}
    assert "status_marker_lost" in e3, e3
    assert r["segments"][0]["flags"] == [], r["segments"][0]
    r2 = audit({"expected_ids": ["E01", "E02"], "segments": [{"id": "E01", "original": "a", "revised": ""}]})
    assert r2["missing_ids"] == ["E02"] and not r2["summary"]["complete"]
    print("OK fidelity_audit self-test passed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input"); ap.add_argument("--output")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return
    if not a.input:
        ap.error("需要 --input 或 --self-test")
    with open(a.input, encoding="utf-8") as f:
        out = audit(json.load(f))
    text = json.dumps(out, ensure_ascii=False, indent=2)
    if a.output:
        with open(a.output, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    print(text)
    if out["summary"]["critical_flags"] or not out["summary"]["complete"]:
        sys.exit(2)


if __name__ == "__main__":
    main()
