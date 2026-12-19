#!/usr/bin/env python3
"""Check fidelity of a literature translation segment by segment. Stdlib only.

Input JSON schema:
{
  "source_lang": "en", "target_lang": "zh",
  "glossary": [{"source_term": "annealing",
                "approved": ["退火"],            // 批准译法，可多个但全篇只用其一
                "variants": ["退火处理", "热处理"]}],  // 已知漂移译法，出现即报告
  "segments": [{"id": "S1", "source": "...", "target": "..."}]
}
Checks per segment: number multiset, units, citation markers, DOIs,
inline formulas ($...$), percentages; glossary term drift across segments;
untranslated (identical) segments; extreme length ratio.
Usage: python3 check_translation_fidelity.py input.json [--out report.json] [--strict]
       python3 check_translation_fidelity.py --self-test
"""
import argparse, json, re, sys
from collections import Counter, defaultdict

NUMBER = re.compile(r"(?<![\w.])-?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][+-]?\d+)?%?")
CITATION = re.compile(r"\[\d+(?:\s*[-,–]\s*\d+)*\]")
DOI = re.compile(r"10\.\d{4,9}/[^\s,;)\]]+")
FORMULA = re.compile(r"\$[^$]+\$")
# 常见科研单位：拉丁字母单位在译文中应原样保留（中文译名另行在术语表声明）
UNITS = ["mg/L", "g/L", "mol/L", "mmol/L", "µmol/L", "nm", "µm", "mm", "cm", "km",
         "mg", "kg", "mL", "µL", "°C", "K", "MPa", "kPa", "Pa", "eV", "keV",
         "rpm", "Hz", "kHz", "MHz", "W", "kW", "V", "mV", "A", "mA", "s", "ms",
         "min", "h", "wt%", "at%", "ppm", "ppb", "mAh/g", "Wh/kg"]
UNIT_RE = re.compile(r"(?<![A-Za-z])(" + "|".join(re.escape(u) for u in
                     sorted(UNITS, key=len, reverse=True)) + r")(?![A-Za-z])")


def norm_number(tok):
    return tok.replace(",", "").lstrip("+")


def multiset_diff(src, tgt):
    """Return (missing_in_target, extra_in_target) as sorted lists."""
    cs, ct = Counter(src), Counter(tgt)
    return sorted((cs - ct).elements()), sorted((ct - cs).elements())


def issue(level, code, locator, message):
    return {"level": level, "code": code, "locator": locator, "message": message}


def validate(doc):
    issues = []
    if not isinstance(doc, dict):
        return {"ok": False, "issues": [issue("error", "not_object", "$", "输入必须是 JSON 对象")],
                "counts": {}, "term_usage": {}}
    segments = doc.get("segments") or []
    if not segments:
        issues.append(issue("error", "no_segments", "$.segments", "无待检译段"))
    glossary = doc.get("glossary") or []
    term_usage = defaultdict(Counter)   # source_term -> Counter(译法 -> 段数)
    seen_ids = Counter()

    for i, seg in enumerate(segments):
        loc = f"segments[{i}]"
        if not isinstance(seg, dict):
            issues.append(issue("error", "segment_not_object", loc, "译段条目不是对象")); continue
        sid = seg.get("id") or loc
        seen_ids[str(sid)] += 1
        src, tgt = seg.get("source") or "", seg.get("target") or ""
        if not src.strip():
            issues.append(issue("error", "empty_source", str(sid), "原文段为空")); continue
        if not tgt.strip():
            issues.append(issue("error", "empty_target", str(sid), "译文段为空（漏译）")); continue
        if src.strip() == tgt.strip() and len(src.strip()) > 20:
            issues.append(issue("error", "untranslated", str(sid), "译文与原文完全相同，疑似未译"))

        checks = [
            ("number", [norm_number(t) for t in NUMBER.findall(src)],
             [norm_number(t) for t in NUMBER.findall(tgt)], "数字"),
            ("citation", CITATION.findall(src), CITATION.findall(tgt), "引用标记"),
            ("doi", DOI.findall(src), DOI.findall(tgt), "DOI"),
            ("formula", [f.replace(" ", "") for f in FORMULA.findall(src)],
             [f.replace(" ", "") for f in FORMULA.findall(tgt)], "行内公式"),
            ("unit", UNIT_RE.findall(src), UNIT_RE.findall(tgt), "单位"),
        ]
        for code, s_vals, t_vals, label in checks:
            missing, extra = multiset_diff(s_vals, t_vals)
            if missing:
                issues.append(issue("error", f"{code}_missing", str(sid),
                                    f"{label}在译文中丢失/被改: {missing}"))
            if extra:
                issues.append(issue("warning", f"{code}_extra", str(sid),
                                    f"译文多出原文没有的{label}: {extra}（增译须有依据）"))

        ratio = len(tgt) / max(len(src), 1)
        if ratio < 0.25 or ratio > 3.0:
            issues.append(issue("warning", "length_ratio_outlier", str(sid),
                                f"译/原长度比 {ratio:.2f} 异常，检查漏译整句或过度增译"))

        for g in glossary:
            term = g.get("source_term") or ""
            if not term or term.lower() not in src.lower():
                continue
            approved = g.get("approved") or []
            variants = g.get("variants") or []
            used = [t for t in approved + variants if t and t in tgt]
            for t in used:
                term_usage[term][t] += 1
            if not used:
                issues.append(issue("warning", "term_not_rendered", str(sid),
                                    f"术语「{term}」在原文出现，但译文未见批准译法 {approved}，"
                                    "可能意译漂移或漏译"))
            for t in used:
                if t in variants:
                    issues.append(issue("warning", "term_variant_used", str(sid),
                                        f"术语「{term}」使用了非批准译法「{t}」，批准译法为 {approved}"))

    for sid, n in seen_ids.items():
        if n > 1:
            issues.append(issue("error", "duplicate_segment_id", "$.segments",
                                f"段落 id 重复: {sid}"))
    for term, counter in term_usage.items():
        if len(counter) > 1:
            issues.append(issue("error", "term_drift", "$.glossary",
                                f"术语「{term}」全篇出现 {len(counter)} 种译法: "
                                f"{dict(counter)}，须统一为一种"))
    errors = [i for i in issues if i["level"] == "error"]
    return {"ok": not errors,
            "counts": {"segments": len(segments), "glossary_terms": len(glossary),
                       "errors": len(errors), "warnings": len(issues) - len(errors)},
            "issues": issues,
            "term_usage": {k: dict(v) for k, v in term_usage.items()}}


def self_test():
    good = {"glossary": [{"source_term": "annealing", "approved": ["退火"],
                          "variants": ["热处理"]}],
            "segments": [{"id": "S1",
                          "source": "After annealing at 450 °C for 2 h, yield rose to 87.5% [12].",
                          "target": "在 450 °C 退火 2 h 后，产率升至 87.5% [12]。"}]}
    r = validate(good)
    assert r["ok"], r
    bad = {"glossary": [{"source_term": "annealing", "approved": ["退火"],
                         "variants": ["热处理"]}],
           "segments": [
               {"id": "S1", "source": "Annealing at 450 °C gave 87.5% [12], doi 10.1000/xyz123.",
                "target": "在 540 °C 热处理后得到 87.5%。"},
               {"id": "S2", "source": "Annealing improved $E_g$ to 1.42 eV.",
                "target": "退火使带隙升至 1.42 eV。"},
               {"id": "S3", "source": "This sentence was never translated at all here.",
                "target": "This sentence was never translated at all here."}]}
    codes = {i["code"] for i in validate(bad)["issues"]}
    for expected in ("number_missing", "citation_missing", "doi_missing",
                     "formula_missing", "term_variant_used", "term_drift", "untranslated"):
        assert expected in codes, (expected, codes)
    print("self-test OK: check_translation_fidelity")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", nargs="?", help="译段与术语表 JSON 路径")
    p.add_argument("--out", help="报告输出 JSON 路径（缺省打印到 stdout）")
    p.add_argument("--strict", action="store_true", help="有 error 时退出码为 1")
    p.add_argument("--self-test", action="store_true")
    a = p.parse_args(argv)
    if a.self_test:
        self_test(); return 0
    if not a.input:
        p.error("需要输入 JSON 路径，或使用 --self-test")
    with open(a.input, encoding="utf-8") as f:
        report = validate(json.load(f))
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    else:
        print(text)
    return 1 if (a.strict and not report["ok"]) else 0


if __name__ == "__main__":
    sys.exit(main())
