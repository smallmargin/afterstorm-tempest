#!/usr/bin/env python3
"""Main OS LENLINE = ROOM (build_room_patch.py) + a line for Length on the Sample page's waveform. Flashes nothing.

The sound ends at Trim End or after its Length, whichever comes first (the sample chip decides the same way). The picture shows it:
  the earlier of the two is the bright end line, and the wave is dim from there on
  the other one stays as a faint line in the dim part, so that a knob that does nothing just now still shows where it is
  the dashed line (Loop Start) divides the part that is left, as in the chip
Length counts from Trim Start, so its line moves with that knob too. No line for Length when it is Off, when it reaches past the picture's
end, when Trim Start and Trim End have crossed, or when the picture does not say how long the sound is (made by an early version of the sound tool).

How long the sound is: hidden in the picture (tools/tempest_sounds.py: duration, hide). A word of 32 bits; a bit is the sum of the
lowest bits of eight levels. High half: E << 8 | f, low half the same with 5AA5h over it as the check. E = the first Length setting not shorter than
the sound, f = how much longer, in 2048ths. A Length step is 1.0665 times the one before; one step down is here 15/16, 0.01 % off.
So the line lies (256 + f/8) * (15/16)^(E - Length) columns behind Trim Start.

One word changes in place: the call of `wave` in WAVE's `wfirst` goes to `wlen`. One piece of new code in the room ROOM made. No RAM.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_room_patch as RM
from build_room_patch import *                             # the constants, for the tests
from build_wave_patch import fix, hi, lo
OUT = RM.OUT.replace("ROOM.bin", "ROOM.LENLINE.bin"); FAINT, CHECK, LENS = 6, 0x5AA5, 0x98
SRC = """
# in the place of `wave`: a0 Trim Start, a1 Trim End, a2 Loop Start; s2 beat, s3 sound, s5 = 0 for osc 3, 2 for osc 4
wlen:
    addiu $sp, $sp, -0x28
    sw    $ra, 0x24($sp)
    sw    $a0, 0x18($sp)
    sw    $a1, 0x14($sp)
    sw    $a2, 0x10($sp)
    addiu $t0, $zero, -1
    sw    $t0, 0x1c($sp)           # the column of the faint line: none so far
    move  $a0, $s2
    move  $a1, $s3
    srl   $t0, $s5, 1
    jal   GET
    addiu $a2, $t0, LENS           # 98h Length of osc 3, 99h of osc 4
    andi  $t3, $v0, 0x7f
    lw    $a0, 0x18($sp)
    lw    $a1, 0x14($sp)
    beqz  $t3, wlgo                # Off
    lw    $a2, 0x10($sp)
    lui   $t8, CHI                 # the hidden word
    addiu $t8, $t8, CPIC
    lui   $t6, 0x1111
    ori   $t6, $t6, 0x1111
    move  $t4, $zero
    ori   $t5, $zero, 32
wlx:
    lw    $t0, 0($t8)
    and   $t0, $t0, $t6
    srl   $t1, $t4, 31
    sll   $t4, $t4, 1
    or    $t4, $t4, $t1
    xor   $t4, $t4, $t0
    addiu $t5, $t5, -1
    bnez  $t5, wlx
    addiu $t8, $t8, 4
    srl   $t0, $t4, 16
    andi  $t1, $t4, 0xffff
    xor   $t1, $t1, $t0
    ori   $t2, $zero, CHECK
    bne   $t1, $t2, wlgo           # a picture without it
    srl   $t1, $t0, 8
    subu  $t1, $t1, $t3            # steps that this Length is shorter
    bltz  $t1, wlgo                # longer than the sound
    andi  $t0, $t0, 0xff
    sll   $t0, $t0, 9
    lui   $t2, 0x10
    addu  $t0, $t0, $t2            # columns, twelve bits behind the point
wlm:
    beqz  $t1, wlk
    srl   $t2, $t0, 4
    subu  $t0, $t0, $t2
    b     wlm
    addiu $t1, $t1, -1
wlk:
    addiu $t0, $t0, -1
    srl   $t0, $t0, 12
    addu  $t0, $t0, $a0            # the last column that Length lets sound
    sltiu $t1, $t0, 256
    beqz  $t1, wlgo
    ori   $t2, $zero, 255
    subu  $t2, $t2, $a1            # the last that Trim End lets sound
    sltu  $t1, $t2, $a0
    bnez  $t1, wlgo                # the points have crossed
    sltu  $t1, $t0, $t2
    beq   $t0, $t2, wlgo
    nop
    beqz  $t1, wlgo
    sw    $t0, 0x1c($sp)           # Trim End comes first: Length is the faint one
    sw    $t2, 0x1c($sp)           # Length comes first
    ori   $t1, $zero, 255
    subu  $a1, $t1, $t0
wlgo:
    jal   wave
    nop
    lw    $t5, 0x1c($sp)
    bltz  $t5, wlout
    lui   $t9, TOPHI
    addiu $t9, $t9, TOPLO
    addu  $t5, $t5, $t9
    ori   $t4, $zero, FAINT
    ori   $t6, $zero, 256
    jal   wline
    ori   $t7, $zero, ROWS
wlout:
    lw    $ra, 0x24($sp)
    jr    $ra
    addiu $sp, $sp, 0x28
"""
def build():
    raw, lab, n = RM.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; jal = lambda to: 3 << 26 | to >> 2 & 0x3FFFFFF; w = lab["wave"]
    site = next(a for a in range(w["wfirst"], w["wfirst"] + 0x80, 4) if W(a) == jal(w["wave"])); assert W(site + 4) == 0x00102A02, hex(W(site + 4))      # srl $a1, $s0, 8
    a, size = PLACES[1]; assert all(b == 0xFF for b in img[at(a):at(a) + size])
    sym = dict(CHI=hi(CACHE), CPIC=lo(CACHE + 0x20), TOPHI=hi(SCREEN + 256 * TOPROW), TOPLO=lo(SCREEN + 256 * TOPROW), FAINT=str(FAINT), ROWS=str(ROWS), CHECK="%#x" % CHECK, LENS="%#x" % LENS)
    code, z = D.assemble(fix(SRC, sym).splitlines(), a, dict(GET=lab["touch"]["GET"], wave=w["wave"], wline=w["wline"])); assert len(code) <= size
    img[at(a):at(a) + len(code)] = code; struct.pack_into("<I", img, at(site), jal(z["wlen"]))
    return bytes(img), dict(lab, lenline={k: z[k] for k in ("wlen", "wlx", "wlm", "wlk", "wlgo", "wlout")}, lenline_sites={site: jal(z["wlen"])}, lenline_places={"wlen": (a, len(code))}), n
def changed(): out = RM.changed(); out.update({a: "lenline" for a in build()[1]["lenline_sites"]}); return out
if __name__ == "__main__":
    assert not os.environ.get("POSPLAIN"); img, lab, n = build(); open(OUT, "wb").write(img); a, size = lab["lenline_places"]["wlen"]
    print("%d bytes at %X, %d left there; word changed in place: %s; sha256 %s" % (size, a, PLACES[1][1] - size, " ".join("%X" % s for s in lab["lenline_sites"]), hashlib.sha256(img).hexdigest()))
