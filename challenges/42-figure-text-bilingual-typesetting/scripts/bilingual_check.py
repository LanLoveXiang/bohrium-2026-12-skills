#!/usr/bin/env python3
"""图内文字中英双语排版检查（纯标准库）。

输入 JSON:
  labels: [{"id":"axis_x","zh":"反应温度 (°C)","en":"Reaction temperature (°C)",
            "box_width_pt":120,"font_size_pt":9}, ...]
  glossary: [{"zh":"反应温度","en":"reaction temperature","forbidden_en":["reactive temperature"]}]
检查:
  0) 目标语言版本 target_language=zh|en|bilingual（默认 bilingual）：单语版不要求
     另一语言齐全；en 版 final_text 含汉字、zh 版混入整句英文均为 language_leakage。
     给定准确文本 expected_text 与成稿转录 final_text 逐字比对（仅空白归一化），
     不一致即 exact_text_mismatch——成稿文字以给定文本为准，不得自行改译/删限定语；
  1) 中英对照完整性：zh/en 缺失、en 仍含汉字、zh 无汉字（疑似未译/串行）；
  2) 术语一致：zh 含术语表中文时 en 必须含规定译法（大小写不敏感），禁用译法出现即报错；
     同一 zh 对应多个不同 en 亦报错；
  3) 数字保真：zh/en 中数字序列必须一致（防 120°C 译成 12°C）；
  4) 文本溢出估算：按字符类宽度系数估算渲染宽度（CJK=1.0em，拉丁小写约0.50em，
     大写约0.68em，数字约0.55em，空格约0.28em，标点约0.32em），与 box_width_pt 比较，
     给出所需最小宽度、建议行数与可容纳的最大字号。估算非排版引擎结果，报告中声明。
产出: out/bilingual_report.json, out/bilingual_labels.svg（可编辑双语标签排版稿）
用法: python3 bilingual_check.py input.json --out-dir out
"""
import argparse, json, math, re
from pathlib import Path
from xml.sax.saxutils import escape

RULE_VERSION = "bilingual-check-1.0"
CJK = re.compile(r"[一-鿿぀-ヿ가-힯]")
NUM = re.compile(r"\d+(?:\.\d+)?")
WIDE_PUNCT = "，。；：、（）《》°±×÷"


def char_em(ch):
    if CJK.match(ch):
        return 1.0
    if ch in WIDE_PUNCT:
        return 0.55
    if ch == " ":
        return 0.28
    if ch.isdigit():
        return 0.55
    if ch.isupper():
        return 0.68
    if ch.islower():
        return 0.50
    return 0.32


def est_width_pt(text, font_size_pt):
    return round(sum(char_em(c) for c in text) * font_size_pt, 2)


def check(data):
    labels = data.get("labels", [])
    glossary = data.get("glossary", [])
    target = str(data.get("target_language") or "bilingual").lower()
    issues, rows = [], []
    zh_to_en = {}
    for lab in labels:
        lid = lab.get("id")
        zh = (lab.get("zh") or "").strip()
        en = (lab.get("en") or "").strip()
        fs = float(lab.get("font_size_pt", 9))
        box = lab.get("box_width_pt")
        expected = lab.get("expected_text")
        final = lab.get("final_text")
        if expected is not None and final is not None:
            norm = lambda t: re.sub(r"\s+", " ", str(t)).strip()
            if norm(expected) != norm(final):
                issues.append({"label": lid, "type": "exact_text_mismatch",
                               "expected_text": expected, "final_text": final,
                               "note": "成稿与给定准确文本逐字不一致，改成稿，不改给定文本"})
            if NUM.findall(str(expected)) != NUM.findall(str(final)):
                issues.append({"label": lid, "type": "number_mismatch",
                               "zh_numbers": NUM.findall(str(expected)),
                               "en_numbers": NUM.findall(str(final)),
                               "note": "数字与给定文本不一致"})
        if final is not None:
            if target == "en" and CJK.search(str(final)):
                issues.append({"label": lid, "type": "language_leakage",
                               "note": "目标为英文版但成稿含汉字"})
            if target == "zh" and re.search(r"[A-Za-z]{4,}(?:\s+[A-Za-z]{3,}){2,}", str(final)):
                issues.append({"label": lid, "type": "language_leakage",
                               "note": "目标为中文版但成稿混入英文句子（缩写/符号除外，人工复核）"})
        if target in ("zh", "bilingual") and not zh and expected is None:
            issues.append({"label": lid, "type": "missing_zh"})
        if target in ("en", "bilingual") and not en and expected is None:
            issues.append({"label": lid, "type": "missing_en",
                           "note": "双语图要求中英齐全；若该标签刻意只用一种语言须在交付说明中声明"})
        if en and CJK.search(en):
            issues.append({"label": lid, "type": "en_contains_cjk", "en": en})
        if zh and not CJK.search(zh) and en:
            issues.append({"label": lid, "type": "zh_without_cjk", "zh": zh,
                           "note": "中文栏无汉字，疑似两栏串行或未译"})
        if zh and en:
            if zh in zh_to_en and zh_to_en[zh] != en:
                issues.append({"label": lid, "type": "inconsistent_translation",
                               "zh": zh, "en_options": [zh_to_en[zh], en]})
            zh_to_en.setdefault(zh, en)
            if NUM.findall(zh) != NUM.findall(en):
                issues.append({"label": lid, "type": "number_mismatch",
                               "zh_numbers": NUM.findall(zh), "en_numbers": NUM.findall(en),
                               "note": "数字/数值在翻译中不一致，逐字核对原图"})
            for g in glossary:
                if g["zh"] in zh and g["en"].lower() not in en.lower():
                    issues.append({"label": lid, "type": "glossary_violation",
                                   "term_zh": g["zh"], "expected_en": g["en"], "actual_en": en})
                for bad in g.get("forbidden_en", []):
                    if bad.lower() in en.lower():
                        issues.append({"label": lid, "type": "forbidden_translation",
                                       "term_zh": g["zh"], "found": bad})
        row = {"id": lid, "zh": zh, "en": en, "font_size_pt": fs, "box_width_pt": box,
               "zh_width_pt": est_width_pt(zh, fs) if zh else 0,
               "en_width_pt": est_width_pt(en, fs) if en else 0}
        widest = max(row["zh_width_pt"], row["en_width_pt"])
        row["min_box_width_pt"] = widest
        if box:
            row["overflow"] = widest > float(box)
            row["suggested_lines"] = max(1, math.ceil(widest / float(box)))
            row["max_font_size_pt"] = round(fs * float(box) / widest, 2) if widest else fs
            if row["overflow"]:
                issues.append({"label": lid, "type": "text_overflow",
                               "widest_pt": widest, "box_width_pt": box,
                               "suggested_lines": row["suggested_lines"],
                               "max_font_size_pt": row["max_font_size_pt"],
                               "note": "宽度为字符系数估算，最终以目标排版软件实测为准"})
        rows.append(row)
    return {"rule_version": RULE_VERSION, "target_language": target,
            "label_count": len(labels),
            "issues": issues, "labels": rows,
            "width_model": "char-class em coefficients; estimate only"}


def to_svg(rows):
    width = 640
    y, out = 24, []
    for r in rows:
        fs = r["font_size_pt"]
        out.append(f'<g id="label-{escape(str(r["id"]))}">'
                   f'<text x="16" y="{y}" font-size="{fs}">{escape(r["zh"])}</text>'
                   f'<text x="16" y="{y + fs + 4}" font-size="{fs}">{escape(r["en"])}</text></g>')
        y += 2 * fs + 18
    h = y + 8
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{h:.0f}" '
            f'viewBox="0 0 {width} {h:.0f}">\n'
            '<!-- editable bilingual label sheet; zh line above en line per label -->\n'
            + "\n".join(out) + "\n</svg>\n")


def run(inp, out_dir):
    data = json.loads(Path(inp).read_text(encoding="utf-8"))
    report = check(data)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "bilingual_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "bilingual_labels.svg").write_text(to_svg(report["labels"]), encoding="utf-8")
    (out / "label_check.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def self_test():
    import tempfile
    data = {"labels": [
                {"id": "x", "zh": "反应温度 (°C)", "en": "Reaction temperature (°C)",
                 "box_width_pt": 60, "font_size_pt": 9},
                {"id": "y", "zh": "转化率 (%)", "en": "", "box_width_pt": 120, "font_size_pt": 9},
                {"id": "z", "zh": "加热至 120 °C", "en": "Heat to 12 °C",
                 "box_width_pt": 200, "font_size_pt": 9},
                {"id": "w", "zh": "反应温度", "en": "Reactive temperature",
                 "box_width_pt": 200, "font_size_pt": 9}],
            "glossary": [{"zh": "反应温度", "en": "reaction temperature",
                          "forbidden_en": ["reactive temperature"]}]}
    rep = check(data)
    types = {(i["label"], i["type"]) for i in rep["issues"]}
    assert ("x", "text_overflow") in types
    assert ("y", "missing_en") in types
    assert ("z", "number_mismatch") in types
    assert ("w", "glossary_violation") in types and ("w", "forbidden_translation") in types
    assert est_width_pt("温度", 10) == 20.0
    assert est_width_pt("ii", 10) < est_width_pt("WW", 10)
    with tempfile.TemporaryDirectory() as td:
        inp = Path(td) / "in.json"
        inp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        run(str(inp), str(Path(td) / "out"))
        svg = (Path(td) / "out" / "bilingual_labels.svg").read_text(encoding="utf-8")
        assert "反应温度" in svg and "Reaction temperature" in svg
    # single-language version: en-only must not demand zh; exact text enforced
    rep_en = check({"target_language": "en", "labels": [
        {"id": "a", "expected_text": "Conversion (%)", "final_text": "Conversion (%)"},
        {"id": "b", "expected_text": "Yield (%)", "final_text": "产率 (%)"}]})
    t_en = {(i["label"], i["type"]) for i in rep_en["issues"]}
    assert ("a", "missing_zh") not in t_en and ("a", "exact_text_mismatch") not in t_en
    assert ("b", "exact_text_mismatch") in t_en and ("b", "language_leakage") in t_en
    print("bilingual_check self-test OK")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", nargs="?")
    ap.add_argument("--out-dir", default="out")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test()
    elif a.input:
        r = run(a.input, a.out_dir)
        print(json.dumps({"issues": len(r["issues"]),
                          "types": sorted({i["type"] for i in r["issues"]})}, ensure_ascii=False))
    else:
        ap.error("input required (or --self-test)")
