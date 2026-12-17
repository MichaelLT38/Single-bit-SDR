#!/usr/bin/env python3
"""Run Questa (QuestaSim Lattice OEM, bundled with Radiant): lint the RTL or run testbenches.

Usage (the Makefile passes the tool folders):
    python scripts/run_sim.py --questa <dir> --lint
    python scripts/run_sim.py --questa <dir> [--radiant <dir>] --units
    python scripts/run_sim.py --questa <dir> [--radiant <dir>] tb_nco tb_radio ...

Each testbench prints "RESULT: PASS" or "RESULT: FAIL" as its last line. A testbench fails
if it prints RESULT: FAIL, if Questa reports an error or fatal, or if no RESULT line appears.
Logs go to sim/out/<tb>.log.
"""
import argparse
import glob
import os
import re
import subprocess
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

# Unit testbenches run by "make sim", in order (section 10 of the build prompt).
UNIT_TBS = ["tb_reset_gen", "tb_uart", "tb_cic_decim"]

# Testbenches that reach Lattice primitives and need the iCE40UP simulation library.
NEEDS_ICE40UP = set()  # testbenches that instantiate top.sv would go here


def rtl_files():
    files = []
    with open(os.path.join(ROOT, "rtl", "files.f")) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                files.append(line)
    return files


def questa_env(radiant):
    """Questa 2025 looks for its license in SALT_LICENSE_SERVER, not LM_LICENSE_FILE.
    Point it at the Radiant license (which carries the Questa OEM feature) unless it is set."""
    env = dict(os.environ)
    if not env.get("SALT_LICENSE_SERVER"):
        lic = os.path.join(radiant, "license", "license.dat")
        if not os.path.exists(lic):
            lic = env.get("LM_LICENSE_FILE", "").split(";")[0]
        env["SALT_LICENSE_SERVER"] = lic
    return env


ENV = dict(os.environ)


def run(cmd, log=None):
    proc = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, errors="replace", env=ENV)
    if log:
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, "w") as f:
            f.write(proc.stdout)
    return proc.returncode, proc.stdout


def tool(questa, name):
    return os.path.join(questa, name + ".exe")


def problems(text):
    """Questa error/warning lines (vlog and vsim print them as '** Error' / '** Warning')."""
    return [l for l in text.splitlines() if re.match(r"\*\* (Error|Fatal|Warning)", l)]


def lint(questa):
    work = "sim/lint_work"
    run([tool(questa, "vlib"), work])
    rc, out = run([tool(questa, "vlog"), "-sv", "-lint", "-work", work, "+incdir+."] +
                  rtl_files(), log=os.path.join(ROOT, "sim", "out", "lint.log"))
    issues = problems(out)
    for l in issues:
        print("   " + l)
    ok = rc == 0 and not issues
    print(f"== lint: {'PASS' if ok else 'FAIL'} ({len(rtl_files())} files, log sim/out/lint.log)")
    return ok


def build_ice40up(questa, radiant):
    """Compile the iCE40UP primitive models the design uses into sim/lib/iCE40UP (once)."""
    lib = "sim/lib/iCE40UP"
    if os.path.isdir(os.path.join(ROOT, lib)):
        return lib
    src = os.path.join(radiant, "cae_library", "simulation", "verilog", "iCE40UP")
    run([tool(questa, "vlib"), lib])
    # Compile every model; files that are only `include fragments fail harmlessly on their own.
    models = sorted(glob.glob(os.path.join(src, "*.v")))
    rc, out = run([tool(questa, "vlog"), "-work", lib, "+incdir+" + src, "-suppress", "2902"] +
                  models, log=os.path.join(ROOT, "sim", "out", "iCE40UP_lib.log"))
    if rc != 0:
        print("   warning: some iCE40UP models did not compile (see sim/out/iCE40UP_lib.log)")
    return lib


def run_tb(questa, radiant, tb):
    work = "sim/work"
    run([tool(questa, "vlib"), work])
    tb_file = os.path.join("sim", tb + ".sv")
    rc, out = run([tool(questa, "vlog"), "-sv", "-work", work, "+incdir+.", "+incdir+sim"] +
                  rtl_files() + [tb_file], log=os.path.join(ROOT, "sim", "out", tb + "_compile.log"))
    if rc != 0 or any(l.startswith("** Error") for l in out.splitlines()):
        print("\n".join("   " + l for l in problems(out)))
        print(f"== {tb}: FAIL (compile, see sim/out/{tb}_compile.log)")
        return False
    libs = []
    if tb in NEEDS_ICE40UP:
        libs = ["-L", build_ice40up(questa, radiant)]
    log = os.path.join(ROOT, "sim", "out", tb + ".log")
    rc, out = run([tool(questa, "vsim"), "-c", "-lib", work] + libs +
                  [tb, "-do", "run -all; quit -f"], log=log)
    result = re.findall(r"RESULT: (PASS|FAIL)", out)
    errors = [l for l in out.splitlines() if re.match(r"# \*\* (Error|Fatal)", l)]
    for l in out.splitlines():
        if l.startswith("# ") and ("CHECK" in l or "RESULT" in l or "INFO" in l):
            print("   " + l[2:])
    for l in errors[:10]:
        print("   " + l)
    ok = result == ["PASS"] and not errors
    print(f"== {tb}: {'PASS' if ok else 'FAIL'} (log sim/out/{tb}.log)")
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--questa", required=True)
    ap.add_argument("--radiant", default="C:/lscc/radiant/2025.2.1")
    ap.add_argument("--lint", action="store_true")
    ap.add_argument("--units", action="store_true")
    ap.add_argument("tbs", nargs="*")
    a = ap.parse_args()
    global ENV
    ENV = questa_env(a.radiant)
    os.makedirs(os.path.join(ROOT, "sim", "out"), exist_ok=True)
    ok = True
    if a.lint:
        ok = lint(a.questa) and ok
    tbs = (UNIT_TBS if a.units else []) + a.tbs
    results = {tb: run_tb(a.questa, a.radiant, tb) for tb in tbs}
    if len(results) > 1:
        print("== summary: " + ", ".join(f"{k} {'PASS' if v else 'FAIL'}" for k, v in results.items()))
    ok = ok and all(results.values())
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
