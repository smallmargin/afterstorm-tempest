#!/usr/bin/env python3
"""Main OS FILTER = SWING (build_swing_patch.py) + the filter of osc 3 and 4: knobs, saving, modulation. Flashes nothing. Needs the sample chip FLASH25.

Oscillator screen of osc 3 or 4, page 6:  Filter | Cutoff | Resonance | Filter Osc      (one filter setting for a sound, for one or both oscillators)
  Filter      Off, LP 12, LP 24, HP 12, HP 24, BP 12, BP 24; from the next note
  Cutoff      0-127, 127 = fully open for a low-pass; Resonance 0-15; both also while a note sounds
  Filter Osc  3+4, 3, 4; from the next note
Two more modulation destinations, "Osc Cutoff" (72) and "Osc Resonance" (73), with every source and in every way Crush and Rate have: LFOs and
envelopes during the note (osc 4 off), pressure, wheels, sliders, several paths from one source, assigning with Mod Paths held, line and moving block.
A full amount moves Cutoff by its whole range, Resonance too.

A knob turned in an empty column of a page wrote a 0 into byte 9Eh; it writes nothing now.

In memory: the two spare bytes of a sound's record, 9Dh and 9Eh. Setting rows A1h Cutoff, A2h Resonance, A3h Filter, A4h Filter Osc are parts of them:
  9Dh bits 0-6 = 127 - Cutoff (so 0, the value of every sound made so far, is fully open), bit 7 = osc 3 not filtered
  9Eh bits 0-3 Resonance, bits 4-6 Filter, bit 7 = osc 4 not filtered
A saved sound: as before when both bytes are 0 and no path leads to 72 or 73. Otherwise the format "filter":
  - The check 64h is made with 96h in the place of 5Ah; 60h-63h, 65h-69h, 5Fh and 7Fh as in FX. 6Ch and 6Dh = the two bytes, 6Ah and 6Bh = 0.
  - Our destinations need the 32 bits of 6Ah-6Dh no more. They stand in the path's own bits, in combinations that DSI's firmware loads as Off
    target t = destination - 58; t < 6: destination 58 + t; else k = (t - 6) * 23 + source, source 23 + k / 58, destination k % 58.
  - Firmware before this one loads such a sound without its modulations to our destinations, Crush, Rate and the filter.
To the chip (channel 2v osc 3, 2v + 1 osc 4): Bn 4A cutoff, Bn 47 kind * 16 + resonance; at a note start only with a filter (the program change
before it switches the chip's off), later only what has changed. During a note the kind and the oscillators stay those of its start.
RAM: 24 bytes at A001DB80h, four a voice: kind << 4 | bits 0-1 Filter Osc, cutoff and resonance as sent, one free.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_swing_patch, layout
from build_swing_patch import *                            # the constants, for the tests
import build_swing_patch as SWING_, build_live_patch as LIVE_
OUT = SWING_.OUT.replace("SWING.bin", "SWING.FILTER.bin"); PLACE = (0x9D0736EC, 20 * 0x9F); FCELLS = 0xA001DB80; NEWROWS = (0xA1, 0xA2, 0xA3, 0xA4); FCHECK = 0x96 - 0x5A; LASTDEST = 73
KINDNAMES = ("Off", "LP 12", "LP 24", "HP 12", "HP 24", "BP 12", "BP 24", "-"); OSCNAMES = ("3+4", "3", "4", "-"); CHIPKIND = (0, 1, 5, 3, 7, 2, 6, 0)
ROWNAMES = ("Cutoff", "Resonance", "Filter", "Filter Osc"); DESTNAMES = ("Osc Cutoff", "Osc Resonance"); HIGHEST = (127, 15, 6, 2)
OLDTABLE, OLDCOUNT, TICKAT, FX_ROWS = 0x9D07B8C0, 72, 0x9D07DEB0, 0x9D07D1E0
GET8, SET8, PEEK_, STRCAT, TEXTPTR, TEXTOUT = 0x9D0444E8, 0x9D04445C, 0x9D04458C, 0x9D065FF4, 0x9D06F4E0, 0x9D004B34
SRC = """
# the byte a2 of a sound's record, without the steps for our rows
rawget:
    sll   $t3, $a0, 2
    j     GET8
    sll   $t2, $a1, 2
rawset:
    sll   $t6, $a1, 2
    j     SET8
    sll   $t7, $a0, 2
# a0 beat, a1 sound -> v0 = byte 9Dh | byte 9Eh << 8
fword:
    addiu $sp, $sp, -0x20
    sw    $ra, 0x1c($sp)
    sw    $a0, 0x18($sp)
    sw    $a1, 0x14($sp)
    jal   rawget
    ori   $a2, $zero, 0x9d
    andi  $v0, $v0, 0xff
    sw    $v0, 0x10($sp)
    lw    $a0, 0x18($sp)
    lw    $a1, 0x14($sp)
    jal   rawget
    ori   $a2, $zero, 0x9e
    andi  $v0, $v0, 0xff
    sll   $v0, $v0, 8
    lw    $t0, 0x10($sp)
    or    $v0, $v0, $t0
    lw    $ra, 0x1c($sp)
    jr    $ra
    addiu $sp, $sp, 0x20
# read a setting: our four rows are parts of the word
fget:
    addiu $t0, $a2, -0xa1
    sltiu $t1, $t0, 4
    beqz  $t1, ggold
    nop
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    jal   fword
    sw    $t0, 0x10($sp)
    lw    $t0, 0x10($sp)
    lw    $ra, 0x14($sp)
    beqz  $t0, gcut
    addiu $sp, $sp, 0x18
    addiu $t0, $t0, -1
    beqz  $t0, gres
    addiu $t0, $t0, -1
    beqz  $t0, gkind
    srl   $t1, $v0, 15             # osc 4 not filtered: 1, osc 3 not filtered: 2
    srl   $v0, $v0, 6
    andi  $v0, $v0, 2
    jr    $ra
    or    $v0, $v0, $t1
gcut:
    andi  $v0, $v0, 0x7f
    ori   $t1, $zero, 127
    jr    $ra
    subu  $v0, $t1, $v0
gres:
    srl   $v0, $v0, 8
    jr    $ra
    andi  $v0, $v0, 15
gkind:
    srl   $v0, $v0, 12
    jr    $ra
    andi  $v0, $v0, 7
ggold:
    j     XGET
    nop
# write a setting, a3 = value
fset:
    addiu $t0, $a2, -0xa1
    sltiu $t1, $t0, 4
    beqz  $t1, ssold
    nop
    addiu $sp, $sp, -0x28
    sw    $ra, 0x24($sp)
    sw    $a0, 0x20($sp)
    sw    $a1, 0x1c($sp)
    sw    $a3, 0x18($sp)
    jal   fword
    sw    $t0, 0x14($sp)
    lw    $t0, 0x14($sp)
    lw    $a3, 0x18($sp)
    bnez  $t0, ssnext
    addiu $t0, $t0, -1
    ori   $t1, $zero, 127          # Cutoff
    subu  $t1, $t1, $a3
    andi  $t1, $t1, 0x7f
    b     ssput
    andi  $v0, $v0, 0xff80
ssnext:
    bnez  $t0, ssnext2
    addiu $t0, $t0, -1
    andi  $t1, $a3, 15             # Resonance
    sll   $t1, $t1, 8
    b     ssput
    andi  $v0, $v0, 0xf0ff
ssnext2:
    bnez  $t0, ssosc
    andi  $t1, $a3, 7              # Filter
    sll   $t1, $t1, 12
    b     ssput
    andi  $v0, $v0, 0x8fff
ssosc:
    andi  $t1, $a3, 1              # Filter Osc: 1 = only osc 3, 2 = only osc 4
    sll   $t1, $t1, 15
    andi  $t2, $a3, 2
    sll   $t2, $t2, 6
    or    $t1, $t1, $t2
    andi  $v0, $v0, 0x7f7f
ssput:
    or    $v0, $v0, $t1
    sw    $v0, 0x10($sp)
    lw    $a0, 0x20($sp)
    lw    $a1, 0x1c($sp)
    andi  $a3, $v0, 0xff
    jal   rawset
    ori   $a2, $zero, 0x9d
    lw    $a0, 0x20($sp)
    lw    $a1, 0x1c($sp)
    lbu   $a3, 0x11($sp)
    jal   rawset
    ori   $a2, $zero, 0x9e
    lw    $ra, 0x24($sp)
    jr    $ra
    addiu $sp, $sp, 0x28
ssold:
    j     XSET
    nop
# the page: t0 = its index, a0 = the state, t2 = the chosen oscillators
fpage:
    ori   $t1, $zero, 4
    beq   $t0, $t1, fpfive
    ori   $t1, $zero, 5
    beq   $t0, $t1, fpsix
    ori   $t1, $zero, 0xa3
    j     PTHREE
    nop
fpfive:
    j     PFIVE
    nop
fpsix:
    sw    $t1, 0x15c($a0)
    ori   $t1, $zero, 0xa1
    sw    $t1, 0x160($a0)
    ori   $t1, $zero, 0xa2
    sw    $t1, 0x164($a0)
    ori   $t1, $zero, 0xa4
    j     PSET
    sw    $t1, 0x168($a0)
# before the page marks: t0 = the setting of the first knob
ftail:
    ori   $t1, $zero, 0xa3
    beq   $t0, $t1, ftback
    ori   $t2, $zero, 5
    ori   $t1, $zero, 0x9f
    beq   $t0, $t1, ftback
    ori   $t2, $zero, 4
    j     TAIL2
    nop
ftback:
    j     TBACK
    nop
# a value as text: s1 setting, s2 beat, s3 sound (a0-a2 the same); called in the place of the reading of the number
ftext:
    addiu $t0, $s1, -0xa3
    sltiu $t1, $t0, 2
    bnez  $t1, ftname
    nop
    j     TVAL
    nop
ftname:
    jal   GETS                     # (the caller's return address is not needed: names go on behind the number's text)
    nop
    addiu $t0, $s1, -0xa3
    sll   $t0, $t0, 3
    addu  $v0, $v0, $t0
    sll   $v0, $v0, 3              # eight bytes a name, eight names a setting
    lui   $a1, TEXTSHI
    addiu $a1, $a1, TEXTSLO
    addu  $a1, $a1, $v0
    lui   $a0, PTRHI
    lw    $a0, PTRLO($a0)
    jal   STRCAT
    nop
    j     TEXTOUT
    nop
# after the check of a saved sound: v0 = 1 if it is in FX's format, t2 = its check byte, v1 = what FX's would be -> v0 = 2: the format "filter"
isnew2:
    bnez  $v0, iout
    subu  $t3, $t2, $v1
    andi  $t3, $t3, 0xff
    addiu $t3, $t3, -FCHECK
    bnez  $t3, iout
    nop
    ori   $v0, $zero, 2
iout:
    jr    $ra
    nop
# loading, behind the trims: v0 = format, a0 = saved sound, a1 = t4 = buffer
fmods:
    addiu $t1, $v0, -2
    beqz  $t1, fpaths
    move  $t0, $zero
    j     OPATH
    nop
fpaths:
    ori   $t1, $zero, 19
    mul   $t1, $t1, $t0
    addiu $t1, $t1, 562
    srl   $t2, $t1, 3
    addu  $t2, $t2, $a0
    andi  $t1, $t1, 7
    lbu   $t3, 0($t2)
    lbu   $t5, 1($t2)
    sll   $t5, $t5, 8
    or    $t3, $t3, $t5
    lbu   $t5, 2($t2)
    sll   $t5, $t5, 16
    or    $t3, $t3, $t5
    lbu   $t5, 3($t2)
    sll   $t5, $t5, 24
    or    $t3, $t3, $t5
    srlv  $t3, $t3, $t1
    andi  $t5, $t3, 0x1f           # source
    srl   $t6, $t3, 13
    andi  $t6, $t6, 0x3f           # destination
    sltiu $t7, $t6, 58
    beqz  $t7, fplow
    addiu $t5, $t5, -23
    bltz  $t5, fpnext              # one of DSI's
    ori   $t7, $zero, 58
    mul   $t5, $t5, $t7
    addu  $t5, $t5, $t6
    ori   $t7, $zero, 23
    div   $zero, $t5, $t7
    mflo  $t6
    mul   $t7, $t6, $t7
    subu  $t5, $t5, $t7            # source
    sltiu $t7, $t6, 10
    beqz  $t7, fpnext              # more than we have
    addiu $t6, $t6, 64
    sb    $t5, 0x5c($t4)
fplow:
    sb    $t6, 0x5e($t4)
fpnext:
    addiu $t0, $t0, 1
    sltiu $t1, $t0, 8
    bnez  $t1, fpaths
    addiu $t4, $t4, 3
    j     ORET
    nop
# loading, the two bytes: in the frame of LOOP's `fetch`: 10h = format, s2 = place of the sound in the settings memory, s3 = saved sound
ffetch:
    lw    $t0, 0x10($sp)
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    addiu $t0, $t0, -2
    move  $a3, $zero
    bnez  $t0, ffset
    sw    $zero, 0x10($sp)
    lbu   $a3, 0x6d($s3)
    sw    $a3, 0x10($sp)
    lbu   $a3, 0x6c($s3)
ffset:
    addiu $a2, $s2, 0x9d
    move  $a0, $zero
    jal   rawset
    move  $a1, $zero
    lw    $a3, 0x10($sp)
    addiu $a2, $s2, 0x9e
    move  $a0, $zero
    jal   rawset
    move  $a1, $zero
    lw    $ra, 0x14($sp)
    jr    $ra
    addiu $sp, $sp, 0x18
# saving: a0 beat, a1 sound, a2 = the 128 bytes, packed as by LOOP
fmore:
    addiu $sp, $sp, -0x28
    sw    $ra, 0x24($sp)
    sw    $s0, 0x20($sp)
    sw    $s2, 0x1c($sp)
    sw    $s3, 0x18($sp)
    sw    $s4, 0x14($sp)
    move  $s2, $a2
    move  $s3, $a0
    jal   fword
    move  $s4, $a1
    bnez  $v0, fmyes
    sw    $v0, 0x10($sp)
    move  $s0, $zero
fmpath:
    move  $a0, $s3
    move  $a1, $s4
    jal   GETS
    addiu $a2, $s0, 0x5e
    andi  $v0, $v0, 0xff
    sltiu $t0, $v0, 72
    beqz  $t0, fmyes
    addiu $s0, $s0, 3
    sltiu $t0, $s0, 24
    bnez  $t0, fmpath
    nop
    move  $a0, $s3                 # nothing of the filter: as before
    move  $a1, $s4
    move  $a2, $s2
    lw    $ra, 0x24($sp)
    lw    $s0, 0x20($sp)
    lw    $s2, 0x1c($sp)
    lw    $s3, 0x18($sp)
    lw    $s4, 0x14($sp)
    j     MORE
    addiu $sp, $sp, 0x28
fmyes:
    move  $a0, $s3
    move  $a1, $s4
    move  $a2, $s2
    jal   fmform
    lw    $a3, 0x10($sp)
    lbu   $t0, 0x64($s2)
    addiu $t0, $t0, FCHECK
    sb    $t0, 0x64($s2)
    lw    $ra, 0x24($sp)
    lw    $s0, 0x20($sp)
    lw    $s2, 0x1c($sp)
    lw    $s3, 0x18($sp)
    lw    $s4, 0x14($sp)
    jr    $ra
    addiu $sp, $sp, 0x28
fmform:                            # the frame of FX's `more`: it ends there, with Crush, Rate and the check
    addiu $sp, $sp, -0x30
    sw    $ra, 0x2c($sp)
    sw    $s0, 0x28($sp)
    sw    $s1, 0x24($sp)
    sw    $s2, 0x20($sp)
    sw    $s3, 0x1c($sp)
    sw    $s4, 0x18($sp)
    sw    $s5, 0x14($sp)
    move  $s1, $a3
    jal   GETS
    ori   $a2, $zero, 0x9f
    andi  $s5, $v0, 0xf
    move  $a0, $s3
    move  $a1, $s4
    jal   GETS
    ori   $a2, $zero, 0xa0
    andi  $v0, $v0, 0x7f
    sll   $v0, $v0, 8
    or    $s5, $s5, $v0            # Rate, Crush
    move  $s0, $zero               # path
fmnext:
    sll   $t0, $s0, 1
    addu  $a2, $t0, $s0
    addiu $a2, $a2, 0x5e
    move  $a0, $s3
    jal   GETS
    move  $a1, $s4
    andi  $v0, $v0, 0xff
    addiu $t0, $v0, -58
    bltz  $t0, fmskip              # one of DSI's: it stands there
    sw    $t0, 0x10($sp)
    sll   $t0, $s0, 1
    addu  $a2, $t0, $s0
    addiu $a2, $a2, 0x5c
    move  $a0, $s3
    jal   GETS
    move  $a1, $s4
    andi  $t3, $v0, 0xff           # source
    lw    $t0, 0x10($sp)
    addiu $t2, $t0, 58             # destination
    sltiu $t1, $t0, 6
    bnez  $t1, fmput
    addiu $t0, $t0, -6
    ori   $t1, $zero, 23
    mul   $t0, $t0, $t1
    addu  $t0, $t0, $t3
    ori   $t1, $zero, 58
    div   $zero, $t0, $t1
    mflo  $t3
    mul   $t1, $t3, $t1
    subu  $t2, $t0, $t1
    addiu $t3, $t3, 23
fmput:
    sll   $t2, $t2, 13
    or    $t3, $t3, $t2
    ori   $t0, $zero, 19
    mul   $t0, $t0, $s0
    addiu $t0, $t0, 562
    srl   $t1, $t0, 3
    addu  $t1, $t1, $s2
    andi  $t0, $t0, 7
    sllv  $t3, $t3, $t0
    lui   $t4, 7
    ori   $t4, $t4, 0xe01f         # 5 bits of the source, 6 of the destination, 8 of the amount between them
    sllv  $t4, $t4, $t0
    ori   $t5, $zero, 4
fmbyte:
    lbu   $t0, 0($t1)
    and   $t2, $t0, $t4
    subu  $t0, $t0, $t2
    andi  $t2, $t3, 0xff
    or    $t0, $t0, $t2
    sb    $t0, 0($t1)
    srl   $t3, $t3, 8
    srl   $t4, $t4, 8
    addiu $t5, $t5, -1
    bnez  $t5, fmbyte
    addiu $t1, $t1, 1
fmskip:
    addiu $s0, $s0, 1
    sltiu $t0, $s0, 8
    bnez  $t0, fmnext
    nop
    sb    $zero, 0x6a($s2)
    sb    $zero, 0x6b($s2)
    sb    $s1, 0x6c($s2)
    srl   $t0, $s1, 8
    j     MOREEND
    sb    $t0, 0x6d($s2)
# LIVE's `core`: two more sums, at 70h and 74h of its frame (slots 24 and 25 for `madd`). t1 is set in the jump's delay slot
fzero:
    sw    $zero, 0x70($sp)
    sw    $zero, 0x74($sp)
    j     MZERO
    addiu $t0, $sp, 0x10
# behind the slot loop of `core`: t0 = 0 when it is through. s2 = voice, s4 = its number; s0, s1, s3, s5, s6 are free
fend:
    beqz  $t0, fsend
    lw    $s0, 0x64($sp)           # 0 = note start
    j     MOUT                     # (the loop's counter: see fback)
    nop
fsend:
    lui   $s5, CELLHI
    addiu $s5, $s5, CELLLO
    sll   $t0, $s4, 2
    addu  $s5, $s5, $t0
    lhu   $a0, -0x7e12($gp)
    lbu   $a1, 0xc($s2)
    jal   PEEKS
    ori   $a2, $zero, 0x9e
    andi  $s1, $v0, 0xff
    lhu   $a0, -0x7e12($gp)
    lbu   $a1, 0xc($s2)
    jal   PEEKS
    ori   $a2, $zero, 0x9d
    andi  $s6, $v0, 0xff
    bnez  $s0, flive
    srl   $t0, $s1, 4
    andi  $t0, $t0, 7
    lui   $t1, KINDSHI
    addiu $t1, $t1, KINDSLO
    addu  $t1, $t1, $t0
    lbu   $t1, 0($t1)
    sll   $t1, $t1, 4
    srl   $t2, $s1, 7
    or    $t1, $t1, $t2
    srl   $t2, $s6, 6
    andi  $t2, $t2, 2
    or    $t1, $t1, $t2
    sb    $t1, 0($s5)
flive:
    lbu   $t1, 0($s5)
    srl   $t1, $t1, 4
    beqz  $t1, fdone               # the note has no filter
    ori   $t3, $zero, 127
    andi  $t2, $s6, 0x7f
    subu  $t2, $t3, $t2
    lw    $t4, 0x70($sp)
    jal   flimit
    addu  $s6, $t2, $t4
    move  $s6, $v0                 # cutoff
    ori   $t3, $zero, 15
    andi  $t2, $s1, 15
    lw    $t4, 0x74($sp)
    move  $s1, $s6
    jal   flimit
    addu  $s6, $t2, $t4
    move  $s6, $v0                 # resonance
    lbu   $t1, 1($s5)
    lbu   $t2, 2($s5)
    sb    $s1, 1($s5)
    sb    $s6, 2($s5)
    beqz  $s0, fgo
    ori   $s3, $zero, 3
    subu  $t1, $t1, $s1
    sltu  $s3, $zero, $t1
    subu  $t2, $t2, $s6
    sltu  $t2, $zero, $t2
    sll   $t2, $t2, 1
    or    $s3, $s3, $t2            # bit 0: a new cutoff, bit 1: a new resonance
    beqz  $s3, fdone
    nop
fgo:
    lbu   $t0, 0($s5)
    srl   $t0, $t0, 4
    sll   $t0, $t0, 4
    or    $s6, $s6, $t0            # with the kind
    move  $s0, $zero               # oscillator
fosc:
    lbu   $t0, 0($s5)
    andi  $t0, $t0, 3
    beqz  $t0, fboth
    addiu $t1, $s0, 1
    bne   $t0, $t1, foff
fboth:
    andi  $t0, $s3, 1
    beqz  $t0, fnocut
    ori   $a1, $zero, 0x4a
    jal   fctl
    move  $a2, $s1
fnocut:
    andi  $t0, $s3, 2
    beqz  $t0, foff
    ori   $a1, $zero, 0x47
    jal   fctl
    move  $a2, $s6
foff:
    addiu $s0, $s0, 1
    sltiu $t0, $s0, 2
    bnez  $t0, fosc
    nop
fdone:
    j     MEXIT
    nop
flimit:                            # s6 between 0 and t3 -> v0
    bgez  $s6, flhigh
    move  $v0, $s6
    move  $v0, $zero
flhigh:
    slt   $t0, $t3, $v0
    beqz  $t0, flout
    nop
    move  $v0, $t3
flout:
    jr    $ra
    nop
fctl:                              # controller a1 = a2 for oscillator s0 of voice s4. 10h-18h of the frame are free by now
    sw    $ra, 0x10($sp)
    sw    $a1, 0x14($sp)
    sw    $a2, 0x18($sp)
    lui   $t1, 0xbf88
    ori   $t0, $zero, 0x8000
    sw    $t0, 0x6024($t1)         # select the chip
    sll   $a0, $s4, 1
    addu  $a0, $a0, $s0
    jal   BYTE
    ori   $a0, $a0, 0xb0
    jal   BYTE
    lw    $a0, 0x14($sp)
    jal   BYTE
    lw    $a0, 0x18($sp)
    lui   $t1, 0xbf88
    ori   $t0, $zero, 0x8000
    sw    $t0, 0x6028($t1)
    lw    $ra, 0x10($sp)
    jr    $ra
    nop
# DOT: setting s0 in voice s4; s2 = dot of the set value, s3 = highest value -> v0: how many dots away, v1 = 0: no block
fdot:
    addiu $t0, $s0, -0xa1
    sltiu $t1, $t0, 2
    bnez  $t1, fdown
    lui   $t1, CELLHI
    j     DSTOCK
    nop
fdown:
    addiu $t1, $t1, CELLLO
    sll   $t2, $s4, 2
    addu  $t1, $t1, $t2
    lbu   $t2, 0($t1)
    srl   $t2, $t2, 4
    beqz  $t2, fdnone
    move  $v1, $zero
    addu  $t1, $t1, $t0
    lbu   $t2, 1($t1)
    sll   $t2, $t2, 5
    div   $zero, $t2, $s3
    mflo  $v0
    subu  $v0, $v0, $s2
    ori   $v1, $zero, 1
fdnone:
    jr    $ra
    nop
# every knob ends here, a2 = the setting; t0 is TOUCH's. 9Eh is the empty column of a page: stock wrote a 0 into its byte, which is ours now
fknob:
    ori   $t1, $zero, 0x9e
    beq   $a2, $t1, fknone
    nop
    j     ASSIGN
    nop
fknone:
    jr    $ra
    nop
# DOT's `tick`: its first five instructions, because our last setting row lies on them
ftick:
    TICKHEAD
    j     TICK5
    nop
"""
SRC = SRC.replace("""    beqz  $t0, fsend
    lw    $s0, 0x64($sp)           # 0 = note start
    j     MOUT                     # (the loop's counter: see fback)
    nop
fsend:
""", """    beqz  $t0, fsend
    nop
    j     MOUT                     # s0 = the next slot
    nop
fsend:
    lw    $s0, 0x64($sp)           # 0 = note start
""")

def build():
    raw, lab, n = SWING_.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; sites = {}
    j = lambda to: 2 << 26 | to >> 2 & 0x3FFFFFF; jal = lambda to: 3 << 26 | to >> 2 & 0x3FFFFFF
    def put_(a, old, new): assert W(a) == old, ("not as read", hex(a), hex(W(a)), hex(old)); struct.pack_into("<I", img, at(a), new); sites[a] = new
    def pair(high, load, was, to):                          # an address made of two instructions: lui, then addiu or ori
        r, op = W(load) >> 21 & 31, W(load) >> 26; v = W(load) & 0xFFFF; assert W(high) >> 26 == 15 and W(high) >> 16 & 31 == r and op in (9, 13), hex(high)
        assert ((W(high) & 0xFFFF) << 16) + (v if op == 13 else (v ^ 0x8000) - 0x8000) == was, hex(high)
        put_(high, W(high), W(high) & 0xFFFF0000 | (to >> 16 if op == 13 else to + 0x8000 >> 16)); put_(load, W(load), W(load) & 0xFFFF0000 | to & 0xFFFF)
    L, dot, T, share = lab, lab["dot"], lab["touch"], lab["share"]; place, room = PLACE; assert all(x == 0xFF for x in img[at(place):at(place) + room]), "not free"
    tables = L["tables"]; MAP, ALLOLD, NAMEAT = tables["MAP"], tables["ALL"], tables["NAME"]; count = max(TARGET) + 1; assert ALLOLD == MAP + count and NAMEAT == ALLOLD + LASTDEST - 1
    # data first: 8-byte names, the kinds, ALL, the table of destinations and its new names
    blob = b"".join(x.encode().ljust(8, b"\0") for x in (*KINDNAMES, *OSCNAMES)); kinds = place + len(blob); blob += bytes(CHIPKIND); allnew = place + len(blob); blob += bytes(img[at(ALLOLD):at(NAMEAT)]) + bytes(2)
    blob = blob.ljust(len(blob) + 3 & ~3, b"\0"); text = b""; where = {}
    s = lambda a: bytes(img[at(a):img.index(b"\0", at(a))]); old = [W(OLDTABLE + 4 * i) for i in range(OLDCOUNT)]; table = place + len(blob); first = table + 4 * (OLDCOUNT + 2)
    def add(t): where.setdefault(t, first + len(text)); return where[t]
    ptr = []
    for i in range(OLDCOUNT + 2):
        if i < FIRST: ptr.append(old[i]); continue
        t = s(old[i]) if i < OLDCOUNT else DESTNAMES[i - OLDCOUNT].encode(); ptr.append(first + len(text)); text += t + b"\0" * (4 - len(t) % 4)
    rowname = []
    for t in (*(s(W(FX_ROWS + 20 * r + 12)) for r in (0x9F, 0xA0)), *(x.encode() for x in ROWNAMES)): rowname.append(first + len(text)); text += t + b"\0" * (4 - len(t) % 4)
    blob += b"".join(struct.pack("<I", a) for a in ptr) + text; base = place + len(blob); assert base % 4 == 0
    tick = [W(TICKAT + 4 * i) for i in range(5)]; assert dot["tick"] == TICKAT and all(w >> 26 in (0, 9, 15, 16, 35) for w in tick)     # lui, addiu, lw, mfc0, subu: no jumps among them
    t = SRC
    for k, v in (("TEXTS", place), ("KINDS", kinds), ("CELL", FCELLS), ("PTR", TEXTPTR)): t = t.replace(k + "HI", hex(v + 0x8000 >> 16)).replace(k + "LO", str((v & 0xFFFF ^ 0x8000) - 0x8000))
    t = t.replace("FCHECK", str(FCHECK)).replace("    TICKHEAD\n", "    nop\n" * 5)
    fetch = L["frates"] + 0x10                              # move $a3, 0; addiu $a2, $s2, 9Dh ...: FX clears the two spare bytes there
    names = dict(GET8=GET8, SET8=SET8, XGET=L["xget"], XSET=L["xset"], PTHREE=L["pthree"], PFIVE=L["page"] + 0x44, PSET=L["pset"], TAIL2=L["tail"] + 0x10, TBACK=L["tback"], TVAL=L["pos"]["tval"], GETS=L["GET"], STRCAT=STRCAT, TEXTOUT=TEXTOUT,
                 OPATH=L["opath"], ORET=L["oret"], MORE=L["more"], MOREEND=L["rbit"] - 0x38, MZERO=L["mzero"], MOUT=L["mout"], MEXIT=L["mexit"], PEEKS=PEEK_, BYTE=L["byte"], DSTOCK=dot["stock"], ASSIGN=T["assign"], TICK5=TICKAT + 20)
    code, z = D.assemble(t.splitlines(), base, dict(names)); code = bytearray(code); k = z["ftick"] - base; code[k:k + 20] = struct.pack("<5I", *tick)
    assert len(blob) + len(code) <= room, "%d bytes, %d there" % (len(blob) + len(code), room); img[at(place):at(place) + len(blob) + len(code)] = blob + code
    # settings: access, rows, what a turned knob does, the page
    put_(L["GET"], j(L["xget"]), j(z["fget"])); put_(L["SET"], j(L["xset"]), j(z["fset"]))
    for a in (0x9D074E70, 0x9D075070): put_(a, W(a), W(a) & 0xFC000000 | z["ftick"] >> 2 & 0x3FFFFFF)
    for r, k in ((0x9F, 0), (0xA0, 1)):
        for q in (12, 16): put_(FX_ROWS + 20 * r + q, W(FX_ROWS + 20 * r + q), rowname[k])
    for i, r in enumerate(NEWROWS):
        for q, v in enumerate((7, HIGHEST[i], 0, rowname[2 + i], rowname[2 + i])): a = FX_ROWS + 20 * r + 4 * q; put_(a, W(a), v)
    assert FX_ROWS + 20 * (NEWROWS[-1] + 1) == TICKAT + 20
    for r in PATHS: put_(FX_ROWS + 20 * r + 4, LAST, LASTDEST)
    assert layout.mark(img, *((at(LIVE_.EFFECT + 4 * r), 4) for r in NEWROWS[:2])) == "0767f7213bd5f75d", "one of these knobs does something already"
    for r in NEWROWS[:2]: struct.pack_into("<I", img, at(LIVE_.EFFECT + 4 * r), L["turn"]); sites[LIVE_.EFFECT + 4 * r] = L["turn"]
    a = P4.PAGES & ~3; w = W(a); b = bytearray(struct.pack("<I", w)); q = P4.PAGES - a; assert b[q:q + 2] == b"\4\4"; b[q:q + 2] = b"\5\5"
    if os.environ.get("PAGEOFF") != "1": put_(a, w, struct.unpack("<I", b)[0])      # PAGEOFF=1: page 6 stays unreachable, for tests that compare the arrows of page 5 with an older build
    a = L["page"] + 0x38; put_(a, 0x34090004, j(z["fpage"])); put_(a + 4, W(a + 4), 0); assert W(L["page"] + 0x44) == 0x3408009F
    a = L["tail"]; put_(a, 0x8C88015C, j(z["ftail"])); put_(a + 4, 0x3409009F, 0x8C88015C)
    put_(0x9D004B0C, jal(L["pos"]["tval"]), jal(z["ftext"]))
    put_(KNOB, j(T["assign"]), j(z["fknob"])); assert W(KNOB + 4) == 0x8F880000 | KEY
    # loading and saving
    put_(fetch, 0x00003821, jal(z["ffetch"])); put_(fetch + 4, 0x2646009D, 0); put_(fetch + 8, 0x00002021, 0x10000007); put_(fetch + 12, W(fetch + 12), 0)       # b over the rest of FX's two writes
    a = L["mods"] - 8; put_(a, 0x03E00008, j(z["isnew2"])); assert W(a + 4) == 0x2C420001
    a = L["opath"] - 8; put_(a, 0x00004021, j(z["fmods"])); assert W(a + 4) >> 16 in (0x00A0,) or W(a + 4) == 0x00A06021, hex(W(a + 4))
    a = L["s2done"] + 8; put_(a, jal(L["more"]), jal(z["fmore"]))
    # modulation
    pair(0x9D004240, 0x9D004244, OLDTABLE, table); pair(0x9D00504C, 0x9D005054, OLDTABLE, table); slots = OLDTABLE + 4 * OLDCOUNT + 16
    a = OLDTABLE + 4 * OLDCOUNT + 12; w = W(a); assert w >> 16 == 0; put_(a, w, w | 24 << 16 | 25 << 24)                                                          # destination 72, 73 -> "slot" 24, 25
    for k_, div in ((24, 1), (25, 8)): a = slots + 8 * k_; put_(a, W(a), NEWROWS[k_ - 24]); put_(a + 4, W(a + 4), 1 << 16 | div << 24)                           # times, divided by: a full amount = the whole range
    for a in range(OLDTABLE, OLDTABLE + 4 * OLDCOUNT, 4): put_(a, W(a), 0xFFFFFFFF)                                                                                # the old table of names is free again
    c = L["core"]; put_(c, 0x27BDFF90, 0x27BDFF80); put_(L["madd"] - 4, 0x27BD0070, 0x27BD0080); a = L["mzero"] - 8; put_(a, 0x27A80010, j(z["fzero"])); assert W(a + 4) == 0x27A90038
    a = L["mdone"] + 4; put_(a, 0x2E08000A, j(z["fend"])); put_(a + 4, W(a + 4), 0x2E08000A)
    a = L["mnext"] + 0x18; put_(a, 0x2E280000 | OLDCOUNT - FIRST, 0x2E280000 | LASTDEST + 1 - FIRST)
    k = [a for a in range(share["snext"], share["snext"] + 0x50, 4) if W(a) == 0x2E280000 | OLDCOUNT - FIRST]; assert len(k) == 1; put_(k[0], W(k[0]), 0x2E280000 | LASTDEST + 1 - FIRST)
    a = L["bmoves"] + 0x10; put_(a, 0x33230078, 0x332300F8); a = L["bsrc"] + 0x1C; put_(a, 0x33230079, 0x332300F9)                                                 # the destination with the LFO, less 57: five bits
    # assigning, lines, the moving block
    a = ALLOLD & ~3; b = bytearray(img[at(a):at(a) + 8]); b[ALLOLD - a:ALLOLD - a + 2] = bytes((72, 73)); [put_(a + q, W(a + q), struct.unpack_from("<I", b, q)[0]) for q in (0, 4) if b[q:q + 4] != img[at(a + q):at(a + q) + 4]]
    for a in (0x9D07DF24, 0x9D07E9F4, 0x9D07ED00): put_(a, W(a), W(a) & 0xFFFF0000 | 0xA3); assert sites[a] >> 26 == 11
    pair(0x9D07E490, 0x9D07E494, ALLOLD, allnew); pair(0x9D07ED5C, 0x9D07ED60, ALLOLD, allnew)
    k = [a for a in range(dot["value"], dot["wours"], 4) if W(a) == jal(dot["stock"])]; assert len(k) == 1; put_(k[0], W(k[0]), jal(z["fdot"]))
    own = {k_: v for k_, v in z.items() if k_ not in names}
    dot = dict(dot, tick=z["ftick"], tclock=z["ftick"] + 12)         # where the tests find them
    return bytes(img), dict(lab, dot=dot, filter=own, filter_sites=sites, filter_places={"names": (place, len(blob)), "code": (base, len(code))}, filter_table=table, filter_all=allnew, filter_room=room - len(blob) - len(code)), n
def changed(): out = SWING_.changed(); out.update({a: "filter" for a in build()[1]["filter_sites"]}); return out
if __name__ == "__main__":
    assert not {"POSPLAIN", "SWINGOFF", "PAGEOFF"} & set(os.environ); img, lab, n = build(); open(OUT, "wb").write(img); p = lab["filter_places"]
    print("%d bytes of names and tables at %X, %d of code at %X, %d left there; %d words changed in place; sha256 %s" % (p["names"][1], p["names"][0], p["code"][1], p["code"][0], lab["filter_room"], len(lab["filter_sites"]), hashlib.sha256(img).hexdigest()))
