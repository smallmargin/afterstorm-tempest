#!/usr/bin/env python3
"""Main OS EVEN = FULL (build_full_patch.py) + the beat keeps its time while the Sample page is open. Flashes nothing.

Found with FLASH26 and FULL, measured by recording the unit's output: with a macro pad on Trim Start (sound on every
step) and the Sample page open, the beat fell 175 ms behind in 20 seconds; with the page closed, or nothing pressed, it was right to 1.5 ms a beat.
Why: the playhead (HEAD) asks the sample chip 34 times a second where the voice is, through `xmsg`, which kept ALL interrupts off until the answer was
there, up to 8 ms. The clock of the beat, the sequencer and the voices stood still that long; a chip that works out new start points answers late. And
after 8 ms nobody fetched the answer any more: the chip then stands with a byte in its port, up to 43 ms each, and plays no note.

Now only the 5 bytes of the question and each single byte of the answer are moved with interrupts off (a few microseconds each); in between everything
else runs. An answer that is late is remembered: the main loop fetches it as soon as it is there, and no new question is asked before. Only after
half a second without it (a chip that does not know the question) is it given up, as before.
  ask    in the place of `xmsg` in three places: the playhead, the waveform's picture, a sound's name. Same registers in and out, same time limit.
         Before the question it empties the port, as `xmsg` does. The first version did not, and on the unit names, picture and
         playhead were gone: something lies in the port after switching on, and every answer was shifted by it
  take   fetches what is still to come, for at most so long       even   in the main loop, in front of `head`       now   the clock (40 MHz)
RAM: 8 bytes at A001DAC8h, between STEADY's clock and HEAD's cells: +0 bytes still to come, +1 the same ^ A5h (else nothing), +4 clock at the question.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, re, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_full_patch as FL
from build_full_patch import *                             # the constants, for the tests
from build_wave_patch import hi, lo
import build_head_patch as HD
jump = lambda op, a: op << 26 | a >> 2 & 0x3FFFFFF           # 2 = j, 3 = jal
OUT = FL.OUT.replace("FULL.bin", "FULL.EVEN.bin"); OWED, ASKED, SEAL, QUICK, FORGET, STILL = 0xA001DAC8, 0xA001DACC, 0xA5, 0x2000, 0x120, 0x320      # QUICK: 0.2 ms; FORGET * 65536 clocks: half a second
POLL, READB, DI_, EI_ = 0x9D079964, 0x9D079994, 0x9D06AD8C, 0x9D06AD94      # one look at the port's state; one byte out of it (s6 = BF800000h); interrupts off, and as they were
EVEN_ = """
even:                              # in the main loop, in front of `head`
    lui   $t9, OHI
    lbu   $t0, OLO($t9)
    lbu   $t1, OLO1($t9)
    xori  $t1, $t1, SEAL
    bne   $t0, $t1, egood          # nothing of ours in the cell yet
    nop
    beqz  $t0, egood
    nop
    addiu $sp, $sp, -0x18          # (not in the branch's delay slot: `egood` does not give it back)
    sw    $ra, 0x14($sp)
    move  $a0, $zero               # an answer came too late: nobody waits for it any more, but it has to leave the port
    jal   take
    ori   $a1, $zero, QUICK
    beqz  $v0, eback
    nop
    jal   now
    nop
    lui   $t9, AHI
    lw    $t1, ALO($t9)
    subu  $t1, $v0, $t1
    lui   $t0, FORGET
    sltu  $t1, $t1, $t0
    beqz  $t1, eback               # it will not come
    lui   $t9, OHI
    lw    $ra, 0x14($sp)
    j     TICK                     # no new question before it is there
    addiu $sp, $sp, 0x18
eback:
    ori   $t0, $zero, NOTHING_
    lui   $t9, OHI
    sh    $t0, OLO($t9)
    lw    $ra, 0x14($sp)
    j     HEAD_
    addiu $sp, $sp, 0x18
egood:
    j     HEAD_
    nop
# as xmsg: a0 message, a1 its length, a2 buffer, a3 bytes of the answer, t8 = time limit in looks of 0.5 us -> v0 = 0: the answer is there
ask:
    addiu $sp, $sp, -0x30
    sw    $ra, 0x2c($sp)
    sw    $s0, 0x28($sp)
    sw    $s1, 0x24($sp)
    sw    $s2, 0x20($sp)
    sw    $a0, 0x10($sp)
    sw    $a1, 0x14($sp)
    move  $s0, $a2
    move  $s1, $a3
    sll   $s2, $t8, 2
    sll   $t8, $t8, 4
    addu  $s2, $s2, $t8            # in clocks
    move  $a0, $zero
    jal   take                     # what an earlier question still brings
    move  $a1, $s2
    ori   $t0, $zero, 512
    sw    $t0, 0x18($sp)
adrain:                            # and whatever else lies in the port: nothing else empties it, and one byte too many would shift every answer from now on
    ori   $t0, $zero, ONE_
    lui   $t9, OHI
    sh    $t0, OLO($t9)
    move  $a0, $zero
    jal   take
    ori   $a1, $zero, STILL
    lw    $t0, 0x18($sp)
    bnez  $v0, aquiet              # nothing for 20 us
    addiu $t0, $t0, -1
    bnez  $t0, adrain
    sw    $t0, 0x18($sp)
aquiet:
    ori   $t0, $zero, NOTHING_
    lui   $t9, OHI
    sh    $t0, OLO($t9)
    lw    $a0, 0x10($sp)
    lw    $a1, 0x14($sp)
    move  $a2, $s0
    move  $a3, $zero
    jal   XMSG                     # the question alone
    ori   $t8, $zero, 0x4000
    bnez  $v0, aout
    nop
    jal   now
    nop
    lui   $t9, AHI
    sw    $v0, ALO($t9)
    xori  $t0, $s1, SEAL
    sll   $t0, $t0, 8
    or    $t0, $t0, $s1
    lui   $t9, OHI
    sh    $t0, OLO($t9)
    move  $a0, $s0
    jal   take
    move  $a1, $s2
aout:
    lw    $ra, 0x2c($sp)
    lw    $s0, 0x28($sp)
    lw    $s1, 0x24($sp)
    lw    $s2, 0x20($sp)
    jr    $ra
    addiu $sp, $sp, 0x30
# a0 = where to (0: nowhere), a1 = for how many clocks at most -> v0 = bytes that did not come
take:
    addiu $sp, $sp, -0x30
    sw    $ra, 0x2c($sp)
    sw    $s0, 0x28($sp)
    sw    $s1, 0x24($sp)
    sw    $s2, 0x20($sp)
    sw    $s3, 0x1c($sp)
    sw    $s4, 0x18($sp)
    sw    $s5, 0x14($sp)
    sw    $s6, 0x10($sp)
    move  $s0, $a0
    move  $s3, $a1
    lui   $t9, OHI
    lbu   $s1, OLO($t9)
    lbu   $t1, OLO1($t9)
    xori  $t1, $t1, SEAL
    beq   $s1, $t1, tstart
    lui   $s6, 0xbf80
    move  $s1, $zero
tstart:
    jal   now
    nop
    move  $s2, $v0
tloop:
    beqz  $s1, tout
    nop
    jal   DI_
    nop
    move  $s4, $v0
    lui   $t1, 0xbf88
    ori   $t0, $zero, 0x8000
    sw    $t0, 0x6024($t1)         # the port is ours
tbusy:
    lw    $t0, 0x7010($s6)
    andi  $t0, $t0, 0x8000
    bnez  $t0, tbusy
    nop
    addiu $t0, $zero, 1
    sw    $t0, 0x7020($s6)
    lw    $t0, 0x7040($s6)         # starts the first look
    jal   POLL
    ori   $s5, $zero, 9
    andi  $t0, $v0, 0x80
    bnez  $t0, tnone               # no byte yet
    nop
    jal   READB
    nop
    beqz  $s0, tnone
    addiu $s1, $s1, -1
    sb    $v0, 0($s0)
    addiu $s0, $s0, 1
tnone:
    lw    $t0, 0x7010($s6)
    andi  $t0, $t0, 0x8000
    bnez  $t0, tnone
    nop
    sw    $zero, 0x7020($s6)
    lui   $t1, 0xbf88
    ori   $t0, $zero, 0x8000
    sw    $t0, 0x6028($t1)
    jal   EI_
    move  $a0, $s4
    jal   now
    nop
    subu  $t0, $v0, $s2
    sltu  $t0, $t0, $s3
    bnez  $t0, tloop
    nop
tout:
    xori  $t0, $s1, SEAL
    sll   $t0, $t0, 8
    or    $t0, $t0, $s1
    lui   $t9, OHI
    sh    $t0, OLO($t9)
    move  $v0, $s1
    lw    $ra, 0x2c($sp)
    lw    $s0, 0x28($sp)
    lw    $s1, 0x24($sp)
    lw    $s2, 0x20($sp)
    lw    $s3, 0x1c($sp)
    lw    $s4, 0x18($sp)
    lw    $s5, 0x14($sp)
    lw    $s6, 0x10($sp)
    jr    $ra
    addiu $sp, $sp, 0x30
now:                               # (not behind a branch: the tests put their own clock here)
    mfc0  $v0, $9
    jr    $ra
    nop
"""
def build():
    raw, lab, n = FL.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]
    xmsg = next(lab[k]["xmsg"] for k in lab if isinstance(lab[k], dict) and "xmsg" in lab[k]) if "xmsg" not in lab else lab["xmsg"]
    calls = [BASE + i for i in range(0, 0x7F000, 4) if struct.unpack_from("<I", img, i)[0] == jump(3, xmsg)]
    h, hn = lab["head_places"]["head"]; w = lab["wpic"] if "wpic" in lab else lab["wave"]["wpic"]; s = 0x9D079EC0                  # NAMES' `sname`, right behind `xmsg`
    mine = {"playhead": [c for c in calls if h <= c < h + hn], "picture": [c for c in calls if w <= c < w + 0x120], "name": [c for c in calls if s <= c < s + 0x80]}
    assert W(s) == 0x27BDFFA0 and all(len(v) == 1 for v in mine.values()) and len({v[0] for v in mine.values()}) == 3, (mine, [hex(c) for c in calls])
    a = sum(lab["ring_places"]["SIDE"]); end = a + lab["ring_room"]; tick = lab["dot"]["tick"]; head = lab["head"]["head"]; assert W(HD.MAIN) == jump(3, head)
    f = {"OHI": hi(OWED), "OLO1": lo(OWED + 1), "OLO": lo(OWED), "AHI": hi(ASKED), "ALO": lo(ASKED), "SEAL": hex(SEAL), "QUICK": hex(QUICK), "FORGET": hex(FORGET), "NOTHING_": hex(SEAL << 8), "ONE_": hex((SEAL ^ 1) << 8 | 1), "STILL": hex(STILL)}
    text = EVEN_
    for k in sorted(f, key=len, reverse=True): text = re.sub(r"\b%s\b" % k, f[k], text)
    code, z = D.assemble(text.splitlines(), a, dict(TICK=tick, HEAD_=head, XMSG=xmsg, POLL=POLL, READB=READB, DI_=DI_, EI_=EI_)); assert a + len(code) <= end and all(b == 0xFF for b in img[at(a):at(end)])
    img[at(a):at(a) + len(code)] = code; sites = {HD.MAIN: jump(3, z["even"]), **{v[0]: jump(3, z["ask"]) for v in mine.values()}}
    for p, v in sites.items(): struct.pack_into("<I", img, at(p), v)
    return bytes(img), dict(lab, even={k: z[k] for k in ("even", "ask", "take", "now", "tloop", "tout")}, even_sites=sites, even_calls={k: v[0] for k, v in mine.items()}, even_places=dict(code=(a, len(code))), even_room=end - a - len(code)), n
def changed(): out = FL.changed(); out.update({a: "even" for a in build()[1]["even_sites"]}); return out
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img); a, size = lab["even_places"]["code"]
    print("%d bytes at %X, %d left there; words changed in place: %s; sha256 %s" % (size, a, lab["even_room"], " ".join("%X %s" % (v, k) for k, v in {**lab["even_calls"], "main loop": HD.MAIN}.items()), hashlib.sha256(img).hexdigest()))
