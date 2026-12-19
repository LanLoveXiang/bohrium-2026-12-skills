#!/usr/bin/env python3
"""Generic multi-column table profiler (stdlib only, no network).

Reads CSV/TSV or SQLite (.db/.sqlite/.sqlite3) and emits a verifiable
profile JSON: shape, per-column type/missing/unique, numeric descriptives
with IQR-outlier counts, categorical counts, exact-duplicate rows,
pairwise Pearson correlations, optional group summaries (--group),
target correlations and OLS multiple regression (--target, numeric).

Usage:
  python3 profile_table.py --input data.csv --output profile.json
  python3 profile_table.py --input data.db --table t --group species \
      --output profile.json
  python3 profile_table.py --input data.csv --target strength \
      --output profile.json
  python3 profile_table.py --self-test
Every number in the output is computed from the input file as read;
nothing is imputed, dropped, or silently coerced (non-numeric tokens in
a mostly-numeric column are counted and exemplified).
"""
import argparse, csv, hashlib, io, json, math, os, sqlite3, statistics, sys, tempfile
from collections import Counter

RULES_VERSION = "profile-table-1.0"
MISSING = {"", "NA", "N/A", "null", "NULL", "nan", "NaN", "None", "-", "--",
           "缺失", "未知", "?"}


def quantile(sv, q):
    pos = q * (len(sv) - 1); lo = int(math.floor(pos)); hi = min(lo + 1, len(sv) - 1)
    return sv[lo] + (sv[hi] - sv[lo]) * (pos - lo)


def describe(vals):
    n = len(vals); mean = statistics.fmean(vals)
    sd = statistics.stdev(vals) if n > 1 else 0.0
    sv = sorted(vals); q1, q3 = quantile(sv, .25), quantile(sv, .75)
    iqr = q3 - q1; lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    skew = (sum((v - mean) ** 3 for v in vals) / n) / (sd ** 3) if sd else 0.0
    return {"n": n, "mean": mean, "sd": sd, "median": statistics.median(vals),
            "q1": q1, "q3": q3, "iqr": iqr, "min": sv[0], "max": sv[-1],
            "skewness": skew, "iqr_fence": [lo, hi],
            "outlier_count_iqr": sum(1 for v in vals if v < lo or v > hi)}


def pearson(xs, ys):
    pairs = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    if len(pairs) < 3:
        return None, len(pairs)
    mx = statistics.fmean(p[0] for p in pairs); my = statistics.fmean(p[1] for p in pairs)
    sxy = sum((x - mx) * (y - my) for x, y in pairs)
    sxx = sum((x - mx) ** 2 for x, _ in pairs); syy = sum((y - my) ** 2 for _, y in pairs)
    if sxx == 0 or syy == 0:
        return None, len(pairs)
    return sxy / math.sqrt(sxx * syy), len(pairs)


def solve(a, b):
    """Gauss-Jordan; returns None if singular."""
    n = len(b); m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(m[r][c]))
        if abs(m[piv][c]) < 1e-12:
            return None
        m[c], m[piv] = m[piv], m[c]
        d = m[c][c]; m[c] = [v / d for v in m[c]]
        for r in range(n):
            if r != c and m[r][c]:
                f = m[r][c]; m[r] = [v - f * w for v, w in zip(m[r], m[c])]
    return [m[i][n] for i in range(n)]


def ols(rows_x, y, names):
    """OLS with intercept on complete cases; standardized betas included."""
    data = [(x, t) for x, t in zip(rows_x, y)
            if t is not None and all(v is not None for v in x)]
    if len(data) <= len(names) + 2:
        return {"status": "skipped", "reason": "complete cases <= predictors+2",
                "n_complete": len(data)}
    X = [[1.0] + list(x) for x, _ in data]; Y = [t for _, t in data]
    k = len(names) + 1
    xtx = [[sum(r[i] * r[j] for r in X) for j in range(k)] for i in range(k)]
    xty = [sum(r[i] * t for r, t in zip(X, Y)) for i in range(k)]
    beta = solve(xtx, xty)
    if beta is None:
        return {"status": "skipped", "reason": "singular design (collinearity)",
                "n_complete": len(data)}
    yhat = [sum(b * v for b, v in zip(beta, r)) for r in X]
    ybar = statistics.fmean(Y)
    ss_res = sum((t - h) ** 2 for t, h in zip(Y, yhat))
    ss_tot = sum((t - ybar) ** 2 for t in Y)
    r2 = 1 - ss_res / ss_tot if ss_tot else None
    n = len(Y)
    adj = 1 - (1 - r2) * (n - 1) / (n - k) if r2 is not None and n > k else None
    sd_y = statistics.stdev(Y) if n > 1 else 0.0
    coefs = {}
    for j, name in enumerate(names):
        col = [x[j] for x, _ in data]
        sd_x = statistics.stdev(col) if n > 1 else 0.0
        coefs[name] = {"coef": beta[j + 1],
                       "standardized_beta": beta[j + 1] * sd_x / sd_y if sd_y else None}
    resid = [t - h for t, h in zip(Y, yhat)]
    return {"status": "ok", "n_complete": n, "intercept": beta[0],
            "coefficients": coefs, "r_squared": r2, "adj_r_squared": adj,
            "rmse": math.sqrt(ss_res / n),
            "residual": {"mean": statistics.fmean(resid),
                         "sd": statistics.stdev(resid) if n > 1 else 0.0,
                         "min": min(resid), "max": max(resid)},
            "note": "描述性拟合;推断(显著性/因果)须另行校验假设,见 rules.md"}


def load_table(path, table=None):
    ext = os.path.splitext(path)[1].lower()
    raw = open(path, "rb").read()
    digest = hashlib.sha256(raw).hexdigest()
    if ext in (".db", ".sqlite", ".sqlite3"):
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        tables = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table','view') "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        schema = {}
        for t in tables:
            schema[t] = [{"column": r[1], "type": r[2], "notnull": bool(r[3]),
                          "pk": bool(r[5])}
                         for r in con.execute(f'PRAGMA table_info("{t}")')]
            schema[t + "__row_count"] = con.execute(
                f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
        chosen = table or (tables[0] if tables else None)
        if chosen not in tables:
            con.close(); raise ValueError(f"表 {chosen} 不存在;实际表={tables}")
        cur = con.execute(f'SELECT * FROM "{chosen}"')
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        con.close()
        return cols, rows, {"kind": "sqlite", "tables": tables, "schema": schema,
                            "table_profiled": chosen, "sha256": digest}
    text = raw.decode("utf-8-sig")
    delim = "\t" if ext == ".tsv" else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    if not reader.fieldnames:
        raise ValueError("CSV/TSV 无表头")
    cols = [c.strip() for c in reader.fieldnames]
    rows = [{cols[i]: (r.get(reader.fieldnames[i]) or "").strip()
             if isinstance(r.get(reader.fieldnames[i]), str)
             else r.get(reader.fieldnames[i]) for i in range(len(cols))}
            for r in reader]
    return cols, rows, {"kind": "csv" if delim == "," else "tsv", "sha256": digest}


def profile(path, table=None, group=None, target=None):
    cols, rows, meta = load_table(path, table)
    numeric, columns = {}, {}
    for c in cols:
        vals, missing, non_numeric = [], 0, []
        raw_vals = []
        for r in rows:
            v = r.get(c)
            if v is None or (isinstance(v, str) and v in MISSING):
                missing += 1; vals.append(None); continue
            raw_vals.append(str(v))
            try:
                vals.append(float(str(v).replace(",", "")))
            except ValueError:
                vals.append(None)
                if len(non_numeric) < 5:
                    non_numeric.append(str(v))
        present = [v for v in vals if v is not None]
        is_num = bool(present) and len(present) >= 0.9 * max(1, len(rows) - missing)
        info = {"missing_count": missing,
                "missing_rate": missing / len(rows) if rows else None,
                "unique_count": len(set(raw_vals)),
                "inferred_type": "numeric" if is_num else "categorical/text"}
        if is_num:
            numeric[c] = vals
            info["descriptive"] = describe(present)
            if non_numeric:
                info["non_numeric_examples"] = non_numeric
        else:
            counts = Counter(raw_vals)
            info["top_values"] = [{"value": v, "count": n}
                                  for v, n in counts.most_common(20)]
            info["level_count"] = len(counts)
        columns[c] = info
    seen, dup_rows = {}, []
    for i, r in enumerate(rows):
        key = tuple(str(r.get(c)) for c in cols)
        if key in seen:
            dup_rows.append({"row": i, "duplicate_of": seen[key]})
        else:
            seen[key] = i
    corrs = []
    names = list(numeric)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            r, n = pearson(numeric[names[i]], numeric[names[j]])
            if r is not None:
                corrs.append({"a": names[i], "b": names[j], "pearson_r": r, "n_pairs": n})
    corrs.sort(key=lambda d: -abs(d["pearson_r"]))
    out = {"rules_version": RULES_VERSION, "input": os.path.basename(path),
           "source": meta, "shape": {"rows": len(rows), "columns": len(cols)},
           "columns": columns, "exact_duplicate_rows": dup_rows,
           "duplicate_row_count": len(dup_rows),
           "correlations_sorted_by_abs_r": corrs}
    if group:
        if group not in cols:
            raise ValueError(f"分组列 {group} 不存在;实际列={cols}")
        levels = sorted({str(r.get(group)) for r in rows})
        out["group_summaries"] = {
            lv: {c: describe([numeric[c][i] for i, r in enumerate(rows)
                               if str(r.get(group)) == lv and numeric[c][i] is not None])
                 for c in names
                 if any(str(r.get(group)) == lv and numeric[c][i] is not None
                        for i, r in enumerate(rows))}
            for lv in levels}
        out["group_counts"] = dict(Counter(str(r.get(group)) for r in rows))
    if target:
        if target not in numeric:
            raise ValueError(f"目标列 {target} 不是数值列;数值列={names}")
        preds = [c for c in names if c != target]
        out["target"] = target
        out["target_correlations"] = [
            {"predictor": c, "pearson_r": pearson(numeric[c], numeric[target])[0],
             "n_pairs": pearson(numeric[c], numeric[target])[1]} for c in preds]
        out["ols_all_numeric_predictors"] = ols(
            [[numeric[c][i] for c in preds] for i in range(len(rows))],
            numeric[target], preds)
    return out


def self_test():
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "t.csv")
        with open(p, "w", encoding="utf-8") as f:
            f.write("grp,x,y,label\nA,1,3,foo\nA,2,5,bar\nA,3,7,foo\n"
                    "B,4,9,bar\nB,5,11,foo\nB,NA,13,bar\nB,5,11,foo\n")
        prof = profile(p, group="grp", target="y")
        assert prof["shape"] == {"rows": 7, "columns": 4}
        assert prof["columns"]["x"]["missing_count"] == 1
        assert prof["columns"]["label"]["inferred_type"] == "categorical/text"
        assert prof["duplicate_row_count"] == 1, prof["exact_duplicate_rows"]
        assert prof["group_counts"] == {"A": 3, "B": 4}
        assert prof["ols_all_numeric_predictors"]["r_squared"] > 0.99
        db = os.path.join(td, "t.db")
        con = sqlite3.connect(db)
        con.execute("CREATE TABLE m (id INTEGER PRIMARY KEY, v REAL)")
        con.executemany("INSERT INTO m VALUES (?,?)", [(1, 1.0), (2, 2.0), (3, 3.0)])
        con.commit(); con.close()
        prof2 = profile(db)
        assert prof2["source"]["table_profiled"] == "m"
        assert prof2["columns"]["v"]["descriptive"]["mean"] == 2.0
    print("OK profile_table self-test (csv+sqlite+group+ols)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--input"); ap.add_argument("--table")
    ap.add_argument("--group"); ap.add_argument("--target")
    ap.add_argument("--output"); ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); sys.exit(0)
    if not a.input:
        ap.error("--input required (or --self-test)")
    result = profile(a.input, a.table, a.group, a.target)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if a.output:
        with open(a.output, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    print(json.dumps({"shape": result["shape"],
                      "numeric_columns": [c for c, v in result["columns"].items()
                                          if v["inferred_type"] == "numeric"],
                      "duplicate_row_count": result["duplicate_row_count"],
                      "output": a.output}, ensure_ascii=False))
