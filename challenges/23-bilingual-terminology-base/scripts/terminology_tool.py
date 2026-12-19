#!/usr/bin/env python3
"""专业领域中英术语库一致性工具：去重、冲突译法检测、覆盖率统计。标准库 only。
用法: python3 terminology_tool.py --input input.json
      python3 terminology_tool.py --self-test
输入: {"terms":[{"zh":"机器学习","en":"machine learning","abbr":"ML","domain":"AI",
                  "source":"教材/标准名","definition":"...","status":"approved|draft"}],
       "corpus_terms":["机器学习","深度学习",...]}   # 待覆盖的术语清单(可选)
输出: 去重后条目、冲突(同中异英/同英异中/缩写冲突)、字段缺失、覆盖率、未覆盖清单。"""
import argparse, json, re
from collections import defaultdict


def norm_en(s):
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def norm_zh(s):
    return re.sub(r"\s+", "", (s or "").strip())


def analyze(data):
    terms = data.get("terms", [])
    seen, deduped, duplicates = {}, [], []
    for i, t in enumerate(terms):
        key = (norm_zh(t.get("zh")), norm_en(t.get("en")))
        if key in seen:
            duplicates.append({"index": i, "zh": t.get("zh"), "en": t.get("en"),
                               "duplicate_of_index": seen[key]})
        else:
            seen[key] = i
            deduped.append(t)

    zh_to_en, en_to_zh, abbr_to_en = defaultdict(set), defaultdict(set), defaultdict(set)
    for t in deduped:
        if t.get("zh") and t.get("en"):
            zh_to_en[norm_zh(t["zh"])].add(norm_en(t["en"]))
            en_to_zh[norm_en(t["en"])].add(norm_zh(t["zh"]))
        if t.get("abbr") and t.get("en"):
            abbr_to_en[t["abbr"].strip().upper()].add(norm_en(t["en"]))

    conflicts = []
    for zh, ens in sorted(zh_to_en.items()):
        if len(ens) > 1:
            conflicts.append({"type": "same_zh_multiple_en", "zh": zh, "en_variants": sorted(ens),
                              "action": "选定首选译法，其余标为别名并注明适用语境，不得静默删除"})
    for en, zhs in sorted(en_to_zh.items()):
        if len(zhs) > 1:
            conflicts.append({"type": "same_en_multiple_zh", "en": en, "zh_variants": sorted(zhs),
                              "action": "确认是同义异译还是概念混淆；同义选首选，异概念须拆条目加限定"})
    for abbr, ens in sorted(abbr_to_en.items()):
        if len(ens) > 1:
            conflicts.append({"type": "abbr_collision", "abbr": abbr, "en_variants": sorted(ens),
                              "action": "缩写冲突：正文首次出现必须给全称，术语库中加领域限定"})

    missing_fields = []
    for t in deduped:
        miss = [f for f in ("zh", "en", "source") if not str(t.get(f, "")).strip()]
        if miss:
            missing_fields.append({"zh": t.get("zh"), "en": t.get("en"), "missing": miss,
                                   "note": "无来源的译法不得标 approved"})
    approved_without_source = [t.get("zh") for t in deduped
                               if t.get("status") == "approved" and not str(t.get("source", "")).strip()]

    corpus = data.get("corpus_terms", []) or []
    covered, uncovered = [], []
    have_zh = {norm_zh(t.get("zh")) for t in deduped}
    have_en = {norm_en(t.get("en")) for t in deduped}
    for c in corpus:
        if norm_zh(c) in have_zh or norm_en(c) in have_en:
            covered.append(c)
        else:
            uncovered.append(c)
    coverage = round(len(covered) / len(corpus), 4) if corpus else None

    by_domain = defaultdict(int)
    for t in deduped:
        by_domain[t.get("domain") or "未分类"] += 1

    return {"input_count": len(terms), "deduped_count": len(deduped),
            "duplicates_removed": duplicates, "conflicts": conflicts,
            "missing_fields": missing_fields,
            "approved_without_source": approved_without_source,
            "coverage": {"corpus_size": len(corpus), "covered": len(covered),
                         "rate": coverage, "uncovered_terms": uncovered},
            "by_domain": dict(by_domain),
            "terms": deduped,
            "note": "冲突只报告不自动裁决；首选译法须由领域专家或权威来源确认后写入 status。"}


def self_test():
    data = {"terms": [
                {"zh": "机器学习", "en": "machine learning", "abbr": "ML", "domain": "AI", "source": "教材A", "status": "approved"},
                {"zh": "机器学习", "en": "Machine  Learning", "abbr": "ML", "domain": "AI", "source": "教材A"},
                {"zh": "机器学习", "en": "machinery learning", "domain": "AI", "source": ""},
                {"zh": "深度学习", "en": "deep learning", "abbr": "DL", "domain": "AI", "source": "教材A"},
                {"zh": "神经网络", "en": "deep learning", "domain": "AI", "source": "教材B"}],
            "corpus_terms": ["机器学习", "深度学习", "强化学习"]}
    r = analyze(data)
    assert r["deduped_count"] == 4 and len(r["duplicates_removed"]) == 1, r
    types = {c["type"] for c in r["conflicts"]}
    assert "same_zh_multiple_en" in types and "same_en_multiple_zh" in types, r["conflicts"]
    assert r["coverage"]["uncovered_terms"] == ["强化学习"], r["coverage"]
    assert abs(r["coverage"]["rate"] - 2 / 3) < 1e-3
    print("OK terminology_tool self-test passed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input"); ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return
    if not a.input:
        ap.error("需要 --input 或 --self-test")
    with open(a.input, encoding="utf-8") as f:
        print(json.dumps(analyze(json.load(f)), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
