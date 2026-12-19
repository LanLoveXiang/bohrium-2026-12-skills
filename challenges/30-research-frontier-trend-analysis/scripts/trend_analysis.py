#!/usr/bin/env python3
"""Trend analysis: year-topic counts, shares, growth, slope, signal-vs-noise
grading. Incomplete last year excluded from trend math by default. Stdlib only.
Usage: trend_analysis.py --input in.json [--output out.json] [--markdown out.md]
       trend_analysis.py --self-test
Input A: {"yearly_totals":{"2019":100,...},"topics":{"T":{"2019":5,...}},
          "incomplete_last_year":bool}
Input B: {"records":[{"year":2019,"topics":["T"]}], "incomplete_last_year":bool}
"""
import argparse, json, sys
from collections import Counter, defaultdict
from pathlib import Path

RULE_VERSION = "trend-analysis-v2-small-corpus-guard"


def from_records(records):
    totals, topics = Counter(), defaultdict(Counter)
    for r in records:
        if r.get("year") is None:
            continue  # counted in corpus_summary, never invent a year
        y = str(r["year"])
        totals[y] += 1
        for t in r.get("topics") or []:
            topics[t][y] += 1
    return dict(totals), {t: dict(c) for t, c in topics.items()}

def corpus_summary(data):
    records = data.get("records") or []
    if not records:
        totals = data.get("yearly_totals") or {}
        return {"n_records": sum(int(v) for v in totals.values()),
                "small_corpus": sum(int(v) for v in totals.values()) < 30}
    ids = [str(r.get("id")) for r in records if r.get("id") is not None]
    titles = Counter(str(r.get("title", "")).strip().lower()
                     for r in records if r.get("title"))
    dois = Counter(str(r.get("doi", "")).strip().lower()
                   for r in records if r.get("doi"))
    return {
        "n_records": len(records),
        "n_unique_ids": len(set(ids)) if ids else None,
        "missing_year": sum(1 for r in records if r.get("year") is None),
        "missing_topics": sum(1 for r in records if not r.get("topics")),
        "duplicate_titles": [t for t, n in titles.items() if n > 1],
        "duplicate_dois": [d for d, n in dois.items() if n > 1],
        "small_corpus": len(records) < 30,
        "warning": ("small corpus: counts are within-corpus description only; "
                    "do not infer population trend/share/growth or global gaps"
                    if len(records) < 30 else None)}


def mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def slope(xs, ys):
    n = len(xs)
    if n < 2:
        return 0.0
    mx, my = mean(xs), mean(ys)
    den = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0.0


def grade(total, first_mean, last_mean, share_pp, share_slope, years_with_data,
          second_half_nonzero):
    if total < 10 or years_with_data < 2:
        return "insufficient"
    if first_mean <= 2 and last_mean >= 5 and share_pp >= 1 and second_half_nonzero >= 2:
        return "emerging"
    if share_slope > 0 and share_pp >= 1 and last_mean > first_mean:
        return "rising"
    if share_slope < 0 and share_pp <= -1 and last_mean < first_mean:
        return "declining"
    return "stable"


def analyze(data):
    if "records" in data:
        totals, topics = from_records(data["records"])
    else:
        totals, topics = data.get("yearly_totals", {}), data.get("topics", {})
    years = sorted(int(y) for y in totals)
    incomplete = bool(data.get("incomplete_last_year"))
    used_years = years[:-1] if incomplete and len(years) > 2 else years
    results = []
    for topic, counts in sorted(topics.items()):
        series = [int(counts.get(str(y), 0)) for y in used_years]
        shares = [round(100 * c / totals[str(y)], 2) if totals[str(y)] else 0.0
                  for c, y in zip(series, used_years)]
        total = sum(series)
        k = max(1, min(3, len(series) // 2)) if len(series) >= 2 else 1
        first_mean, last_mean = mean(series[:k]), mean(series[-k:])
        half = len(series) // 2
        first_half = mean(series[:half]) if half else first_mean
        second_half = mean(series[half:]) if half else last_mean
        share_pp = round(shares[-1] - shares[0], 2) if shares else 0.0
        share_slope = round(slope([float(y) for y in used_years], shares), 4)
        growth = (round((last_mean - first_mean) / first_mean, 4)
                  if first_mean >= 10 else None)
        g = grade(total, first_half, second_half, share_pp, share_slope,
                  sum(1 for c in series if c > 0),
                  sum(1 for c in series[half:] if c > 0) if half else 0)
        # rising/declining also need the 3yr-mean direction; grade() used halves,
        # so downgrade a rising whose last-3 mean fell (late reversal)
        flags = []
        if g == "rising" and last_mean <= first_mean:
            g, flags = "stable", ["late_reversal"]
        if g == "declining" and last_mean >= first_mean:
            g, flags = "stable", ["late_reversal"]
        if total < 10:
            flags.append("small_base")
        results.append({"topic": topic, "grade": g, "total_count": total,
                        "counts_by_year": dict(zip(map(str, used_years), series)),
                        "share_pct_by_year": dict(zip(map(str, used_years), shares)),
                        "share_change_pp": share_pp,
                        "share_slope_pp_per_year": share_slope,
                        "first_period_mean": round(first_mean, 2),
                        "last_period_mean": round(last_mean, 2),
                        "growth_rate_first_to_last_period": growth,
                        "flags": flags})
    order = {"emerging": 0, "rising": 1, "declining": 2, "stable": 3, "insufficient": 4}
    results.sort(key=lambda r: (order[r["grade"]], -r["total_count"]))
    return {"rule_version": RULE_VERSION, "years_all": years,
            "years_used": used_years, "incomplete_last_year_excluded": incomplete,
            "yearly_totals": {str(y): totals[str(y)] for y in years},
            "grade_counts": dict(Counter(r["grade"] for r in results)),
            "topics": results,
            "corpus_summary": corpus_summary(data),
            "note": "share denominator = yearly total records; growth_rate only "
                    "when first-period mean >= 10 (small-base guard); "
                    "small corpora (<30 records) support bounded within-corpus "
                    "comparison only, not population trend inference"}


def to_markdown(res):
    lines = ["# 趋势分析", "",
             f"年份 {res['years_used']}（末年不完整剔除：{res['incomplete_last_year_excluded']}），"
             f"分级计数 {res['grade_counts']}", "",
             "| 主题 | 分级 | 总计数 | 份额变化(pp) | 份额斜率(pp/年) | 首段均值 | 末段均值 | 标记 |",
             "|---|---|---|---|---|---|---|---|"]
    for r in res["topics"]:
        lines.append(f"| {r['topic']} | {r['grade']} | {r['total_count']} | "
                     f"{r['share_change_pp']:+} | {r['share_slope_pp_per_year']:+} | "
                     f"{r['first_period_mean']} | {r['last_period_mean']} | "
                     f"{','.join(r['flags']) or '-'} |")
    return "\n".join(lines) + "\n"


def self_test():
    p = Path(__file__).resolve().parent.parent / "examples" / "input.json"
    res = analyze(json.loads(p.read_text(encoding="utf-8")))
    g = {r["topic"]: r["grade"] for r in res["topics"]}
    assert res["years_used"][-1] == 2024, res["years_used"]
    assert g == {"主题甲": "rising", "主题乙": "stable",
                 "主题丙": "emerging", "主题丁": "insufficient"}, g
    yi = [r for r in res["topics"] if r["topic"] == "主题乙"][0]
    assert yi["share_change_pp"] == 0.0  # count rose with denominator, share flat
    ding = [r for r in res["topics"] if r["topic"] == "主题丁"][0]
    assert ding["growth_rate_first_to_last_period"] is None  # small-base guard
    # records input form
    rec = analyze({"records": [{"year": 2020, "topics": ["X"]},
                               {"year": 2021, "topics": ["X", "Y"]}]})
    assert rec["yearly_totals"] == {"2020": 1, "2021": 1}
    # small-corpus guard: missing year kept, duplicates flagged, no crash
    small = analyze({"records": [
        {"id": "r1", "title": "Same", "year": 2022, "topics": ["A"]},
        {"id": "r2", "title": "same", "year": None},
        {"id": "r3", "title": "Other", "year": 2024, "topics": ["A"]}]})
    cs = small["corpus_summary"]
    assert cs["n_records"] == 3 and cs["missing_year"] == 1 and cs["small_corpus"]
    assert cs["duplicate_titles"] == ["same"] and cs["warning"]
    print("OK trend_analysis self-test")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input"); ap.add_argument("--output"); ap.add_argument("--markdown")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return 0
    if not a.input:
        ap.error("need --input")
    res = analyze(json.loads(Path(a.input).read_text(encoding="utf-8")))
    if a.output:
        Path(a.output).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.markdown:
        Path(a.markdown).write_text(to_markdown(res), encoding="utf-8")
    print(json.dumps({"grade_counts": res["grade_counts"],
                      "years_used": res["years_used"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
