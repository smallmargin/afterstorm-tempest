#!/usr/bin/env python3
"""Main OS RING = STEADY (build_steady_patch.py) + a ringing note keeps its pitch when its pad gets another sound. Flashes nothing.

Found by comparing with DSI's own system in emulation: since SWEEP, the pitch routine compares the
Pitch a note began with to the Pitch the pad has now. That is right for a knob. But if the pad's sound is replaced while the note still rings
(a sound or project loaded, copied, a new one, or another beat), the new sound's Pitch bent the old note, by up to 48 semitones.
Now a voice keeps both values itself, and only DSI's own route for a turned setting moves the second one: 9D0448FCh -> for each sounding
voice of that sound the side effect of the setting (9D044630h, table 9D074678h). Loading, copying, changing the beat and the FX sliders do
not go that way: a slider set to Pitch bent a ringing sample in SWEEP to STEADY, and counts from the next note here, as in DSI's system. The pitch routine reads two bytes of memory now and asks the settings memory for nothing.

  pstart   note start (as in SWEEP): both values = the setting               p3, p4   in the pitch routine, before its limit (as in SWEEP)
  pn3, pn4 in front of DSI's side effects of settings 0Ch and 12h: the voice's second value = the setting
RAM: SWEEP's 7 bytes a voice at A001D9F0h: +0, +1 Pitch at the start (osc 3, osc 4), +2, +3 Pitch now.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_steady_patch as SD, build_sweep_patch as SW, build_trim_patch as TP_
from build_steady_patch import *                           # the constants, for the tests
OUT = SD.OUT.replace("STEADY.bin", "STEADY.RING.bin"); EFFECT = 0x9D074678; STOCKFX = {0x0C: 0x9D04485C, 0x12: 0x9D04483C}; KNOBS = SW.KNOBS; assert KNOBS >> 16 == (KNOBS + 3) >> 16
START_ = SW.START.replace("    sb    $v0, 1($t0)\n    sb    $t1, 0($t0)\n", "    sb    $v0, 1($t0)\n    sb    $v0, 3($t0)\n    sb    $t1, 0($t0)\n    sb    $t1, 2($t0)\n"); assert START_ != SW.START
LIVE_ = """
# the pitch routine, before its limit: v1 = fine tune + sum of the voice processor + 3F80h (256 = a semitone), s7 = 7 * voice. s0 is free,
# and so is the result register of the other oscillator. Out: v1 with the way the knob went since the note began; the limit as in stock
p3:
    lui   $t0, KHI
    addu  $t0, $t0, $s7
    lbu   $t1, KNOW3($t0)
    lbu   $t2, KWAS3($t0)
    lui   $s0, ON3HI
    b     pgo
    ori   $s0, $s0, ON3LO
p4:
    lui   $t0, KHI
    addu  $t0, $t0, $s7
    lbu   $t1, KNOW4($t0)
    lbu   $t2, KWAS4($t0)
    lui   $s0, ON4HI
    ori   $s0, $s0, ON4LO
pgo:
    subu  $t1, $t1, $t2
    sll   $t1, $t1, 8
    addu  $v1, $v1, $t1
    slti  $t4, $v1, 0x2800
    beqz  $t4, pon                 # not under the limit: stock goes on with its upper limit and sets the result itself
    addiu $a1, $zero, 0x2800       # under it: the result is the limit (a2 for osc 3, a1 for osc 4; the other one is free in both places)
    addiu $s0, $s0, 12
pon:
    jr    $s0
    addiu $a2, $zero, 0x2800
"""
SIDE = """
# the side effect of a changed Pitch for one sounding voice: s0 project, s1 sound, s2 voice, a2 setting; stock's own follows
pn3:
    move  $a0, $s0
    jal   GET
    move  $a1, $s1
    b     pnote
    addiu $t2, $zero, 0
pn4:
    move  $a0, $s0
    jal   GET
    move  $a1, $s1
    addiu $t2, $zero, 1
pnote:
    sll   $t0, $s2, 3
    subu  $t0, $t0, $s2
    lui   $t1, KHI
    addu  $t0, $t0, $t1
    addu  $t0, $t0, $t2
    bnez  $t2, pto4
    sb    $v0, KNOW3($t0)
    j     FX3
    nop
pto4:
    j     FX4
    nop
"""
def build():
    raw, lab, n = SD.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; put_ = lambda a, v: struct.pack_into("<I", img, at(a), v); jump = lambda op, to: op << 26 | to >> 2 & 0x3FFFFFF
    low = KNOBS & 0xFFFF; high = (KNOBS >> 16) + (low >> 15); low -= (low >> 15) << 16; text = lambda s: s
    f = {"KHI": hex(high), "KNOW3": str(low + 2), "KNOW4": str(low + 3), "KWAS3": str(low), "KWAS4": str(low + 1), "KNOBSHI": hex(high), "KNOBSLO": str(low), "$zero, P3": "$zero, %d" % SW.PITCH[0], "$zero, P4": "$zero, %d" % SW.PITCH[1]}
    for k, (_, on, _, _) in zip("34", SW.SITES): f["ON%sHI" % k] = hex(on >> 16); f["ON%sLO" % k] = hex(on & 0xFFFF)
    def fill(s):
        for k, v in f.items(): s = s.replace(k, v)
        return s.splitlines()
    sym = dict(PEEK=TP_.PEEK, SEND3=lab["send3"], GET=lab["touch"]["GET"], FX3=STOCKFX[0x0C], FX4=STOCKFX[0x12]); places = {}; labels = {}
    for name, src, hi_ in (("LIVE", LIVE_, SW.ROOM[0][1]), ("START", START_, SW.ROOM[1][1])):            # both take the place of SWEEP's
        lo_, old = lab["sweep_places"][name]; code, z = D.assemble(fill(src), lo_, sym); assert lo_ + len(code) <= hi_ and all(b == 0xFF for b in img[at(lo_) + old:at(lo_) + len(code)]), (name, len(code), old)
        img[at(lo_):at(lo_) + max(old, len(code))] = code + b"\xFF" * (old - len(code)); places[name] = (lo_, len(code)); labels.update(z)
    a, size = lab["steady_places"]["code"]; a += size; code, z = D.assemble(fill(SIDE), a, sym); end = a + lab["steady_room"]; assert all(b == 0xFF for b in img[at(a):at(end)]) and a + len(code) <= end; img[at(a):at(a) + len(code)] = code; places["SIDE"] = (a, len(code)); labels.update(z)
    sites = {}
    for (site, *_), nm in zip(SW.SITES, ("p3", "p4")): assert W(site) == jump(2, lab["sweep"][nm]) and W(site + 4) == 0; sites[site] = jump(2, labels[nm])
    s = [p for p, v in lab["sweep_sites"].items() if v == jump(3, lab["sweep"]["pstart"])]; assert len(s) == 1 and W(s[0]) == jump(3, lab["sweep"]["pstart"]); sites[s[0]] = jump(3, labels["pstart"])
    for i, nm in ((0x0C, "pn3"), (0x12, "pn4")): assert W(EFFECT + 4 * i) == STOCKFX[i]; sites[EFFECT + 4 * i] = labels[nm]
    for p, v in sites.items(): put_(p, v)
    return bytes(img), dict(lab, ring={k: labels[k] for k in ("p3", "p4", "pstart", "pn3", "pn4")}, ring_sites=sites, ring_places=places, ring_room=end - a - len(code)), n
def changed(): out = SD.changed(); out.update({EFFECT + 4 * i: "ring" for i in STOCKFX}); return out
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img)
    print("pieces: %s; %d left; words changed in place: %s; sha256 %s" % (", ".join("%s %d at %X" % (k, b, a) for k, (a, b) in lab["ring_places"].items()), lab["ring_room"], " ".join("%X" % s for s in lab["ring_sites"]), hashlib.sha256(img).hexdigest()))
