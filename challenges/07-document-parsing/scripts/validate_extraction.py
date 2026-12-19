#!/usr/bin/env python3
"""Validate a structured extraction of a scientific document. Stdlib only.

Input JSON schema (all fields optional in file, missing ones are reported):
{
  "title": str, "authors": [str], "abstract": str, "doi": str,
  "sections": [{"level": int, "heading": str, "page": int, "text": str}],
  "tables": [{"id": str, "caption": str, "page": int,
              "columns": [str], "rows": [[cell, ...]]}],
  "figures": [{"id": str, "caption": str, "page": int}],
  "references": [{"id": str, "raw": str, "year": int, "doi": str}],
  "citations_in_text": [str],         // reference ids cited in body text
  "affiliations": [str], "keywords": [str],
  "equations": [{"id": str, "page": int, "latex_or_text": str}],
  "footnotes": [{"id": str, "page": int, "text": str, "anchor": str}],
  "total_pages": int, "pages_covered": [int]
}
Usage: python3 validate_extraction.py input.json [--out report.json] [--strict]
       python3 validate_extraction.py --self-test
Exit code is 0 unless --strict and errors exist (then 1).
"""
import argparse, json, re, sys
from collections import Counter

REQUIRED_TOP = ["title", "authors", "abstract", "sections", "tables", "references"]


def issue(level, code, locator, message):
    return {"level": level, "code": code, "locator": locator, "message": message}


def validate(doc):
    issues = []
    if not isinstance(doc, dict):
        return {"ok": False, "issues": [issue("error", "not_object", "$", "输入必须是 JSON 对象")],
                "counts": {}}
    for f in REQUIRED_TOP:
        v = doc.get(f)
        if v is None or v == "" or v == []:
            issues.append(issue("error", "missing_field", f"$.{f}", f"必填字段缺失或为空: {f}"))
    if doc.get("doi") and not re.match(r"^10\.\d{4,9}/\S+$", str(doc["doi"]).strip()):
        issues.append(issue("warning", "doi_format", "$.doi", f"DOI 格式可疑: {doc['doi']}"))

    sections = doc.get("sections") or []
    prev_level, prev_page, seen_headings = 0, None, Counter()
    for i, s in enumerate(sections):
        loc = f"sections[{i}]"
        if not isinstance(s, dict):
            issues.append(issue("error", "section_not_object", loc, "章节条目不是对象")); continue
        heading = (s.get("heading") or "").strip()
        if not heading:
            issues.append(issue("error", "empty_heading", loc, "章节标题为空"))
        else:
            seen_headings[heading.lower()] += 1
        level = s.get("level")
        if not isinstance(level, int) or level < 1:
            issues.append(issue("error", "bad_level", loc, f"标题层级无效: {level!r}"))
        elif prev_level and level > prev_level + 1:
            issues.append(issue("warning", "level_jump", loc,
                                f"标题层级从 {prev_level} 跳到 {level}，可能漏抽中间层级标题"))
        if isinstance(level, int):
            prev_level = level
        if not (s.get("text") or "").strip():
            issues.append(issue("warning", "empty_section_text", loc,
                                f"章节「{heading}」正文为空，确认是真空节还是抽取丢失"))
        page = s.get("page")
        if page is None:
            issues.append(issue("warning", "missing_page", loc, f"章节「{heading}」缺页码定位"))
        elif prev_page is not None and isinstance(page, int) and page < prev_page:
            issues.append(issue("warning", "page_order", loc,
                                f"页码倒退 {prev_page} -> {page}，检查双栏阅读顺序"))
        if isinstance(page, int):
            prev_page = page
    for h, n in seen_headings.items():
        if n > 1:
            issues.append(issue("warning", "duplicate_heading", "sections",
                                f"标题重复 {n} 次: {h}（同名小节需用页码区分）"))

    for kind in ("tables", "figures"):
        seen_ids = Counter()
        for i, item in enumerate(doc.get(kind) or []):
            loc = f"{kind}[{i}]"
            if not isinstance(item, dict):
                issues.append(issue("error", "item_not_object", loc, "条目不是对象")); continue
            iid = item.get("id")
            if not iid:
                issues.append(issue("error", "missing_id", loc, f"{kind} 条目缺 id"))
            else:
                seen_ids[str(iid)] += 1
            if not (item.get("caption") or "").strip():
                issues.append(issue("warning", "missing_caption", loc,
                                    f"{iid or loc} 缺图注/表注，数值将失去语境"))
            if item.get("page") is None:
                issues.append(issue("warning", "missing_page", loc, f"{iid or loc} 缺页码定位"))
            if kind == "tables":
                cols = item.get("columns") or []
                rows = item.get("rows") or []
                if not cols:
                    issues.append(issue("error", "table_no_columns", loc, f"表 {iid} 无列名"))
                if not rows:
                    issues.append(issue("warning", "table_no_rows", loc, f"表 {iid} 无数据行"))
                for r, row in enumerate(rows):
                    if not isinstance(row, list) or len(row) != len(cols):
                        issues.append(issue("error", "table_row_width", f"{loc}.rows[{r}]",
                                            f"表 {iid} 第 {r} 行单元格数 "
                                            f"{len(row) if isinstance(row, list) else '非数组'} != 列数 {len(cols)}，"
                                            "常见于合并单元格或跨页表被截断"))
                    elif any(c is None or (isinstance(c, str) and c.strip() == "") for c in row):
                        issues.append(issue("warning", "table_empty_cell", f"{loc}.rows[{r}]",
                                            f"表 {iid} 第 {r} 行有空单元格，须区分原文为空与抽取丢失"))
        for iid, n in seen_ids.items():
            if n > 1:
                issues.append(issue("error", "duplicate_id", kind, f"id 重复 {n} 次: {iid}"))

    refs = doc.get("references") or []
    ref_ids = []
    for i, r in enumerate(refs):
        loc = f"references[{i}]"
        if not isinstance(r, dict):
            issues.append(issue("error", "ref_not_object", loc, "参考文献条目不是对象")); continue
        rid = r.get("id")
        if not rid:
            issues.append(issue("error", "ref_missing_id", loc, "参考文献缺 id"))
        else:
            ref_ids.append(str(rid))
        if not (r.get("raw") or "").strip():
            issues.append(issue("error", "ref_missing_raw", loc, f"参考文献 {rid} 缺原文条目"))
        if r.get("year") is None:
            issues.append(issue("warning", "ref_missing_year", loc, f"参考文献 {rid} 缺年份"))
        elif not (isinstance(r["year"], int) and 1500 <= r["year"] <= 2100):
            issues.append(issue("warning", "ref_bad_year", loc, f"参考文献 {rid} 年份可疑: {r['year']!r}"))
    for rid, n in Counter(ref_ids).items():
        if n > 1:
            issues.append(issue("error", "ref_duplicate_id", "references", f"参考文献 id 重复: {rid}"))

    cited = [str(c) for c in (doc.get("citations_in_text") or [])]
    if cited or refs:
        for c in sorted(set(cited) - set(ref_ids)):
            issues.append(issue("error", "citation_without_reference", "citations_in_text",
                                f"正文引用 [{c}] 在参考文献表中无对应条目"))
        for rid in sorted(set(ref_ids) - set(cited)):
            issues.append(issue("warning", "reference_never_cited", "references",
                                f"参考文献 [{rid}] 未被正文引用（或引用标记抽取丢失）"))


    # --- coverage / equations / footnotes / garble (warnings: absence may be genuine) ---
    for f in ("affiliations", "keywords", "equations", "footnotes"):
        if f not in doc:
            issues.append(issue("warning", "coverage_field_absent", f"$.{f}",
                                f"未登记 {f}: 原文确无须在 parse_notes 声明, 有则补抽"))
    for i, eq in enumerate(doc.get("equations") or []):
        loc = f"equations[{i}]"
        if not isinstance(eq, dict) or not (eq.get("latex_or_text") or "").strip():
            issues.append(issue("error", "equation_empty", loc, "公式条目缺转写内容"))
        elif eq.get("page") is None:
            issues.append(issue("warning", "missing_page", loc, "公式缺页码定位"))
        if isinstance(eq, dict) and not eq.get("id"):
            issues.append(issue("warning", "equation_no_number", loc,
                                "公式无编号: 原文无编号须注明, 有编号漏抽须补"))
    for i, fn in enumerate(doc.get("footnotes") or []):
        if not isinstance(fn, dict) or not (fn.get("text") or "").strip():
            issues.append(issue("warning", "footnote_empty", f"footnotes[{i}]", "脚注条目为空"))
        elif fn.get("page") is None:
            issues.append(issue("warning", "missing_page", f"footnotes[{i}]", "脚注缺页码定位"))
    total_pages, covered = doc.get("total_pages"), doc.get("pages_covered")
    if isinstance(total_pages, int) and total_pages > 0:
        if not covered:
            issues.append(issue("warning", "page_coverage_undeclared", "$.pages_covered",
                                f"总页数 {total_pages} 但未声明已解析页清单"))
        else:
            missing_pages = sorted(set(range(1, total_pages + 1)) - set(covered))
            if missing_pages:
                issues.append(issue("error", "pages_not_covered", "$.pages_covered",
                                    f"未解析页: {missing_pages} (逐页说明或补解析)"))
    def _garble(obj, loc):
        if isinstance(obj, str) and ("\ufffd" in obj or "(cid:" in obj):
            issues.append(issue("warning", "garbled_text", loc,
                                "含替换字符/cid 乱码: 回渲染页核对或标注未可靠提取"))
        elif isinstance(obj, dict):
            for k, v in obj.items(): _garble(v, f"{loc}.{k}")
        elif isinstance(obj, list):
            for j, v in enumerate(obj): _garble(v, f"{loc}[{j}]")
    _garble({k: doc.get(k) for k in ("title", "abstract", "sections")}, "$")

    errors = [i for i in issues if i["level"] == "error"]
    return {"ok": not errors,
            "counts": {"sections": len(sections), "tables": len(doc.get("tables") or []),
                       "figures": len(doc.get("figures") or []), "references": len(refs),
                       "citations_in_text": len(cited), "equations": len(doc.get("equations") or []),
                       "footnotes": len(doc.get("footnotes") or []),
                       "errors": len(errors), "warnings": len(issues) - len(errors)},
            "issues": issues}


def self_test():
    good = {"title": "T", "authors": ["A"], "abstract": "abs",
            "sections": [{"level": 1, "heading": "Intro", "page": 1, "text": "x"},
                         {"level": 2, "heading": "Setup", "page": 2, "text": "y"}],
            "tables": [{"id": "Table 1", "caption": "c", "page": 2,
                        "columns": ["a", "b"], "rows": [[1, 2]]}],
            "figures": [], "references": [{"id": "1", "raw": "A 2020", "year": 2020}],
            "citations_in_text": ["1"], "affiliations": ["U"], "keywords": ["k"],
            "equations": [{"id": "(1)", "page": 2, "latex_or_text": "E=mc^2"}],
            "footnotes": [], "total_pages": 2, "pages_covered": [1, 2]}
    r = validate(good)
    assert r["ok"] and r["counts"]["errors"] == 0, r
    bad = {"title": "", "sections": [{"level": 1, "heading": "A", "page": 3, "text": ""},
                                     {"level": 3, "heading": "B", "page": 2, "text": "z"}],
           "tables": [{"id": "Table 1", "caption": "", "columns": ["a", "b"],
                       "rows": [[1], [None, 2]]}],
           "references": [{"id": "1", "raw": "x"}, {"id": "1", "raw": "y", "year": 2021}],
           "citations_in_text": ["9"]}
    codes = {i["code"] for i in validate(bad)["issues"]}
    for expected in ("missing_field", "level_jump", "page_order", "table_row_width",
                     "table_empty_cell", "missing_caption", "ref_duplicate_id",
                     "citation_without_reference", "reference_never_cited"):
        assert expected in codes, (expected, codes)
    assert validate("nope")["ok"] is False
    cov = validate({**good, "pages_covered": [1], "equations": [{"page": 1, "latex_or_text": ""}]})
    ccodes = {i["code"] for i in cov["issues"]}
    assert "pages_not_covered" in ccodes and "equation_empty" in ccodes, ccodes
    print("self-test OK: validate_extraction")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", nargs="?", help="抽取结果 JSON 路径")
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
