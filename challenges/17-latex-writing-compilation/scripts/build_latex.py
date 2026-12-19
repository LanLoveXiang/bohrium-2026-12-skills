#!/usr/bin/env python3
"""LaTeX 真实编译与验证：探测引擎 -> 多遍编译（处理交叉引用/参考文献）-> 解析 log -> 验证 PDF。

标准库 only。引擎探测顺序按内容调整：含 ctex/中文优先 xelatex，其余 pdflatex 优先；
候选 xelatex/pdflatex/lualatex/tectonic。无引擎时如实报告 engine_unavailable，绝不伪造 PDF。
用法:
  python3 build_latex.py --tex /app/work/main.tex --outdir /app/output [--engine xelatex] [--passes 3]
  python3 build_latex.py --self-test
输出: stdout 与 <outdir>/build_report.json（引擎/版本/命令/轮次/log 错误定位/警告/PDF 页数）；
成功时把 PDF 与 .log 复制到 outdir。退出码: 0=编译成功且 PDF 验证通过; 3=无引擎; 4=编译失败或 PDF 无效。
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, tempfile

ENGINES = ["xelatex", "pdflatex", "lualatex", "tectonic"]

def detect_engines():
    return {e: shutil.which(e) for e in ENGINES}

def choose_engine(tex_text, available, preferred=None):
    if preferred:
        return preferred if available.get(preferred) else None
    has_cjk = bool(re.search(r"[一-鿿]", tex_text)) or "ctex" in tex_text or "xeCJK" in tex_text
    order = (["xelatex", "lualatex", "pdflatex", "tectonic"] if has_cjk
             else ["pdflatex", "xelatex", "lualatex", "tectonic"])
    for e in order:
        if available.get(e):
            return e
    return None

def parse_log(log_text):
    """从 .log 提取错误（! 开头 + l.<行号> 上下文）、未定义引用/引文、缺失文件/宏包/字体、overfull 数。"""
    errors, undefined_refs, undefined_cites, missing = [], [], [], []
    lines = log_text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("! "):
            ctx = ""
            for j in range(i + 1, min(i + 6, len(lines))):
                m = re.match(r"l\.(\d+)\s*(.*)", lines[j])
                if m:
                    ctx = f"line {m.group(1)}: {m.group(2).strip()[:120]}"
                    break
            errors.append({"message": line[2:].strip()[:200], "context": ctx})
        m = re.search(r"Reference `([^']+)' .*undefined", line)
        if m: undefined_refs.append(m.group(1))
        m = re.search(r"Citation `([^']+)' .*undefined", line)
        if m: undefined_cites.append(m.group(1))
        m = re.search(r"(?:File|Package) `?([^'\s]+)'? not found", line)
        if m: missing.append(m.group(1))
        m = re.search(r"Font .*?not loadable|fontspec Error.*", line)
        if m: missing.append(line.strip()[:160])
    return {"errors": errors, "first_error": errors[0] if errors else None,
            "undefined_refs": sorted(set(undefined_refs)),
            "undefined_cites": sorted(set(undefined_cites)),
            "missing_files_or_packages": sorted(set(missing)),
            "overfull_hbox_count": log_text.count("Overfull \\hbox"),
            "rerun_requested": "Rerun to get" in log_text or "Label(s) may have changed" in log_text}

def pdf_page_count(path):
    """优先 pdfinfo；否则数 /Type /Page（排除 /Pages）。返回 (pages, method)。"""
    pdfinfo = shutil.which("pdfinfo")
    if pdfinfo:
        try:
            r = subprocess.run([pdfinfo, path], capture_output=True, text=True, timeout=60)
            m = re.search(r"^Pages:\s*(\d+)", r.stdout, re.M)
            if m:
                return int(m.group(1)), "pdfinfo"
        except Exception:
            pass
    data = open(path, "rb").read()
    n = len(re.findall(rb"/Type\s*/Page(?![s\w])", data))
    return (n if n else None), "regex-/Type/Page"

def verify_pdf(path):
    if not path or not os.path.exists(path) or os.path.getsize(path) == 0:
        return {"exists": False, "valid": False, "pages": None}
    head = open(path, "rb").read(5)
    pages, method = pdf_page_count(path)
    return {"exists": True, "valid": head == b"%PDF-" and bool(pages),
            "header_ok": head == b"%PDF-", "pages": pages, "page_count_method": method,
            "bytes": os.path.getsize(path)}

def _run(cmd, cwd, timeout=600):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    return {"cmd": cmd, "returncode": r.returncode,
            "stdout_tail": (r.stdout or "")[-1500:], "stderr_tail": (r.stderr or "")[-500:]}

def build(tex_path, outdir, preferred_engine=None, max_passes=3):
    os.makedirs(outdir, exist_ok=True)
    tex_path = os.path.abspath(tex_path)
    workdir = os.path.dirname(tex_path)
    stem = os.path.splitext(os.path.basename(tex_path))[0]
    tex_text = open(tex_path, encoding="utf-8", errors="replace").read()
    available = detect_engines()
    engine = choose_engine(tex_text, available, preferred_engine)
    report = {"tex": os.path.basename(tex_path), "engines_available": {k: bool(v) for k, v in available.items()},
              "engine": engine, "passes": [], "bib_tool": None, "status": None}
    if not engine:
        report["status"] = "engine_unavailable"
        report["note"] = ("环境无 xelatex/pdflatex/lualatex/tectonic，未编译、未生成 PDF；"
                          "交付 .tex 源 + 静态检查报告并如实记录，不得声称编译通过。")
        _write_report(report, outdir)
        return report, 3
    ver = _run([engine, "--version"], workdir, timeout=60)
    report["engine_version"] = (ver["stdout_tail"].splitlines() or [""])[0][:160]
    has_bib = bool(re.search(r"\\bibliography\{|\\addbibresource", tex_text))
    biblatex = "biblatex" in tex_text
    for p in range(1, max_passes + 1):
        if engine == "tectonic":
            cmd = [engine, os.path.basename(tex_path)]
        else:
            cmd = [engine, "-interaction=nonstopmode", "-halt-on-error",
                   "-file-line-error", os.path.basename(tex_path)]
        res = _run(cmd, workdir)
        log_path = os.path.join(workdir, stem + ".log")
        log_text = open(log_path, encoding="utf-8", errors="replace").read() if os.path.exists(log_path) else res["stdout_tail"]
        parsed = parse_log(log_text)
        report["passes"].append({"pass": p, "cmd": " ".join(cmd), "returncode": res["returncode"],
                                 "errors": parsed["errors"][:5], "rerun_requested": parsed["rerun_requested"]})
        report["log_parse"] = parsed
        if res["returncode"] != 0 or parsed["errors"]:
            break
        # 参考文献：首遍后跑 bibtex/biber，再继续两遍收敛
        if p == 1 and has_bib and engine != "tectonic":
            tool = "biber" if biblatex else "bibtex"
            if shutil.which(tool):
                report["bib_tool"] = tool
                report["bib_run"] = _run([tool, stem], workdir)
                report["bib_run"].pop("stdout_tail", None)
            else:
                report["bib_tool"] = f"{tool} unavailable"
        if not parsed["rerun_requested"] and p >= 2:
            break
        if p == 1 and not has_bib and not parsed["rerun_requested"]:
            # 无引用收敛需求也至少跑第二遍确认稳定（交叉引用）
            continue
    pdf_src = os.path.join(workdir, stem + ".pdf")
    report["pdf"] = verify_pdf(pdf_src)
    ok = report["pdf"]["valid"] and not report.get("log_parse", {}).get("errors")
    report["status"] = "compiled" if ok else "compile_failed"
    if os.path.exists(pdf_src) and os.path.getsize(pdf_src) > 0:
        shutil.copy2(pdf_src, os.path.join(outdir, stem + ".pdf"))
        report["pdf_copied_to"] = stem + ".pdf"
    log_src = os.path.join(workdir, stem + ".log")
    if os.path.exists(log_src):
        shutil.copy2(log_src, os.path.join(outdir, stem + ".log"))
        report["log_copied_to"] = stem + ".log"
    report["artifacts"] = [a for a in [report.get("pdf_copied_to"), report.get("log_copied_to"),
                                       "build_report.json"] if a]
    _write_report(report, outdir)
    return report, 0 if ok else 4

def _write_report(report, outdir):
    open(os.path.join(outdir, "build_report.json"), "w", encoding="utf-8").write(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n")

def self_test():
    # 1) log 解析（合成日志）
    fake_log = ("! Undefined control sequence.\nl.12 \\badcmd{x}\n"
                "LaTeX Warning: Reference `fig:missing' on page 1 undefined on input line 20.\n"
                "LaTeX Warning: Citation `ghost2021' on page 1 undefined on input line 21.\n"
                "! LaTeX Error: File `ctex.sty' not found.\nOverfull \\hbox (12pt too wide)\n"
                "LaTeX Warning: Label(s) may have changed. Rerun to get cross-references right.\n")
    p = parse_log(fake_log)
    assert p["first_error"]["context"].startswith("line 12"), p
    assert p["undefined_refs"] == ["fig:missing"] and p["undefined_cites"] == ["ghost2021"], p
    assert "ctex.sty" in p["missing_files_or_packages"] and p["overfull_hbox_count"] == 1 and p["rerun_requested"], p
    # 2) 引擎选择逻辑
    assert choose_engine("中文 \\usepackage{ctex}", {"xelatex": "/x", "pdflatex": "/p"}) == "xelatex"
    assert choose_engine("english", {"xelatex": "/x", "pdflatex": "/p"}) == "pdflatex"
    assert choose_engine("x", {}) is None
    # 3) PDF 验证（合成最小 PDF 字节，只测验证逻辑，不冒充编译产物）
    with tempfile.TemporaryDirectory() as td:
        fake_pdf = os.path.join(td, "fake.pdf")
        open(fake_pdf, "wb").write(b"%PDF-1.4\n1 0 obj<</Type /Page>>endobj\n2 0 obj<</Type /Pages>>endobj\n%%EOF")
        v = verify_pdf(fake_pdf)
        assert v["valid"] and v["pages"] == 1, v
        assert verify_pdf(os.path.join(td, "nope.pdf"))["valid"] is False
        # 4) 真实编译或如实降级
        tex = os.path.join(td, "main.tex")
        open(tex, "w", encoding="utf-8").write(
            "\\documentclass{article}\n\\begin{document}\nHello \\ref{sec:a}.\n"
            "\\section{A}\\label{sec:a}\nText.\n\\end{document}\n")
        out = os.path.join(td, "out")
        report, code = build(tex, out)
        if report["engine"]:
            assert code == 0 and report["status"] == "compiled" and report["pdf"]["pages"] >= 1, report
            assert os.path.exists(os.path.join(out, "main.pdf"))
            print(f"OK build_latex self-test; engine={report['engine']} compiled, "
                  f"pages={report['pdf']['pages']}, passes={len(report['passes'])}")
        else:
            assert code == 3 and report["status"] == "engine_unavailable", report
            assert not os.path.exists(os.path.join(out, "main.pdf")), "无引擎不得伪造 PDF"
            assert os.path.exists(os.path.join(out, "build_report.json"))
            print("OK build_latex self-test; no TeX engine on this machine -> "
                  "engine_unavailable recorded honestly, no PDF fabricated; log-parse/pdf-verify logic passed")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tex"); ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--engine", choices=ENGINES); ap.add_argument("--passes", type=int, default=3)
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return 0
    if not a.tex:
        ap.error("需要 --tex 或 --self-test")
    report, code = build(a.tex, a.outdir, a.engine, a.passes)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return code

if __name__ == "__main__":
    sys.exit(main())
