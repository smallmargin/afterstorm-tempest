#!/usr/bin/env python3
"""Main OS 1.5.0.2 "REPEAT" = SHARE (build_share_patch.py) + Loop Start reaches the SAM while a note sounds. Flashes nothing.

With SAM firmware FLASH15 (build_sam_loops_patch.py) a note that repeats then takes the new loop start, and its end point and length,
while it sounds. With FLASH12 or FLASH13 the loop value counts from the next note, as before: this build does not need FLASH15.
ENDS left the two Loop slots (6, 7) out of a marked pass. Here they are sent again, so such a pass sends End point, Length and Loop of
both oscillators, then Crush and Rate. What marks a voice is what marks it in ENDS, and now also the Loop Start knobs of osc 3 and 4
(settings 9Bh, 93h). Pad pressure with a path to Loop marked already; now the pass it asks for sends the loop too.
Not changed: Loop 0 (off) sends nothing during a note, as at a note start (the note start itself sends the 0 with the sound's other
settings), so a loop that is switched off under a note is taken at the next note. A pass that an LFO or envelope asks for sends Crush
and Rate only. Start points are not sent during a note.
REPEATON=LABEL in front: the same three words on top of LABEL (build_label_patch.py), file ...LABEL.REPEAT.bin. That is the build with
everything: SWEEP, ENDS, SHARE, LABEL and this.
One instruction put back as it was before ENDS (ENDS's 36 bytes for leaving the slots out stay, unused), two entries of the table
"what a turned knob does".
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ON = os.environ.get("REPEATON", "SHARE"); assert ON in ("SHARE", "LABEL"), ON      # REPEATON=LABEL: on top of LABEL (the engines' knob names), DSI base only
if ON == "LABEL": from build_label_patch import *; import build_label_patch as SH      # (the star import brings LABEL's own SH: name it after)
else: from build_share_patch import *; import build_share_patch as SH        # the constants, for the tests
import layout
assert SH.__name__ == ("build_label_patch" if ON == "LABEL" else "build_share_patch")
OUT = D.IMG_IN.replace("1.5.0.2.bin", "1.5.0.2.LABEL.REPEAT.bin" if ON == "LABEL" else "1.5.0.2.REPEAT.bin"); LOOPKNOBS = (0x9B, 0x93); KNOBS6 = (*KNOBS4, *LOOPKNOBS)
def build():
    raw, lab, n = SH.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; sites = {}
    def put_(a, old, new): assert W(a) == old, ("not as read", hex(a), hex(W(a)), hex(old)); struct.pack_into("<I", img, at(a), new); sites[a] = new
    m = lab["mdone"]; assert W(m + 4) == 0x2E08000A, "the end of the loop"; put_(m, 2 << 26 | lab["ends"]["nexts"] >> 2 & 0x3FFFFFF, 0x26100001)      # j nexts -> addiu $s0, $s0, 1, as SWEEP has it
    assert layout.mark(img, *((at(LV.EFFECT + 4 * i), 4) for i in LOOPKNOBS)) == "0767f7213bd5f75d", "one of these knobs does something already"
    for i in LOOPKNOBS: struct.pack_into("<I", img, at(LV.EFFECT + 4 * i), lab["turn"]); sites[LV.EFFECT + 4 * i] = lab["turn"]
    return bytes(img), dict(lab, repeat_sites=sites), n
AREAS = SH.AREAS
def changed(): out = SH.changed(); out.update({a: "repeat" for a in build()[1]["repeat_sites"]}); return out
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img); print("%d words changed; sha256 %s" % (len(lab["repeat_sites"]), hashlib.sha256(img).hexdigest()))
