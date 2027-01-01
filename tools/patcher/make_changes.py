#!/usr/bin/env python3
"""For the project itself: writes changes.json for patcher.py from the official and the changed update files.

  make_changes.py SAM MAIN ABOUT.txt VERSION [NAME.json]     (default changes.json) SAM and MAIN: names of builds, the last part is enough (FLASH26 RING.FULL.EVEN);
                                                   ABOUT.txt = the lines after "What it adds:" in the instructions
The changed files are looked for by name below analysis/firmware/patch (they lie in folders such as effects_page). Owners get plain file
names; which build a file is stands in changes.json.
Every byte of a changed stretch that belongs to 8 bytes or more in a row of the original is written as "copy from", also where such a stretch crosses from one note into the next, so that the list holds no stretch of the original code.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import json, os, re, sys
import patcher as P
ROOT = os.path.join(P.HERE, "../../analysis/firmware/patch"); LEAST = 8
NAME, BY = "Afterstorm", "smallmargin"                    # the name of the whole project; VERSION is the only place where its number is given: windows, file names and the application take it from changes.json
READ_ME = """{NAME} {VERSION} for the Dave Smith Instruments / Sequential Tempest, by {BY}
========================================================================
BETA AND EXPERIMENTAL. At your own risk; not made or supported by Sequential / Dave Smith Instruments.
What {NAME} adds can still be changed, moved or taken out again from one version to the next; a sound or project that
uses it may then need to be set again. Keep copies of your projects and of your own samples on the computer.

What it adds: {ABOUT}

Before you start
  1. Save your projects to the computer.
  2. Connect USB directly, no hub.
Most important
  After a file has arrived the Tempest writes it into its own memory. NEVER switch it off then. For the Main OS its screen says
  "Writing!!! Do not power down until FX 1 LEDs reach the top and stop moving, then restart the Tempest". It keeps this text
  when the writing is over: the LEDs standing still at the top are the sign. If the power fails during these seconds, the
  Tempest does not start any more and has to be repaired with a programmer inside the unit. The same is true for every
  official update. Before that nothing is written. If the sending seems to stop, look at the screen first: if it says that
  it is writing, wait. Only if it still counts and the number no longer moves, restart the Tempest and send again.
  If the power fails while the sample chip is written, no samples play: restart, touch nothing, send the chip's file again.
Order
  1. Send the file that starts with 1 (sample chip, about 10 seconds). Wait until the screen says it is finished, then restart.
  2. Send the file that starts with 2 (Main OS, about a minute). Wait until the FX 1 LEDs stand still at the top, then restart.
  3. Play a few factory sounds. Everything should sound as before.
  4. Make a full copy of the sample memory with the tools BEFORE you write any own sound.
Going back: send the two official files in the folder going-back, in this order.
  1. The file that starts with 1 is the Main OS. Wait until the FX 1 LEDs stand still at the top, then restart.
  2. The file that starts with 2 is the sample chip's. Wait until the screen says it is finished, then restart.
The factory sounds play as before. Own samples stay in the memory, but do not play until this patch is on again.
Sounds with own samples on a Tempest without this patch (yours after going back, or a friend's)
  They load and play, with a factory sample in place of yours. But do NOT open the osc 3 or 4 page of such a sound: the official
  Main OS has no name for the number and can hang (switch off and on again; nothing stored is lost). Before you go back or pass
  a sound on, choose a factory sample for it, 1 to 464.
"""
def find(name):
    """Path of the update file of a build below ROOT, relative to it; there must be one only. name: part and the end of the build's name."""
    part, build = name; hit = sorted(os.path.relpath(os.path.join(d, n), ROOT) for d, _, ns in os.walk(ROOT) for n in ns if n.startswith(part) and n.endswith("." + build + ".syx") and "stock_fallback" not in d); assert len(hit) == 1, (name, hit); return hit[0]
def runs(old, new):
    """Changed stretches [start, end); short gaps between them are bridged, because a changed word often keeps some bytes."""
    out = []; i = 0
    while i < len(new):
        if old[i] == new[i]: i += 1; continue
        j = i
        while j < len(new) and any(old[k] != new[k] for k in range(j, min(j + 4, len(new)))): j += 1
        while old[j - 1] == new[j - 1]: j -= 1
        out.append((i, j)); i = j
    return out
def pieces(old, new, a, b, index):
    """[a, b) of the new version as own bytes and copies. Every byte that belongs to LEAST bytes in a row of the original (anywhere in
    it) becomes part of a copy, also where two such stretches from different places meet or overlap."""
    reach = []; far = (a, 0, 0)                             # for each place: how far a stretch of the original that begins at or before it reaches, and from where
    for i in range(a, b):
        for s in index.get(new[i:i + LEAST], ()) if b - i >= LEAST else ():
            n = LEAST
            while i + n < b and s + n < len(old) and old[s + n] == new[i + n]: n += 1
            far = max(far, (i + n, i, s))
        reach.append(far)
    out = []; i = own = a
    def flush(e):
        if e > own: out.append(dict(at=own, bytes=new[own:e].hex()))
    while i < b:
        end, j, s = reach[i - a]
        if end > i: flush(i); out.append(dict(at=i, copy_from=s + i - j, length=end - i)); i = own = end
        else: i += 1
    flush(b); return out
def entry(orig, build, version, number):
    o, r = (open(os.path.join(ROOT, p), "rb").read() for p in (os.path.join("stock_fallback", orig), find((orig[:-4], build)))); part, old = P.unpack(o); q, new = P.unpack(r); assert part == q and len(old) == len(new)
    index = {}
    for i in range(len(old) - LEAST + 1):
        k = old[i:i + LEAST]
        if len(index.setdefault(k, [])) < 16: index[k].append(i)
    ch = [c for a, b in runs(old, new) for c in pieces(old, new, a, b, index)]
    return dict(version=version, original=orig, build=build, result="%s-%s_for-%s.syx" % (NAME.lower(), number, version.replace(" ", "-")), part=part, original_sha256=P.sha(o), result_sha256=P.sha(r), changes=ch)
def main():
    if len(sys.argv) not in (5, 6): sys.exit(__doc__)
    sam, main_, about, version, name = (sys.argv[1:] + ["changes.json"])[:5]; about = open(about).read().strip()
    assert re.fullmatch(r"\d+(\.\d+)+(-[a-z0-9]+)?", version), "a version is a number such as 0.9, 0.9.1 or 1.1-preview"
    c = dict(title="%s %s%s" % (NAME, version, " beta" if version.startswith("0.") else ""), version=version, read_me=READ_ME.replace("{ABOUT}", about).replace("{NAME}", NAME).replace("{BY}", BY).replace("{VERSION}", version), files=[entry("Tempest_Sam_1.1.syx", sam, "SAM 1.1", version), entry("Tempest_Main_1.5.0.2.syx", main_, "Main OS 1.5.0.2", version)])
    with open(os.path.join(P.HERE, name), "w") as f: json.dump(c, f, indent=0)
    for f in c["files"]: own = sum(len(x.get("bytes", "")) // 2 for x in f["changes"]); print("%s (%s): %d changes, %d own bytes, %d copied from the original" % (f["result"], f["build"], len(f["changes"]), own, sum(x.get("length", 0) for x in f["changes"])))
if __name__ == "__main__": main()
