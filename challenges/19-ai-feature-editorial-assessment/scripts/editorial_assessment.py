#!/usr/bin/env python3
"""候选覆盖与字段校验：逐候选二元判断表的完整性检查。标准库 only。
用法:
  python3 editorial_assessment.py --input candidates.json [--output coverage_check.json]
  python3 editorial_assessment.py --result result.json [--expected-ids C01-1,C01-2] [--output coverage_check.json]
  python3 editorial_assessment.py --self-test
--input 输入: {"expected_ids":["C01-1",...],
       "candidates":[{"candidate_id":"C01-1","feature":"...","verdict":"应修改|应保留",
                      "context_function":"...","evidence":"...","handling":"..."}],
       "summary":{"total":8,"revise":3,"keep":5}}   # summary 可选，给了就核对计数
--result 输入: 平台 result.json（case_id/result.candidates/result.summary/status/
       evidence/uncertainties），逐项核对 output_contract 外层字段与计数一致性。
只查覆盖与格式（缺项/重复/多余/verdict 二值/字段非空/证据锚定形式/计数一致），
不代替语境判断；warnings 是复核信号，不是改判指令。
硬校验（error，退出码 1）：candidates 为空、--input 缺 expected_ids 或 summary、
summary 非整数或计数不一致、evidence 过短（<12 字符，容不下摘录+定位）；
--result 模式另查 status 枚举、uncertainties 为数组、completed 时
case_id/外层 evidence/summary 不得缺空。摘录引号、定位词、handling 分级词
等措辞相关项只给 warning，避免误伤等价表述。"""
import argparse, json, os, re, sys
from collections import Counter

FIELDS = ["candidate_id", "feature", "verdict", "context_function", "evidence", "handling"]
VERDICTS = {"应修改", "应保留"}
# context_function 写成这些套话 = 没点名具体功能（rules.md §9 比例自检）
GENERIC_FUNCTION = ("强调重要性", "起强调作用", "承上启下", "增强可读性", "使表达更",
                    "突出重点", "引起读者注意", "学术表达", "连接上下文", "总结上文")
# handling 处置分级词（rules.md §13）：应修改须落到一种处置，应保留须落到保护对象
REVISE_ACTIONS = ("只清理", "清理", "删除", "压缩", "降级", "补限定", "补支撑", "拆分", "合并")
KEEP_ACTIONS = ("保护", "不得", "保留", "勿删", "不可删", "不得弱化", "不得删除")
LOCATOR_RE = re.compile(r"(第\s*\d+\s*[段节句]|段落|章节|小节|锚点|高亮|C0\d|P01|表\s*\d|图\s*\d|方法|结果|讨论|局限|结论|命题|伦理|框架)")
QUOTE_RE = re.compile(r"[「『“\"].{4,}[」』”\"]")

def check(data, require_expected=False, require_summary=False):
    errors, warnings = [], []
    cands = data.get("candidates") or []
    expected = [str(x) for x in (data.get("expected_ids") or [])]
    if not isinstance(cands, list):
        return {"ok": False, "errors": ["candidates 不是数组"], "warnings": [],
                "total": 0, "expected_total": len(expected) or None, "verdict_counts": {}}
    if not cands:
        errors.append("candidates 为空：每个候选恰好一行，不得空表交付")
    if any(not str(x).strip() for x in expected):
        errors.append("expected_ids 含空编号")
    ids = [str(c.get("candidate_id", "")) for c in cands if isinstance(c, dict)]
    for dup, n in Counter(ids).items():
        if n > 1: errors.append(f"编号重复: {dup} x{n}")
    if expected:
        for m in sorted(set(expected) - set(ids)): errors.append(f"缺项: {m}")
        for x in sorted(set(ids) - set(expected)): errors.append(f"候选范围外多余行: {x}")
        # 顺序与清单不一致不算错，但提示（便于评审逐行对照）
        if set(ids) == set(expected) and ids != expected:
            warnings.append("candidates 顺序与 expected_ids 不一致，建议按清单顺序排列")
    elif require_expected:
        errors.append("缺 expected_ids：无法核对覆盖率，须填入全部候选编号")
    else:
        warnings.append("未提供 expected_ids，无法核对覆盖率")
    counts = Counter()
    functions = []
    for c in cands:
        if not isinstance(c, dict):
            errors.append("候选行不是对象"); continue
        cid = c.get("candidate_id", "?")
        for f in FIELDS:
            if not str(c.get(f, "")).strip(): errors.append(f"{cid}: 字段 {f} 为空")
        v = c.get("verdict")
        if v not in VERDICTS: errors.append(f"{cid}: verdict 非二选一: {v!r}")
        else: counts[v] += 1
        ev, hd, cf = (str(c.get(k, "")) for k in ("evidence", "handling", "context_function"))
        ft = str(c.get("feature", ""))
        if ev and len(ev.strip()) < 12: errors.append(f"{cid}: evidence 过短（<12 字符），须含原文摘录+定位")
        if ev and not QUOTE_RE.search(ev):
            warnings.append(f"{cid}: evidence 无引号原文摘录（须逐字摘录候选所在句）")
        if ev and not LOCATOR_RE.search(ev):
            warnings.append(f"{cid}: evidence 无可回查定位（段落/章节/锚点）")
        if cf:
            functions.append(cf.strip())
            if cf.strip() == ft.strip():
                warnings.append(f"{cid}: context_function 与 feature 相同，未写具体语境功能")
            if len(cf.strip()) < 8:
                warnings.append(f"{cid}: context_function 过短，须点名具体功能（限定谁/哪一步/哪条边界）")
            if any(g in cf for g in GENERIC_FUNCTION):
                warnings.append(f"{cid}: context_function 含套话，未点名具体功能；点不出名是应修改信号")
        if ft and len(ft.strip()) < 4:
            warnings.append(f"{cid}: feature 过短，须用普通语言描述观察到的形式")
        if v == "应保留" and hd and not any(k in hd for k in KEEP_ACTIONS):
            warnings.append(f"{cid}: 应保留但 handling 未写明保护对象")
        if v == "应修改" and hd and not any(k in hd for k in REVISE_ACTIONS):
            warnings.append(f"{cid}: 应修改但 handling 未落到处置分级（只清理/降级/补限定/拆分等）")
        if v == "应修改" and hd and not any(k in hd for k in ("保留", "不可丢失", "不变", "不得")):
            warnings.append(f"{cid}: 应修改但 handling 未写不可丢失信息")
    if cands and len(counts) == 1 and len(cands) >= 4:
        warnings.append("全部候选同一 verdict：逐项重审，固定案例通常两类皆有")
    if len(functions) >= 4 and len(set(functions)) <= max(1, len(functions) // 3):
        warnings.append("context_function 高度雷同：逐项写本候选的具体功能，勿套模板")
    summary = data.get("summary")
    if require_summary and not isinstance(summary, dict):
        errors.append("缺 summary：须含 total/revise/keep 三数并与逐行计数一致")
    if isinstance(summary, dict):
        for k, v in summary.items():
            if not isinstance(v, int) or isinstance(v, bool):
                errors.append(f"summary.{k} 非整数: {v!r}")
        want = {"total": len(cands), "revise": counts.get("应修改", 0), "keep": counts.get("应保留", 0)}
        # 兼容中文键
        alias = {"total": ("total", "候选总数", "总数"), "revise": ("revise", "应修改", "应修改数"),
                 "keep": ("keep", "应保留", "应保留数")}
        for key, names in alias.items():
            for name in names:
                if name in summary and summary[name] != want[key]:
                    errors.append(f"summary.{name}={summary[name]} 与逐行计数 {want[key]} 不一致")
    return {"ok": not errors, "errors": errors, "warnings": warnings,
            "total": len(cands), "expected_total": len(expected) or None,
            "verdict_counts": dict(counts)}

def check_result(data, expected_ids=None):
    """核对平台 result.json 外层契约 + 内层候选表。"""
    errors, warnings = [], []
    for f in ("case_id", "result", "evidence", "status", "uncertainties"):
        if f not in data: errors.append(f"result.json 缺外层字段: {f}")
    status = data.get("status")
    if status not in ("completed", "partial", "blocked",
                       "成功", "部分完成", "无法判断", "失败"):
        errors.append(f"status 缺失或非法: {status!r}（须 completed/partial/blocked）")
    done = status in ("completed", "成功")
    if done and not data.get("case_id"):
        errors.append("status=completed 但 case_id 为空：须原样回填输入 case_id")
    if "uncertainties" in data and not isinstance(data.get("uncertainties"), list):
        errors.append("uncertainties 须为数组（无存疑写 []）")
    result = data.get("result") or {}
    if not isinstance(result, dict):
        errors.append("result 不是对象"); result = {}
    inner = {"candidates": result.get("candidates") or [],
             "expected_ids": expected_ids or result.get("expected_ids") or [],
             "summary": result.get("summary")}
    r = check(inner, require_summary=done)
    errors += r["errors"]; warnings += r["warnings"]
    if done and r["errors"]:
        errors.append("status=completed 但候选表校验有错误，须修复或改 partial")
    if not data.get("evidence"):
        if done:
            errors.append("status=completed 但外层 evidence 为空：须含每项关键判断定位与脚本校验摘要")
        else:
            warnings.append("外层 evidence 为空：须含每项关键判断定位与脚本校验摘要")
    return {"ok": not errors, "errors": errors, "warnings": warnings,
            "total": r["total"], "expected_total": r["expected_total"],
            "verdict_counts": r["verdict_counts"], "case_id": data.get("case_id"),
            "status": data.get("status")}

def _row(cid, verdict, **kw):
    base = {"candidate_id": cid, "feature": "空泛强调语", "verdict": verdict,
            "context_function": "强调后无具体信息增量",
            "evidence": "第2段原文摘录「该方法至关重要。」（段落定位：第2段）",
            "handling": "只清理强调语，保留句中数字与限定不变"}
    base.update(kw); return base

def self_test():
    good = {"expected_ids": ["X-1", "X-2"], "summary": {"total": 2, "revise": 1, "keep": 1},
            "candidates": [
                _row("X-1", "应修改"),
                _row("X-2", "应保留", feature="适用范围限定语",
                     context_function="限定结论仅适用于成人门诊人群",
                     evidence="第3段原文摘录「仅适用于成人门诊患者。」（段落定位：第3段）",
                     handling="保护适用条件，不得删除或弱化人群限定")]}
    r = check(good); assert r["ok"] and not r["warnings"], r
    assert r["verdict_counts"] == {"应修改": 1, "应保留": 1}, r
    bad = {"expected_ids": ["X-1", "X-2"], "candidates": [
        {"candidate_id": "X-1", "feature": "f", "verdict": "待定",
         "context_function": "", "evidence": "e", "handling": "h"}]}
    r = check(bad); assert not r["ok"] and len(r["errors"]) >= 3, r
    same = {"expected_ids": [f"Y-{i}" for i in range(4)], "candidates": [
        {"candidate_id": f"Y-{i}", "feature": "强调语", "verdict": "应保留",
         "context_function": "强调重要性", "evidence": "短", "handling": "看看"} for i in range(4)]}
    r = check(same); assert not r["ok"] and len(r["warnings"]) >= 4, r  # evidence 过短已升 error
    # 硬校验: --input 严格模式缺 expected_ids/summary、空 candidates 均报错
    r = check({"candidates": good["candidates"]},
              require_expected=True, require_summary=True)
    assert not r["ok"] and len(r["errors"]) >= 2, r
    assert not check({"expected_ids": [], "candidates": [], "summary": {}})["ok"]
    # summary 计数不一致 = error
    mismatch = {"expected_ids": ["X-1"], "summary": {"total": 1, "revise": 0, "keep": 1},
                "candidates": [_row("X-1", "应修改")]}
    r = check(mismatch); assert not r["ok"] and any("summary" in e for e in r["errors"]), r
    # result.json 契约模式
    res = {"case_id": "C01", "status": "completed", "evidence": [{"claim": "x"}],
           "uncertainties": [], "result": {"candidates": good["candidates"],
           "summary": {"total": 2, "revise": 1, "keep": 1}}}
    r = check_result(res, ["X-1", "X-2"]); assert r["ok"], r
    res2 = {"status": "completed", "result": {"candidates": []}}
    r = check_result(res2); assert not r["ok"] and len(r["errors"]) >= 3, r
    res3 = dict(res, status="done", evidence=[], uncertainties="none")
    r = check_result(res3, ["X-1", "X-2"])
    assert not r["ok"] and len(r["errors"]) >= 2, r  # status 非法 + uncertainties 非数组
    print("self-test passed")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input"); ap.add_argument("--result")
    ap.add_argument("--expected-ids", help="逗号分隔，仅 --result 模式用")
    ap.add_argument("--output", help="把校验 JSON 写到该路径（父目录不存在则创建）")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test: self_test(); return
    if bool(a.input) == bool(a.result):
        ap.error("exactly one of --input / --result required")
    path = a.input or a.result
    try:
        with open(path, encoding="utf-8") as f: data = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"ERROR: 无法读取/解析 {path}: {e}", file=sys.stderr)
        sys.exit(2)
    if a.input:
        out = check(data, require_expected=True, require_summary=True)
    else:
        exp = [s.strip() for s in a.expected_ids.split(",") if s.strip()] if a.expected_ids else None
        out = check_result(data, exp)
    text = json.dumps(out, ensure_ascii=False, indent=2)
    if a.output:
        parent = os.path.dirname(os.path.abspath(a.output))
        os.makedirs(parent, exist_ok=True)
        with open(a.output, "w", encoding="utf-8") as f: f.write(text + "\n")
    print(text)
    sys.exit(0 if out["ok"] else 1)

if __name__ == "__main__":
    main()
