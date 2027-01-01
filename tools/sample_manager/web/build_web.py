#!/usr/bin/env python3
"""Puts the web version of the sample manager together: build_web.py OUTDIR --pyodide DIR

DIR: the folder `package` of Pyodide from the npm registry (Python for browsers, licence MPL-2.0). OUTDIR can go onto any web host as it is.
Only files from the list below go in. None of them holds anything of Dave Smith Instruments.
"""
import argparse, hashlib, json, os, shutil, sys, sysconfig, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
PAGE = "index.html", "shell.js", "worker.js", "store.js", "sw.js"
APP = ["tools/sample_manager/" + n for n in ("manager.py", "first.py", "recorder.py", "page.html", "first.html", "web/web.py")] + ["tools/patcher/patcher.py", "tools/patcher/changes.json"] + \
      ["tools/%s.py" % n for n in ("tempest_audio", "tempest_bank", "tempest_make_userbank", "tempest_sam_dump", "tempest_sam_flash", "tempest_sample_dump", "tempest_sounds")]
PYODIDE = "pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("out"); ap.add_argument("--pyodide", required=True); a = ap.parse_args()
    if os.path.exists(a.out): sys.exit("%s exists already; choose a new folder" % a.out)
    os.makedirs(os.path.join(a.out, "pyodide")); [shutil.copy(os.path.join(HERE, n), a.out) for n in PAGE]; [shutil.copy(os.path.join(a.pyodide, n), os.path.join(a.out, "pyodide")) for n in PYODIDE]
    shutil.copy(os.path.join(HERE, "..", "CREDITS.md"), os.path.join(a.out, "credits.txt")); shutil.copy(os.path.join(sysconfig.get_paths()["stdlib"], "LICENSE.txt"), os.path.join(a.out, "pyodide", "PYTHON-LICENSE.txt"))
    with zipfile.ZipFile(os.path.join(a.out, "app.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for n in APP: i = zipfile.ZipInfo(n, (2026, 1, 1, 0, 0, 0)); i.compress_type = zipfile.ZIP_DEFLATED; z.writestr(i, open(os.path.join(ROOT, n), "rb").read())
    files = sorted(os.path.relpath(os.path.join(d, f), a.out).replace(os.sep, "/") for d, _, ns in os.walk(a.out) for f in ns if f != "sw.js"); h = hashlib.sha256(); [h.update(n.encode() + b"\0" + open(os.path.join(a.out, n), "rb").read()) for n in files]
    sw = open(os.path.join(a.out, "sw.js")).read(); line = 'VERSION = "tempest-dev", FILES = []'
    if sw.count(line) != 1: raise SystemExit("sw.js has no line for the version and the list of files")
    open(os.path.join(a.out, "sw.js"), "w").write(sw.replace(line, "VERSION = %s, FILES = %s" % (json.dumps("tempest-" + h.hexdigest()[:12]), json.dumps(["./", *files]))))
    print("%d files, %.1f MB" % (sum(len(f) for _, _, f in os.walk(a.out)), sum(os.path.getsize(os.path.join(d, n)) for d, _, f in os.walk(a.out) for n in f) / 1e6))
if __name__ == "__main__": main()
