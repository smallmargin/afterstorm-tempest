#!/usr/bin/env python3
"""Builds the changed firmware from the source in analysis/firmware/patch and compares it with what the patcher makes.

  python3 tools/build_firmware.py OFFICIAL_UPDATE.zip        (or a folder, or the two .syx files: Main OS 1.5.0.2 and SAM 1.1)
The two programs are unpacked to analysis/firmware/tempest_os_1.5.0.2, where the results are written too (.bin, kept out of git).
The sample chip's program is built only where its assembler is (tools/p24asm.py and its table of instructions, which are not public);
without it the main system is built and compared, and the chip's file comes from the patcher as always.
Owners don't need this: tools/patcher makes the files to send. This is for reading, checking and changing the source.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, os.path.join(HERE, "patcher")); import patcher as P
SRC, OUT = os.path.join(ROOT, "analysis/firmware/patch"), os.path.join(ROOT, "analysis/firmware/tempest_os_1.5.0.2")
SCRIPTS = {"Tempest_Sam_1.1": ("build_sam_quick_patch.py", ".FLASH26.bin"), "Tempest_Main_1.5.0.2": ("build_even_patch.py", ".RING.FULL.EVEN.bin")}
CHIP = all(os.path.exists(os.path.join(HERE, n)) for n in ("p16dis.py", "p24asm.py"))       # the assembler for the sample chip
SWITCHES = "POSPLAIN SWINGOFF PAGEOFF FULLOFF TRIMFREE REPEATON MAINFW SAMFW SAMNEW NEWEST".split()      # for tests of parts only
def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"): print(__doc__); sys.exit(len(sys.argv) < 2 and 2)
    c = json.load(open(os.path.join(HERE, "patcher", "changes.json"))); jobs = []
    try: got = {P.sha(b): b for _, b in P.found(sys.argv[1:])}
    except P.PatchError as e: sys.exit("STOPPED: %s" % e)
    os.makedirs(OUT, exist_ok=True)
    for f in c["files"]:
        syx = got.get(f["original_sha256"])
        if syx is None: sys.exit("%s is missing, or another version" % f["original"])
        name = f["original"][:-4]; raw = P.unpack(syx)[1]; p = os.path.join(OUT, name + ".bin")
        if os.path.exists(p) and open(p, "rb").read() != raw: sys.exit("%s is there with other contents; nothing was changed" % p)
        open(p, "wb").write(raw); want = P.unpack(P.patch(syx, f))[1]
        if "Sam" in name and not CHIP: print("%s: not built here, its assembler is not part of this repository; the patcher makes this file (fingerprint checked)" % SCRIPTS[name][0]); continue
        jobs.append((name, *SCRIPTS[name], want))
    env = {**{k: v for k, v in os.environ.items() if k not in SWITCHES}, "STARTSON": "LABEL"}; run = [(j, subprocess.Popen([sys.executable, os.path.join(SRC, j[1])], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)) for j in jobs]; ok = True
    for (name, script, end, want), p in run:
        text = p.communicate()[0]; hit = [n for n in os.listdir(OUT) if n.startswith(name) and n.endswith(end)]; same = p.returncode == 0 and len(hit) == 1 and open(os.path.join(OUT, hit[0]), "rb").read() == want; ok &= same
        print("%s: %s" % (script, "every byte as from the patcher" if same else "NOT the same as from the patcher\n" + text[-1500:]))
    sys.exit(not ok)
if __name__ == "__main__": main()
