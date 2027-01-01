#!/usr/bin/env python3
"""Main OS 1.5.0.2 "MOD" = PAGE4 (build_page4_patch.py) + start and length as modulation destinations. Flashes nothing.

The eight modulation paths of a sound get six more destinations, numbers 58 to 63 (stock uses 0-57):
  Osc 3 Start | Osc 4 Start | Osc 3+4 Start | Osc 3 Length | Osc 4 Length | Osc 3+4 Length
Per note: at the start of a note the main processor adds amount * source to the setting and sends the result to the SAM (FLASH7).
  - Sources that work: Velocity, Pad Pressure (at the hit), Note Number (60 = no change), Random and Noise (one new value per note), Slider
    Position and Pressure 1/2, Foot Pedal 1/2, Pitch Bend, Mod Wheel, Breath, Expression.
  - LFO 1 and 2 work for the start of osc 3 (destinations 58 and 60) while osc 4 is switched off. They live in the voice processor, so it gets
    the path with Osc 4 Level as destination: nobody hears that, and its sum can be asked for (EDh) when the note starts.
  - Envelopes do nothing: they only begin when the note starts.
  - Full amount and full source move the start by the whole sound, the length by the whole range. Length "off" counts as the longest.
  - The voice processors never see the new numbers: they get "Off" instead, in the copy of a whole sound and after a turn of a knob.
  - Last value of sliders, pedals and MIDI: kept as it passes on its way to the voice processors, in filler bytes 5 and 6 of the voice records. Byte 7 helps the copy.
  - Saved sound: destination "Off" in its stock place, the new one in bytes 6Bh-6Dh (3 bits per path), check byte 6Ah over 65h-69h and
    6Bh-6Dh. Older firmware loads such a sound with the path switched off.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from layout import put
import build_page4_patch as P4
TP, D, BASE = P4.TP, P4.D, P4.BASE; OUT = D.IMG_IN.replace("1.5.0.2.bin", "1.5.0.2.MOD.bin"); CODE, END = put((0x9D07C6D0, 0x9D07D000), (0x9D07C0A0, 0x9D07CF00)); APART = put(0, CODE)
NAMES = ("Osc 3 Start", "Osc 4 Start", "Osc 3+4 Start", "Osc 3 Length", "Osc 4 Length", "Osc 3+4 Length"); FIRST = 58; ROWS = tuple(range(0x5E, 0x75, 3)); BIT = 575      # bit of path k's destination in a saved sound: 575 + 19 k
TABLE, TEXT = 0x9D06E0B8, 0x9D00504C; ONE, ALL, DI = 0x9D04F560, 0x9D04F61C, 0x9D06AD8C; BLOCK, AGAIN, AFTER = 0x9D0383E4, 0x9D038398, 0x9D0383F4      # name table and its use; the two senders; the copy of a sound
ASK = 0x9D04F7E4; KEEP = 0xA000EB38 + 5; STORED = (0, 1, 2, 3, 9, 10, 6, 4, 8, 11)      # source 13-22 -> message B9h + n
SNOOP = """
# in the place of "interrupts off" in a routine that sends REG to the voice processors
NAME:
    srl   $t1, REG, 8
    addiu $t2, $t1, -0xb9
    sltiu $t3, $t2, 12
    beqz  $t3, NAMEd
    lui   $t4, KEEPHI
    addiu $t4, $t4, KEEPLO
    sltiu $t3, $t2, 6
    bnez  $t3, NAMEa
    nop
    addiu $t4, $t4, 1
    addiu $t2, $t2, -6
NAMEa:
    sll   $t3, $t2, 7
    sll   $t2, $t2, 4
    subu  $t3, $t3, $t2
    addu  $t4, $t4, $t3
    j     DI
    sb    REG, 0($t4)
NAMEd:
    addiu $t2, $t1, -0x5e          # destination of one of the eight paths?
    sltiu $t3, $t2, 22
    beqz  $t3, NAMEo
    lui   $t6, 0x24
    ori   $t6, $t6, 0x9249
    srlv  $t6, $t6, $t2
    andi  $t6, $t6, 1
    beqz  $t6, NAMEo
    andi  $t5, REG, 0xff
    sltiu $t3, $t5, 58
    bnez  $t3, NAMEo
    nop
    andi  REG, REG, 0xff00
NAMEo:
    j     DI
    nop
"""
SRC = SNOOP.replace("NAME", "one").replace("REG", "$s1") + SNOOP.replace("NAME", "every").replace("REG", "$s0") + """
# the copy of a sound to a voice processor: a1 = the next word (two settings), a2 = its number, s2 = voice; free: ra v0 v1 a0 t9 fp
# voice byte 7: bit 0 = osc 4 is off; bits 1 and 2 = the word before had an LFO as source in its low or high byte
block:
    addiu $v0, $a2, -10
    bnez  $v0, bpath
    addiu $v0, $a2, -0x2e
    sltiu $v1, $a1, 1              # sound of osc 4: 0 = off
    b     bout
    sb    $v1, 7($s2)
bpath:
    sltiu $v1, $v0, 12
    beqz  $v1, bout
    lbu   $t9, 7($s2)
    andi  $a0, $a1, 0xfe
    addiu $a0, $a0, -6
    sltiu $a0, $a0, 1              # 6 or 7: LFO 1, LFO 2
    sll   $a0, $a0, 1
    srl   $v1, $a1, 8
    andi  $v1, $v1, 0xfe
    addiu $v1, $v1, -6
    sltiu $v1, $v1, 1
    sll   $v1, $v1, 2
    or    $a0, $a0, $v1
    andi  $v1, $t9, 1
    or    $a0, $a0, $v1
    sb    $a0, 7($s2)
    ori   $v1, $zero, 0x492        # words with a destination in the low byte
    srlv  $v1, $v1, $v0
    andi  $v1, $v1, 1
    beqz  $v1, bhigh
    andi  $a0, $a1, 0xff
    sltiu $v1, $a0, 58
    bnez  $v1, bout
    andi  $v1, $t9, 2
    ori   $ra, $zero, 8            # Osc 4 Level
    b     bnew
    andi  $a1, $a1, 0xff00
bhigh:
    ori   $v1, $zero, 0x924        # words with one in the high byte
    srlv  $v1, $v1, $v0
    andi  $v1, $v1, 1
    beqz  $v1, bout
    srl   $a0, $a1, 8
    sltiu $v1, $a0, 58
    bnez  $v1, bout
    andi  $v1, $t9, 4
    ori   $ra, $zero, 0x800
    andi  $a1, $a1, 0xff
bnew:                              # Off, or for LFO -> start of osc 3 with osc 4 off: Osc 4 Level, to be asked for later
    beqz  $v1, bout
    andi  $t9, $t9, 1
    beqz  $t9, bout
    addiu $a0, $a0, -58
    andi  $a0, $a0, 0xfd
    bnez  $a0, bout
    nop
    or    $a1, $a1, $ra
bout:
    sltiu $ra, $a2, 0x3f
    beqz  $ra, bend
    nop
    j     AGAIN
    nop
bend:
    j     AFTER
    nop
# load a saved sound (a0) into a buffer (a1): as before, then the new destinations
load3:
    b     lgo
    lui   $t0, LOAD2HI
import3:
    lui   $t0, IMPORT2HI
    b     lgo2
    ori   $t0, $t0, IMPORT2LO
lgo:
    ori   $t0, $t0, LOAD2LO
lgo2:
    addiu $sp, $sp, -0x20
    sw    $ra, 0x1c($sp)
    sw    $a0, 0x18($sp)
    jalr  $t0
    sw    $a1, 0x14($sp)
    lw    $a0, 0x18($sp)
    lw    $a1, 0x14($sp)
    lw    $ra, 0x1c($sp)
    addiu $sp, $sp, 0x20
    lbu   $t0, 0x6b($a0)
    lbu   $t1, 0x6c($a0)
    lbu   $t2, 0x6d($a0)
    addu  $t3, $t0, $t1
    addu  $t3, $t3, $t2
    beqz  $t3, lout
    addiu $t3, $t3, 0xa5
    move  $t4, $zero
lsum:
    addu  $t5, $a0, $t4
    lbu   $t6, 0x65($t5)
    addiu $t4, $t4, 1
    sltiu $t7, $t4, 5
    bnez  $t7, lsum
    addu  $t3, $t3, $t6
    lbu   $t4, 0x6a($a0)
    andi  $t3, $t3, 0xff
    bne   $t3, $t4, lout
    sll   $t1, $t1, 8
    sll   $t2, $t2, 16
    or    $t0, $t0, $t1
    or    $t0, $t0, $t2
    move  $t4, $zero
lpath:
    andi  $t1, $t0, 7
    beqz  $t1, lnext
    addiu $t2, $t1, -7
    beqz  $t2, lnext
    addu  $t3, $a1, $t4
    addiu $t1, $t1, 57
    sb    $t1, 0x5e($t3)
lnext:
    addiu $t4, $t4, 3
    sltiu $t2, $t4, 24
    bnez  $t2, lpath
    srl   $t0, $t0, 3
lout:
    jr    $ra
    nop
# pack a sound: a0 = project, a1 = sound, a2 = 128 bytes; as before, then move the new destinations
save3:
    addiu $sp, $sp, -0x20
    sw    $ra, 0x1c($sp)
    jal   SAVE2
    sw    $a2, 0x18($sp)
    lw    $a2, 0x18($sp)
    lw    $ra, 0x1c($sp)
    addiu $sp, $sp, 0x20
    move  $t0, $zero               # path * 3
    move  $t1, $zero               # the 24 bits
    ori   $t2, $zero, 575
pnext:
    srl   $t3, $t2, 3
    addu  $t3, $a2, $t3
    andi  $t4, $t2, 7
    lbu   $t5, 0($t3)
    lbu   $t6, 1($t3)
    sll   $t6, $t6, 8
    or    $t5, $t5, $t6
    srlv  $t6, $t5, $t4
    andi  $t6, $t6, 0x3f
    addiu $t7, $t6, -57
    blez  $t7, pskip
    sllv  $t8, $t7, $t0
    or    $t1, $t1, $t8
    sllv  $t6, $t6, $t4
    xor   $t5, $t5, $t6
    sb    $t5, 0($t3)
    srl   $t5, $t5, 8
    sb    $t5, 1($t3)
pskip:
    addiu $t0, $t0, 3
    sltiu $t9, $t0, 24
    bnez  $t9, pnext
    addiu $t2, $t2, 19
    beqz  $t1, pout                # none: as before
    move  $t0, $zero
    ori   $t2, $zero, 0xa5
psum:
    addu  $t3, $a2, $t0
    lbu   $t4, 0x65($t3)
    addiu $t0, $t0, 1
    sltiu $t5, $t0, 5
    bnez  $t5, psum
    addu  $t2, $t2, $t4
    move  $t0, $zero
pput:
    addu  $t3, $a2, $t0
    sb    $t1, 0x6b($t3)
    andi  $t4, $t1, 0xff
    addu  $t2, $t2, $t4
    addiu $t0, $t0, 1
    sltiu $t5, $t0, 3
    bnez  $t5, pput
    srl   $t1, $t1, 8
    sb    $t2, 0x6a($a2)
pout:
    jr    $ra
    nop
# voice task, note start: s2 = voice, s4 = its number. All messages as before, then what the modulation changes
send3:
    addiu $sp, $sp, -0x58
    sw    $ra, 0x54($sp)
    jal   SEND2
    sw    $a1, 0x50($sp)
    sw    $a2, 0x4c($sp)
    sw    $a3, 0x48($sp)
    sw    $s0, 0x44($sp)
    sw    $s1, 0x40($sp)
    sw    $s3, 0x3c($sp)
    sw    $s5, 0x38($sp)
    sw    $s6, 0x34($sp)
    sw    $zero, 0x10($sp)         # sums: start 3, start 4, length 3, length 4
    sw    $zero, 0x14($sp)
    sw    $zero, 0x18($sp)
    sw    $zero, 0x1c($sp)
    sw    $zero, 0x24($sp)         # an LFO path to the start of osc 3?
chance:
    mfc0  $t0, $9                  # clock counter: one random value for this note
    lui   $t1, 0x9e37
    ori   $t1, $t1, 0x79b1
    mul   $t0, $t0, $t1
    srl   $t0, $t0, 25
    sw    $t0, 0x20($sp)
    move  $s0, $zero
mnext:
    lhu   $a0, -0x7e12($gp)        # project
    lbu   $a1, 0xc($s2)            # sound
    jal   PEEK
    addiu $a2, $s0, 0x5e
    andi  $v0, $v0, 0xff
    addiu $s1, $v0, -58
    sltiu $t0, $s1, 6
    beqz  $t0, mskip
    lhu   $a0, -0x7e12($gp)
    lbu   $a1, 0xc($s2)
    jal   PEEK
    addiu $a2, $s0, 0x5d
    andi  $v0, $v0, 0xff
    addiu $s6, $v0, -127           # amount
    lhu   $a0, -0x7e12($gp)
    lbu   $a1, 0xc($s2)
    jal   PEEK
    addiu $a2, $s0, 0x5c
    andi  $s5, $v0, 0xff           # source
    addiu $t0, $s5, -6
    sltiu $t0, $t0, 2
    beqz  $t0, mnolfo
    andi  $t1, $s1, 0xfd
    bnez  $t1, mskip
    nop
    b     mskip
    sw    $s5, 0x24($sp)
mnolfo:
    addiu $t0, $s5, -8
    beqz  $t0, mval
    lbu   $v1, 2($s2)              # velocity
    addiu $t0, $s5, -12
    beqz  $t0, mval
    lbu   $v1, 3($s2)              # pressure
    addiu $t0, $s5, -10
    sltiu $t0, $t0, 2
    bnez  $t0, mval
    lw    $v1, 0x20($sp)           # noise, random
    addiu $t0, $s5, -9
    beqz  $t0, mnote
    addiu $t0, $s5, -13
    sltiu $t1, $t0, 10
    beqz  $t1, mskip               # envelopes, LFOs, off
    lui   $t1, LISTHI
    ori   $t1, $t1, LISTLO
    addu  $t1, $t1, $t0
    lbu   $t2, 0($t1)
    lui   $t4, KEEPHI
    addiu $t4, $t4, KEEPLO
    sltiu $t3, $t2, 6
    bnez  $t3, mkept
    nop
    addiu $t4, $t4, 1
    addiu $t2, $t2, -6
mkept:
    sll   $t3, $t2, 7
    sll   $t2, $t2, 4
    subu  $t3, $t3, $t2
    addu  $t4, $t4, $t3
    addiu $t0, $s5, -19
    bnez  $t0, mval
    lbu   $v1, 0($t4)
    addiu $v1, $v1, -0x20          # pitch bend, 20h = middle
    b     msigned
    sll   $v1, $v1, 2
mnote:
    lbu   $v1, 1($s2)
    addiu $v1, $v1, -60
    b     msigned
    sll   $v1, $v1, 1
mval:
    sltiu $t0, $v1, 128
    bnez  $t0, msigned
    nop
    ori   $v1, $zero, 127
msigned:
    mul   $t0, $v1, $s6
    ori   $t1, $zero, 127
    div   $zero, $t0, $t1
    mflo  $t0
    addiu $t1, $sp, 0x10
    addiu $t2, $s1, -3
    bltz  $t2, mstart
    sll   $t0, $t0, 1              # start: 0-255
    sra   $t0, $t0, 1
    move  $s1, $t2
    addiu $t1, $t1, 8
mstart:
    addiu $t2, $s1, -1
    beqz  $t2, mfour               # oscillator 4 only
    lw    $t3, 0($t1)
    addu  $t3, $t3, $t0
    sw    $t3, 0($t1)
mfour:
    beqz  $s1, mskip               # oscillator 3 only
    lw    $t3, 4($t1)
    addu  $t3, $t3, $t0
    sw    $t3, 4($t1)
mskip:
    addiu $s0, $s0, 3
    sltiu $t0, $s0, 24
    bnez  $t0, mnext
    lw    $t0, 0x24($sp)
    beqz  $t0, mready
    lhu   $a0, -0x7e12($gp)
    lbu   $a1, 0xc($s2)
    jal   PEEK
    ori   $a2, $zero, 0x14         # sound of osc 4, two bytes
    andi  $s0, $v0, 0xff
    lhu   $a0, -0x7e12($gp)
    lbu   $a1, 0xc($s2)
    jal   PEEK
    ori   $a2, $zero, 0x15
    andi  $v0, $v0, 0xff
    or    $v0, $v0, $s0
    bnez  $v0, mready
    ori   $a0, $zero, 0xed00       # its level sum = amount * LFO, as the voice processor has it now
    move  $a1, $s4
    jal   ASK
    addiu $a2, $zero, 3
    sll   $v0, $v0, 16
    sra   $v0, $v0, 24             # -127 to 127
    sll   $v0, $v0, 1
    lw    $t0, 0x10($sp)
    addu  $t0, $t0, $v0
    sw    $t0, 0x10($sp)
mready:
    move  $s0, $zero
mout:
    sll   $t0, $s0, 2
    addiu $t1, $sp, 0x10
    addu  $t0, $t0, $t1
    lw    $s6, 0($t0)
    beqz  $s6, mdone
    addiu $t2, $s0, -2
    sll   $a2, $s0, 1
    bltz  $t2, mbase
    addiu $a2, $a2, 0x94           # setting: 94h, 96h start; 98h, 99h length
    addiu $a2, $t2, 0x98
mbase:
    lhu   $a0, -0x7e12($gp)
    jal   PEEK
    lbu   $a1, 0xc($s2)
    andi  $v0, $v0, 0xff
    addiu $t2, $s0, -2
    bltz  $t2, mlimit
    ori   $t3, $zero, 255
    ori   $t3, $zero, 127
    bnez  $v0, mlimit
    ori   $t4, $zero, 1
    move  $v0, $t3                 # length off = the longest
mlimit:
    bgez  $t2, mlow
    ori   $t4, $zero, 1
    move  $t4, $zero
mlow:
    addu  $s1, $v0, $s6
    slt   $t0, $s1, $t4
    beqz  $t0, mhigh
    nop
    move  $s1, $t4
mhigh:
    slt   $t0, $t3, $s1
    beqz  $t0, mput
    nop
    move  $s1, $t3
mput:
    beq   $s1, $v0, mdone          # no change
    lui   $s3, 0xbf88
    ori   $t0, $zero, 0x8000
    sw    $t0, 0x6024($s3)         # select the SAM
    sll   $a0, $s4, 1
    andi  $t1, $s0, 1
    addu  $a0, $a0, $t1
    jal   BYTE
    ori   $a0, $a0, 0xb0
    addiu $t2, $s0, -2
    bgez  $t2, mctl
    ori   $a0, $zero, 0x6c
    andi  $t1, $s1, 1
    addiu $a0, $t1, 0x66
    srl   $s1, $s1, 1
mctl:
    jal   BYTE
    nop
    jal   BYTE
    move  $a0, $s1
    ori   $t0, $zero, 0x8000
    sw    $t0, 0x6028($s3)
mdone:
    addiu $s0, $s0, 1
    sltiu $t0, $s0, 4
    bnez  $t0, mout
    lw    $ra, 0x54($sp)
    lw    $a1, 0x50($sp)
    lw    $a2, 0x4c($sp)
    lw    $a3, 0x48($sp)
    lw    $s0, 0x44($sp)
    lw    $s1, 0x40($sp)
    lw    $s3, 0x3c($sp)
    lw    $s5, 0x38($sp)
    lw    $s6, 0x34($sp)
    lbu   $t5, 0x20($s2)
    lbu   $t8, 0x16($s2)
    jr    $ra
    addiu $sp, $sp, 0x58
"""
hi, lo = lambda a: a + 0x8000 >> 16 & 0xFFFF, lambda a: (a & 0xFFFF) - (a & 0x8000) * 2                                    # for lui + addiu
def page4():
    """PAGE4 with its check byte also over bytes 6Bh-6Dh, which are 0 there."""
    old = "    lbu   $t2, 0x6a($a0)\n    andi  $s1, $s1, 0xff\n"; assert P4.SRC.count(old) == 1; keep = P4.SRC
    P4.SRC = keep.replace(old, "".join("    lbu   $t2, 0x%x($a0)\n    addu  $s1, $s1, $t2\n" % k for k in (0x6B, 0x6C, 0x6D)) + old)
    try: return P4.build()
    finally: P4.SRC = keep
def changed():
    out = P4.changed(); out.update({TEXT: "names", TEXT + 8: "names", ONE: "send", ALL: "send", BLOCK: "block", BLOCK + 4: "block"}); out.update({TP.ROWS + 20 * r + 4: "row" for r in ROWS}); return out
def build():
    raw, lab0, used = page4(); assert P4.CODE + used <= CODE + 0x40; img = bytearray(raw); start = APART or P4.CODE + used; at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; put = lambda a, v: struct.pack_into("<I", img, at(a), v); jal = P4.jal
    sym = dict(ASK=ASK, PEEK=TP.PEEK, BYTE=lab0["byte"], DI=DI, AGAIN=AGAIN, AFTER=AFTER, SAVE2=lab0["save2"], SEND2=lab0["send2"]); f = {"KEEPHI": hi(KEEP), "KEEPLO": lo(KEEP), "LOAD2HI": lab0["load2"] >> 16, "LOAD2LO": lab0["load2"] & 0xFFFF, "IMPORT2HI": lab0["import2"] >> 16, "IMPORT2LO": lab0["import2"] & 0xFFFF}
    def src(a):
        s = SRC
        for k, v in dict(f, LISTHI=a >> 16, LISTLO=a & 0xFFFF).items(): s = s.replace(k, str(v) if v < 0 else hex(v))
        return s.splitlines()
    n = len(D.assemble(src(start), start, dict(sym))[0]); code, lab = D.assemble(src(start + n), start, dict(sym)); assert len(code) == n; blob = code + bytes(STORED) + b"\0\0"; blob += b"\0" * (-len(blob) % 4); names = []
    for s in NAMES: names.append(start + len(blob)); s = s.encode(); blob += s + b"\0" * (4 - len(s) % 4)
    table = start + len(blob); blob += bytes(img[at(TABLE):at(TABLE) + 4 * FIRST]) + b"".join(struct.pack("<I", a) for a in names); assert start + len(blob) <= END and all(x == 0xFF for x in img[at(start):at(start) + len(blob)]), "area not free: %#x" % (start + len(blob)); img[at(start):at(start) + len(blob)] = blob
    count = {k: 0 for k in ("load2", "import2", "save2")}
    for x in range(BASE, BASE + 0x71000, 4):
        for a, b in (("load2", "load3"), ("import2", "import3"), ("save2", "save3")):
            if W(x) == jal(lab0[a]): put(x, jal(lab[b])); count[a] += 1
    assert count == dict(load2=4, import2=1, save2=5), count
    assert W(TP.SEND) == jal(lab0["send2"]); put(TP.SEND, jal(lab["send3"]))
    for x, name in ((ONE, "one"), (ALL, "every")): assert W(x) == jal(DI); put(x, jal(lab[name]))
    assert (W(BLOCK), W(BLOCK + 4)) == (0x24C60001, 0x2CDF003F), "block"; put(BLOCK, 2 << 26 | lab["block"] >> 2 & 0x3FFFFFF); put(BLOCK + 4, 0x24C60001)
    assert W(TEXT) == 0x3C0F9D07 and W(TEXT + 8) == 0x25E3E0B8, "names"; put(TEXT, 0x3C0F0000 | hi(table)); put(TEXT + 8, 0x25E30000 | table & 0xFFFF)
    for r in ROWS: a = TP.ROWS + 20 * r; assert (W(a), W(a + 4)) == (6, 57); put(a + 4, 63)
    return bytes(img), dict(lab0, **lab, table=table), len(blob)
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img); print("code %#x-%#x, sha256 %s" % (lab["one"], lab["one"] + n, hashlib.sha256(img).hexdigest()))
