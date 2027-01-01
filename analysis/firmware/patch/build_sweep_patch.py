#!/usr/bin/env python3
"""Main OS 1.5.0.2 "SWEEP" = DOT (build_dot_patch.py) + the Pitch knob of osc 3 and 4 moves a note that is sounding. Flashes nothing.

Stock: the Pitch setting (0Ch osc 3, 12h osc 4, 40h = 0) is added to the note number, and the note number goes to the SAM only when a note
starts (0x9D0308DC and 0x9D03E41C: note + transpose - 12 + Pitch - 40h, kept at +26h/+27h of the voice's record). While the voice sounds, the
routine at 0x9D03B100 asks the voice processor for the pitch sum of each oscillator (F4h, ECh: LFOs, envelopes, paths; 512 = a semitone) and
sends it with the fine tune as controllers 10h/11h, limited to 24 semitones up and down. So only modulation moves a sounding sample.
Here: the Pitch values a note starts with are kept (42 bytes of RAM behind DOT's, index 7 * voice + oscillator), and the routine adds
256 * (Pitch now - Pitch at the start) before its limit. The SAM and the saved sound do not change; the drum engines follow as well.
Not changed: pitch bend. Stock bends osc 3 and 4 only for the sound whose number is at 0xA000CB6C + 76h (0x9D03C800, 0x9D03C7B8).
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_dot_patch as DT, layout
from build_dot_patch import *                              # the constants, for the tests
OUT = D.IMG_IN.replace("1.5.0.2.bin", "1.5.0.2.SWEEP.bin"); KNOBS = DT.RAM + 0xB0; PITCH = (0x0C, 0x12)
SITES = ((0x9D03B66C, 0x9D03B678, 0x9D03B684, 6), (0x9D03C0B4, 0x9D03C0C0, 0x9D03C0CC, 5))       # osc 3, osc 4: the limit, its two ways on, the register of the result
ROOM = ((0x9D07BF40, 0x9D07C000), (0x9D07CD78, 0x9D07CE00))                                     # free room that DOT leaves; on Tempester: the first blank runs that fit
START = """
# a note starts: voice record s2, number s4. Keep both Pitch values, then go on as before
pstart:
    addiu $sp, $sp, -0x28
    sw    $ra, 0x24($sp)
    sw    $a1, 0x20($sp)
    sw    $a2, 0x1c($sp)
    sw    $a3, 0x18($sp)
    lhu   $a0, -0x7e12($gp)        # project
    lbu   $a1, 0xc($s2)            # sound
    jal   PEEK
    addiu $a2, $zero, P3
    sw    $v0, 0x14($sp)
    lhu   $a0, -0x7e12($gp)
    lbu   $a1, 0xc($s2)
    jal   PEEK
    addiu $a2, $zero, P4
    sll   $t0, $s4, 3
    subu  $t0, $t0, $s4
    lui   $t1, KNOBSHI
    addiu $t1, $t1, KNOBSLO
    addu  $t0, $t0, $t1
    lw    $t1, 0x14($sp)
    sb    $v0, 1($t0)
    sb    $t1, 0($t0)
    lw    $ra, 0x24($sp)
    lw    $a1, 0x20($sp)
    lw    $a2, 0x1c($sp)
    lw    $a3, 0x18($sp)
    j     SEND3
    addiu $sp, $sp, 0x28
"""
LIVE = """
# the pitch routine, before its limit: v1 = fine tune + sum of the voice processor + 3F80h (256 = a semitone), s7 = 7 * voice, fp = the
# records. s0, s1, s2 and s5 are free here, and so is the result register of the other oscillator. Out: v1 with the way the knob went since the note began; the limit as in stock
p3:
    addiu $a2, $zero, P3
    lui   $s0, ON3HI
    ori   $s0, $s0, ON3LO
    b     pgo
    move  $s5, $zero
p4:
    addiu $a2, $zero, P4
    lui   $s0, ON4HI
    ori   $s0, $s0, ON4LO
    addiu $s5, $zero, 1
pgo:
    move  $s1, $v1
    sll   $t7, $s7, 4
    addu  $s2, $t7, $fp
    lbu   $a1, 0xc($s2)
    jal   PEEK
    lhu   $a0, -0x7e12($gp)
    lui   $t0, KNOBSHI
    addiu $t0, $t0, KNOBSLO
    addu  $t0, $t0, $s7
    addu  $t0, $t0, $s5
    lbu   $t1, 0($t0)
    subu  $t1, $v0, $t1
    sll   $t1, $t1, 8
    addu  $v1, $s1, $t1
    slti  $t4, $v1, 0x2800
    beqz  $t4, pon                 # not under the limit: stock goes on with its upper limit and sets the result itself
    addiu $a1, $zero, 0x2800       # under it: the result is the limit (a2 for osc 3, a1 for osc 4; the other one is free in both places)
    addiu $s0, $s0, 12
pon:
    jr    $s0
    addiu $a2, $zero, 0x2800
"""
def build():
    raw, lab, n = DT.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; put_ = lambda a, v: struct.pack_into("<I", img, at(a), v); jump = lambda a: 2 << 26 | a >> 2 & 0x3FFFFFF
    send3 = (W(TP.SEND) & 0x3FFFFFF) << 2 | BASE & 0xF0000000; assert W(TP.SEND) >> 26 == 3 and send3 == lab["live"]["send3"] if "live" in lab else True
    seen = hashlib.sha256(b"".join(bytes(img[at(site):at(site) + 24]) for site, *_ in SITES)).hexdigest()[:16]         # the limit of stock, as read: six instructions at each place, known here by their fingerprint only
    assert seen == "676b993c8fc8f3ee" and all((site + 12, site + 24) == (on, low) for site, on, low, _ in SITES), ("limit", seen)
    assert all(low == on + 12 for _, on, low, _ in SITES); sym = dict(PEEK=TP.PEEK, SEND3=send3)
    def text(s):
        for k, (_, on, _, _) in zip("34", SITES): s = s.replace("ON%sHI" % k, hex(on >> 16)).replace("ON%sLO" % k, hex(on & 0xFFFF))
        return s.replace("KNOBSHI", hex(MP.hi(KNOBS))).replace("KNOBSLO", str(MP.lo(KNOBS))).replace("$zero, P3", "$zero, %d" % PITCH[0]).replace("$zero, P4", "$zero, %d" % PITCH[1]).splitlines()
    places = {}; labels = {}; room = list(ROOM)
    if layout.BASEOS:                                       # every run of blank words in the room Tempester leaves, as layout.free says
        room = []; k = 0x79648
        while k < 0x7F000:
            e = k
            while e < 0x7F000 and layout.free(e, img): e += 4
            if e - k >= 4 * 30: room.append((BASE + k, BASE + e))
            k = e + 4
        assert len(room) >= 2, "no room"
    for (lo, hi), (name, src) in zip(room, (("LIVE", LIVE), ("START", START))):
        code, z = D.assemble(text(src), lo, sym); assert lo + len(code) <= hi, "%s: %d bytes, room for %d" % (name, len(code), hi - lo); assert all(x == 0xFF for x in img[at(lo):at(lo) + len(code)]), name + ": not free"
        img[at(lo):at(lo) + len(code)] = code; places[name] = (lo, len(code)); labels.update(z)
    sites = {TP.SEND: P4.jal(labels["pstart"]), SITES[0][0]: jump(labels["p3"]), SITES[0][0] + 4: 0, SITES[1][0]: jump(labels["p4"]), SITES[1][0] + 4: 0}; [put_(a, v) for a, v in sites.items()]
    return bytes(img), dict(lab, sweep=labels, sweep_sites=sites, sweep_places=places, send3=send3), n
def changed(): out = DT.changed(); out.update({a: "sweep" for site, *_ in SITES for a in (site, site + 4)}); return out
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img); print("%d bytes in %d pieces: %s; sha256 %s" % (sum(b for a, b in lab["sweep_places"].values()), len(lab["sweep_places"]), ", ".join("%s %#x+%d" % (k, a, b) for k, (a, b) in lab["sweep_places"].items()), hashlib.sha256(img).hexdigest()))
