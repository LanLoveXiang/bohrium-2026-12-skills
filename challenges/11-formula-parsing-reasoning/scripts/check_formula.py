#!/usr/bin/env python3
"""Check LaTeX formula structure, symbol definitions and dimension notes.

Stdlib only. Input JSON schema:
{
  "formulas": [{"id": "Eq. (3)", "latex": "E = mc^2", "locator": "p.4",
                "defined_symbols": [{"symbol": "E", "definition": "能量",
                                     "unit": "J", "dimension": "ML^2T^-2"}]}],
  "symbol_table": [{"symbol": "m", "definition": "质量", "unit": "kg",
                    "dimension": "M"}]        // 全局符号表，可选
}
Checks: bracket balance (), [], {}; \\left/\\right pairing; \\begin/\\end
pairing; empty ^/_/\\frac arguments; symbol extraction (letters, Greek and
named commands); undefined symbols; defined-but-unused symbols; same symbol
defined with conflicting unit/dimension; dimension checklist for equations
(lhs/rhs dimension strings compared when both sides are single defined
symbols or explicit dimension annotations are given).
Usage: python3 check_formula.py input.json [--out report.json] [--strict]
       python3 check_formula.py --mathml source-formulas.xml [--out skeleton.json]
       python3 check_formula.py --self-test
Optional per-formula fields: "source_id" (publisher XML node id),
"numeric_checks": [{"expression": "m*c**2", "values": {"m": 2, "c": 3},
 "expected": 18, "tolerance_rel": 1e-6, "note": "代入出处"}] -- safely
recomputed (AST whitelist, no eval) and compared with expected.
defined_symbols entries may carry "source_type":
"original" | "inferred" | "common_knowledge" (last one is warned).
"""
import argparse, ast, json, math, re, sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

GREEK = {"alpha", "beta", "gamma", "delta", "epsilon", "varepsilon", "zeta",
         "eta", "theta", "vartheta", "iota", "kappa", "lambda", "mu", "nu",
         "xi", "pi", "rho", "sigma", "tau", "upsilon", "phi", "varphi",
         "chi", "psi", "omega", "Gamma", "Delta", "Theta", "Lambda", "Xi",
         "Pi", "Sigma", "Phi", "Psi", "Omega"}
# 不是符号的常见命令（运算符/函数/排版），抽取符号时跳过
NON_SYMBOL = {"frac", "dfrac", "tfrac", "sqrt", "sum", "prod", "int", "oint",
              "lim", "log", "ln", "exp", "sin", "cos", "tan", "max", "min",
              "left", "right", "begin", "end", "text", "mathrm", "mathbf",
              "mathit", "mathcal", "mathbb", "hat", "bar", "vec", "dot",
              "ddot", "tilde", "overline", "underline", "partial", "nabla",
              "infty", "approx", "sim", "propto", "cdot", "times", "pm",
              "mp", "leq", "geq", "neq", "equiv", "in", "to", "rightarrow",
              "Rightarrow", "quad", "qquad", "displaystyle", "limits",
              "binom", "det", "tr", "arg", "sup", "inf", "forall", "exists"}
COMMAND = re.compile(r"\\([A-Za-z]+)")
# 独立拉丁字母符号：排除命令名内部与 \text{...} 内容
TEXT_BLOCK = re.compile(r"\\(?:text|mathrm|operatorname)\{[^}]*\}")


def issue(level, code, locator, message):
    return {"level": level, "code": code, "locator": locator, "message": message}


def extract_symbols(latex):
    cleaned = TEXT_BLOCK.sub(" ", latex)
    symbols = []
    for cmd in COMMAND.findall(cleaned):
        if cmd in GREEK:
            symbols.append("\\" + cmd)
    no_cmd = COMMAND.sub(" ", cleaned)
    for ch in no_cmd:
        if ch.isalpha():
            symbols.append(ch)
    return symbols


def bracket_issues(latex, loc):
    out, stack = [], []
    pairs = {")": "(", "]": "[", "}": "{"}
    i = 0
    while i < len(latex):
        ch = latex[i]
        if ch == "\\":            # 跳过转义字符与命令名首字母干扰
            i += 2
            continue
        if ch in "([{":
            stack.append((ch, i))
        elif ch in ")]}":
            if not stack or stack[-1][0] != pairs[ch]:
                out.append(issue("error", "bracket_mismatch", loc,
                                 f"位置 {i} 的 '{ch}' 无匹配的 '{pairs[ch]}'"))
            else:
                stack.pop()
        i += 1
    for ch, pos in stack:
        out.append(issue("error", "bracket_unclosed", loc,
                         f"位置 {pos} 的 '{ch}' 未闭合"))
    return out


def structure_issues(latex, loc):
    out = bracket_issues(latex, loc)
    n_left, n_right = latex.count("\\left"), latex.count("\\right")
    if n_left != n_right:
        out.append(issue("error", "left_right_mismatch", loc,
                         f"\\left 出现 {n_left} 次而 \\right {n_right} 次"))
    begins = re.findall(r"\\begin\{([^}]+)\}", latex)
    ends = re.findall(r"\\end\{([^}]+)\}", latex)
    if Counter(begins) != Counter(ends):
        out.append(issue("error", "environment_mismatch", loc,
                         f"\\begin{begins} 与 \\end{ends} 不配对"))
    if re.search(r"[\^_]\s*(?=[\^_\)\]\}]|$)", latex):
        out.append(issue("error", "empty_script", loc, "存在空的上标/下标（^ 或 _ 后无内容）"))
    if re.search(r"\\[dt]?frac\s*(?![{\d\\])", latex):
        out.append(issue("error", "frac_missing_argument", loc,
                         "\\frac 后缺分子/分母参数"))
    if "$$" in latex or latex.count("$") % 2 == 1:
        out.append(issue("warning", "dollar_delimiter", loc,
                         "公式内含 $ 定界符，确认抽取时未把行内公式边界吞入"))
    unknown = sorted({c for c in COMMAND.findall(latex)
                      if c not in GREEK and c not in NON_SYMBOL})
    if unknown:
        out.append(issue("warning", "unknown_commands", loc,
                         f"未识别命令 {unknown}：确认是自定义宏还是抽取误识（如 \\rn 误作 m）"))
    return out



# ---------- 数值复算（算得回）：AST 白名单安全求值，禁止 eval ----------
_FUNCS = {n: getattr(math, n) for n in
          ("exp", "log", "log10", "sqrt", "sin", "cos", "tan", "fabs")}
_CONSTS = {"pi": math.pi, "e": math.e}
_FUNCS["abs"] = abs

def _eval(node, values):
    if isinstance(node, ast.Expression):
        return _eval(node.body, values)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id in values:
            return float(values[node.id])
        if node.id in _CONSTS:
            return _CONSTS[node.id]
        raise ValueError(f"变量 {node.id} 无代入值（不得填 0 冒充）")
    if isinstance(node, ast.BinOp) and type(node.op) in (
            ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod):
        a, b = _eval(node.left, values), _eval(node.right, values)
        return {ast.Add: a + b, ast.Sub: a - b, ast.Mult: a * b,
                ast.Div: a / b, ast.Pow: a ** b, ast.Mod: a % b}[type(node.op)]
    if isinstance(node, ast.UnaryOp) and type(node.op) in (ast.UAdd, ast.USub):
        v = _eval(node.operand, values)
        return v if isinstance(node.op, ast.UAdd) else -v
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id in _FUNCS and len(node.args) == 1
            and not node.keywords):
        return _FUNCS[node.func.id](_eval(node.args[0], values))
    raise ValueError(f"表达式含不支持的语法: {ast.dump(node)[:80]}")

def numeric_checks(formulas, issues):
    """逐条复算 numeric_checks；返回结果清单，超差/无解记 issue。"""
    results = []
    for f in formulas:
        if not isinstance(f, dict):
            continue
        fid = str(f.get("id") or "?")
        for chk in f.get("numeric_checks") or []:
            expr = chk.get("expression") or ""
            tol = chk.get("tolerance_rel", 1e-6)
            entry = {"formula_id": fid, "expression": expr,
                     "values": chk.get("values") or {},
                     "expected": chk.get("expected"), "tolerance_rel": tol,
                     "note": chk.get("note")}
            try:
                computed = _eval(ast.parse(expr, mode="eval"), entry["values"])
            except Exception as exc:  # 无解/缺值/语法不支持：如实报告，不填 0
                entry.update(status="cannot_compute", error=str(exc))
                issues.append(issue("warning", "numeric_cannot_compute", fid,
                                    f"复算 {expr!r} 无法完成: {exc}"))
                results.append(entry); continue
            entry["computed"] = computed
            exp = chk.get("expected")
            if exp is None:
                entry["status"] = "computed_no_expected"
            else:
                denom = abs(exp) if exp else 1.0
                rel = abs(computed - exp) / denom
                entry.update(rel_error=rel,
                             status="pass" if rel <= tol else "fail")
                if rel > tol:
                    issues.append(issue(
                        "error", "numeric_mismatch", fid,
                        f"复算 {expr!r}={computed} 与预期 {exp} 相对误差 "
                        f"{rel:.3g} 超过容差 {tol}：查符号/单位/数量级"))
            results.append(entry)
    return results

# ---------- MathML 公式节点抽取（publisher XML 分支） ----------
def _local(tag):
    return tag.rsplit("}", 1)[-1]

def extract_mathml(path):
    """从 source-formulas.xml / publisher-source.xml 抽公式节点骨架。

    只登记来源 ID、扁平文本与结构计数（分式/上下标/根号），不生成
    线性化答案：LaTeX 转写须由 Agent 对照 MathML 结构逐项完成。"""
    tree = ET.parse(path)
    formulas = []
    # disp-formula/inline-formula 包裹 math 时只计外层，避免嵌套重复计数
    nested = {id(sub) for el in tree.iter()
              if _local(el.tag) in ("inline-formula", "disp-formula", "formula")
              for sub in el.iter() if sub is not el}
    for el in tree.iter():
        if _local(el.tag) not in ("math", "inline-formula", "disp-formula",
                                  "formula") or id(el) in nested:
            continue
        text = " ".join("".join(el.itertext()).split())
        counts = {}
        for sub in el.iter():
            name = _local(sub.tag)
            if name in ("mfrac", "msup", "msub", "msubsup", "msqrt", "mroot",
                        "mtable", "munder", "mover", "munderover"):
                counts[name] = counts.get(name, 0) + 1
        fid = (el.get("id") or el.get("{http://www.w3.org/XML/1998/namespace}id")
               or f"node-{len(formulas) + 1}")
        formulas.append({"id": fid, "source_id": fid, "locator": path,
                         "mathml_text": text, "structure_counts": counts,
                         "latex": "", "defined_symbols": []})
    return {"formulas": formulas, "symbol_table": [],
            "note": "骨架由 --mathml 生成：latex 待 Agent 对照 MathML "
                    "分式/上下标结构转写，defined_symbols 待回正文汇集"}


def validate(doc):
    issues, checklists = [], []
    if not isinstance(doc, dict):
        return {"ok": False, "issues": [issue("error", "not_object", "$", "输入必须是 JSON 对象")],
                "counts": {}, "symbol_table": {}, "dimension_checklist": []}
    formulas = doc.get("formulas") or []
    if not formulas:
        issues.append(issue("error", "no_formulas", "$.formulas", "无待检公式"))

    definitions = defaultdict(list)   # symbol -> [{definition, unit, dimension, where}]
    def add_defs(entries, where):
        for e in entries or []:
            if isinstance(e, dict) and e.get("symbol"):
                definitions[str(e["symbol"])].append(
                    {"definition": e.get("definition"), "unit": e.get("unit"),
                     "dimension": e.get("dimension"),
                     "source_type": e.get("source_type"), "where": where})
    add_defs(doc.get("symbol_table"), "symbol_table")

    used_all = Counter()
    for i, f in enumerate(formulas):
        loc = f"formulas[{i}]"
        if not isinstance(f, dict):
            issues.append(issue("error", "formula_not_object", loc, "公式条目不是对象")); continue
        fid = f.get("id") or loc
        latex = f.get("latex") or ""
        if not latex.strip():
            issues.append(issue("error", "empty_latex", str(fid), "公式 LaTeX 为空")); continue
        if not (f.get("locator") or "").strip():
            issues.append(issue("warning", "formula_no_locator", str(fid),
                                "公式缺定位（页/式号），结论无法回溯"))
        issues.extend(structure_issues(latex, str(fid)))
        add_defs(f.get("defined_symbols"), str(fid))
        symbols = extract_symbols(latex)
        used_all.update(set(symbols))
        f["_symbols"] = sorted(set(symbols))

    for sym, defs in definitions.items():
        units = {d["unit"] for d in defs if d["unit"]}
        dims = {d["dimension"] for d in defs if d["dimension"]}
        if len(units) > 1:
            issues.append(issue("error", "symbol_unit_conflict", sym,
                                f"符号 {sym} 被定义为多种单位 {sorted(units)}，"
                                "同名异义或单位换算未注明"))
        if len(dims) > 1:
            issues.append(issue("error", "symbol_dimension_conflict", sym,
                                f"符号 {sym} 量纲定义冲突 {sorted(dims)}"))
        for d in defs:
            if not (d["definition"] or "").strip():
                issues.append(issue("warning", "symbol_no_definition", sym,
                                    f"符号 {sym} 在 {d['where']} 只有单位/量纲无文字定义"))
            if d.get("source_type") == "common_knowledge":
                issues.append(issue("warning", "symbol_common_knowledge", sym,
                                    f"符号 {sym} 定义来自常识补充而非原文，"
                                    "须与原文定义分开标注，不得冒充原文"))
            if not d["unit"] and not d["dimension"]:
                issues.append(issue("warning", "symbol_no_unit_dimension", sym,
                                    f"符号 {sym} 缺单位与量纲（无量纲须显式注明）"))

    for f in formulas:
        if not isinstance(f, dict) or "_symbols" not in f:
            continue
        fid = f.get("id")
        undefined = [s for s in f["_symbols"] if s not in definitions]
        if undefined:
            issues.append(issue("warning", "undefined_symbols", str(fid),
                                f"公式中符号未见定义: {undefined}（查正文/符号表，"
                                "勿凭常识猜义，如 k 可为玻尔兹曼常数或速率常数）"))
        # 量纲清单：等式两侧若为单一已定义符号则可直接比对量纲
        latex = f.get("latex") or ""
        item = {"formula_id": fid, "symbols": f["_symbols"],
                "undefined": undefined, "dimension_check": "manual"}
        sides = [s.strip() for s in re.split(r"(?<![<>!])=(?!=)", latex)]
        if len(sides) == 2:
            dims = []
            for side in sides:
                syms = extract_symbols(side)
                if len(syms) == 1 and syms[0] in definitions:
                    d = next((x["dimension"] for x in definitions[syms[0]]
                              if x["dimension"]), None)
                    dims.append(d)
                else:
                    dims.append(None)
            if all(dims):
                item["dimension_check"] = "pass" if dims[0] == dims[1] else "fail"
                item["lhs_dimension"], item["rhs_dimension"] = dims
                if dims[0] != dims[1]:
                    issues.append(issue("error", "dimension_mismatch", str(fid),
                                        f"等式两侧量纲不一致: {dims[0]} vs {dims[1]}"))
            else:
                item["note"] = "两侧非单一符号，须人工逐项核量纲（乘除加减、指数函数宗量须无量纲）"
        checklists.append(item)
        del f["_symbols"]

    for sym in sorted(set(definitions) - set(used_all)):
        issues.append(issue("warning", "defined_but_unused", sym,
                            f"符号 {sym} 有定义但未在任何公式中出现，检查公式漏抽"))
    numeric = numeric_checks(formulas, issues)
    errors = [i for i in issues if i["level"] == "error"]
    return {"ok": not errors, "numeric_results": numeric,
            "counts": {"formulas": len(formulas), "defined_symbols": len(definitions),
                       "used_symbols": len(used_all),
                       "errors": len(errors), "warnings": len(issues) - len(errors),
                       "numeric_pass": sum(1 for r in numeric if r["status"] == "pass"),
                       "numeric_fail": sum(1 for r in numeric if r["status"] == "fail"),
                       "numeric_cannot_compute": sum(
                           1 for r in numeric if r["status"] == "cannot_compute")},
            "issues": issues,
            "symbol_table": {k: v for k, v in sorted(definitions.items())},
            "dimension_checklist": checklists}


def self_test():
    good = {"formulas": [{"id": "Eq. (1)", "latex": "E = m c^2", "locator": "p.4",
                          "defined_symbols": [
                              {"symbol": "E", "definition": "能量", "unit": "J",
                               "dimension": "ML^2T^-2"},
                              {"symbol": "c", "definition": "光速", "unit": "m/s",
                               "dimension": "LT^-1"}]}],
            "symbol_table": [{"symbol": "m", "definition": "质量", "unit": "kg",
                              "dimension": "M"}]}
    r = validate(good)
    assert r["ok"], r
    assert r["dimension_checklist"][0]["symbols"] == ["E", "c", "m"]
    bad = {"formulas": [
        {"id": "Eq. (2)", "latex": "\\frac{a}{b + \\left( c ]", "locator": "p.5",
         "defined_symbols": [{"symbol": "a", "definition": "甲", "unit": "m",
                              "dimension": "L"}]},
        {"id": "Eq. (3)", "latex": "x = y^", "locator": "p.6",
         "defined_symbols": [{"symbol": "a", "definition": "甲", "unit": "s",
                              "dimension": "T"}]}]}
    codes = {i["code"] for i in validate(bad)["issues"]}
    for expected in ("bracket_mismatch", "left_right_mismatch", "empty_script",
                     "undefined_symbols", "symbol_unit_conflict",
                     "symbol_dimension_conflict"):
        assert expected in codes, (expected, codes)
    assert extract_symbols("\\alpha + \\beta x") == ["\\alpha", "\\beta", "x"]
    # 数值复算：算对 pass、算错 fail、缺值 cannot_compute（不填 0）
    num = {"formulas": [{"id": "Eq. (9)", "latex": "E = m c^2", "locator": "p.9",
                         "defined_symbols": [],
                         "numeric_checks": [
                             {"expression": "m*c**2", "values": {"m": 2, "c": 3},
                              "expected": 18},
                             {"expression": "m*c**2", "values": {"m": 2, "c": 3},
                              "expected": 12},
                             {"expression": "exp(-Ea/(R*T))",
                              "values": {"Ea": 1}, "expected": 0.5}]}]}
    nr = validate(num)
    assert [r["status"] for r in nr["numeric_results"]] == \
        ["pass", "fail", "cannot_compute"], nr["numeric_results"]
    assert "numeric_mismatch" in {i["code"] for i in nr["issues"]}
    # MathML 抽取：保留来源 ID 与结构计数
    import tempfile, os
    xml = ('<article><disp-formula id="eq1"><math>'
           '<msup><mi>c</mi><mn>2</mn></msup>'
           '<mfrac><mi>a</mi><mi>b</mi></mfrac></math></disp-formula></article>')
    with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False) as tf:
        tf.write(xml); tmp = tf.name
    try:
        skel = extract_mathml(tmp)
        assert skel["formulas"][0]["source_id"] == "eq1", skel
        assert skel["formulas"][0]["structure_counts"] == {"msup": 1, "mfrac": 1}
    finally:
        os.unlink(tmp)
    print("self-test OK: check_formula")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", nargs="?", help="公式与符号表 JSON 路径")
    p.add_argument("--out", help="报告 JSON 输出路径（缺省打印到 stdout）")
    p.add_argument("--strict", action="store_true", help="有 error 时退出码为 1")
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--mathml", help="publisher/source-formulas XML 路径，抽公式节点骨架")
    a = p.parse_args(argv)
    if a.self_test:
        self_test(); return 0
    if a.mathml:
        text = json.dumps(extract_mathml(a.mathml), ensure_ascii=False, indent=2)
        if a.out:
            with open(a.out, "w", encoding="utf-8") as f:
                f.write(text + "\n")
        else:
            print(text)
        return 0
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
