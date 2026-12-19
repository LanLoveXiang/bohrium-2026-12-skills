#!/usr/bin/env python3
"""Check fidelity of a literature translation segment by segment. Stdlib only.

Input JSON schema:
{
  "source_lang": "en", "target_lang": "zh",
  "glossary": [{"source_term": "annealing",
                "approved": ["退火"],
                "variants": ["退火处理", "热处理"]}],
  "segments": [{"id": "S1", "locator": "p.3 Results para.2",
                "source": "...", "target": "...",
                "status": "translated"}]
}
status: translated|retained_original|unreadable. Aliases accepted:
segment_id/id, source_text/source, target_text/translation/target,
approved as a bare string. retained_original segments (e.g. reference
entries kept verbatim by declaration) and unreadable segments are counted
in coverage and are NOT flagged untranslated/empty.

Checks per translated segment: number multiset (citations/DOI/formulas/
labels masked first so one loss is not double-counted), units, citation
markers, author-year citations, DOIs, URLs, formulas ($..$, $$..$$,
\\(..\\)), figure/table/equation labels (Fig. 2a == 图 2a), acronyms kept,
missing locator / invalid status / banned variant / author-year loss are
errors (unambiguous); negation/hedge/contrast markers not silently dropped, hedge
not upgraded to proof, sentence-count alignment, duplicate targets,
Latin residue in a Chinese target, bracket balance, locator present;
glossary term drift across segments (longest-match, so 退火处理 is not
also counted as 退火); untranslated segments; extreme length ratio.
Report metrics: coverage, invariant_preservation_rate,
term_consistency_rate -- quote these, do not claim consistency by impression.

Usage: python3 check_translation_fidelity.py input.json [--out report.json] [--strict]
       python3 check_translation_fidelity.py --self-test
       python3 check_translation_fidelity.py --extract-terms source.txt [--out terms.json]
         Candidate glossary extraction: acronyms with expansion,
         capitalised phrases, hyphenated terms. Candidates only.
"""
import argparse, json, re, sys
from collections import Counter, defaultdict

NUMBER = re.compile(r"(?<![\w.])-?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][+-]?\d+)?%?")
CITATION = re.compile(r"\[\d+(?:\s*[-,–—]\s*\d+)*\]")
DOI = re.compile(r"10\.\d{4,9}/[^\s,;)\]]+")
URL = re.compile(r"https?://[^\s,;)\]]+|[\w.+-]+@[\w-]+\.[\w.]+")
FORMULA = re.compile(r"\$\$[^$]+\$\$|\$[^$]+\$|\\\([^)]*\\\)|\\\[[^\]]*\\\]")
LABEL = re.compile(
    r"(?i)\b(fig(?:ure)?|table|tab|eq(?:uation)?|scheme|chart|section|sec|appendix)\.?\s*"
    r"\(?(\d+(?:\.\d+)*[a-z]?)\b"
    r"|(图|表|式|方程|章节|附录)\s*\(?(\d+(?:\.\d+)*[a-z]?)\b")
LABEL_KIND = {"fig": "figure", "figure": "figure", "图": "figure",
              "table": "table", "tab": "table", "表": "table",
              "eq": "equation", "equation": "equation", "式": "equation",
              "方程": "equation", "scheme": "scheme", "chart": "chart",
              "section": "section", "sec": "section", "章节": "section",
              "appendix": "appendix", "附录": "appendix"}
AUTHOR_YEAR = re.compile(
    r"\b([A-Z][A-Za-z'’-]+)(?:\s+et al\.?)?\s*\(\s*(\d{4}[a-z]?)\s*\)"
    r"|\(\s*([A-Z][A-Za-z'’-]+)(?:\s+(?:et al\.?|&\s*[A-Z][A-Za-z'’-]+))?,?\s*(\d{4}[a-z]?)\s*\)")
ACRONYM = re.compile(r"(?<![A-Za-z])[A-Z][A-Z0-9]{1,}(?:-[A-Z0-9]+)?(?![A-Za-z])")
UNITS = ["mg/L", "g/L", "mol/L", "mmol/L", "µmol/L", "μmol/L", "ng/mL", "µg/mL",
         "nm", "µm", "μm", "mm", "cm", "km", "mg", "kg", "ng", "µg", "μg",
         "mL", "µL", "μL", "°C", "°F", "K", "GPa", "MPa", "kPa", "Pa", "eV",
         "keV", "MeV", "rpm", "Hz", "kHz", "MHz", "GHz", "W", "kW", "mW", "V",
         "mV", "A", "mA", "µA", "s", "ms", "µs", "min", "h", "wt%", "at%",
         "vol%", "ppm", "ppb", "mM", "µM", "μM", "nM", "mAh/g", "Wh/kg",
         "m2/g", "cm-1", "s-1"]
UNIT_RE = re.compile(r"(?<![A-Za-z])(" + "|".join(re.escape(u) for u in
                     sorted(UNITS, key=len, reverse=True)) + r")(?![A-Za-z])")
EN_NEG = re.compile(r"(?i)\b(not|no|never|without|none|neither|nor|cannot|n't|"
                    r"fail(?:s|ed)? to|unable to|absence of|lack of)\b")
ZH_NEG = re.compile(r"不|没|未|无|非|否|难以|缺乏|缺失")
EN_HEDGE = re.compile(r"(?i)\b(may|might|could|suggest\w*|indicat\w*|likely|"
                      r"approximately|approx\.|possibly|probably|appear\w*|"
                      r"seem\w*|tend\w*|presumably|relatively)\b")
ZH_HEDGE = re.compile(r"可能|提示|表明|约|很可能|大概|似乎|倾向|也许|或可|相对|初步")
ZH_PROOF = re.compile(r"证明|证实|必然|肯定|确凿|毫无疑问")
EN_PROOF = re.compile(r"(?i)\b(prove\w*|demonstrat\w*|confirm\w*|conclusively|definitely)\b")
EN_REL = re.compile(r"(?i)\b(however|although|though|whereas|unless|despite|"
                    r"in contrast|nevertheless|therefore|because|thus|hence)\b")
ZH_REL = re.compile(r"然而|但是|但|虽然|尽管|除非|相比之下|相反|因此|因为|所以|从而|故")
LATIN_WORD = re.compile(r"[A-Za-z][a-z]{2,}")


def norm_text(t):
    return (t or "").replace("−", "-").replace("–", "-").replace("—", "-")


def norm_number(tok):
    return tok.replace(",", "").lstrip("+")


def labels(text):
    out = []
    for m in LABEL.finditer(norm_text(text)):
        kind = m.group(1) or m.group(3)
        num = m.group(2) or m.group(4)
        out.append(f"{LABEL_KIND.get(kind.lower(), kind.lower())} {num.lower()}")
    return out


def author_years(text):
    out = []
    for m in AUTHOR_YEAR.finditer(text or ""):
        out.append((m.group(1) or m.group(3), m.group(2) or m.group(4)))
    return out


def mask_invariants(text):
    t = norm_text(text)
    for rx in (DOI, URL, FORMULA, CITATION):
        t = rx.sub(" ", t)
    return LABEL.sub(" ", t)


def sentence_count(text, lang):
    t = re.sub(r"(?i)\b(fig|eq|sec|tab|et al|approx|e\.g|i\.e|vs|dr|prof)\.",
               r"\1", text or "")
    if lang and lang.startswith("zh"):
        return len(re.findall(r"[。！？]", t))
    return len(re.findall(r"[.!?](?=\s|$|[\"')\]])", t))


def multiset_diff(src, tgt):
    cs, ct = Counter(src), Counter(tgt)
    return sorted((cs - ct).elements()), sorted((ct - cs).elements())


def issue(level, code, locator, message):
    return {"level": level, "code": code, "locator": locator, "message": message}


def as_list(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def validate(doc):
    issues = []
    if not isinstance(doc, dict):
        return {"ok": False,
                "issues": [issue("error", "not_object", "$", "输入必须是 JSON 对象")],
                "counts": {}, "metrics": {}, "term_usage": {}}
    segments = doc.get("segments") or []
    if not segments:
        issues.append(issue("error", "no_segments", "$.segments", "无待检译段"))
    glossary = doc.get("glossary") or []
    src_lang = (doc.get("source_lang") or "en").lower()
    tgt_lang = (doc.get("target_lang") or "zh").lower()
    term_usage = defaultdict(Counter)
    term_segments = Counter()
    term_approved_segments = Counter()
    seen_ids, seen_targets = Counter(), {}
    coverage = Counter()
    invariant_total = invariant_missing = 0

    for i, seg in enumerate(segments):
        loc = f"segments[{i}]"
        if not isinstance(seg, dict):
            issues.append(issue("error", "segment_not_object", loc, "译段条目不是对象"))
            continue
        sid = str(seg.get("id") or seg.get("segment_id") or loc)
        seen_ids[sid] += 1
        src = seg.get("source") or seg.get("source_text") or ""
        tgt = seg.get("target") or seg.get("target_text") or seg.get("translation") or ""
        status = (seg.get("status") or "translated").lower()
        coverage[status] += 1
        if not (seg.get("locator") or seg.get("source_locator") or
                seg.get("page") or seg.get("section")):
            issues.append(issue("error", "missing_locator", sid,
                                "段落无原文定位（locator/page/section），译文无法指回原文"))
        if status not in ("translated", "retained_original", "unreadable"):
            issues.append(issue("error", "invalid_status", sid,
                                f"status={status!r} 非法，只许 translated/retained_original/unreadable，台账无法对账"))
            continue
        if status in ("retained_original", "unreadable"):
            if status == "retained_original" and not tgt.strip():
                issues.append(issue("error", "retained_without_text", sid,
                                    "声明保留原文但 target 为空，台账与交付不一致"))
            if status == "retained_original" and src.strip() and tgt.strip() != src.strip():
                issues.append(issue("warning", "retained_modified", sid,
                                    "声明保留原文但 target 与 source 不一致：确已翻译改标 translated，否则逐字保留"))
            if status == "unreadable" and tgt.strip() and tgt.strip() != src.strip():
                issues.append(issue("warning", "unreadable_with_target", sid,
                                    "标 unreadable 却有译文：能译改标 translated，不能译清空并登记不可读范围"))
            continue
        if not src.strip():
            issues.append(issue("error", "empty_source", sid, "原文段为空"))
            continue
        if not tgt.strip():
            issues.append(issue("error", "empty_target", sid, "译文段为空（漏译）"))
            continue
        if src.strip() == tgt.strip() and len(src.strip()) > 20:
            issues.append(issue("error", "untranslated", sid, "译文与原文完全相同，疑似未译"))
        if tgt.strip() in seen_targets and seen_targets[tgt.strip()][0] != sid:
            prev_sid, prev_src = seen_targets[tgt.strip()]
            if prev_src.strip() != src.strip():
                issues.append(issue("error", "duplicate_target", sid,
                                    f"译文与 {prev_sid} 完全相同但原文不同，复制错位/漏译一段"))
            else:
                issues.append(issue("warning", "duplicate_target", sid,
                                    f"原文与译文均与 {prev_sid} 相同，确认是原文重复而非台账重复登记"))
        seen_targets.setdefault(tgt.strip(), (sid, src))

        checks = [
            ("number", [norm_number(t) for t in NUMBER.findall(mask_invariants(src))],
             [norm_number(t) for t in NUMBER.findall(mask_invariants(tgt))], "数字"),
            ("citation", [c.replace(" ", "") for c in CITATION.findall(norm_text(src))],
             [c.replace(" ", "") for c in CITATION.findall(norm_text(tgt))], "引用标记"),
            ("doi", [d.rstrip(".,") for d in DOI.findall(src)],
             [d.rstrip(".,") for d in DOI.findall(tgt)], "DOI"),
            ("url", URL.findall(src), URL.findall(tgt), "URL/邮箱"),
            ("formula", [f.replace(" ", "") for f in FORMULA.findall(src)],
             [f.replace(" ", "") for f in FORMULA.findall(tgt)], "公式"),
            ("label", labels(src), labels(tgt), "图表/公式/章节标注"),
            ("unit", UNIT_RE.findall(src), UNIT_RE.findall(tgt), "单位"),
        ]
        for code, s_vals, t_vals, label in checks:
            missing, extra = multiset_diff(s_vals, t_vals)
            invariant_total += len(s_vals)
            invariant_missing += len(missing)
            if missing:
                issues.append(issue("error", f"{code}_missing", sid,
                                    f"{label}在译文中丢失/被改: {missing}"))
            if extra:
                issues.append(issue("warning", f"{code}_extra", sid,
                                    f"译文多出原文没有的{label}: {extra}（增译须有依据）"))

        for surname, year in author_years(src):
            if surname not in tgt:
                issues.append(issue("error", "author_citation_missing", sid,
                                    f"著者-年引用 {surname} ({year}) 的作者名未保留原文拼写"))
            elif year not in tgt:
                issues.append(issue("error", "author_year_missing", sid,
                                    f"著者-年引用 {surname} ({year}) 的年份未保留"))

        approved_by_term = {g.get("source_term"): as_list(g.get("approved"))
                            for g in glossary if isinstance(g, dict)}
        for acr in sorted(set(ACRONYM.findall(src)) - set(UNITS)):
            if acr in tgt:
                continue
            if any(a and a in tgt for a in approved_by_term.get(acr, [])):
                continue
            issues.append(issue("warning", "acronym_missing", sid,
                                f"缩略语 {acr} 未在译文保留（首次全称+缩写，其后用缩写；"
                                "确已译为全称且全篇一致时书面说明）"))

        if src_lang.startswith("en") and tgt_lang.startswith("zh"):
            if EN_NEG.search(src) and not ZH_NEG.search(tgt):
                issues.append(issue("warning", "negation_possibly_dropped", sid,
                                    "原文有否定，译文未见否定标记，逐句核对否定与辖域"))
            if EN_HEDGE.search(src) and not ZH_HEDGE.search(tgt):
                issues.append(issue("warning", "hedge_possibly_dropped", sid,
                                    "原文有限定词（may/suggest/approximately 等），译文未见对应限定"))
            if EN_HEDGE.search(src) and ZH_PROOF.search(tgt) and not EN_PROOF.search(src):
                issues.append(issue("warning", "hedge_upgraded", sid,
                                    "原文为推测性表述，译文出现证明/证实/必然，结论强度被升格"))
            if EN_REL.search(src) and not ZH_REL.search(tgt):
                issues.append(issue("warning", "relation_possibly_dropped", sid,
                                    "原文有转折/让步/因果连接，译文未见对应连接，核对关系是否丢失"))
        elif src_lang.startswith("zh") and tgt_lang.startswith("en"):
            if ZH_NEG.search(src) and not EN_NEG.search(tgt):
                issues.append(issue("warning", "negation_possibly_dropped", sid,
                                    "原文有否定，译文未见否定标记"))
            if ZH_HEDGE.search(src) and not EN_HEDGE.search(tgt):
                issues.append(issue("warning", "hedge_possibly_dropped", sid,
                                    "原文有限定词，译文未见对应限定"))

        ns, nt = sentence_count(src, src_lang), sentence_count(tgt, tgt_lang)
        if ns and nt and abs(ns - nt) >= 2:
            issues.append(issue("warning", "sentence_count_mismatch", sid,
                                f"句数原文 {ns} / 译文 {nt}，逐句对齐核对漏句或增句"
                                "（合法拆句/合句须在译注说明）"))
        ratio = len(tgt) / max(len(src), 1)
        if ratio < 0.25 or ratio > 3.0:
            issues.append(issue("warning", "length_ratio_outlier", sid,
                                f"译/原长度比 {ratio:.2f} 异常，检查漏译整句或过度增译"))
        if tgt_lang.startswith("zh"):
            latin = LATIN_WORD.findall(mask_invariants(tgt))
            if len(latin) >= 8 and len(latin) * 6 > len(tgt):
                issues.append(issue("warning", "latin_residue", sid,
                                    f"中文译文残留较多英文词 {latin[:8]}，疑似整句未译"))
        for a, b in (("(", ")"), ("[", "]"), ("（", "）"), ("【", "】")):
            if tgt.count(a) != tgt.count(b):
                issues.append(issue("warning", "bracket_unbalanced", sid,
                                    f"译文括号 {a}{b} 不配对"))

        for g in glossary:
            if not isinstance(g, dict):
                continue
            term = g.get("source_term") or ""
            if not term or not re.search(r"(?i)(?<![A-Za-z])" + re.escape(term) +
                                         r"(?:s|es)?(?![A-Za-z])", src):
                continue
            approved = as_list(g.get("approved"))
            variants = as_list(g.get("variants"))
            term_segments[term] += 1
            rest, used = tgt, []
            for t in sorted([x for x in approved + variants if x],
                            key=len, reverse=True):
                if t in rest:
                    used.append(t)
                    rest = rest.replace(t, " ")
            for t in used:
                term_usage[term][t] += 1
            if any(t in approved for t in used):
                term_approved_segments[term] += 1
            if not used:
                issues.append(issue("warning", "term_not_rendered", sid,
                                    f"术语「{term}」在原文出现，但译文未见批准译法 {approved}，"
                                    "可能意译漂移或漏译"))
            for t in used:
                if t in variants:
                    issues.append(issue("error", "term_variant_used", sid,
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
    total = len(segments)
    accounted = sum(coverage.values())
    term_total = sum(term_segments.values())
    metrics = {
        "coverage": {"total_segments": total, "by_status": dict(coverage),
                     "accounted": accounted, "ledger_balanced": accounted == total},
        "invariant_items_source": invariant_total,
        "invariant_items_missing": invariant_missing,
        "invariant_preservation_rate": (
            round(1 - invariant_missing / invariant_total, 4)
            if invariant_total else None),
        "term_segments_checked": term_total,
        "term_consistency_rate": (
            round(sum(term_approved_segments.values()) / term_total, 4)
            if term_total else None),
    }
    return {"ok": not errors,
            "counts": {"segments": total, "glossary_terms": len(glossary),
                       "errors": len(errors),
                       "warnings": len(issues) - len(errors)},
            "metrics": metrics,
            "issues": issues,
            "term_usage": {k: dict(v) for k, v in term_usage.items()}}


def extract_terms(text):
    expansions = {}
    for m in re.finditer(r"([A-Za-z][A-Za-z\- ]{2,60}?)\s*\(([A-Z][A-Z0-9-]{1,})\)", text):
        expansions[m.group(2)] = m.group(1).strip()
    acronyms = Counter(ACRONYM.findall(text))
    phrases = Counter(p.strip() for p in
                      re.findall(r"\b(?:[A-Z][a-z]+(?:[- ][A-Z][a-z]+)+)\b", text))
    hyphen = Counter(h.lower() for h in
                     re.findall(r"\b[A-Za-z]+(?:-[A-Za-z]+)+\b", text))
    return {
        "acronyms": [{"term": t, "count": n, "expansion": expansions.get(t)}
                     for t, n in acronyms.most_common() if t not in UNITS],
        "capitalised_phrases": [{"term": t, "count": n}
                                for t, n in phrases.most_common(40) if n >= 2],
        "hyphenated": [{"term": t, "count": n}
                       for t, n in hyphen.most_common(40) if n >= 2],
        "note": "候选清单：逐条人工定 approved 唯一译法与 variants 后写入 glossary，"
                "未定译法的候选不得直接当术语表使用",
    }


def self_test():
    good = {"source_lang": "en", "target_lang": "zh",
            "glossary": [{"source_term": "annealing", "approved": "退火",
                          "variants": ["退火处理", "热处理"]}],
            "segments": [
                {"id": "S1", "locator": "p.1 Abstract",
                 "source": "After annealing at 450 °C for 2 h, yield rose to 87.5% [12] (Fig. 2a).",
                 "target": "在 450 °C 退火 2 h 后，产率升至 87.5% [12]（图 2a）。"},
                {"id": "S2", "locator": "p.5 References", "status": "retained_original",
                 "source": "Smith J. A long reference entry that stays verbatim here.",
                 "target": "Smith J. A long reference entry that stays verbatim here."}]}
    r = validate(good)
    assert r["ok"] and not r["issues"], r
    assert r["metrics"]["coverage"]["ledger_balanced"]
    assert r["metrics"]["term_consistency_rate"] == 1.0
    bad = {"source_lang": "en", "target_lang": "zh",
           "glossary": [{"source_term": "annealing", "approved": ["退火"],
                         "variants": ["热处理"]}],
           "segments": [
               {"id": "S1", "locator": "p.2",
                "source": "Annealing at 450 °C gave 87.5% [12], doi 10.1000/xyz123.",
                "target": "在 540 °C 热处理后得到 87.5%。"},
               {"id": "S2", "locator": "p.3",
                "source": "Annealing improved $E_g$ to 1.42 eV.",
                "target": "退火使带隙升至 1.42 eV。"},
               {"id": "S3", "locator": "p.4",
                "source": "This sentence was never translated at all here.",
                "target": "This sentence was never translated at all here."},
               {"id": "S4",
                "source": "SEM images (Fig. 2a) suggest the coating may not crack, "
                          "although Smith et al. (2020) reported otherwise.",
                "target": "扫描电镜图像证明涂层会开裂。"}]}
    codes = {i["code"] for i in validate(bad)["issues"]}
    for expected in ("number_missing", "citation_missing", "doi_missing",
                     "formula_missing", "term_variant_used", "term_drift",
                     "untranslated", "label_missing", "acronym_missing",
                     "author_citation_missing", "negation_possibly_dropped",
                     "hedge_upgraded", "relation_possibly_dropped",
                     "missing_locator"):
        assert expected in codes, (expected, codes)
    sub = {"glossary": [{"source_term": "annealing", "approved": ["退火"],
                         "variants": ["退火处理"]}],
           "segments": [{"id": "S1", "locator": "p.1",
                         "source": "Annealing was applied.",
                         "target": "进行了退火处理。"}]}
    assert validate(sub)["term_usage"] == {"annealing": {"退火处理": 1}}
    # 无歧义项升 error：缺 locator / 禁用 variant / 非法 status / 异源同译 / 著者年份丢失
    hard = {"segments": [
        {"id": "S1", "source": "Yield rose after treatment.", "target": "处理后产率升高。"},
        {"id": "S2", "locator": "p.2", "status": "done",
         "source": "Yield fell after treatment.", "target": "处理后产率升高。"},
        {"id": "S3", "locator": "p.3",
         "source": "Smith et al. (2020) reported a rise.", "target": "Smith 等报告了升高。"}]}
    hcodes = {i["code"]: i["level"] for i in validate(hard)["issues"]}
    assert hcodes.get("missing_locator") == "error", hcodes
    assert hcodes.get("invalid_status") == "error", hcodes
    assert hcodes.get("author_year_missing") == "error", hcodes
    dup = {"segments": [
        {"id": "S1", "locator": "p.1", "source": "Yield rose sharply in spring.",
         "target": "产率明显升高。"},
        {"id": "S2", "locator": "p.2", "source": "Yield fell sharply in winter.",
         "target": "产率明显升高。"}]}
    dcodes = {i["code"]: i["level"] for i in validate(dup)["issues"]}
    assert dcodes.get("duplicate_target") == "error", dcodes
    terms = extract_terms("Scanning electron microscopy (SEM) and SEM again; "
                          "X-ray diffraction (XRD). X-ray diffraction peaks.")
    assert any(a["term"] == "SEM" and a["expansion"] for a in terms["acronyms"]), terms
    print("self-test OK: check_translation_fidelity")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", nargs="?",
                   help="译段与术语表 JSON 路径（--extract-terms 时为原文文本或 segments JSON）")
    p.add_argument("--out", help="报告输出 JSON 路径（缺省打印到 stdout）")
    p.add_argument("--strict", action="store_true", help="有 error 时退出码为 1")
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--extract-terms", action="store_true", help="从原文抽候选术语")
    a = p.parse_args(argv)
    if a.self_test:
        self_test()
        return 0
    if not a.input:
        p.error("需要输入路径，或使用 --self-test")
    with open(a.input, encoding="utf-8") as f:
        raw = f.read()
    if a.extract_terms:
        try:
            doc = json.loads(raw)
            text = "\n".join((s.get("source") or s.get("source_text") or "")
                             for s in doc.get("segments", [])) or raw
        except json.JSONDecodeError:
            text = raw
        report = extract_terms(text)
    else:
        report = validate(json.loads(raw))
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    else:
        print(text)
    return 1 if (a.strict and not report.get("ok", True)) else 0


if __name__ == "__main__":
    sys.exit(main())
