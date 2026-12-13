#!/usr/bin/env python3
"""Pre-submit verification: files, tests, sample run, secret scan. Stdlib only."""
import re, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REQUIRED = ["slogscope.py", "README.md", "LICENSE", ".gitignore",
            "samples/sensor-fault.log", "samples/boot-healthy.log",
            "target/qnx_producer.c", "tests/test_slogscope.py"]
SECRET = re.compile(r"(ghp_[A-Za-z0-9]{20,}|github_pat_\w+|AKIA[0-9A-Z]{16}"
                    r"|BEGIN [A-Z ]*PRIVATE KEY|sk-[A-Za-z0-9]{20,})")

def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    return ok

def main():
    ok = True
    for f in REQUIRED:
        ok &= check(f"exists {f}", (ROOT / f).is_file())
    ok &= check("LICENSE is MIT", "MIT License" in (ROOT / "LICENSE").read_text())
    ok &= check("README has Mermaid", "```mermaid" in (ROOT / "README.md").read_text())
    leaks = [str(p.relative_to(ROOT)) for p in ROOT.rglob("*")
             if p.is_file() and "__pycache__" not in p.parts
             and p.suffix in {".py", ".md", ".c", ".log", ".txt", ""}
             and SECRET.search(p.read_text(errors="ignore"))]
    ok &= check("no hardcoded secrets", not leaks, str(leaks))
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                       cwd=ROOT, capture_output=True, text=True)
    ok &= check("18 tests green", r.returncode == 0 and "Ran 18 tests" in r.stderr)
    with tempfile.TemporaryDirectory() as td:
        r = subprocess.run([sys.executable, "slogscope.py", "analyze",
                            "samples/sensor-fault.log", "--baseline",
                            "samples/boot-healthy.log", "--out", td],
                           cwd=ROOT, capture_output=True, text=True)
        arts = ["report.html", "report.json", "summary.md", "annotated.log", "timeline.csv"]
        ok &= check("sample run writes 5 artifacts",
                    r.returncode == 0 and all((Path(td) / a).is_file() for a in arts))
        r = subprocess.run([sys.executable, "slogscope.py", "analyze",
                            "samples/sensor-fault.log", "--baseline",
                            "samples/boot-healthy.log", "--fail-on", "new-errors",
                            "--out", td], cwd=ROOT, capture_output=True, text=True)
        ok &= check("CI gate exits 2 on new errors", r.returncode == 2)
    print("VERIFY:", "ALL PASS" if ok else "FAILURES ABOVE")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
