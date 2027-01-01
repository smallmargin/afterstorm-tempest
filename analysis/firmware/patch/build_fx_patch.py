#!/usr/bin/env python3
"""Main OS 1.5.0.2 "FX" = LOOP (build_loop_patch.py) + Crush and Rate, 14 modulation destinations and a longer table of settings. Flashes nothing.

Oscillator screen of osc 3 or 4, page 5:  Crush | Rate | - | -        (for both sample oscillators of the sound; 0 = off)
  - Crush 0-14 = bits taken away, Rate 0-127 = 44.1 kHz down to 332 Hz.
The eight modulation paths of a sound: destinations 58-71 (stock uses 0-57):
  Osc 3 / Osc 4 / Osc 3+4, each with Start, End, Length, Loop; then Crush and Rate.
  - Worked out once per note, at its start: amount * source is added to the setting, as in the experiment MOD (build_mod_patch.py, with the
    list of sources). Start, End and Loop move by the whole range, Length too (off counts as the longest); a loop that is off stays off.
  - LFO 1 and 2 work while osc 4 is off, for one destination per sound: the one of the first path that has an LFO and a new destination.
The table and the memory:
  - The stock table of settings (0x9D0736EC, 158 rows of 20 bytes) is copied to free room and gets four more rows, 9Fh-A2h. The 29
    places that use it point to the copy. The old table stays: some stock code reads single rows of it. Rows A1h and A2h are free.
  - A sound's record in the settings memory is A0h bytes; stock, TRIM and LOOP use 00h-9Bh. The new rows live in the last four:
    9Fh in byte 9Fh, A0h-A2h in bytes 9Ch-9Eh. The three access routines (read, write, quick read) do that step.
Saved sound, 120 bits are free in it (all others change something when loaded):
  - No Crush, Rate or new destination: written exactly as by LOOP, and without loop, length and random as by TRIM.
  - Otherwise: 60h-63h trims, 65h-69h as LOOP, 6Ah-6Dh destination of paths 1-8 (four bits each, 0 = a stock one, n = 57 + n), Crush in bits
    4-7 of 5Fh, Rate in bits 4-7 of 7Fh and bit 7 of 65h, 66h, 67h (places in memory; a file has the bytes of each pair swapped). 64h = 5Ah + the sum of all these, 6Ah taken away instead of added: so a
    sound in one of the older formats never passes. In its stock place such a destination is written as Off, for older firmware.
  - TRIM and stock load such a sound with everything new off, LOOP too.
Repaired on the way: when a sound, beat or project goes out over MIDI, stock counts every filler byte of the last group twice
  (0x9D0434F0). The upper bits of the last bytes then arrive in the wrong place: one bit of setting 92h, and here one of Rate. One
  instruction less (0x9D043518) puts it right; the length of the message stays the same.
Note start: Crush as controller 6Ah, Rate as 6Bh, after the program change, which switches both off in the SAM.
Needs the FLASH10 SAM firmware (build_sam_fx_patch.py). Older SAM firmware ignores the controllers.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import contextlib, hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from layout import put
import build_loop_patch as LP, build_mod_patch as MP
from build_loop_patch import *                              # the constants, for the tests
OUT = D.IMG_IN.replace("1.5.0.2.bin", "1.5.0.2.FX.bin"); OLDROWS, ROWS2, ROOM2 = TP.ROWS, *put((0x9D07D1E0, 0x9D07E000), (0x9D07C0A0, 0x9D07CE00)); PEEK = TP.PEEK
NEWIDS, NEWNAMES, NEWTOPS = (0x9F, 0xA0), ("Crush", "Rate"), (14, 127); BYTES = {0x9F: 0x9F, 0xA0: 0x9C, 0xA1: 0x9D, 0xA2: 0x9E}
SENDS = LP.SENDS + ((0x9F, 0x6A, 0, 2), (0xA0, 0x6B, 0, 0)); KNOBS2 = (0x9F, 0xA0, 0x9E, 0x9E); RECORD = 0xA0; FLUSH = 0x9D043518                     # 2 = three bits to the left
CODE2, END2, TABLES, TABLES_END = put((0x9D079FB0, 0x9D07A780, 0x9D07B8C0, 0x9D07C000), (0x9D07E870, 0x9D07F000, 0x9D07DF00, 0x9D07E180))                    # two more pieces of free room: modulation, and its names and tables
FIRST, NEWDEST = 58, tuple("Osc %s %s" % (o, w) for w in ("Start", "End", "Length", "Loop") for o in ("3", "4", "3+4")) + ("Crush", "Rate"); LAST = FIRST + len(NEWDEST) - 1; PATHS = MP.ROWS
DEST = bytes(2 * g + (o == 1) | (0x80 if o == 2 else 0) for g in range(4) for o in range(3)) + bytes((8, 9))      # destination -> slot, 80h = and the next one
# slot: setting, controller, oscillator | how << 4 (as in SENDS), highest, lowest, what 0 means (0 = 0, 1 = the highest, 2 = off, stays off), times, divided by
SLOTS = ((0x94, 0x66, 0x10, 255, 0, 0, 2, 1), (0x96, 0x66, 0x11, 255, 0, 0, 2, 1), (0x95, 0x68, 0x10, 255, 0, 0, 2, 1), (0x97, 0x68, 0x11, 255, 0, 0, 2, 1), (0x98, 0x6C, 0, 127, 1, 1, 1, 1),
         (0x99, 0x6C, 1, 127, 1, 1, 1, 1), (0x9B, 0x6E, 0x10, 255, 1, 2, 2, 1), (0x93, 0x6E, 0x11, 255, 1, 2, 2, 1), (0x9F, 0x6A, 0x20, 14, 0, 0, 1, 9), (0xA0, 0x6B, 0, 127, 0, 0, 1, 1))
SITES = (0x9d005750, 0x9d005774, 0x9d005b3c, 0x9d006874, 0x9d006898, 0x9d00c934, 0x9d012418, 0x9d0125e0, 0x9d012704, 0x9d012e64, 0x9d0136cc, 0x9d0137f4, 0x9d0138bc, 0x9d013a28, 0x9d013b54,
         0x9d031c48, 0x9d033098, 0x9d03484c, 0x9d041bc0, 0x9d044cc4, 0x9d045890, 0x9d0459b4, 0x9d045ad0, 0x9d045ba8, 0x9d045d1c, 0x9d045e74, 0x9d045f0c, 0x9d046548, 0x9d047304)      # the low half; the high half is before it
STEP = """
# read (get), write (set) and quick read (peek) a setting: the rows A0h-A2h are kept in bytes 9Ch-9Eh of the record
xget:
    sltiu $t0, $a2, 0xa0
    bnez  $t0, xget1
    sltiu $t0, $a2, 0xa3
    beqz  $t0, xget1
    nop
    addiu $a2, $a2, -4
xget1:
    sll   $t3, $a0, 2
    j     GET2
    sll   $t2, $a1, 2
xset:
    sltiu $t0, $a2, 0xa0
    bnez  $t0, xset1
    sltiu $t0, $a2, 0xa3
    beqz  $t0, xset1
    nop
    addiu $a2, $a2, -4
xset1:
    sll   $t6, $a1, 2
    j     SET2
    sll   $t7, $a0, 2
xpeek:
    sltiu $t0, $a2, 0xa0
    bnez  $t0, xpeek1
    sltiu $t0, $a2, 0xa3
    beqz  $t0, xpeek1
    nop
    addiu $a2, $a2, -4
xpeek1:
    sll   $v0, $a0, 2
    j     PEEK2
    sll   $t9, $a1, 2
"""
FORMAT = """
# is the saved sound at a0 in the new format? v0 = 1 if so, v1 = the check byte it should have. Keeps a0 and a1
isnew:
    ori   $v1, $zero, 0x5a
    move  $t0, $zero
nsum:
    addu  $t1, $a0, $t0
    lbu   $t2, 0x60($t1)
    addiu $t3, $t0, -4             # 64h: the check byte itself
    beqz  $t3, nskip
    addiu $t3, $t0, -10            # 6Ah: taken away
    bnez  $t3, nadd
    nop
    subu  $t2, $zero, $t2
nadd:
    addu  $v1, $v1, $t2
nskip:
    addiu $t0, $t0, 1
    sltiu $t3, $t0, 14
    bnez  $t3, nsum
    lbu   $t2, 0x5f($a0)
    srl   $t2, $t2, 4
    addu  $v1, $v1, $t2
    lbu   $t2, 0x7f($a0)
    srl   $t2, $t2, 4
    addu  $v1, $v1, $t2
    andi  $v1, $v1, 0xff
    lbu   $t2, 0x64($a0)
    xor   $v0, $v1, $t2
    jr    $ra
    sltiu $v0, $v0, 1
# saved sound a0 -> buffer a1: trims and destinations of the new format. Keeps a0 and a1
mods:
    move  $t9, $ra
    jal   isnew
    nop
    beqz  $v0, oret
    move  $t0, $zero
otrim:
    addu  $t1, $a0, $t0
    lbu   $t2, 0x60($t1)
    addu  $t1, $a1, $t0
    sb    $t2, 0x94($t1)
    addiu $t0, $t0, 1
    sltiu $t1, $t0, 4
    bnez  $t1, otrim
    nop
    move  $t0, $zero               # path
    move  $t4, $a1
opath:
    srl   $t1, $t0, 1
    addu  $t1, $t1, $a0
    lbu   $t2, 0x6a($t1)
    andi  $t1, $t0, 1
    sll   $t1, $t1, 2
    srlv  $t2, $t2, $t1
    andi  $t2, $t2, 0xf
    beqz  $t2, onone
    sltiu $t1, $t2, NEWCOUNT
    beqz  $t1, onone
    addiu $t2, $t2, 57
    sb    $t2, 0x5e($t4)
onone:
    addiu $t0, $t0, 1
    sltiu $t1, $t0, 8
    bnez  $t1, opath
    addiu $t4, $t4, 3
oret:
    jr    $t9
    nop
# a sound was packed as by LOOP: a0 = project, a1 = sound, a2 = 128 bytes. Crush, Rate and new destinations, if there are any
more:
    addiu $sp, $sp, -0x30
    sw    $ra, 0x2c($sp)
    sw    $s0, 0x28($sp)
    sw    $s1, 0x24($sp)
    sw    $s2, 0x20($sp)
    sw    $s3, 0x1c($sp)
    sw    $s4, 0x18($sp)
    sw    $s5, 0x14($sp)
    move  $s2, $a2
    move  $s3, $a0
    move  $s4, $a1
    jal   GET
    ori   $a2, $zero, 0x9f
    andi  $s5, $v0, 0xf
    move  $a0, $s3
    move  $a1, $s4
    jal   GET
    ori   $a2, $zero, 0xa0
    andi  $v0, $v0, 0x7f
    sll   $v0, $v0, 8
    or    $s5, $s5, $v0            # Rate, Crush
    move  $s0, $zero               # path
    move  $s1, $zero               # the eight numbers
rnext:
    sll   $t0, $s0, 1
    addu  $a2, $t0, $s0
    addiu $a2, $a2, 0x5e
    move  $a0, $s3
    jal   GET
    move  $a1, $s4
    andi  $v0, $v0, 0xff
    addiu $t0, $v0, -57
    blez  $t0, rskip
    sll   $t1, $s0, 2
    sllv  $t0, $t0, $t1
    or    $s1, $s1, $t0
    ori   $t0, $zero, 19           # its stock place, six bits from bit 575 + 19 * path: Off
    mul   $t0, $t0, $s0
    addiu $t0, $t0, 575
    srl   $t1, $t0, 3
    addu  $t1, $t1, $s2
    andi  $t0, $t0, 7
    lbu   $t2, 0($t1)
    lbu   $t3, 1($t1)
    sll   $t3, $t3, 8
    or    $t2, $t2, $t3
    ori   $t3, $zero, 0x3f
    sllv  $t3, $t3, $t0
    and   $t3, $t3, $t2
    xor   $t2, $t2, $t3
    sb    $t2, 0($t1)
    srl   $t2, $t2, 8
    sb    $t2, 1($t1)
rskip:
    addiu $s0, $s0, 1
    sltiu $t0, $s0, 8
    bnez  $t0, rnext
    or    $t0, $s1, $s5
    beqz  $t0, rout                # nothing of it: stays as it is
    nop
    sb    $s1, 0x6a($s2)
    srl   $t0, $s1, 8
    sb    $t0, 0x6b($s2)
    srl   $t0, $s1, 16
    sb    $t0, 0x6c($s2)
    srl   $t0, $s1, 24
    sb    $t0, 0x6d($s2)
    sll   $t0, $s5, 4
    lbu   $t1, 0x5f($s2)
    andi  $t1, $t1, 0xf
    or    $t0, $t0, $t1
    sb    $t0, 0x5f($s2)
    srl   $t2, $s5, 8
    sll   $t0, $t2, 4
    lbu   $t1, 0x7f($s2)
    andi  $t1, $t1, 0xf
    or    $t0, $t0, $t1
    sb    $t0, 0x7f($s2)
    move  $t3, $s2
    ori   $t4, $zero, 3
    srl   $t2, $t2, 4
rbit:
    sll   $t0, $t2, 7
    lbu   $t1, 0x65($t3)
    or    $t0, $t0, $t1
    sb    $t0, 0x65($t3)
    addiu $t3, $t3, 1
    addiu $t4, $t4, -1
    bnez  $t4, rbit
    srl   $t2, $t2, 1
    jal   isnew
    move  $a0, $s2
    sb    $v1, 0x64($s2)
rout:
    lw    $ra, 0x2c($sp)
    lw    $s0, 0x28($sp)
    lw    $s1, 0x24($sp)
    lw    $s2, 0x20($sp)
    lw    $s3, 0x1c($sp)
    lw    $s4, 0x18($sp)
    lw    $s5, 0x14($sp)
    jr    $ra
    addiu $sp, $sp, 0x30
""".replace("NEWCOUNT", str(len(NEWDEST) + 1))
# ---- modulation: what goes to the voice processors, and the note start
def mod_source():
    """From MOD's text, with a list of slots in the place of start and length only."""
    m = MP.SRC; block = m[m.index("# the copy of a sound to a voice processor"):m.index("# load a saved sound (a0)")]
    block = change(block, "bits 1 and 2 = the word before had an LFO as source in its low or high byte\n", "bits 1 and 2 = the word before had an LFO as source in its low or high byte;\n# bits 3 to 6 = the destination (57 less) that has the LFO: the first one found\n")
    block = change(block, "    or    $a0, $a0, $v1\n    sb    $a0, 7($s2)\n", "    or    $a0, $a0, $v1\n    andi  $v1, $t9, 0x78\n    or    $a0, $a0, $v1\n    sb    $a0, 7($s2)\n")
    a = block.index("bnew: "); b = block.index("bout:\n"); block = block[:a] + """bnew:                              # Off, or for an LFO with osc 4 off: Osc 4 Level, to be asked for later
    beqz  $v1, bout
    andi  $v1, $t9, 1
    beqz  $v1, bout
    addiu $a0, $a0, -57
    sll   $a0, $a0, 3
    andi  $v1, $t9, 0x78
    beqz  $v1, bfirst
    nop
    bne   $v1, $a0, bout           # another destination has it
bfirst:
    lbu   $v1, 7($s2)
    or    $v1, $v1, $a0
    sb    $v1, 7($s2)
    or    $a1, $a1, $ra
""" + block[b:]
    a = m.index("mnolfo:\n"); b = m.index("    mflo  $t0\n", a); middle = change(m[a:b], "    lw    $v1, 0x20($sp)           # noise, random\n", "    lw    $v1, 0x38($sp)           # noise, random\n")
    return m[:m.index("# the copy of a sound to a voice processor")] + block + ("""
# voice task, note start: s2 = voice, s4 = its number. All messages as before, then what the modulation changes
send3:
    addiu $sp, $sp, -0x68
    sw    $ra, 0x60($sp)
    jal   SEND2
    sw    $a1, 0x5c($sp)
    sw    $a2, 0x58($sp)
    sw    $a3, 0x54($sp)
    sw    $s0, 0x50($sp)
    sw    $s1, 0x4c($sp)
    sw    $s3, 0x48($sp)
    sw    $s5, 0x44($sp)
    sw    $s6, 0x40($sp)
    sw    $zero, 0x3c($sp)         # destination + 1 that has the LFO
    addiu $t0, $sp, 0x10           # ten sums
    addiu $t1, $sp, 0x38
mzero:
    sw    $zero, 0($t0)
    addiu $t0, $t0, 4
    bne   $t0, $t1, mzero
    nop
chance:
    mfc0  $t0, $9                  # clock counter: one random value for this note
    lui   $t1, 0x9e37
    ori   $t1, $t1, 0x79b1
    mul   $t0, $t0, $t1
    srl   $t0, $t0, 25
    sw    $t0, 0x38($sp)
    move  $s0, $zero
mnext:
    lhu   $a0, -0x7e12($gp)        # project
    lbu   $a1, 0xc($s2)            # sound
    jal   PEEK
    addiu $a2, $s0, 0x5e
    andi  $v0, $v0, 0xff
    addiu $s1, $v0, -58
    sltiu $t0, $s1, %d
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
    lw    $t1, 0x3c($sp)
    bnez  $t1, mskip
    addiu $t1, $s1, 1
    b     mskip
    sw    $t1, 0x3c($sp)
""" % len(NEWDEST)) + middle + """    jal   madd
    mflo  $t0
mskip:
    addiu $s0, $s0, 3
    sltiu $t0, $s0, 24
    bnez  $t0, mnext
    lw    $t0, 0x3c($sp)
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
    lw    $s1, 0x3c($sp)
    addiu $s1, $s1, -1
    jal   madd
    sra   $t0, $v0, 24             # -127 to 127
mready:
    move  $s0, $zero               # slot
mout:
    sll   $t0, $s0, 2
    addu  $t0, $t0, $sp
    lw    $s6, 0x10($t0)
    beqz  $s6, mdone
    lui   $s5, SLOTHI
    ori   $s5, $s5, SLOTLO
    sll   $t0, $s0, 3
    addu  $s5, $s5, $t0
    lhu   $a0, -0x7e12($gp)
    lbu   $a1, 0xc($s2)
    jal   PEEK
    lbu   $a2, 0($s5)
    andi  $v0, $v0, 0xff
    bnez  $v0, mlimit
    lbu   $t3, 3($s5)              # highest
    lbu   $t4, 5($s5)              # what 0 means
    beqz  $t4, mlimit
    addiu $t4, $t4, -1
    bnez  $t4, mdone
    nop
    move  $v0, $t3
mlimit:
    lbu   $t4, 4($s5)              # lowest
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
    lbu   $t1, 2($s5)
    andi  $t1, $t1, 1
    sll   $a0, $s4, 1
    addu  $a0, $a0, $t1
    jal   BYTE
    ori   $a0, $a0, 0xb0
    lbu   $a0, 1($s5)
    lbu   $t1, 2($s5)
    srl   $t1, $t1, 4              # as in the list of sends
    beqz  $t1, mctl
    addiu $t1, $t1, -1
    bnez  $t1, mthree
    andi  $t2, $s1, 1
    addu  $a0, $a0, $t2
    b     mctl
    srl   $s1, $s1, 1
mthree:
    sll   $s1, $s1, 3
mctl:
    jal   BYTE
    nop
    jal   BYTE
    move  $a0, $s1
    ori   $t0, $zero, 0x8000
    sw    $t0, 0x6028($s3)
mdone:
    addiu $s0, $s0, 1
    sltiu $t0, $s0, 10
    bnez  $t0, mout
    lw    $ra, 0x60($sp)
    lw    $a1, 0x5c($sp)
    lw    $a2, 0x58($sp)
    lw    $a3, 0x54($sp)
    lw    $s0, 0x50($sp)
    lw    $s1, 0x4c($sp)
    lw    $s3, 0x48($sp)
    lw    $s5, 0x44($sp)
    lw    $s6, 0x40($sp)
    lbu   $t5, 0x20($s2)
    lbu   $t8, 0x16($s2)
    jr    $ra
    addiu $sp, $sp, 0x68
# add t0 (-127 to 127, pitch bend up to 380) to the sums of destination s1, in the frame of send3
madd:
    lui   $t1, DESTHI
    ori   $t1, $t1, DESTLO
    addu  $t1, $t1, $s1
    lbu   $t1, 0($t1)
    andi  $t2, $t1, 0x7f
    lui   $t3, SLOTHI
    ori   $t3, $t3, SLOTLO
    sll   $t4, $t2, 3
    addu  $t3, $t3, $t4
    lbu   $t4, 6($t3)
    mul   $t0, $t0, $t4
    lbu   $t4, 7($t3)
    div   $zero, $t0, $t4
    mflo  $t0
    sll   $t2, $t2, 2
    addu  $t3, $sp, $t2
    lw    $t4, 0x10($t3)
    addu  $t4, $t4, $t0
    sw    $t4, 0x10($t3)
    andi  $t1, $t1, 0x80
    beqz  $t1, mret
    lw    $t4, 0x14($t3)
    addu  $t4, $t4, $t0
    sw    $t4, 0x14($t3)
mret:
    jr    $ra
    nop
"""
def source():
    s = LP_source()
    # five pages: which one is drawn, and back to it before the page marks
    s = change(s, "    lbu   $t0, 0x139($a0)\n    ori   $t1, $zero, 3\n    bne   $t0, $t1, pdraw\n", "    lbu   $t0, 0x139($a0)\n    sltiu $t1, $t0, 3\n    bnez  $t1, pdraw\n")
    s = change(s, "    sw    $t2, 0xc($sp)\n    ori   $t3, $t2, 0xf ", "    sw    $t2, 0xc($sp)\n    sw    $t0, 8($sp)\n    ori   $t3, $t2, 0xf ")
    five = "".join("    ori   $t0, $zero, %#x\n    sw    $t0, %#x($a0)\n" % z for z in zip(KNOBS2, (0x15C, 0x160, 0x164, 0x168)))
    s = change(s, "    andi  $t2, $t2, 4              # as in stock: osc 3 before osc 4\n", "    lw    $t0, 8($sp)\n    ori   $t1, $zero, 4\n    bne   $t0, $t1, pthree\n    nop\n" + five + "    b     pset\n    nop\npthree:\n    andi  $t2, $t2, 4              # as in stock: osc 3 before osc 4\n")
    a = s.index("tail:\n"); b = s.index("tmark:\n"); s = s[:a] + """tail:
    lw    $t0, 0x15c($a0)          # the first knob: Crush = page 5
    ori   $t1, $zero, 0x9f
    beq   $t0, $t1, tback
    ori   $t2, $zero, 4
    lw    $t0, 0x160($a0)          # Trim End of osc 3 or 4 in the second place = page 4
    andi  $t0, $t0, 0xfd
    ori   $t1, $zero, 0x95
    bne   $t0, $t1, tmark
    ori   $t2, $zero, 3
tback:
    sb    $t2, 0x139($a0)
    lw    $t0, 0xc($sp)            # the frame of "page": the oscillators that are really chosen
    sw    $t0, 8($a0)
""" + s[b:]
    # load: the trims and destinations into the buffer, the rest from "fetch" into the settings memory
    s = change(s, "    lw    $a1, 0x14($sp)\n    subu  $t0, $a1, $a0\n", "    jal   mods\n    lw    $a1, 0x14($sp)\n    subu  $t0, $a1, $a0\n")
    s = change(s, "    sw    $a1, 0x14($sp)\n    lw    $t0, 0x148($fp) ", "    sw    $a1, 0x14($sp)\n    lw    $a0, 0x18($sp)\n    jal   mods\n    lw    $a1, 0x14($sp)\n    lw    $t0, 0x148($fp) ")
    s = change(s, "    beqz  $a0, fnone\n    ori   $s1, $zero, 0xa5\n", "    beqz  $a0, fnone\n    sw    $zero, 0x10($sp)\n    jal   isnew\n    ori   $s1, $zero, 0xa5\n    bnez  $v0, fgood\n    sw    $v0, 0x10($sp)\n")
    s = change(s, "    addu  $t0, $s3, $s0\n    lbu   $a3, 0x65($t0)\nfput:\n", "    addu  $t0, $s3, $s0\n    lbu   $a3, 0x65($t0)\n    sltiu $t0, $s0, 3              # the upper bit of the first three is part of Rate\n    beqz  $t0, fput\n    nop\n    andi  $a3, $a3, 0x7f\nfput:\n")
    s = change(s, "    bnez  $t0, fnext\n    lw    $ra, 0x24($sp)\n", """    bnez  $t0, fnext
    lw    $t0, 0x10($sp)
    beqz  $t0, fcrush
    move  $a3, $zero
    lbu   $a3, 0x5f($s3)
    srl   $a3, $a3, 4
fcrush:
    addiu $a2, $s2, 0x9f
    move  $a0, $zero
    jal   SET
    move  $a1, $zero
    lw    $t0, 0x10($sp)
    beqz  $t0, frates
    move  $a3, $zero
    lbu   $a3, 0x7f($s3)
    srl   $a3, $a3, 4
    lbu   $t0, 0x65($s3)
    andi  $t0, $t0, 0x80
    srl   $t0, $t0, 3
    or    $a3, $a3, $t0
    lbu   $t0, 0x66($s3)
    andi  $t0, $t0, 0x80
    srl   $t0, $t0, 2
    or    $a3, $a3, $t0
    lbu   $t0, 0x67($s3)
    andi  $t0, $t0, 0x80
    srl   $t0, $t0, 1
    or    $a3, $a3, $t0
frates:
    addiu $a2, $s2, 0x9c
    move  $a0, $zero
    jal   SET
    move  $a1, $zero
    move  $a3, $zero               # the two spare ones
    addiu $a2, $s2, 0x9d
    move  $a0, $zero
    jal   SET
    move  $a1, $zero
    move  $a3, $zero
    addiu $a2, $s2, 0x9e
    move  $a0, $zero
    jal   SET
    move  $a1, $zero
    lw    $ra, 0x24($sp)
""")
    # save: as LOOP, then in the new format if it is needed
    s = change(s, "s2done:\n", "s2done:\n    lw    $a0, 0x20($sp)\n    lw    $a1, 0x1c($sp)\n    jal   more\n    lw    $a2, 0x18($sp)\n")
    # note start: 0 = as it is, 1 = eight bits, 2 = three bits to the left
    s = change(s, "    beqz  $t1, s3put\n    andi  $t2, $s1, 1\n", "    beqz  $t1, s3put\n    addiu $t1, $t1, -1\n    bnez  $t1, s3three\n    andi  $t2, $s1, 1\n")
    s = change(s, "    srl   $s1, $s1, 1\ns3put:\n", "    b     s3put\n    srl   $s1, $s1, 1\ns3three:\n    sll   $s1, $s1, 3\ns3put:\n")
    return s + FORMAT + STEP.replace("GET2", "%#x" % (TP.GET + 8)).replace("SET2", "%#x" % (P4.SET + 8)).replace("PEEK2", "%#x" % (PEEK + 8))
LP_source = LP.source
@contextlib.contextmanager
def instead():
    keep = LP.source, LP.SENDS, P4.LIMITS; LP.source, LP.SENDS, P4.LIMITS = source, SENDS, {a: RECORD for a in P4.LIMITS}
    try: yield
    finally: LP.source, LP.SENDS, P4.LIMITS = keep
def highs(img):
    """The lui that belongs to each place."""
    W = lambda a: struct.unpack_from("<I", img, a - BASE)[0]; out = {}
    for s in SITES:
        w = W(s); assert w >> 26 == 9 and w & 0xFFFF == 0x36EC, hex(s); r = w >> 21 & 31; k = s - 4
        while W(k) != 0x3C000000 | r << 16 | 0x9D07: k -= 4; assert s - k < 0x80, hex(s)
        out[s] = k
    return out
def build():
    with instead(): raw, lab, n = LP.build()
    img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; put = lambda a, v: struct.pack_into("<I", img, at(a), v)
    rows = bytearray(img[at(OLDROWS):at(OLDROWS) + 20 * 0x9F]); names, text = [], b""; first = ROWS2 + 20 * 0xA3
    for s in NEWNAMES: names.append(first + len(text)); s = s.encode(); text += s + b"\0" * (4 - len(s) % 4)
    for i in range(0x9F, 0xA3): k = NEWIDS.index(i) if i in NEWIDS else None; rows += struct.pack("<5I", 7, NEWTOPS[k], 0, names[k], names[k]) if k is not None else rows[20 * 0x9E:20 * 0x9F]
    blob = bytes(rows) + text; assert ROWS2 + len(blob) <= ROOM2 and all(x == 0xFF for x in img[at(ROWS2):at(ROWS2) + len(blob)]), "area not free"; img[at(ROWS2):at(ROWS2) + len(blob)] = blob
    for i in range(0x9C, 0xA0): assert struct.unpack_from("<I", blob, 20 * i + 8)[0] == 0, "default not 0"      # "new sound" writes these defaults to the bytes of the new rows
    hi, lo = ROWS2 + 0x8000 >> 16, ROWS2 & 0xFFFF
    for s, k in highs(img).items(): put(k, W(k) & 0xFFFF0000 | hi); put(s, W(s) & 0xFFFF0000 | lo)
    j = lambda a: 2 << 26 | a >> 2 & 0x3FFFFFF
    for a, stock, to in ((TP.GET, (0x00045880, 0x00055080), "xget"), (P4.SET, (0x00057080, 0x00047880), "xset")): assert (W(a), W(a + 4)) == stock, (hex(a), hex(W(a)), hex(W(a + 4))); put(a, j(lab[to])); put(a + 4, 0)
    assert (W(PEEK), W(PEEK + 4)) == (0x00041080, 0x0005C880); put(PEEK, j(lab["xpeek"])); put(PEEK + 4, 0)
    assert img[at(PAGES):at(PAGES) + 2] == b"\3\3"; img[at(PAGES):at(PAGES) + 2] = b"\4\4"
    assert W(FLUSH) == 0xA78280FA, hex(W(FLUSH)); put(FLUSH, 0)      # the filler routine counts itself
    # modulation
    count = len(NEWDEST); place = TABLES; blob = bytes(img[at(MP.TABLE):at(MP.TABLE) + 4 * FIRST]); names = []; text = b""; table = place; dest = table + 4 * (FIRST + count); slots = dest + len(DEST) + 2; first = slots + 8 * len(SLOTS); assert slots % 4 == 0 == (dest | table) % 4
    for s in NEWDEST: names.append(first + len(text)); s = s.encode(); text += s + b"\0" * (4 - len(s) % 4)
    blob += b"".join(struct.pack("<I", a) for a in names) + DEST + bytes(2) + b"".join(bytes(r) for r in SLOTS) + text; assert place + len(blob) <= TABLES_END and all(x == 0xFF for x in img[at(place):at(place) + len(blob)]), "area not free"; img[at(place):at(place) + len(blob)] = blob
    t = mod_source()
    for k, v in (("KEEPHI", MP.hi(MP.KEEP)), ("KEEPLO", MP.lo(MP.KEEP)), ("DESTHI", dest >> 16), ("DESTLO", dest & 0xFFFF), ("SLOTHI", slots >> 16), ("SLOTLO", slots & 0xFFFF)): t = t.replace(k, str(v) if v < 0 else hex(v))
    sym = dict(ASK=MP.ASK, PEEK=PEEK, BYTE=lab["byte"], DI=MP.DI, AGAIN=MP.AGAIN, AFTER=MP.AFTER, SEND2=lab["send2"]); src = lambda a: t.replace("LISTHI", hex(a >> 16)).replace("LISTLO", hex(a & 0xFFFF)).splitlines()
    size = len(D.assemble(src(CODE2), CODE2, dict(sym))[0]); code, lab2 = D.assemble(src(CODE2 + size), CODE2, dict(sym)); assert len(code) == size; code += bytes(MP.STORED); assert CODE2 + len(code) <= END2 and all(x == 0xFF for x in img[at(CODE2):at(CODE2) + len(code)]), "area not free: %#x" % (CODE2 + len(code)); img[at(CODE2):at(CODE2) + len(code)] = code
    jal = P4.jal; assert W(TP.SEND) == jal(lab["send2"]); put(TP.SEND, jal(lab2["send3"]))
    for x, name in ((MP.ONE, "one"), (MP.ALL, "every")): assert W(x) == jal(MP.DI); put(x, jal(lab2[name]))
    assert (W(MP.BLOCK), W(MP.BLOCK + 4)) == (0x24C60001, 0x2CDF003F), "block"; put(MP.BLOCK, j(lab2["block"])); put(MP.BLOCK + 4, 0x24C60001)
    assert W(MP.TEXT) == 0x3C0F9D07 and W(MP.TEXT + 8) == 0x25E3E0B8, "names"; put(MP.TEXT, 0x3C0F0000 | MP.hi(table)); put(MP.TEXT + 8, 0x25E30000 | table & 0xFFFF)
    for r in PATHS:
        for a in (OLDROWS + 20 * r, ROWS2 + 20 * r): assert (W(a), W(a + 4)) == (6, 57); put(a + 4, LAST)
    used = dict(page=CODE + n, modulation=CODE2 + len(code), tables=place + len(blob), rows=ROWS2 + len(rows) + sum(4 * (len(q) // 4 + 1) for q in NEWNAMES))
    return bytes(img), dict(lab, **lab2, used=used), n
def changed():
    with instead(): out = LP.changed()
    out[FLUSH] = "MIDI end"; out.update({MP.TEXT: "names", MP.TEXT + 8: "names", MP.ONE: "send", MP.ALL: "send", MP.BLOCK: "block", MP.BLOCK + 4: "block"}); out.update({OLDROWS + 20 * r + 4: "row" for r in PATHS})
    stock = open(D.IMG_IN, "rb").read()
    for s, k in highs(stock).items(): out[s] = out[k] = "table"
    for a in (TP.GET, P4.SET, PEEK): out[a] = out[a + 4] = "access"
    return out
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img); print("ends: %s; sha256 %s" % (", ".join("%s %#x" % z for z in lab["used"].items()), hashlib.sha256(img).hexdigest()))
