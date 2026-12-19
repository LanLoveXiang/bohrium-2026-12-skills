#!/usr/bin/env python3
"""Validate all 57 Bohrium skill packages. Stdlib only.
Usage: python3 validate.py [--run-scripts] [--only NN,NN]
Exit 0 iff no errors."""
import json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEXT_EXT = {".md",".txt",".json",".yaml",".yml",".toml",".csv",".tex",".py",".sh",".js",".html",".css",".svg",".bib",".tsv",".xml"}
SECRET = re.compile(r"(?i)(api[_-]?key|password|passwd|secret|token)\s*[:=]\s*['\"][^'\"]{6,}['\"]|sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{16,}")
PLACEHOLDER = re.compile(r"\b(TODO|TBD|FIXME|Lorem ipsum)\b|占位符|待填写|XXX+")

def check_pkg(d: Path, run_scripts: bool):
    errs, warns = [], []
    files = [p for p in d.rglob("*") if p.is_file()]
    if len(files) > 50: errs.append(f"{d.name}: {len(files)} files > 50")
    total = 0
    for p in files:
        if p.is_symlink(): errs.append(f"{d.name}: symlink {p}")
        if p.suffix.lower() not in TEXT_EXT: errs.append(f"{d.name}: non-text file {p.relative_to(d)}")
        size = p.stat().st_size; total += size
        if size > 500_000: errs.append(f"{d.name}: {p.name} {size}B > 500KB")
        try: text = p.read_text(encoding="utf-8")
        except Exception as e: errs.append(f"{d.name}: {p.name} not utf-8: {e}"); continue
        if SECRET.search(text): errs.append(f"{d.name}: possible secret in {p.relative_to(d)}")
        if PLACEHOLDER.search(text): errs.append(f"{d.name}: placeholder in {p.relative_to(d)}")
    if total > 2_000_000: errs.append(f"{d.name}: total {total}B > 2MB")
    for req in ["SKILL.md", "SUBMISSION.md", "references/rules.md", "examples/example.md"]:
        if not (d / req).exists(): errs.append(f"{d.name}: missing {req}")
    skill = d / "SKILL.md"
    if skill.exists():
        t = skill.read_text(encoding="utf-8")
        m = re.match(r"^---\n(.*?)\n---\n", t, re.S)
        if not m: errs.append(f"{d.name}: SKILL.md missing YAML frontmatter")
        else:
            fm = m.group(1)
            if not re.search(r"^name:\s*[a-z0-9][a-z0-9-]*\s*$", fm, re.M): errs.append(f"{d.name}: frontmatter name invalid")
            dm = re.search(r"^description:\s*(.+)$", fm, re.M)
            if not dm or len(dm.group(1).strip()) < 20: errs.append(f"{d.name}: frontmatter description missing/too short")
        for kw in ["触发", "输入盘点", "执行步骤", "质量门", "不确定性", "输出", "禁止"]:
            if kw not in t: errs.append(f"{d.name}: SKILL.md missing section keyword {kw}")
        if len(t) < 1500: warns.append(f"{d.name}: SKILL.md short ({len(t)} chars)")
    sub = d / "SUBMISSION.md"
    if sub.exists():
        t = sub.read_text(encoding="utf-8")
        for kw in ["好任务", "好作品", "好效果"]:
            if kw not in t: errs.append(f"{d.name}: SUBMISSION.md missing {kw}")
    rules = d / "references/rules.md"
    if rules.exists() and len(rules.read_text(encoding="utf-8")) < 800:
        warns.append(f"{d.name}: rules.md short")
    ex = d / "examples/example.md"
    if ex.exists() and "自造示例" not in ex.read_text(encoding="utf-8"):
        errs.append(f"{d.name}: example.md must label 自造示例")
    scripts = sorted((d / "scripts").glob("*.py")) if (d / "scripts").exists() else []
    if not scripts: errs.append(f"{d.name}: no scripts/*.py")
    for s in scripts:
        if "--self-test" not in s.read_text(encoding="utf-8"):
            errs.append(f"{d.name}: {s.name} lacks --self-test")
        elif run_scripts:
            r = subprocess.run([sys.executable, str(s), "--self-test"], capture_output=True, text=True, timeout=60)
            if r.returncode != 0: errs.append(f"{d.name}: {s.name} --self-test failed: {r.stderr.strip()[-300:]}")
    return errs, warns

def main():
    run = "--run-scripts" in sys.argv
    only = None
    for a in sys.argv:
        if a.startswith("--only="): only = set(a.split("=",1)[1].split(","))
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    entries = manifest["challenges"]
    errs, warns = [], []
    if len(entries) != 57: errs.append(f"manifest has {len(entries)} entries, expected 57")
    for e in entries:
        if only and str(e["n"]).zfill(2) not in only: continue
        d = ROOT / e["dir"]
        if not d.is_dir(): errs.append(f"{e['dir']}: directory missing"); continue
        a, b = check_pkg(d, run); errs += a; warns += b
    print(f"packages checked: {len(entries) if not only else len(only)}  errors: {len(errs)}  warnings: {len(warns)}")
    for w in warns: print("WARN", w)
    for e in errs: print("ERROR", e)
    print("VALIDATION", "PASSED" if not errs else "FAILED")
    return 0 if not errs else 1

if __name__ == "__main__":
    sys.exit(main())
