#!/usr/bin/env python3
"""LaTeX 静态检查：环境配平、label/ref、cite 与 bib 条目、特殊字符、括号配平。标准库 only，不调用编译器。
用法: python3 latex_static_check.py --tex main.tex [--bib refs.bib]
      python3 latex_static_check.py --input input.json   # {"tex":"...","bib":"..."}
      python3 latex_static_check.py --self-test
输出JSON: errors/warnings 分级，每条含行号与原文摘录。"""
import argparse, json, re, sys


def strip_comments(tex):
    out = []
    for line in tex.splitlines():
        out.append(re.sub(r"(?<!\\)%.*$", "", line))
    return "\n".join(out)


def line_of(tex, pos):
    return tex.count("\n", 0, pos) + 1


def check(tex_raw, bib_raw=""):
    tex = strip_comments(tex_raw)
    errors, warnings = [], []

    # 环境配平（栈）
    stack = []
    for m in re.finditer(r"\\(begin|end)\{([^}]+)\}", tex):
        kind, env = m.group(1), m.group(2)
        ln = line_of(tex, m.start())
        if kind == "begin":
            stack.append((env, ln))
        else:
            if not stack:
                errors.append({"type": "env_end_without_begin", "env": env, "line": ln})
            elif stack[-1][0] != env:
                errors.append({"type": "env_mismatch", "expected_end": stack[-1][0],
                               "found_end": env, "begin_line": stack[-1][1], "line": ln})
                # 尝试恢复：若栈中存在该 env，弹到它为止
                names = [e for e, _ in stack]
                if env in names:
                    while stack and stack[-1][0] != env:
                        stack.pop()
                    stack.pop()
            else:
                stack.pop()
    for env, ln in stack:
        errors.append({"type": "env_unclosed", "env": env, "line": ln})

    # 花括号配平（忽略转义 \{ \}）
    depth, min_depth_line = 0, None
    for i, ch in enumerate(tex):
        if ch in "{}" and (i == 0 or tex[i - 1] != "\\"):
            depth += 1 if ch == "{" else -1
            if depth < 0 and min_depth_line is None:
                min_depth_line = line_of(tex, i)
    if depth != 0 or min_depth_line:
        errors.append({"type": "brace_imbalance", "net_depth": depth,
                       "first_negative_line": min_depth_line})

    # label / ref
    labels = {}
    for m in re.finditer(r"\\label\{([^}]+)\}", tex):
        name = m.group(1)
        if name in labels:
            errors.append({"type": "duplicate_label", "label": name,
                           "lines": [labels[name], line_of(tex, m.start())]})
        labels.setdefault(name, line_of(tex, m.start()))
    refs = {}
    for m in re.finditer(r"\\(?:ref|eqref|autoref|cref|Cref|pageref)\{([^}]+)\}", tex):
        for name in m.group(1).split(","):
            refs.setdefault(name.strip(), []).append(line_of(tex, m.start()))
    for name, lines in refs.items():
        if name not in labels:
            errors.append({"type": "undefined_ref", "label": name, "lines": lines})
    for name, ln in labels.items():
        if name not in refs:
            warnings.append({"type": "unreferenced_label", "label": name, "line": ln})

    # cite / bib
    cites = {}
    for m in re.finditer(r"\\cite\w*(?:\[[^\]]*\]){0,2}\{([^}]+)\}", tex):
        for key in m.group(1).split(","):
            cites.setdefault(key.strip(), []).append(line_of(tex, m.start()))
    bib_keys = {}
    if bib_raw:
        for m in re.finditer(r"@\w+\s*\{\s*([^,\s]+)\s*,", bib_raw):
            key = m.group(1)
            if key in bib_keys:
                errors.append({"type": "duplicate_bib_key", "key": key})
            bib_keys.setdefault(key, line_of(bib_raw, m.start()))
        for key, lines in cites.items():
            if key not in bib_keys:
                errors.append({"type": "missing_bib_entry", "key": key, "cite_lines": lines})
        for key, ln in bib_keys.items():
            if key not in cites:
                warnings.append({"type": "uncited_bib_entry", "key": key, "bib_line": ln})
    elif cites:
        warnings.append({"type": "no_bib_provided", "cite_keys": sorted(cites),
                         "note": "未提供 .bib，无法核验引用条目是否存在"})

    # 特殊字符：正文中未转义的 & # _（排除表格环境内 & 与数学模式内 _ 的粗略启发）
    in_math = False
    for ln, line in enumerate(tex.splitlines(), 1):
        # 去掉命令名与 \_ \& \# \$ \% 转义后再查
        probe = re.sub(r"\\[a-zA-Z]+", "", line)
        probe = re.sub(r"\\[_&#$%{}]", "", probe)
        probe = re.sub(r"\$[^$]*\$", "", probe)  # 行内数学
        if re.search(r"(?<!\\)&", probe) and "\\begin{tabular}" not in tex:
            warnings.append({"type": "unescaped_ampersand", "line": ln, "text": line.strip()[:80]})
        if re.search(r"(?<!\\)#", probe):
            warnings.append({"type": "unescaped_hash", "line": ln, "text": line.strip()[:80]})
        if re.search(r"(?<!\\)_", probe):
            warnings.append({"type": "unescaped_underscore", "line": ln, "text": line.strip()[:80],
                             "note": "URL/文件名中可用 \\url{} 或 \\_；宏定义参数 #1 等情形需人工排除"})
        if "$$" in line:
            warnings.append({"type": "double_dollar_display_math", "line": ln,
                             "note": "LaTeX 中建议用 \\[ \\] 或 equation 环境"})
    if "\\documentclass" not in tex:
        warnings.append({"type": "no_documentclass", "note": "可能是被 \\input 的子文件，确认主文件"})
    for pkg in re.findall(r"\\usepackage(?:\[[^\]]*\])?\{([^}]+)\}", tex):
        if pkg.strip() in ("times", "epsfig", "subfigure"):
            warnings.append({"type": "deprecated_package", "package": pkg.strip()})

    return {"errors": errors, "warnings": warnings,
            "stats": {"labels": len(labels), "refs": len(refs), "cite_keys": len(cites),
                      "bib_keys": len(bib_keys), "lines": tex.count("\n") + 1},
            "note": "静态检查不能替代编译；宏展开生成的 label/cite 不会被识别，需结合 .log 复核。"}


def self_test():
    tex = (r"\documentclass{article}" "\n"
           r"\begin{document}" "\n"
           r"见图~\ref{fig:a} 与 \ref{fig:missing}，引用 \cite{smith2020,ghost2021}。" "\n"
           r"\begin{figure}\label{fig:a}\label{fig:a}\end{figure}" "\n"
           r"覆盖率 50\%_x 与 A&B" "\n"
           r"\begin{itemize}\item x" "\n"
           r"\end{document}" "\n")
    bib = "@article{smith2020, title={T}, author={S}, year={2020}}\n@book{unused2019, title={U}}\n"
    r = check(tex, bib)
    types = {e["type"] for e in r["errors"]}
    assert "undefined_ref" in types and "duplicate_label" in types, r
    assert "missing_bib_entry" in types and ("env_unclosed" in types or "env_mismatch" in types), r
    wtypes = {w["type"] for w in r["warnings"]}
    assert "uncited_bib_entry" in wtypes and "unescaped_underscore" in wtypes, r
    ok = check(r"\documentclass{article}\begin{document}hi\end{document}")
    assert ok["errors"] == [], ok
    print("OK latex_static_check self-test passed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tex"); ap.add_argument("--bib"); ap.add_argument("--input")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return
    if a.input:
        with open(a.input, encoding="utf-8") as f:
            d = json.load(f)
        tex, bib = d.get("tex", ""), d.get("bib", "")
    elif a.tex:
        with open(a.tex, encoding="utf-8") as f:
            tex = f.read()
        bib = ""
        if a.bib:
            with open(a.bib, encoding="utf-8") as f:
                bib = f.read()
    else:
        ap.error("需要 --tex 或 --input 或 --self-test")
    print(json.dumps(check(tex, bib), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
