#!/usr/bin/env python3
"""Main OS HEAD = LENLINE (build_lenline_patch.py) + a playhead on the Sample page's waveform. Flashes nothing. Needs the sample chip FLASH22.

While a voice plays the sound of the page, a line runs along the wave at the place the voice is at: with trims, Length, loops, Reverse and any
pitch, because the chip is asked where the voice is (F0 01 28 6c F7, build_sam_where_patch.py), 34 times a second. The line is the wave's
column turned inside out (15 - brightness), so it shows on the bright and on the dim part and on the other lines, and taking it away needs no memory.
  which voice   as for the moving dot (DOT): of the voices with this beat and sound that are not silent, the one that started last
  no line       no such voice, the voice is past the sound's end, a sound under 2,048 samples (46 ms: a cycle runs through 100 times a second)
  the chip does not answer (a build before FLASH22): after three failures in a row (8 ms each) it is not asked again until the next start
  the wave is not on the screen: nothing is asked or drawn. The screen itself tells: the middle row of the picture must be as `wave` left it

Two words change in place: the call of DOT's `tick` in the main loop goes to `head`, and LENLINE's call of `wave` to `hdraw`, which notes
where the bright part begins and ends. One piece of code behind LENLINE's. RAM: 12 bytes at A001DAD0h, behind WAVE's: +0 mark 4844h, +3 failures
in a row, +4 clock at the last step, +8 first and +9 last column that sounds, +10 the line's column, FFFFh = none.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_lenline_patch
from build_lenline_patch import *                          # the constants, for the tests
import build_dot_patch as DT, build_lenline_patch as LINE_, build_wave_patch as WV
OUT = LINE_.OUT.replace("LENLINE.bin", "LENLINE.HEAD.bin"); CELLS, HMAGIC, STEP, SHORT, NOCOL = 0xA001DAD0, 0x4844, 0x12, 2048, 0xFFFF
MAIN = DT.MAIN
SRC = """
hdraw:                             # in the place of `wave`: a0 Trim Start, a1 columns cut away at the end
    lui   $t9, HCHI
    addiu $t9, $t9, HCLO
    ori   $t0, $zero, HMAGIC
    lhu   $t1, 0($t9)
    beq   $t1, $t0, hd1
    nop
    sh    $t0, 0($t9)              # the first wave since the start
    sb    $zero, 3($t9)
hd1:
    sb    $a0, 8($t9)
    ori   $t0, $zero, 255
    subu  $t0, $t0, $a1
    sb    $t0, 9($t9)
    ori   $t1, $zero, NOCOL        # a page drawn again has no line
    j     wave
    sh    $t1, 10($t9)
head:                              # in the main loop, in front of `tick`
    lui   $t9, HCHI
    addiu $t9, $t9, HCLO
    lhu   $t0, 0($t9)
    ori   $t1, $zero, HMAGIC
    bne   $t0, $t1, hno
    lw    $t1, 4($t9)
hclock:                            # (not behind a branch: the tests put their own clock here)
    mfc0  $t3, $9
    subu  $t1, $t3, $t1
    lui   $t2, STEP
    sltu  $t1, $t1, $t2
    bnez  $t1, hno
    lbu   $t0, 3($t9)
    sltiu $t0, $t0, GIVEUP
    bnez  $t0, hgo
    nop
hno:
    j     tick
    nop
hgo:
    addiu $sp, $sp, -0x38
    sw    $ra, 0x34($sp)
    sw    $s0, 0x30($sp)
    sw    $t3, 4($t9)
    lui   $t8, MIDHI               # is the wave on the screen
    addiu $t8, $t8, MIDLO
    lbu   $t4, 8($t9)
    lbu   $t5, 9($t9)
    lhu   $t6, 10($t9)
    move  $t0, $zero
    move  $t7, $zero
hscan:
    addu  $t1, $t8, $t0
    beq   $t0, $t6, hnext          # the line itself
    lbu   $t1, 0($t1)
    ori   $t3, $zero, LINE
    beq   $t1, $t3, hcount
    ori   $t3, $zero, FAINT
    beq   $t1, $t3, hcount
    sltu  $t2, $t0, $t4
    sltu  $t3, $t5, $t0
    or    $t2, $t2, $t3
    beqz  $t2, hlit
    ori   $t3, $zero, INSIDE
    ori   $t3, $zero, OUTSIDE
hlit:
    bne   $t1, $t3, hout           # something else is there: leave it alone
    nop
    b     hnext
    nop
hcount:
    addiu $t7, $t7, 1
hnext:
    addiu $t0, $t0, 1
    sltiu $t1, $t0, 256
    bnez  $t1, hscan
    addiu $t1, $t7, -1
    sltiu $t1, $t1, 4              # one to four lines: start, end, loop start, the faint one
    beqz  $t1, hout
    addiu $s0, $zero, -1
    lhu   $t0, -0x7e12($gp)        # the voice, as DOT's `where` finds it
    lw    $t1, STBEAT($gp)
    bne   $t0, $t1, hnone          # the page shows another beat
    lbu   $t1, STSOUND($gp)
    lui   $t2, VOICEHI
    addiu $t2, $t2, VOICELO
    lui   $t3, DRHI
    addiu $t3, $t3, DRLO
    lbu   $t4, 5($t3)
    ori   $t5, $zero, 256
    move  $t6, $zero
hvoice:
    lbu   $t7, 0xc($t2)
    bne   $t7, $t1, hnextv
    lbu   $t7, 0x23($t2)
    beqz  $t7, hnextv              # silent
    lbu   $t7, 0x3a($t3)
    subu  $t7, $t4, $t7
    andi  $t7, $t7, 0xff           # how many notes ago it started
    sltu  $t8, $t7, $t5
    beqz  $t8, hnextv
    nop
    move  $t5, $t7
    move  $s0, $t6
hnextv:
    addiu $t6, $t6, 1
    addiu $t3, $t3, 16
    sltiu $t7, $t6, 6
    bnez  $t7, hvoice
    addiu $t2, $t2, 0x70
    bltz  $s0, hnone
    lw    $t0, COLS($gp)           # the first knob: 94h Trim Start of osc 3, 96h of osc 4
    andi  $t0, $t0, 2
    srl   $t0, $t0, 1
    sll   $t1, $s0, 1
    or    $t0, $t0, $t1            # the oscillator's channel
    sll   $t0, $t0, 24
    lui   $t1, 0x6028              # F0 01 28 6c F7
    ori   $t1, $t1, 0x01f0
    or    $t0, $t0, $t1
    sw    $t0, 0x10($sp)
    ori   $t0, $zero, 0xf7
    sb    $t0, 0x14($sp)
    addiu $a0, $sp, 0x10
    addiu $a1, $zero, 5
    addiu $a2, $sp, 0x1b           # A5h, place at 0x1c, length at 0x20, sum at 0x24
    ori   $t8, $zero, BUDGET
    jal   xmsg
    addiu $a3, $zero, 10
    bnez  $v0, hfail
    lbu   $t0, 0x1b($sp)
    ori   $t1, $zero, 0xa5
    bne   $t0, $t1, hfail
    addiu $t2, $sp, 0x1c
    move  $t3, $zero
hsum:
    lbu   $t0, 0($t2)
    addu  $t3, $t3, $t0
    addiu $t2, $t2, 1
    addiu $t0, $sp, 0x24
    bne   $t2, $t0, hsum
    nop
    lbu   $t0, 0($t2)
    andi  $t3, $t3, 0xff
    bne   $t0, $t3, hfail
    lui   $t9, HCHI
    addiu $t9, $t9, HCLO
    sb    $zero, 3($t9)
    lw    $t0, 0x1c($sp)
    lw    $t1, 0x20($sp)
    sltiu $t2, $t1, SHORT          # (nothing sounds: length 0)
    bnez  $t2, hnone
    sll   $t0, $t0, 8
    divu  $zero, $t0, $t1
    b     hput
    mflo  $s0
hfail:
    lui   $t9, HCHI
    addiu $t9, $t9, HCLO
    lbu   $t0, 3($t9)
    addiu $t0, $t0, 1
    sb    $t0, 3($t9)
hnone:
    ori   $s0, $zero, NOCOL
hput:
    lui   $t9, HCHI
    addiu $t9, $t9, HCLO
    lhu   $t5, 10($t9)
    beq   $t5, $s0, hout
    nop
    jal   hturn
    sh    $s0, 10($t9)
    jal   hturn
    move  $t5, $s0
hout:
    lw    $ra, 0x34($sp)
    lw    $s0, 0x30($sp)
    j     tick
    addiu $sp, $sp, 0x38
hturn:                             # the column t5 inside out; NOCOL: nothing
    sltiu $t0, $t5, 256
    beqz  $t0, hturned
    lui   $t0, TOPHI
    addiu $t0, $t0, TOPLO
    addu  $t0, $t0, $t5
    ori   $t1, $zero, ROWS
    ori   $t3, $zero, 15
hdot:
    lbu   $t2, 0($t0)
    subu  $t2, $t3, $t2
    sb    $t2, 0($t0)
    addiu $t1, $t1, -1
    bnez  $t1, hdot
    addiu $t0, $t0, 256
hturned:
    jr    $ra
    nop
"""
def build():
    raw, lab, n = LINE_.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; jal = lambda to: 3 << 26 | to >> 2 & 0x3FFFFFF
    tick, wave, ll = lab["dot"]["tick"], lab["wave"]["wave"], lab["lenline"]; draw = ll["wlgo"]; assert W(draw) == jal(wave) and W(draw + 4) == 0 and W(MAIN) == jal(tick), "not as read"
    a, size = lab["lenline_places"]["wlen"]; a += size; room = PLACES[1][0] + PLACES[1][1] - a; assert all(b == 0xFF for b in img[at(a):at(a) + room])
    xmsg = next(lab[k]["xmsg"] for k in lab if isinstance(lab[k], dict) and "xmsg" in lab[k]); state = -0x7B68; c = CELLS; assert hi(c) == hi(c + 12) and CACHE + 0xA1 <= c and c + 12 <= WV.SP.UB
    # DOT's own routine tells where the page keeps beat and sound
    w = lab["dot"]["where"]; words = [W(w + 4 * k) for k in range(40)]; assert words[5] == 0x978881EE and words[6] >> 16 == 0x8F89 and words[7] >> 26 == 5 and words[9] >> 16 == 0x9389, [hex(x) for x in words[:10]]
    low = lambda x: str((x & 0xFFFF ^ 0x8000) - 0x8000); assert low(words[6]) == str(state + 0x13C) and low(words[9]) == str(state + 0x52)
    sym = dict(HCHI=hi(c), HCLO=lo(c), HMAGIC="%#x" % HMAGIC, STEP="%#x" % STEP, GIVEUP=str(GIVEUP), NOCOL="%#x" % NOCOL, MIDHI=hi(SCREEN + 256 * MIDROW), MIDLO=lo(SCREEN + 256 * MIDROW), TOPHI=hi(SCREEN + 256 * TOPROW), TOPLO=lo(SCREEN + 256 * TOPROW),
               LINE=str(LINE), FAINT=str(FAINT), INSIDE=str(INSIDE), OUTSIDE=str(OUTSIDE), ROWS=str(ROWS), STBEAT=low(words[6]), STSOUND=low(words[9]), VOICEHI=hi(DT.VOICES), VOICELO=lo(DT.VOICES), DRHI=hi(DT.RAM), DRLO=lo(DT.RAM), COLS=str(state + 0x15C), BUDGET="%#x" % BUDGET, SHORT=str(SHORT))
    code, z = D.assemble(fix(SRC, sym).splitlines(), a, dict(tick=tick, wave=wave, xmsg=xmsg)); assert len(code) <= room, (len(code), room)
    img[at(a):at(a) + len(code)] = code; sites = {MAIN: jal(z["head"]), draw: jal(z["hdraw"])}
    for s, v in sites.items(): struct.pack_into("<I", img, at(s), v)
    return bytes(img), dict(lab, head={k: v for k, v in z.items() if k.startswith("h")}, head_sites=sites, head_places={"head": (a, len(code))}, head_room=room - len(code)), n
def changed(): out = LINE_.changed(); out.update({a: "head" for a in build()[1]["head_sites"]}); return out
if __name__ == "__main__":
    assert not os.environ.get("POSPLAIN"); img, lab, n = build(); open(OUT, "wb").write(img); a, size = lab["head_places"]["head"]
    print("%d bytes at %X, %d left there; words changed in place: %s; sha256 %s" % (size, a, lab["head_room"], " ".join("%X" % s for s in lab["head_sites"]), hashlib.sha256(img).hexdigest()))
