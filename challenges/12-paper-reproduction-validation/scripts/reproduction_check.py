#!/usr/bin/env python3
"""论文复现完整性检查：数据/代码/超参/种子/环境/评估六类缺口分级 + 复现清单生成。
标准库 only，不联网。输入 JSON 结构见 examples/input.json。
用法: python3 reproduction_check.py input.json [-o report.json] [--md checklist.md]
      python3 reproduction_check.py --compare metrics.json [-o comparison.json]
      python3 reproduction_check.py --self-test
metrics.json: {"metrics":[{"name","reported","reproduced":{"A":x,"B":y}
  或 "reproduced":x,"tolerance_abs":..,"tolerance_rel":..,
  "tolerance_source":"case|paper|self-set","source_locator":"表2"}]}
容差须事前登记；无容差依据判 cannot_judge，绝不自动放宽。
"""
import argparse, json, re, sys

RULES_VERSION = "rules-v1"
# (类别, 字段路径, 中文名, 缺失等级, 权重)
CHECKS = [
    ("data", "data.name", "数据集名称", "blocking", 3),
    ("data", "data.source", "数据来源渠道", "blocking", 2),
    ("data", "data.version", "数据版本/获取日期", "major", 2),
    ("data", "data.split", "训练/验证/测试划分", "blocking", 3),
    ("data", "data.preprocessing", "预处理步骤", "major", 2),
    ("data", "data.size", "样本量", "minor", 1),
    ("code", "code.url", "代码地址", "major", 2),
    ("code", "code.version", "代码版本(commit/tag)", "major", 2),
    ("code", "code.entrypoint", "入口命令", "minor", 1),
    ("hyperparameters", "hyperparameters.learning_rate", "学习率", "blocking", 3),
    ("hyperparameters", "hyperparameters.batch_size", "批大小", "blocking", 2),
    ("hyperparameters", "hyperparameters.epochs", "轮次/步数", "blocking", 2),
    ("hyperparameters", "hyperparameters.optimizer", "优化器", "major", 2),
    ("hyperparameters", "hyperparameters.model_config", "模型结构参数", "blocking", 2),
    ("hyperparameters", "hyperparameters.regularization", "正则化设定", "minor", 1),
    ("randomness", "randomness.seed", "随机种子", "major", 2),
    ("randomness", "randomness.runs", "重复运行次数", "major", 1),
    ("randomness", "randomness.aggregation", "结果聚合方式", "major", 1),
    ("environment", "environment.framework", "框架名称", "major", 1),
    ("environment", "environment.framework_version", "框架版本", "major", 2),
    ("environment", "environment.python_version", "Python 版本", "minor", 1),
    ("environment", "environment.hardware", "硬件型号", "minor", 1),
    ("evaluation", "evaluation.metrics", "评估指标", "blocking", 2),
    ("evaluation", "evaluation.metric_definition", "指标定义/口径", "blocking", 2),
    ("evaluation", "evaluation.baseline_source", "基线数值来源", "major", 1),
]
VERSION_RE = re.compile(r"^\d+(\.\d+){1,3}([.\-+][0-9A-Za-z.]+)?$")


def get_path(obj, path):
    cur = obj
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def is_missing(v):
    return v is None or v == "" or v == [] or v == {}


def check(data):
    gaps, present = [], []
    total_w = sum(c[4] for c in CHECKS)
    got_w = 0
    for cat, path, label, level, w in CHECKS:
        v = get_path(data, path)
        if is_missing(v):
            gaps.append({"category": cat, "field": path, "label": label,
                         "level": level, "issue": "missing",
                         "action": f"向作者索取或从附录/配置中补抽「{label}」，补齐前不得用默认值冒充"})
        else:
            got_w += w
            present.append({"category": cat, "field": path, "label": label, "value": v})
    # 类型/格式异常（字段在但可疑）
    seed = get_path(data, "randomness.seed")
    if not is_missing(seed) and not isinstance(seed, int):
        gaps.append({"category": "randomness", "field": "randomness.seed", "label": "随机种子",
                     "level": "major", "issue": f"seed 非整数: {seed!r}",
                     "action": "确认种子原始表述，字符串种子需注明框架如何处理"})
    for f in ("hyperparameters.learning_rate", "hyperparameters.batch_size", "hyperparameters.epochs"):
        v = get_path(data, f)
        if not is_missing(v) and not isinstance(v, (int, float)):
            gaps.append({"category": "hyperparameters", "field": f, "label": f.split(".")[-1],
                         "level": "major", "issue": f"数值型超参为非数值: {v!r}（可能仅给出搜索范围）",
                         "action": "索取最终取值；仅有范围时按缺失处理"})
    fv = get_path(data, "environment.framework_version")
    if not is_missing(fv) and not VERSION_RE.match(str(fv).strip()):
        gaps.append({"category": "environment", "field": "environment.framework_version",
                     "label": "框架版本", "level": "minor",
                     "issue": f"版本串格式可疑: {fv!r}", "action": "核对原文版本表述"})
    # 冲突登记（输入 conflicts: [{field, values:[...], locators:[...]}]）
    conflicts = data.get("conflicts") or []
    for c in conflicts:
        gaps.append({"category": "conflict", "field": c.get("field", "?"), "label": "材料间冲突",
                     "level": "major", "issue": f"多处表述不一致: {c.get('values')}",
                     "action": "保留全部数值，注明定位，以代码配置核对后裁决"})
    counts = {lv: sum(1 for g in gaps if g["level"] == lv) for lv in ("blocking", "major", "minor")}
    score = round(got_w / total_w, 3) if total_w else 0
    if counts["blocking"]:
        verdict = "材料层面不可复现（存在 blocking 缺口）"
    elif counts["major"] <= 2:
        verdict = "材料层面可复现"
    else:
        verdict = "有条件可复现（major 缺口较多，结果对照需放宽并声明）"
    return {"rules_version": RULES_VERSION, "paper": data.get("paper", {}),
            "completeness_score": score,
            "score_note": "加权完整度，不等于复现成功概率",
            "gap_counts": counts, "verdict": verdict,
            "gaps": gaps, "present": present}


def to_markdown(rep):
    lines = ["# 复现清单与缺口报告", "",
             f"- 论文: {rep['paper'].get('title', '未提供')}",
             f"- 完整度(加权): {rep['completeness_score']}（{rep['score_note']}）",
             f"- 缺口: blocking={rep['gap_counts']['blocking']} major={rep['gap_counts']['major']} minor={rep['gap_counts']['minor']}",
             f"- 判定: {rep['verdict']}", "", "## 已声明设定"]
    for p in rep["present"]:
        lines.append(f"- [x] {p['label']}（{p['field']}）: {p['value']}")
    lines += ["", "## 缺口（按等级）"]
    for lv in ("blocking", "major", "minor"):
        for g in rep["gaps"]:
            if g["level"] == lv:
                lines.append(f"- [ ] [{lv}] {g['label']}（{g['field']}）: {g['issue']} → {g['action']}")
    lines += ["", "## 执行顺序", "1. 先补 blocking 缺口（索取/重建），未补齐不启动重跑",
              "2. 对齐代码版本与环境版本", "3. 固定种子与划分", "4. 跑基线再跑主方法",
              "5. 按预先定义的指标口径与容差对照论文数值"]
    return "\n".join(lines) + "\n"


def compare(data):
    """Numeric comparison vs pre-registered tolerance. Reproduced values
    must come from actually running the candidate methods; this function
    only does the arithmetic and never invents a tolerance."""
    rows = []
    for m in data.get("metrics", []):
        reported = m.get("reported")
        tol_abs, tol_rel = m.get("tolerance_abs"), m.get("tolerance_rel")
        allowed = None
        if isinstance(reported, (int, float)) and (tol_abs is not None
                                                    or tol_rel is not None):
            allowed = (tol_abs or 0) + (tol_rel or 0) * abs(reported)
        repro = m.get("reproduced")
        cands = repro if isinstance(repro, dict) else {"reproduced": repro}
        cand_rows = {}
        for name, val in cands.items():
            if not isinstance(val, (int, float)) or \
                    not isinstance(reported, (int, float)):
                cand_rows[name] = {"value": val, "verdict": "cannot_judge",
                                   "reason": "missing reported/reproduced value"}
                continue
            diff = val - reported
            rel = diff / reported if reported else None
            if allowed is None:
                verdict, reason = "cannot_judge", "no pre-registered tolerance"
            elif abs(diff) <= allowed:
                verdict, reason = "within_tolerance", ""
            else:
                verdict, reason = "exceeds_tolerance", ""
            cand_rows[name] = {"value": val, "abs_diff": diff,
                               "rel_diff": rel, "verdict": verdict,
                               "reason": reason}
        vals = [v for v in cands.values() if isinstance(v, (int, float))]
        rows.append({"name": m.get("name"), "reported": reported,
                     "source_locator": m.get("source_locator"),
                     "tolerance_abs": tol_abs, "tolerance_rel": tol_rel,
                     "tolerance_source": m.get("tolerance_source"),
                     "allowed_abs_diff": allowed, "candidates": cand_rows,
                     "candidate_spread": (max(vals) - min(vals)
                                          if len(vals) > 1 else None)})
    verdicts = [c["verdict"] for r in rows for c in r["candidates"].values()]
    overall = ("cannot_judge" if not verdicts or
               "cannot_judge" in verdicts else
               "exceeds_tolerance" if "exceeds_tolerance" in verdicts
               else "within_tolerance")
    return {"rules_version": RULES_VERSION, "overall": overall,
            "metrics": rows,
            "note": "tolerance must be registered before running; "
                    "synthetic organizer trials are not author runs"}


def self_test():
    full = {"paper": {"title": "T"},
            "data": {"name": "D", "source": "s", "version": "v1", "split": "8/1/1",
                     "preprocessing": "norm", "size": 1000},
            "code": {"url": "u", "version": "abc123", "entrypoint": "train.py"},
            "hyperparameters": {"learning_rate": 0.001, "batch_size": 32, "epochs": 50,
                                "optimizer": "Adam", "model_config": "12层", "regularization": "dropout 0.1"},
            "randomness": {"seed": 42, "runs": 3, "aggregation": "mean±std"},
            "environment": {"framework": "PyTorch", "framework_version": "2.1.0",
                            "python_version": "3.11", "hardware": "A100"},
            "evaluation": {"metrics": ["F1"], "metric_definition": "macro-F1", "baseline_source": "同条件重跑"}}
    r = check(full)
    assert r["completeness_score"] == 1.0 and r["gap_counts"] == {"blocking": 0, "major": 0, "minor": 0}, r
    assert "可复现" in r["verdict"]
    sparse = {"paper": {"title": "T"}, "hyperparameters": {"learning_rate": "1e-4~1e-3"},
              "randomness": {"seed": "42"}, "conflicts": [{"field": "epochs", "values": [50, 80]}]}
    r2 = check(sparse)
    assert r2["gap_counts"]["blocking"] >= 3, r2["gap_counts"]
    issues = " ".join(g["issue"] for g in r2["gaps"])
    assert "非整数" in issues and "搜索范围" in issues and "不一致" in issues, issues
    md = to_markdown(r2)
    assert "blocking" in md and "执行顺序" in md
    comp = compare({"metrics": [
        {"name": "acc", "reported": 0.873, "reproduced": {"A": 0.8732, "B": 0.85},
         "tolerance_abs": 0.0005, "tolerance_source": "self-set",
         "source_locator": "表2"},
        {"name": "f1", "reported": 0.80, "reproduced": {"A": 0.99}}]})
    a = comp["metrics"][0]["candidates"]
    assert a["A"]["verdict"] == "within_tolerance", comp
    assert a["B"]["verdict"] == "exceeds_tolerance", comp
    assert comp["metrics"][0]["candidate_spread"] > 0.02
    assert comp["metrics"][1]["candidates"]["A"]["verdict"] == "cannot_judge"
    assert comp["overall"] == "cannot_judge"
    print("OK reproduction_check self-test passed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", nargs="?")
    ap.add_argument("-o", "--output")
    ap.add_argument("--md")
    ap.add_argument("--compare")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return 0
    if a.compare:
        with open(a.compare, encoding="utf-8") as f:
            comp = compare(json.load(f))
        out = json.dumps(comp, ensure_ascii=False, indent=2)
        if a.output:
            open(a.output, "w", encoding="utf-8").write(out + "\n")
        print(json.dumps({"overall": comp["overall"],
                          "metrics": len(comp["metrics"])},
                         ensure_ascii=False))
        return 0
    if not a.input:
        ap.error("需要 input.json、--compare 或 --self-test")
    with open(a.input, encoding="utf-8") as f:
        rep = check(json.load(f))
    out = json.dumps(rep, ensure_ascii=False, indent=2)
    if a.output:
        open(a.output, "w", encoding="utf-8").write(out + "\n")
    else:
        print(out)
    if a.md:
        open(a.md, "w", encoding="utf-8").write(to_markdown(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
