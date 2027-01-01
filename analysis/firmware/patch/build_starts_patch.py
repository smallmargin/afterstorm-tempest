#!/usr/bin/env python3
"""Main OS 1.5.0.2 "STARTS" = REPEAT (build_repeat_patch.py) + Trim Start reaches the SAM while a note sounds. Flashes nothing.

With SAM firmware FLASH16 (build_sam_starts_patch.py) a note that repeats then moves its whole repeating part with the start point.
With FLASH12 to FLASH15 the value counts from the next note, as before: this build does not need FLASH16.
A marked pass now begins with slot 0: Start point (Bn 66h/67h), End point, Length and Loop of both oscillators, then Crush and Rate.
What marks a voice is what marks it in REPEAT, and now also the Trim Start knobs of osc 3 and 4 (settings 94h, 96h) and pad pressure
with a path to a Start destination (pad pressure marked from Osc 3 End on).
Not changed: a pass that an LFO or envelope asks for sends Crush and Rate only. Every note start sends what REPEAT sends.
STARTSON=LABEL in front (it sets REPEATON): on top of LABEL.REPEAT, file ...LABEL.STARTS.bin.
Two instructions changed (the mode of a marked pass 2 -> 4, whose first slot is 0; the first destination that marks at pad pressure),
two entries of the table "what a turned knob does".
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if os.environ.get("STARTSON") == "LABEL": os.environ["REPEATON"] = "LABEL"
import build_repeat_patch as RP, layout
from build_repeat_patch import *
import build_ends_patch as EN_
OUT = RP.OUT.replace("REPEAT.bin", "STARTS.bin"); STARTKNOBS = (0x94, 0x96); KNOBS8 = (*RP.KNOBS6, *STARTKNOBS); MARKED = 4; assert MARKED & EN_.MASK == 0 and MARKED != EN_.POLL
def build():
    raw, lab, n = RP.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; sites = {}
    def put_(a, old, new): assert W(a) == old, ("not as read", hex(a), hex(W(a)), hex(old)); struct.pack_into("<I", img, at(a), new); sites[a] = new
    def one(lo, hi, word): k = [a for a in range(lo, hi, 4) if W(a) == word]; assert len(k) == 1, (hex(lo), hex(word), k); return k[0]
    put_(one(lab["clock"], lab["igo"], 0x34190000 | EN_.MARKED), 0x34190000 | EN_.MARKED, 0x34190000 | MARKED)                 # ori $t9, $zero, 2: the mode of a marked pass; mode & 10 = its first slot
    put_(one(lab["press"], lab["press"] + 0x100, 0x2C420000 | EN_.PRESSFROM), 0x2C420000 | EN_.PRESSFROM, 0x2C420000 | FIRST)   # sltiu $v0, $v0, Osc 3 End: from Osc 3 Start on
    assert layout.mark(img, *((at(LV.EFFECT + 4 * i), 4) for i in STARTKNOBS)) == "0767f7213bd5f75d", "one of these knobs does something already"
    for i in STARTKNOBS: struct.pack_into("<I", img, at(LV.EFFECT + 4 * i), lab["turn"]); sites[LV.EFFECT + 4 * i] = lab["turn"]
    return bytes(img), dict(lab, starts_sites=sites), n
AREAS = RP.AREAS
def changed(): out = RP.changed(); out.update({a: "starts" for a in build()[1]["starts_sites"]}); return out
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img); print("%d words changed; sha256 %s" % (len(lab["starts_sites"]), hashlib.sha256(img).hexdigest()))
