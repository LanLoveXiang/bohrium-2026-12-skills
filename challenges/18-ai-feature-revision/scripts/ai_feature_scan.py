#!/usr/bin/env python3
"""AI 腔特征扫描：套话/空泛连接词/过度排比/句式单调计数定位，支持改写前后对比。标准库 only。
用法: python3 ai_feature_scan.py --text draft.txt
      python3 ai_feature_scan.py --before a.txt --after b.txt
      python3 ai_feature_scan.py --input input.json   # {"text":"..."} 或 {"before":"...","after":"..."}
      python3 ai_feature_scan.py --self-test
注意：特征计数只用于定位改写对象，不构成“AI 生成”的判定。"""
import argparse, json, re, statistics

CLICHES_ZH = ["值得注意的是", "综上所述", "总而言之", "不难发现", "显而易见", "毋庸置疑",
              "在当今", "随着科技的不断发展", "起着至关重要的作用", "发挥着重要作用",
              "具有重要意义", "提供了有力支撑", "奠定了坚实基础", "开辟了新的", "注入了新的活力",
              "多维度", "全方位", "深层次", "进一步提升", "有效促进", "显著提升"]
CLICHES_EN = ["it is worth noting", "in conclusion", "furthermore", "moreover", "additionally",
              "delve into", "tapestry", "landscape of", "plays a crucial role", "pivotal role",
              "in today's", "ever-evolving", "leverage", "utilize", "facilitate", "underscore",
              "highlight the importance", "a wide range of", "in order to", "due to the fact that"]
CONNECTORS_ZH = ["此外", "与此同时", "另一方面", "不仅如此", "换言之", "也就是说", "由此可见", "因此", "然而", "同时"]
HEDGES = ["可能", "也许", "或许", "一定程度上", "某种程度上", "相对而言", "generally", "typically", "often", "may", "might", "could potentially"]
EMPTY_EVAL = ["效果显著", "性能优异", "表现良好", "大幅提升", "明显改善", "significant improvement",
              "greatly improved", "excellent performance", "remarkable"]


def sentences(text):
    protected = re.sub(r"(\d)\.(\d)", lambda m: m.group(1) + "\u0001" + m.group(2), text.strip())
    parts = re.split(r"(?<=[。！？.!?])\s*", protected)
    return [p.replace("\u0001", ".").strip() for p in parts if p.strip()]


def find_all(text, phrases, category):
    hits = []
    low = text.lower()
    for p in phrases:
        for m in re.finditer(re.escape(p.lower()), low):
            hits.append({"category": category, "phrase": p,
                         "char_offset": m.start(),
                         "context": text[max(0, m.start() - 20):m.start() + len(p) + 20].replace("\n", " ")})
    return sorted(hits, key=lambda h: h["char_offset"])


def parallelism(text):
    """三段以上同构短语排比：顿号/逗号分隔的等长片段连续出现。"""
    out = []
    for sent in sentences(text):
        frags = re.split(r"[、，,；;]", sent)
        run = []
        for fr in frags:
            fr = fr.strip()
            if 2 <= len(fr) <= 12:
                run.append(fr)
                if len(run) >= 3 and max(map(len, run)) - min(map(len, run)) <= 4:
                    out.append({"sentence": sent[:120], "fragments": run.copy()})
            else:
                run = []
    return out


def scan(text):
    chars = max(len(re.sub(r"\s", "", text)), 1)
    sents = sentences(text)
    lens = [len(re.sub(r"\s", "", s)) for s in sents]
    groups = {"cliche_zh": CLICHES_ZH, "cliche_en": CLICHES_EN, "connector_zh": CONNECTORS_ZH,
              "hedge": HEDGES, "empty_evaluation": EMPTY_EVAL}
    hits, counts = [], {}
    for cat, phrases in groups.items():
        h = find_all(text, phrases, cat)
        hits += h
        counts[cat] = {"count": len(h), "per_1000_chars": round(len(h) * 1000 / chars, 2)}
    par = parallelism(text)
    counts["parallelism_runs"] = {"count": len(par), "per_1000_chars": round(len(par) * 1000 / chars, 2)}
    cv = round(statistics.pstdev(lens) / statistics.mean(lens), 3) if len(lens) >= 3 and statistics.mean(lens) else None
    flags = []
    if counts["cliche_zh"]["per_1000_chars"] + counts["cliche_en"]["per_1000_chars"] > 6:
        flags.append("套话密度偏高(>6/千字)，优先逐处删除或换成具体信息")
    if cv is not None and cv < 0.35:
        flags.append(f"句长变异系数低({cv})，句式单调，考虑长短句交错")
    if par:
        flags.append(f"检出{len(par)}处三段式排比，保留至多一处且须信息真实并列")
    if counts["empty_evaluation"]["count"] and not re.search(r"\d", text):
        flags.append("有空泛评价词但全文无数值，评价无据，须补数据或降格措辞")
    return {"chars": chars, "sentences": len(sents), "sentence_len_cv": cv,
            "counts": counts, "hits": sorted(hits, key=lambda h: h["char_offset"]),
            "parallelism": par, "flags": flags,
            "note": "计数仅定位改写对象；单个特征不证明文本来源，改写目标是具体、准确、有作者判断。"}


def compare(before, after):
    b, a = scan(before), scan(after)
    delta = {}
    for k in b["counts"]:
        delta[k] = {"before_per_1000": b["counts"][k]["per_1000_chars"],
                    "after_per_1000": a["counts"][k]["per_1000_chars"],
                    "change": round(a["counts"][k]["per_1000_chars"] - b["counts"][k]["per_1000_chars"], 2)}
    return {"before": b, "after": a, "delta_per_1000_chars": delta,
            "chars_before": b["chars"], "chars_after": a["chars"],
            "warning": "密度下降不等于质量上升；须人工核对事实、数值、限定语是否被误删。"}


def self_test():
    bad = ("值得注意的是，随着科技的不断发展，该方法起着至关重要的作用。综上所述，效果显著。"
           "该方法提升了效率、降低了成本、增强了稳定性。此外，此外，它可能也许或许有效。")
    r = scan(bad)
    assert r["counts"]["cliche_zh"]["count"] >= 4, r["counts"]
    assert r["counts"]["parallelism_runs"]["count"] >= 1, r
    good = "在 120 例样本中，方法 A 的误差为 2.3%，低于方法 B 的 4.1%（表 2）。失败案例集中在低光照条件。"
    c = compare(bad, good)
    assert c["delta_per_1000_chars"]["cliche_zh"]["change"] < 0, c["delta_per_1000_chars"]
    print("OK ai_feature_scan self-test passed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text"); ap.add_argument("--before"); ap.add_argument("--after")
    ap.add_argument("--input"); ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return
    if a.input:
        with open(a.input, encoding="utf-8") as f:
            d = json.load(f)
        out = compare(d["before"], d["after"]) if "before" in d else scan(d.get("text", ""))
    elif a.before and a.after:
        out = compare(open(a.before, encoding="utf-8").read(), open(a.after, encoding="utf-8").read())
    elif a.text:
        out = scan(open(a.text, encoding="utf-8").read())
    else:
        ap.error("需要 --text / --before+--after / --input / --self-test")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
