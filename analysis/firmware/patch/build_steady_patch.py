#!/usr/bin/env python3
"""Main OS STEADY = PEAK (build_peak_patch.py) + three repairs on the Sample page. Flashes nothing.

Found on the unit with FLASH23 and PEAK:
  1. Loop on: the sound dies away, the playhead goes on. The chip's voice keeps looping; the amp envelope of the voice processor has closed.
     Now a voice whose amp level is (nearly) 0 counts as silent. The level is there already: DSI's voice routine asks each voice processor
     for it (question F300h, answer 0-7F80h, 7000h while the attack is still to come) and keeps it at +42h of the voice's record.
  2. After much turning of knobs the playhead was gone until a restart. Three answers in a row later than 8 ms switched it off for good
     (`head`); a chip that is busy with new trim and loop points can be that late. Now it asks again after half a second, as long as it
     takes. The same for the waveform's picture (`wpic`), which had the same rule.
  3. Trim Start could go past Trim End (since TRIM; what was left was a click of 64 samples). Now each knob stops one
     step (1/256 of the sound) in front of the other. Sounds that are stored crossed keep playing as they do; a turn of either knob
     brings that one in front of the other. Modulation may still cross them: the chip keeps 64 samples then. A drum engine's knobs are its own.
Not changed: the moving block under a knob (DOT) goes on while a silent voice still runs; its values are right.

  hslow   behind `head`'s count of failures        hloud   behind its test of the voice's own flag
  wslow   behind `wpic`'s count of failures        tlimit  in front of POS's `tstep`
RAM: 4 bytes at A001DAC4h (clock at the last question for a picture), between WAVE's cells and HEAD's.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_peak_patch as KB
from build_peak_patch import *                             # the constants, for the tests
import build_space_patch as SPACE_
OUT = KB.OUT.replace("PEAK.bin", "PEAK.STEADY.bin"); WCLOCK, SLOW, QUIET = 0xA001DAC4, 0x120, 0x40      # half a second (0x120 * 65536 clocks of 25 ns); 1/500 of the full level
SITE = 0x9D0459C8
REPAIRS = """
hslow:                             # t0 = fewer than three failures, t3 = the clock, t9 = the cells
    bnez  $t0, hs1
    lw    $t1, 4($t9)
    subu  $t1, $t3, $t1
    lui   $t2, SLOW
    sltu  $t1, $t1, $t2
    beqz  $t1, hs1
    nop
    j     HNO
    nop
hs1:
    j     HGO
    nop
hloud:                             # t2 = the voice's record; t7 is taken, t8 is free
    lbu   $t8, 0x23($t2)
    beqz  $t8, hl1
    lhu   $t8, 0x42($t2)
    sltiu $t8, $t8, QUIET
    bnez  $t8, hl1
    nop
    j     HVON
    nop
hl1:
    j     HNEXTV
    nop
wslow:                             # t0 = fewer than three failures; a0, t1 and t9 stay
    lui   $t4, WCHI
    addiu $t4, $t4, WCLO
wclock:
    mfc0  $t3, $9
    bnez  $t0, ws1
    lw    $t2, 0($t4)
    subu  $t2, $t3, $t2
    lui   $t0, SLOW
    sltu  $t2, $t2, $t0
    beqz  $t2, ws1
    nop
    j     WNO
    nop
ws1:
    j     WGO
    sw    $t3, 0($t4)
tlimit:                            # a0 value, a1 step, a2 highest value; s2 setting, s4 beat, s3 sound
    addiu $t0, $s2, -0x94          # 94h 95h Trim Start and End of osc 3, 96h 97h of osc 4
    sltiu $t0, $t0, 4
    bnez  $t0, tl1
    nop
    j     TSTEP
    nop
tl1:
    addiu $sp, $sp, -0x28
    sw    $ra, 0x24($sp)
    sw    $a0, 0x20($sp)
    sw    $a1, 0x1c($sp)
    sw    $a2, 0x18($sp)
    move  $a0, $s4
    move  $a1, $s3
    ori   $a2, $s2, 1
    jal   MIRROR                   # 0: an engine
    move  $a3, $zero
    beqz  $v0, tl3
    move  $a0, $s4
    move  $a1, $s3
    andi  $t0, $s2, 1
    sll   $t0, $t0, 1
    addiu $a2, $s2, 1
    jal   GET                      # the other one of the two
    subu  $a2, $a2, $t0
    andi  $v0, $v0, 0xff
    ori   $t0, $zero, 254          # start + cut at the end <= 254
    sltu  $t1, $t0, $v0
    bnez  $t1, tl2
    move  $t2, $zero
    subu  $t2, $t0, $v0
tl2:
    lw    $t0, 0x18($sp)
    sltu  $t1, $t2, $t0
    beqz  $t1, tl3
    nop
    sw    $t2, 0x18($sp)
tl3:
    lw    $ra, 0x24($sp)
    lw    $a0, 0x20($sp)
    lw    $a1, 0x1c($sp)
    lw    $a2, 0x18($sp)
    j     TSTEP
    addiu $sp, $sp, 0x28
"""
def build():
    raw, lab, n = KB.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; jump = lambda op, to: op << 26 | to >> 2 & 0x3FFFFFF
    h, w, pos = lab["head"], lab["wave"], lab["pos"]; end = sum(SPACE_.SPACE); a = end - lab["peak_room"]; assert all(b == 0xFF for b in img[at(a):at(end)])
    from build_wave_patch import hi, lo, fix
    sym = dict(SLOW="%#x" % SLOW, QUIET=str(QUIET), WCHI=hi(WCLOCK), WCLO=lo(WCLOCK)); calls = dict(HNO=h["hno"], HGO=h["hgo"], HVON=h["hvoice"] + 0x14, HNEXTV=h["hnextv"], WNO=w["wno"], WGO=w["wgo"], TSTEP=pos["tstep"], MIRROR=pos["mirror"], GET=lab["touch"]["GET"])
    code, z = D.assemble(fix(REPAIRS, sym).splitlines(), a, dict(calls)); assert a + len(code) <= end, "no room"; img[at(a):at(a) + len(code)] = code
    br = lambda p, to: (to - p - 4 >> 2) & 0xFFFF; sites = {}
    p = h["hgo"] - 16; assert W(p) == 0x15000000 | br(p, h["hgo"]) and W(p - 4) == 0x2D080003 and W(p + 4) == 0 and h["hno"] == p + 8; sites[p] = jump(2, z["hslow"])                 # bnez t0, hgo
    p = h["hvoice"] + 12; assert W(p) == 0x11E00000 | br(p, h["hnextv"]) and W(p - 4) == 0x914F0023 and W(p + 4) == 0x916F003A and W(p + 8) == 0x018F7823; sites[p] = jump(2, z["hloud"])  # beqz t7, hnextv; lbu t7, 0x3a(t3)
    p = w["wask"] + 12; assert W(p) == 0x15000000 | br(p, w["wgo"]) and W(p - 4) == 0x2D080003 and W(p + 4) == 0 and w["wno"] == p + 8; sites[p] = jump(2, z["wslow"])                  # bnez t0, wgo
    assert W(SITE) == jump(3, pos["tstep"]); sites[SITE] = jump(3, z["tlimit"])
    if os.environ.get("TRIMFREE"): sites.pop(SITE)         # for older tests, which let the two points cross
    for p, v in sites.items(): struct.pack_into("<I", img, at(p), v)
    own = ("hslow", "hloud", "wslow", "wclock", "tlimit")
    return bytes(img), dict(lab, steady={k: z[k] for k in own}, steady_sites=sites, steady_places=dict(code=(a, len(code))), steady_room=end - a - len(code)), n
def changed(): out = KB.changed(); out.update({a: "steady" for a in build()[1]["steady_sites"]}); return out
if __name__ == "__main__":
    assert not os.environ.get("TRIMFREE"); img, lab, n = build(); open(OUT, "wb").write(img); a, size = lab["steady_places"]["code"]
    print("%d bytes at %X, %d left there; words changed in place: %s; sha256 %s" % (size, a, lab["steady_room"], " ".join("%X" % s for s in lab["steady_sites"]), hashlib.sha256(img).hexdigest()))
