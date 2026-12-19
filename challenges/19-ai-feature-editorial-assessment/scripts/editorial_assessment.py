#!/usr/bin/env python3
"""候选覆盖与字段校验：逐候选二元判断表的完整性检查。标准库 only。
用法: python3 editorial_assessment.py --input candidates.json
      python3 editorial_assessment.py --self-test
输入: {"expected_ids":["C01-1",...],
       "candidates":[{"candidate_id":"C01-1","feature":"...","verdict":"应修改|应保留",
                      "context_function":"...","evidence":"...","handling":"..."}]}
只查覆盖与格式（缺项/重复/多余/verdict 二值/字段非空），不代替语境判断。"""
import argparse, json, sys
from collections import Counter

FIELDS = ["candidate_id", "feature", "verdict", "context_function", "evidence", "handling"]
VERDICTS = {"应修改", "应保留"}

def check(data):
    errors, warnings = [], []
    cands = data.get("candidates") or []
    expected = [str(x) for x in (data.get("expected_ids") or [])]
    ids = [str(c.get("candidate_id", "")) for c in cands if isinstance(c, dict)]
    for dup, n in Counter(ids).items():
        if n > 1: errors.append(f"编号重复: {dup} x{n}")
    if expected:
        for m in sorted(set(expected) - set(ids)): errors.append(f"缺项: {m}")
        for x in sorted(set(ids) - set(expected)): errors.append(f"候选范围外多余行: {x}")
    else:
        warnings.append("未提供 expected_ids，无法核对覆盖率")
    counts = Counter()
    for c in cands:
        if not isinstance(c, dict):
            errors.append("候选行不是对象"); continue
        cid = c.get("candidate_id", "?")
        for f in FIELDS:
            if not str(c.get(f, "")).strip(): errors.append(f"{cid}: 字段 {f} 为空")
        v = c.get("verdict")
        if v not in VERDICTS: errors.append(f"{cid}: verdict 非二选一: {v!r}")
        else: counts[v] += 1
    return {"ok": not errors, "errors": errors, "warnings": warnings,
            "total": len(cands), "expected_total": len(expected) or None,
            "verdict_counts": dict(counts)}

def self_test():
    good = {"expected_ids": ["X-1", "X-2"], "candidates": [
        {"candidate_id": "X-1", "feature": "空泛强调", "verdict": "应修改",
         "context_function": "无具体所指", "evidence": "第2段原文摘录", "handling": "只清理强调语，保留数字"},
        {"candidate_id": "X-2", "feature": "限定语", "verdict": "应保留",
         "context_function": "限定适用范围", "evidence": "第3段原文摘录", "handling": "保护适用条件，不得弱化"}]}
    r = check(good); assert r["ok"] and r["verdict_counts"] == {"应修改": 1, "应保留": 1}, r
    bad = {"expected_ids": ["X-1", "X-2"], "candidates": [
        {"candidate_id": "X-1", "feature": "f", "verdict": "待定",
         "context_function": "", "evidence": "e", "handling": "h"}]}
    r = check(bad); assert not r["ok"] and len(r["errors"]) >= 3, r
    print("self-test passed")

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--input"); ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test: self_test(); return
    if not a.input: ap.error("--input required")
    with open(a.input, encoding="utf-8") as f: data = json.load(f)
    print(json.dumps(check(data), ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
