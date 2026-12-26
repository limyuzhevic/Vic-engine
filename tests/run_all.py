"""Run every offline test (no Blender, no network, no keys needed):   python tests/run_all.py
Each test file is its own script that prints ALL PASSED (or SKIPPED when something it needs is missing, such as the
assets: python setup_check.py --fetch-assets). Exit code 1 if any test fails."""
import glob
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
bad = []
for f in sorted(glob.glob(os.path.join(HERE, "test_*.py"))):
    t = time.time()
    r = subprocess.run([sys.executable, f], cwd=os.path.dirname(HERE), capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip().splitlines()
    ok = r.returncode == 0
    last = next((ln for ln in reversed(out) if "PASSED" in ln or "SKIPPED" in ln or ln.strip() == "OK"), "")
    print("%-34s %-6s %5.1fs  %s" % (os.path.basename(f), "ok" if ok else "FAILED", time.time() - t, last[:60]),
          flush=True)
    if not ok:
        bad.append(f)
        print("\n".join(out[-30:]))
print("\n%d test file(s) failed" % len(bad) if bad else "\nall test files passed")
sys.exit(1 if bad else 0)
