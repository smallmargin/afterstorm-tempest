#!/usr/bin/env python3
"""Puts the web version of the sample manager together: build_web.py OUTDIR --pyodide DIR

DIR: the folder `package` of Pyodide from the npm registry (Python for browsers, licence MPL-2.0). OUTDIR can go onto any web host as it is.
Only files from the list below go in. None of them holds anything of Dave Smith Instruments.
Pyodide's five files must be the ones of the version below, byte for byte: the licence texts that go with them (RUNTIME-LICENCES.txt) are those of that version.
"""
import argparse, hashlib, json, os, shutil, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
PAGE = "index.html", "shell.js", "worker.js", "store.js", "sw.js", "about.html"
APP = ["tools/sample_manager/" + n for n in ("manager.py", "first.py", "recorder.py", "page.html", "first.html", "web/web.py")] + ["tools/patcher/patcher.py", "tools/patcher/changes.json"] + \
      ["tools/%s.py" % n for n in ("tempest_audio", "tempest_bank", "tempest_make_userbank", "tempest_sam_dump", "tempest_sam_flash", "tempest_sample_dump", "tempest_sounds")]
PYODIDE = {"pyodide.mjs": "1bb8cc14f9405aaa7cd4e00c12edd0a8539de9cc026618d6ee5a9663f367dc70", "pyodide.asm.mjs": "22514b8be6980e28a02c8b1d6387ce8dfe666fc4edf8d547cff5dce29ff4d972",      # Pyodide 314.0.8: SHA-256 of the files in the package of the npm registry
           "pyodide.asm.wasm": "e14d49ceca9b4a0e274ea918f3a898de2d3880b6e5573a6cfe1a2267ecc70329", "python_stdlib.zip": "2bd3394a145bfbbe5bbc9d9d6ab9136abbb986c6fef6c142b3a2962227aa5c28",
           "pyodide-lock.json": "5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010"}
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("out"); ap.add_argument("--pyodide", required=True); a = ap.parse_args()
    if os.path.exists(a.out): sys.exit("%s exists already; choose a new folder" % a.out)
    other = [n for n, h in PYODIDE.items() if not os.path.isfile(os.path.join(a.pyodide, n)) or hashlib.sha256(open(os.path.join(a.pyodide, n), "rb").read()).hexdigest() != h]
    if other: sys.exit("not the files of Pyodide 314.0.8: %s. This page and its licence texts are made for that version." % ", ".join(other))
    licence = next((p for p in (os.path.join(ROOT, "LICENSE"), os.path.join(ROOT, "tools", "public", "LICENSE")) if os.path.isfile(p)), None)
    if not licence: sys.exit("the file LICENSE of this repository is missing; the page must carry it")
    extra = next((p for p in (os.path.join(ROOT, "ADDITIONAL-PERMISSION.md"), os.path.join(ROOT, "tools", "public", "ADDITIONAL-PERMISSION.md")) if os.path.isfile(p)), None)
    if not extra: sys.exit("the file ADDITIONAL-PERMISSION.md of this repository is missing; the page passes on the sample chip's program and must carry it")
    os.makedirs(os.path.join(a.out, "pyodide")); [shutil.copy(os.path.join(HERE, n), a.out) for n in PAGE]; [shutil.copy(os.path.join(a.pyodide, n), os.path.join(a.out, "pyodide")) for n in PYODIDE]
    shutil.copy(os.path.join(HERE, "..", "CREDITS.md"), os.path.join(a.out, "credits.txt")); shutil.copy(licence, os.path.join(a.out, "LICENSE.txt")); shutil.copy(extra, os.path.join(a.out, "additional-permission.txt")); shutil.copy(os.path.join(HERE, "RUNTIME-LICENCES.txt"), os.path.join(a.out, "runtime-licences.txt"))      # every licence text goes with the page
    about = os.path.join(a.out, "about.html"); text = open(about, encoding="utf-8").read(); version = json.load(open(os.path.join(ROOT, "tools/patcher/changes.json"), encoding="utf-8"))["version"]
    if text.count("@VERSION@") != 2: sys.exit("about.html has no place for the version")
    open(about, "w", encoding="utf-8", newline="\n").write(text.replace("@VERSION@", version))      # the link leads to the source of exactly this version
    for n in APP: t = os.path.join(a.out, "app", n); os.makedirs(os.path.dirname(t), exist_ok=True); shutil.copyfile(os.path.join(ROOT, n), t)      # file by file, not packed: anyone can read what the page runs
    open(os.path.join(a.out, "app", "files.json"), "w").write(json.dumps(sorted(APP), indent=1) + "\n")
    files = sorted(os.path.relpath(os.path.join(d, f), a.out).replace(os.sep, "/") for d, _, ns in os.walk(a.out) for f in ns if f != "sw.js"); h = hashlib.sha256(); [h.update(n.encode() + b"\0" + open(os.path.join(a.out, n), "rb").read()) for n in files]
    sw = open(os.path.join(a.out, "sw.js")).read(); line = 'VERSION = "tempest-dev", FILES = []'
    if sw.count(line) != 1: raise SystemExit("sw.js has no line for the version and the list of files")
    open(os.path.join(a.out, "sw.js"), "w").write(sw.replace(line, "VERSION = %s, FILES = %s" % (json.dumps("tempest-" + h.hexdigest()[:12]), json.dumps(["./", *files]))))
    print("%d files, %.1f MB" % (sum(len(f) for _, _, f in os.walk(a.out)), sum(os.path.getsize(os.path.join(d, n)) for d, _, f in os.walk(a.out) for n in f) / 1e6))
if __name__ == "__main__": main()
