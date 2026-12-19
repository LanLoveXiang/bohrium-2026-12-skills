#!/usr/bin/env python3
"""Bounded parameter optimisation: evaluate versioned candidate plans.

Pure standard library, real arithmetic only -- every number below is computed
from values the case actually gives (finite domains, organiser resource /
price / booking contracts, hard thresholds). Missing prices or responses are
reported as unknown, never as zero or as measured future results. Planning
figures are prospective scenario arithmetic, not vendor quotes, safety
approvals, or measured responses.

Input spec JSON (agent transcribes the case contracts verbatim, with sources):
{
 "currency":"CNY",
 "parameters":[{"name":"temperature","unit":"degC","domain":[80,100,120],
                "hard_min":None,"hard_max":120,"safety_max":110,"source":"case field"}],
   # domain may also be {"min":..,"max":..,"step":..}
 "constraints":[{"id":"c1","type":"sum_lte|sum_gte|product_lte|linear_lte|"
                 "mutually_exclusive|requires","params":["a","b"],"limit":10,
                 "coefficients":{"a":2},"hard":true,"description":"...","source":"..."}],
 "resources":[{"name":"furnace","unit":"hour","unit_price":50,"capacity":40,
               "price_source":"organiser contract ...","booking_slots":4}],
 "budgets":{"max_cost":1000,"max_duration_hours":24,"max_runs":12},
 "hard_thresholds":[{"field":"cost|duration_hours|runs|predicted_response",
                     "op":"<=","value":1000,"description":"..."}],
 "objectives":[{"name":"cost","field":"cost","direction":"min"},
               {"name":"response","field":"predicted_response","direction":"max"}],
 "candidate_plans":[{"plan_id":"A","version":"v1",
   "parameters":{"temperature":100},"runs":3,"duration_hours_per_run":2,
   "resource_use":[{"resource":"furnace","quantity_per_run":2}],
   "predicted_response":{"value":0.82,"unit":"fraction","basis":"given model/history",
                         "uncertainty":"+/-0.05, prospective, not measured"}}]
}
Usage: plan_evaluator.py spec.json --out-dir /app/output | --self-test
Writes plan_evaluation.json, candidate_comparison.csv, plan_evaluation.md.
"""
import argparse, csv, itertools, json, sys
from pathlib import Path

RULES_VERSION = "plan-evaluator-2.0"
ENUM_CAP = 200000


def domain_values(p):
    d = p.get("domain")
    if isinstance(d, list):
        return list(d)
    if isinstance(d, dict) and d.get("step"):
        vals, v = [], d["min"]
        while v <= d["max"] + 1e-9:
            vals.append(round(v, 10)); v += d["step"]
        return vals
    return None  # continuous / unstated: bounds checks only, no enumeration


def check_param(p, value):
    out = []
    vals = domain_values(p)
    if vals is not None and value not in vals:
        out.append({"type": "outside_finite_domain", "parameter": p["name"], "value": value,
                    "domain": vals, "source": p.get("source")})
    for key, op in (("hard_min", "min"), ("hard_max", "max"), ("safety_max", "max")):
        lim = p.get(key)
        if lim is not None and ((op == "min" and value < lim) or (op == "max" and value > lim)):
            out.append({"type": f"violates_{key}", "parameter": p["name"], "value": value,
                        "limit": lim, "unit": p.get("unit"), "source": p.get("source")})
    return out


def eval_constraint(c, params):
    t, names = c.get("type"), c.get("params") or []
    vals = {n: params.get(n) for n in names}
    if any(v is None for v in vals.values()):
        return {"id": c.get("id"), "status": "unknown_missing_parameter", "values": vals}
    if t == "sum_lte":
        lhs, ok = sum(vals.values()), sum(vals.values()) <= c["limit"]
    elif t == "sum_gte":
        lhs, ok = sum(vals.values()), sum(vals.values()) >= c["limit"]
    elif t == "product_lte":
        lhs = 1
        for v in vals.values(): lhs *= v
        ok = lhs <= c["limit"]
    elif t == "linear_lte":
        co = c.get("coefficients") or {}
        lhs = sum(co.get(n, 1) * vals[n] for n in names); ok = lhs <= c["limit"]
    elif t == "mutually_exclusive":
        lhs = sum(1 for v in vals.values() if v); ok = lhs <= 1
    elif t == "requires":
        lhs = vals[names[0]]; ok = (not vals[names[0]]) or bool(vals[names[1]])
    else:
        return {"id": c.get("id"), "status": "unknown_constraint_type", "type": t}
    return {"id": c.get("id"), "type": t, "hard": c.get("hard", True),
            "lhs": lhs, "limit": c.get("limit"), "status": "pass" if ok else "fail",
            "description": c.get("description"), "source": c.get("source")}


def evaluate_plan(spec, plan):
    params = plan.get("parameters") or {}
    runs = plan.get("runs", 1)
    violations, unknowns = [], []
    for p in spec.get("parameters") or []:
        if p["name"] not in params:
            unknowns.append({"type": "parameter_not_set_in_plan", "parameter": p["name"]})
        else:
            violations += check_param(p, params[p["name"]])
    constraint_results = [eval_constraint(c, params) for c in spec.get("constraints") or []]
    for cr in constraint_results:
        if cr["status"] == "fail" and cr.get("hard", True):
            violations.append({"type": "hard_constraint_failed", **cr})
        elif cr["status"].startswith("unknown"):
            unknowns.append({"type": "constraint_uncheckable", **cr})
    resources = {r["name"]: r for r in spec.get("resources") or []}
    line_items, cost, cost_complete = [], 0.0, True
    for use in plan.get("resource_use") or []:
        r = resources.get(use.get("resource")) or {}
        price = use.get("unit_price", r.get("unit_price"))
        qty_total = (use.get("quantity_per_run", use.get("quantity", 0)) or 0) * runs
        item = {"resource": use.get("resource"), "unit": r.get("unit"),
                "quantity_per_run": use.get("quantity_per_run", use.get("quantity")),
                "runs": runs, "quantity_total": qty_total, "unit_price": price,
                "price_source": use.get("price_source", r.get("price_source"))}
        if price is None:
            cost_complete = False; item["line_cost"] = None
            unknowns.append({"type": "price_missing_cost_unknown", "resource": use.get("resource")})
        else:
            item["line_cost"] = round(qty_total * price, 6); cost += item["line_cost"]
        cap = r.get("capacity")
        if cap is not None and qty_total > cap:
            violations.append({"type": "resource_capacity_exceeded", "resource": use.get("resource"),
                               "quantity_total": qty_total, "capacity": cap, "unit": r.get("unit")})
        slots = r.get("booking_slots")
        if slots is not None and runs > slots:
            violations.append({"type": "booking_slots_exceeded", "resource": use.get("resource"),
                               "runs": runs, "booking_slots": slots})
        line_items.append(item)
    duration = None
    if plan.get("duration_hours_per_run") is not None:
        duration = round(plan["duration_hours_per_run"] * runs, 6)
    elif plan.get("duration_hours") is not None:
        duration = plan["duration_hours"]
    fields = {"cost": round(cost, 6) if cost_complete else None,
              "duration_hours": duration, "runs": runs,
              "predicted_response": (plan.get("predicted_response") or {}).get("value")}
    budgets = spec.get("budgets") or {}
    for field, bkey in (("cost", "max_cost"), ("duration_hours", "max_duration_hours"),
                        ("runs", "max_runs")):
        if budgets.get(bkey) is not None:
            if fields[field] is None:
                unknowns.append({"type": "budget_uncheckable", "field": field, "budget": budgets[bkey]})
            elif fields[field] > budgets[bkey]:
                violations.append({"type": "budget_exceeded", "field": field,
                                   "value": fields[field], "budget": budgets[bkey]})
    threshold_results = []
    for th in spec.get("hard_thresholds") or []:
        v, op, lim = fields.get(th["field"]), th.get("op", "<="), th["value"]
        if v is None:
            status = "unknown"; unknowns.append({"type": "hard_threshold_uncheckable", **th})
        else:
            ok = {"<=": v <= lim, ">=": v >= lim, "<": v < lim, ">": v > lim}[op]
            status = "pass" if ok else "fail"
            if not ok:
                violations.append({"type": "hard_threshold_failed", "field": th["field"],
                                   "value": v, "op": op, "limit": lim,
                                   "description": th.get("description")})
        threshold_results.append({**th, "value": v, "status": status})
    if violations:
        verdict = "infeasible"
    elif unknowns:
        verdict = "feasibility_unknown"  # never call it feasible on missing data
    else:
        verdict = "feasible"
    return {"plan_id": plan.get("plan_id"), "version": plan.get("version"),
            "parameters": params, "runs": runs, "fields": fields,
            "currency": spec.get("currency"), "cost_complete": cost_complete,
            "line_items": line_items, "constraint_results": constraint_results,
            "threshold_results": threshold_results, "violations": violations,
            "unknowns": unknowns, "verdict": verdict,
            "predicted_response_detail": plan.get("predicted_response"),
            "note": "prospective scenario arithmetic from organiser contracts; "
                    "not a vendor quote, safety approval, or measured future response"}


def enumerate_domain(spec):
    params = spec.get("parameters") or []
    domains = [domain_values(p) for p in params]
    if any(d is None for d in domains) or not domains:
        return {"enumerated": False, "reason": "some parameter domain is continuous/unstated"}
    total = 1
    for d in domains: total *= len(d)
    if total > ENUM_CAP:
        return {"enumerated": False, "total_combinations": total,
                "reason": f"exceeds enumeration cap {ENUM_CAP}; use staged search, do not claim exhaustive"}
    feasible = []
    for combo in itertools.product(*domains):
        cand = {p["name"]: v for p, v in zip(params, combo)}
        if any(check_param(p, cand[p["name"]]) for p in params):
            continue
        if any(eval_constraint(c, cand)["status"] == "fail" and c.get("hard", True)
               for c in spec.get("constraints") or []):
            continue
        feasible.append(cand)
    return {"enumerated": True, "total_combinations": total,
            "feasible_combinations": len(feasible), "feasible_examples": feasible[:10],
            "_feasible_all": feasible}


def nearest_repair(spec, plan, feasible_all):
    if not feasible_all:
        return None
    params = plan.get("parameters") or {}
    spans = {}
    for p in spec.get("parameters") or []:
        vals = domain_values(p) or [params.get(p["name"], 0)]
        spans[p["name"]] = (max(vals) - min(vals)) or 1
    def dist(cand):
        return sum(abs(cand[n] - params.get(n, cand[n])) / spans[n] for n in cand
                   if isinstance(cand[n], (int, float)))
    best = min(feasible_all, key=dist)
    return {"suggested_parameters": best, "normalised_distance": round(dist(best), 6),
            "note": "nearest feasible point in the finite domain by normalised distance; "
                    "cost/booking/response must be re-evaluated before recommending"}


def pareto(spec, evaluated):
    objectives = spec.get("objectives") or []
    feas = [e for e in evaluated if e["verdict"] == "feasible"]
    def dominates(a, b):
        better = False
        for o in objectives:
            av, bv = a["fields"].get(o["field"]), b["fields"].get(o["field"])
            if av is None or bv is None:
                return False
            if o.get("direction", "min") == "min":
                if av > bv: return False
                better |= av < bv
            else:
                if av < bv: return False
                better |= av > bv
        return better
    front = [e["plan_id"] for e in feas
             if not any(dominates(o, e) for o in feas if o is not e)]
    return {"objectives": objectives, "pareto_front_plan_ids": front,
            "feasible_plan_ids": [e["plan_id"] for e in feas],
            "note": "dominance only among feasible plans with complete objective values; "
                    "no weighted score invented without case-given weights"}


def build(spec, out_dir):
    plans = spec.get("candidate_plans") or []
    evaluated = [evaluate_plan(spec, p) for p in plans]
    enum = enumerate_domain(spec)
    feasible_all = enum.pop("_feasible_all", [])
    for e, p in zip(evaluated, plans):
        if e["verdict"] == "infeasible":
            e["nearest_feasible_repair"] = nearest_repair(spec, p, feasible_all)
    report = {"rules_version": RULES_VERSION, "plan_count": len(plans),
              "expected_plan_count_note": "case gives 3 versioned candidate plans; "
              "report any other count as-is, do not invent plans",
              "plans": evaluated, "domain_enumeration": enum,
              "pareto": pareto(spec, evaluated)}
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    (out / "plan_evaluation.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with open(out / "candidate_comparison.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["plan_id", "version", "verdict", "cost", "currency", "duration_hours",
                    "runs", "predicted_response", "violations", "unknowns", "parameters"])
        for e in evaluated:
            w.writerow([e["plan_id"], e["version"], e["verdict"], e["fields"]["cost"],
                        e["currency"], e["fields"]["duration_hours"], e["runs"],
                        e["fields"]["predicted_response"], len(e["violations"]),
                        len(e["unknowns"]), json.dumps(e["parameters"], ensure_ascii=False)])
    lines = ["# Candidate plan evaluation (prospective scenario arithmetic)", "",
             f"- plans evaluated: {len(plans)}; domain enumeration: {enum}", ""]
    for e in evaluated:
        lines += [f"## Plan {e['plan_id']} ({e['version']}) — {e['verdict']}",
                  f"- parameters: {e['parameters']}",
                  f"- cost {e['fields']['cost']} {e['currency']} (complete={e['cost_complete']}), "
                  f"duration_hours {e['fields']['duration_hours']}, runs {e['runs']}, "
                  f"predicted_response {e['fields']['predicted_response']}",
                  f"- line items: {e['line_items']}",
                  f"- violations: {e['violations']}", f"- unknowns: {e['unknowns']}"]
        if e.get("nearest_feasible_repair"):
            lines.append(f"- nearest feasible repair: {e['nearest_feasible_repair']}")
    lines += ["", f"Pareto: {report['pareto']}"]
    (out / "plan_evaluation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def self_test():
    import tempfile
    spec = {"currency": "CNY",
            "parameters": [{"name": "temperature", "unit": "degC", "domain": [80, 100, 120],
                            "safety_max": 110, "source": "synthetic"},
                           {"name": "time_h", "unit": "h", "domain": [1, 2, 4], "source": "synthetic"}],
            "constraints": [{"id": "c1", "type": "linear_lte", "params": ["temperature", "time_h"],
                             "coefficients": {"temperature": 1, "time_h": 10}, "limit": 130,
                             "hard": True, "description": "synthetic coupled limit"}],
            "resources": [{"name": "furnace", "unit": "hour", "unit_price": 50,
                           "capacity": 20, "booking_slots": 4, "price_source": "synthetic contract"}],
            "budgets": {"max_cost": 500, "max_duration_hours": 12, "max_runs": 4},
            "hard_thresholds": [{"field": "predicted_response", "op": ">=", "value": 0.7,
                                 "description": "synthetic response floor"}],
            "objectives": [{"name": "cost", "field": "cost", "direction": "min"},
                           {"name": "response", "field": "predicted_response", "direction": "max"}],
            "candidate_plans": [
                {"plan_id": "A", "version": "v1", "parameters": {"temperature": 100, "time_h": 2},
                 "runs": 3, "duration_hours_per_run": 2,
                 "resource_use": [{"resource": "furnace", "quantity_per_run": 2}],
                 "predicted_response": {"value": 0.82, "basis": "synthetic given model"}},
                {"plan_id": "B", "version": "v1", "parameters": {"temperature": 120, "time_h": 4},
                 "runs": 3, "duration_hours_per_run": 4,
                 "resource_use": [{"resource": "furnace", "quantity_per_run": 4}],
                 "predicted_response": {"value": 0.9, "basis": "synthetic given model"}},
                {"plan_id": "C", "version": "v2", "parameters": {"temperature": 90, "time_h": 2},
                 "runs": 2, "duration_hours_per_run": 2,
                 "resource_use": [{"resource": "unknown_kit", "quantity_per_run": 1}],
                 "predicted_response": {"value": 0.75, "basis": "synthetic given model"}}]}
    with tempfile.TemporaryDirectory() as td:
        rep = build(spec, td)
        by = {p["plan_id"]: p for p in rep["plans"]}
        assert by["A"]["verdict"] == "feasible" and by["A"]["fields"]["cost"] == 300, by["A"]
        assert by["B"]["verdict"] == "infeasible", by["B"]  # safety_max + constraint + budget
        assert any(v["type"] == "violates_safety_max" for v in by["B"]["violations"])
        assert by["B"].get("nearest_feasible_repair"), "infeasible plan needs a repair suggestion"
        assert by["C"]["verdict"] != "feasible" and by["C"]["fields"]["cost"] is None, by["C"]
        assert rep["pareto"]["pareto_front_plan_ids"] == ["A"]
        assert rep["domain_enumeration"]["enumerated"]
        assert (Path(td) / "candidate_comparison.csv").exists()
    print("OK plan_evaluator self-test passed")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", nargs="?"); ap.add_argument("--out-dir", default="/app/output")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return 0
    if not a.input:
        ap.error("need spec.json or --self-test")
    spec = json.loads(Path(a.input).read_text(encoding="utf-8"))
    rep = build(spec, a.out_dir)
    print(json.dumps({"plans": [{"plan_id": p["plan_id"], "verdict": p["verdict"],
                                  "cost": p["fields"]["cost"]} for p in rep["plans"]],
                      "pareto_front": rep["pareto"]["pareto_front_plan_ids"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
