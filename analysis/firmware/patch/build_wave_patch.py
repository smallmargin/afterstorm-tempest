#!/usr/bin/env python3
"""Main OS WAVE = LABEL.STREAM.FETCH + the waveform of the sound on the Sample page. Flashes nothing.

On the Sample page of osc 3 or 4 the four knob pictures give way to the sound's waveform across the whole screen:
  the part that sounds is bright, what Trim Start and Trim End cut away is dim
  a full line where the sound starts and one where it ends (each two dots taller than the wave)
  a dashed line where it repeats from, when Loop Start is not Off (Loop Start 1 = the whole part: the start line turns dashed)
  under the wave, in each knob's column: its value; when the knob is modulated, source and amount behind it in the small letters
  and under both the line with the moving dot, as before. The names of the knobs are in the top line, as before.
Turning a knob moves its line at once: every turn draws the page again (the stock code clears the screen and draws all four knobs).
A sound without a picture (a drum engine, a sound added before pictures were made, an older chip build) shows the four knobs as before.

Where the wave comes from: the sample chip. tools/tempest_sounds.py stores a picture of 256 levels for every sound in the flash
(`pictures`), and the chip build FLASH20 (build_sam_pict_patch.py) hands it out: F0 01 28 5A hh ll F7 with index 2000h + sound
number -> A5h, 128 bytes, sum. The Main OS cannot read the sample memory itself without moving the chip's read pointer under a
transfer. The picture of the sound last looked at is kept in RAM, so the chip is asked once for each sound, not for each drawing
(0.23 ms for a name; a picture is 130 bytes and a longer search: about 1 to 2 ms with interrupts off, like every exchange with the chip).
An older chip build answers a picture question with 32 bytes of "no name"; the exchange then runs into its limit (16,384 polls, about
8 ms). After three such failures in a row no picture is asked for until the next start.

One word changes in place: the call of the stock knob routine in TOUCH's `knob`. New code: nine pieces in zones of unused DSI
code (whole ones, and the ends of zones that earlier builds of ours begin in: nothing leads into those ends, see `tails`).
RAM: A001DA20h-A001DAC0h, between SWEEP's cells and the USB buffers: +0 mark 5743h, +2 sound number of the picture, +4 1 = there is a
picture, +5 failures in a row, +1Fh the chip's answer (A5h, picture from +20h, sum at +A0h). Start-up does not clear it; the mark tells.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, re, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_fetch_patch as FP, study_room
from build_fetch_patch import *                            # the constants, for the tests
SP = FP.SP; A, D = SP.A, SP.D; OUT = FP.OUT.replace("FETCH.bin", "FETCH.WAVE.bin"); STOCK = SP.STOCK
CACHE, MAGIC, BUDGET, GIVEUP = 0xA001DA20, 0x5743, 0x4000, 3
SCREEN, MIDROW, TOPROW, ROWS = 0xA0000A8C, 29, 19, 21      # the wave's middle row; the lines' first row and their height
INSIDE, OUTSIDE, LINE = 12, 3, 15                          # brightness (14 is DOT's own)
VROW, MROW, GAP = 40, 42, 3                                # rows of the value and of the modulation text behind it, dots between them; DOT's line is at 47-49
WIDTH, SETFONT, TEXT, SMALLFONT, BIGFONT = 0x9D064464, 0x9D063E70, 0x9D064358, 0x9D0780EC, 0x9D07857C
PICS = 0x2000
WKNOB = """
# in the place of the stock knob routine in TOUCH's `knob`: a0 x, a1 y, a2 name (or source and amount), a3 the value as text; value and
# limit at 0x10 and 0x14 of the caller's frame, 0x30 there: not 0 = modulated; s1 setting, s2 beat, s3 sound
wknob:
    addiu $t0, $s1, -0x93
    sltiu $t1, $t0, 9
    beqz  $t1, wstock
    lui   $t7, MAPHI
    addu  $t1, $t7, $t0
    lbu   $t0, MAPLO($t1)          # LABEL's table: knob 0-3, + 4 for osc 4; FFh = not a knob of the Sample page
    sltiu $t1, $t0, 8
    beqz  $t1, wstock
    andi  $t2, $t0, 4
    move  $t3, $zero
    addiu $t4, $gp, COLS           # the settings of the page's four columns
wcheck:                            # the Sample page: Trim Start, Trim End, Loop Start, Length of this oscillator, in that order. (The page
    lw    $t5, 0($t4)              # number does not tell: PAGE4 draws this page with the stock routine of another.)
    addiu $t5, $t5, -0x93
    sltiu $t6, $t5, 9
    beqz  $t6, wstock
    addu  $t5, $t5, $t7
    lbu   $t5, MAPLO($t5)
    or    $t6, $t2, $t3
    bne   $t5, $t6, wstock
    addiu $t3, $t3, 1
    sltiu $t6, $t3, 4
    bnez  $t6, wcheck
    addiu $t4, $t4, 4
    addiu $sp, $sp, -0x38
    sw    $ra, 0x34($sp)
    sw    $s0, 0x30($sp)
    sw    $s4, 0x2c($sp)
    sw    $s5, 0x28($sp)
    sw    $a0, 0x24($sp)
    sw    $a1, 0x20($sp)
    sw    $a2, 0x1c($sp)
    sw    $a3, 0x18($sp)
    move  $s4, $t0
    andi  $t1, $t0, 4              # the sound number of osc 3 is at 0Eh/0Fh, that of osc 4 six further
    srl   $t2, $t1, 1
    addu  $s5, $t1, $t2
    move  $a0, $s2
    move  $a1, $s3
    jal   GET
    addiu $a2, $s5, 0x0f           # high part
    sll   $s0, $v0, 7
    move  $a0, $s2
    move  $a1, $s3
    jal   GET
    addiu $a2, $s5, 0x0e           # low part
    andi  $a1, $s4, 3
    jal   wpic
    or    $a0, $s0, $v0
    j     wk2
    nop
wstock:
    j     DRAWKNOB
    nop
"""
WK2 = """
wk2:
    bnez  $v0, wshow
    andi  $t0, $s4, 3
    lw    $a0, 0x24($sp)           # no picture: the knob as always
    lw    $a1, 0x20($sp)
    lw    $a2, 0x1c($sp)
    lw    $a3, 0x18($sp)
    lw    $ra, 0x34($sp)
    lw    $s0, 0x30($sp)
    lw    $s4, 0x2c($sp)
    lw    $s5, 0x28($sp)
    j     DRAWKNOB
    addiu $sp, $sp, 0x38
wshow:
    beqz  $t0, wfirst              # the first knob (Trim Start) draws the wave
    srl   $t0, $s4, 1
    j     wk3
    nop
wfirst:
    andi  $s5, $t0, 2              # the settings: 94h 95h 9Bh for osc 3, 96h 97h 93h for osc 4
    move  $a0, $s2
    move  $a1, $s3
    jal   GET
    addiu $a2, $s5, 0x94           # Trim Start
    move  $s0, $v0
    move  $a0, $s2
    move  $a1, $s3
    jal   GET
    addiu $a2, $s5, 0x95           # Trim End
    andi  $v0, $v0, 0xff
    sll   $t0, $v0, 8
    andi  $s0, $s0, 0xff
    or    $s0, $s0, $t0
    sll   $t0, $s5, 2
    ori   $a2, $zero, 0x9b
    subu  $a2, $a2, $t0            # Loop Start
    move  $a0, $s2
    jal   GET
    move  $a1, $s3
    andi  $a2, $v0, 0xff
    andi  $a0, $s0, 0xff
    jal   wave
    srl   $a1, $s0, 8
    j     wk3
    nop
"""
WK3 = """
# the texts under the wave, in the knob's column: the value in the large font; behind it, when the knob is modulated, source and amount
# in the small one. Both together sit in the middle of the column, over the line with the moving dot
wk3:
    lw    $a0, 0x1c($sp)           # source and amount (0x30 of the knob routine's frame is not 0 then)
    lw    $t0, 0x68($sp)
    addiu $s5, $zero, -GAP
    beqz  $t0, wk4
    lui   $a1, SMALLHI
    jal   WIDTH
    addiu $a1, $a1, SMALLLO
    move  $s5, $v0
wk4:
    lw    $a0, 0x18($sp)           # the value
    lui   $a1, BIGHI
    jal   WIDTH
    addiu $a1, $a1, BIGLO
    move  $s4, $v0
    addu  $t0, $s4, $s5
    addiu $t0, $t0, GAP
    srl   $t0, $t0, 1
    lw    $t1, 0x24($sp)
    addiu $t1, $t1, 12             # the middle of the column
    j     wk5
    subu  $s0, $t1, $t0
"""
WK5 = """
wk5:
    move  $a0, $s0
    addiu $a1, $zero, VROW
    lw    $a2, 0x18($sp)
    lui   $a3, BIGHI
    jal   wtext
    addiu $a3, $a3, BIGLO
    bltz  $s5, wk6                 # not modulated
    addu  $a0, $s0, $s4
    addiu $a0, $a0, GAP
    addiu $a1, $zero, MROW
    lw    $a2, 0x1c($sp)
    lui   $a3, SMALLHI
    jal   wtext
    addiu $a3, $a3, SMALLLO
wk6:
    j     wend
    nop
"""
WTEXT = """
# a0 x, a1 row, a2 text, a3 font
wtext:
    addiu $sp, $sp, -0x20
    sw    $ra, 0x1c($sp)
    sw    $a0, 0x18($sp)
    sw    $a1, 0x14($sp)
    sw    $a2, 0x10($sp)
    jal   SETFONT
    move  $a0, $a3
    lw    $a0, 0x18($sp)
    lw    $a1, 0x14($sp)
    lw    $a2, 0x10($sp)
    lw    $ra, 0x1c($sp)
    j     TEXT
    addiu $sp, $sp, 0x20
wend:
    lw    $ra, 0x34($sp)
    lw    $s0, 0x30($sp)
    lw    $s4, 0x2c($sp)
    lw    $s5, 0x28($sp)
    jr    $ra
    addiu $sp, $sp, 0x38
"""
WAVE = """
# the picture in RAM as a wave: a0 Trim Start, a1 Trim End, a2 Loop Start. A level of 0-15 becomes 0-9 dots above and below the middle row
wave:
    ori   $t0, $zero, 255
    subu  $a1, $t0, $a1            # the last column that sounds
    lui   $t8, CHI
    addiu $t8, $t8, CPIC
    lui   $t9, MIDHI
    addiu $t9, $t9, MIDLO
    move  $t0, $zero
wcol:
    srl   $t1, $t0, 1
    addu  $t1, $t1, $t8
    lbu   $t1, 0($t1)
    andi  $t2, $t0, 1
    sll   $t2, $t2, 2
    srlv  $t1, $t1, $t2
    andi  $t1, $t1, 15
    sll   $t2, $t1, 2
    addu  $t1, $t1, $t2
    srl   $t1, $t1, 3
    sltu  $t2, $t0, $a0
    sltu  $t3, $a1, $t0
    or    $t2, $t2, $t3            # cut away
    ori   $t4, $zero, INSIDE
    beqz  $t2, wlit
    sll   $t3, $t1, 8
    ori   $t4, $zero, OUTSIDE
wlit:
    addu  $t5, $t9, $t0
    subu  $t5, $t5, $t3            # the top dot of this column
    sll   $t1, $t1, 1
wdot:
    sb    $t4, 0($t5)
    addiu $t1, $t1, -1
    bgez  $t1, wdot
    addiu $t5, $t5, 256
    addiu $t0, $t0, 1
    sltiu $t1, $t0, 256
    bnez  $t1, wcol
    nop
    j     wlines
    nop
"""
WLINES = """
# the lines: a0 first column that sounds, a1 the last, a2 Loop Start
wlines:
    move  $v1, $ra
    lui   $t9, TOPHI
    addiu $t9, $t9, TOPLO
    ori   $t4, $zero, LINE
    ori   $t6, $zero, 256
    addu  $t5, $t9, $a0
    jal   wline
    ori   $t7, $zero, ROWS
    addu  $t5, $t9, $a1
    jal   wline
    ori   $t7, $zero, ROWS
    beqz  $a2, wldone              # Loop Start is Off
    addiu $t0, $a1, 1
    subu  $t0, $t0, $a0            # columns that sound
    blez  $t0, wldone              # none: the two points have crossed
    ori   $t6, $zero, 512
    mul   $t0, $t0, $a2
    srl   $t0, $t0, 8
    addu  $t0, $t0, $a0
    addu  $t0, $t0, $t9            # where it repeats from: bright dots on every other row ...
    move  $t5, $t0
    jal   wline
    ori   $t7, $zero, DASHES
    addiu $t5, $t0, 256            # ... and dark ones between, so that it shows on the wave and on the start line too
    move  $t4, $zero
    jal   wline
    ori   $t7, $zero, GAPS
wldone:
    jr    $v1
    nop
"""
WLINE = """
# t7 dots of brightness t4 from t5 on, t6 apart
wline:
    sb    $t4, 0($t5)
    addiu $t7, $t7, -1
    bnez  $t7, wline
    addu  $t5, $t5, $t6
    jr    $ra
    nop
"""
WPIC = """
# a0 = stored sound number, a1 = knob 0-3 -> v0 = 1: its picture is in RAM. Asks the chip when it is another sound than last time, and
# only for the first knob: the four knobs of one drawing are drawn alike, whatever the chip answers
wpic:
    lui   $t9, CHI
    lhu   $t0, CLO($t9)
    ori   $t1, $zero, MAGIC
    bne   $t0, $t1, wfresh         # nothing of ours in the cells yet
    lhu   $t0, CKEY($t9)
    bne   $t0, $a0, wask
    nop
    jr    $ra
    lbu   $v0, CHAVE($t9)
wfresh:
    sb    $zero, CFAILS($t9)
wask:
    bnez  $a1, wno
    lbu   $t0, CFAILS($t9)
    sltiu $t0, $t0, GIVEUP
    bnez  $t0, wgo
    nop
wno:
    jr    $ra                      # not the first knob, or this chip hands out no pictures
    move  $v0, $zero
wgo:
    addiu $sp, $sp, -0x28
    sw    $ra, 0x24($sp)
    sw    $s0, 0x20($sp)
    move  $s0, $a0
    ori   $t0, $zero, 0xffff       # while the answer comes in, and after a failure: the picture of no sound
    sh    $t0, CKEY($t9)
    sh    $t1, CLO($t9)
    lui   $t0, 0x5a28              # F0 01 28 5A hh ll F7, index 2000h + the number
    ori   $t0, $t0, 0x01f0
    sw    $t0, 0x10($sp)
    srl   $t0, $a0, 7
    ori   $t0, $t0, 0x40
    sb    $t0, 0x14($sp)
    andi  $t0, $a0, 0x7f
    sb    $t0, 0x15($sp)
    ori   $t0, $zero, 0xf7
    sb    $t0, 0x16($sp)
    addiu $a0, $sp, 0x10
    addiu $a1, $zero, 7
    addiu $a2, $t9, CANS
    ori   $t8, $zero, BUDGET
    jal   xmsg
    addiu $a3, $zero, 130
    lui   $t9, CHI
    bnez  $v0, wfail
    lbu   $t0, CANS($t9)
    ori   $t1, $zero, 0xa5
    bne   $t0, $t1, wfail
    addiu $t2, $t9, CPIC
    addiu $t3, $zero, 128
    move  $t4, $zero
wsum:
    lbu   $t5, 0($t2)
    addu  $t4, $t4, $t5
    addiu $t3, $t3, -1
    bnez  $t3, wsum
    addiu $t2, $t2, 1
    lbu   $t5, 0($t2)
    andi  $t4, $t4, 0xff
    bne   $t4, $t5, wfail
    lbu   $t0, CPIC($t9)           # a picture never starts with 0: zeros are the chip's "none"
    sltu  $v0, $zero, $t0
    sb    $v0, CHAVE($t9)
    sb    $zero, CFAILS($t9)
    b     wpout
    sh    $s0, CKEY($t9)
wfail:
    lbu   $t0, CFAILS($t9)
    addiu $t0, $t0, 1
    sb    $t0, CFAILS($t9)
    move  $v0, $zero
wpout:
    lw    $ra, 0x24($sp)
    lw    $s0, 0x20($sp)
    jr    $ra
    addiu $sp, $sp, 0x28
"""
TEXTS = (("wknob", WKNOB), ("wk2", WK2), ("wk3", WK3), ("wk5", WK5), ("wtext", WTEXT), ("wave", WAVE), ("wlines", WLINES), ("wline", WLINE), ("wpic", WPIC))
hi = lambda v: "%#x" % ((v + 0x8000) >> 16 & 0xFFFF); lo = lambda v: str((v & 0xFFFF) - (0x10000 if v & 0x8000 else 0))
def fix(t, sym):
    for k in sorted(sym, key=len, reverse=True): t = re.sub(r"\b%s\b" % k, sym[k], t)
    return t
def tails(raw):
    """Ends of zones that a build of ours begins in: still DSI's words, behind code that ends a routine or behind data, and no word
    outside leads into them. (address, bytes), 24 bytes or more."""
    stock = open(STOCK, "rb").read(); out = []
    for a, n in study_room.zones():
        o = a - BASE; k = n
        while k > 0 and raw[o + k - 4:o + k] == stock[o + k - 4:o + k]: k -= 4
        if not 0 < k < n or n - k < 24: continue
        t, m = a + k, n - k
        if not study_room.refs(raw, [(t, m)])[t]: out.append((t, m))
    return out
def build():
    raw, lab, n = FP.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; sites = {}
    jal = lambda to: 3 << 26 | to >> 2 & 0x3FFFFFF; knob = lab["touch"]["knob"]; drawknob = D.SYMBOLS.get("DRAWKNOB") or A.TO.DRAWKNOB if hasattr(A, "TO") else None
    site = next(k for k in range(knob, knob + 0x80, 4) if W(k) >> 26 == 3 and W(k + 4) == 0x8FA7002C); drawknob = BASE & 0xF0000000 | (W(site) & 0x3FFFFFF) << 2      # jal DRAWKNOB; lw $a3, 0x2c($sp)
    assert drawknob == 0x9D062340 and W(knob) == 0x27BDFFC0 and W(site - 8) == 0x8FA40038, "TOUCH's knob routine is not as read"
    names, map_ = lab["label_places"]["names"], lab["label_places"]["names"][0]; xmsg = next(lab[k]["xmsg"] for k in lab if isinstance(lab[k], dict) and "xmsg" in lab[k])
    assert bytes(img[at(map_):at(map_) + 9]) == bytes([6, 0, 1, 4, 5, 3, 7, 0xFF, 2]), "LABEL's table of the Sample page's knobs is not as read"        # settings 93h-9Bh
    assert W(xmsg) == 0x27BDFFC0, "the message routine is not as read"; state = A.TO.STATE if hasattr(A, "TO") else -0x7B68
    c = CACHE; sym = dict(MAPHI=hi(map_), MAPLO=lo(map_), COLS=str(state + 0x15C), CHI=hi(c), CLO=lo(c), CKEY=lo(c + 2), CHAVE=lo(c + 4), CFAILS=lo(c + 5), CANS=lo(c + 0x1F), CPIC=lo(c + 0x20),
               MIDHI=hi(SCREEN + 256 * MIDROW), MIDLO=lo(SCREEN + 256 * MIDROW), TOPHI=hi(SCREEN + 256 * TOPROW), TOPLO=lo(SCREEN + 256 * TOPROW), BIGHI=hi(BIGFONT), BIGLO=lo(BIGFONT), SMALLHI=hi(SMALLFONT), SMALLLO=lo(SMALLFONT),
               MAGIC="%#x" % MAGIC, BUDGET="%#x" % BUDGET, GIVEUP=str(GIVEUP), INSIDE=str(INSIDE), OUTSIDE=str(OUTSIDE), LINE=str(LINE), ROWS=str(ROWS), DASHES=str((ROWS + 1) // 2), GAPS=str(ROWS // 2), VROW=str(VROW), MROW=str(MROW), GAP=str(GAP))
    assert hi(c) == hi(c + 0xA0) and c + 0xA1 <= SP.UB and c >= 0xA001DA1A, "the cells must lie between SWEEP's and the USB buffers"
    calls = dict(GET=FP.SP.A.GET if hasattr(FP.SP.A, "GET") else 0x9D0444E0, DRAWKNOB=drawknob, WIDTH=WIDTH, SETFONT=SETFONT, TEXT=TEXT, xmsg=xmsg)
    texts = [(nm, fix(t, sym).splitlines()) for nm, t in TEXTS]; own = set(re.findall(r"^(\w+):", "".join(t for _, t in TEXTS), re.M))
    size = {nm: len(D.assemble(t, BASE, dict(calls, **{x: BASE for x in own}))[0]) for nm, t in texts}
    zones = sorted(list(SP.free_zones(raw)) + tails(raw), key=lambda z: -z[1]); room = [[a, n_] for a, n_ in zones]; where = {}
    for nm in sorted(size, key=lambda x: -size[x]):         # the largest piece into the smallest zone that takes it
        fit = sorted((z for z in room if z[1] >= size[nm]), key=lambda z: z[1]); assert fit, "no zone for %s (%d bytes); zones left: %s" % (nm, size[nm], sorted((z[1] for z in room), reverse=True))
        where[nm] = fit[0][0]; fit[0][0] += size[nm]; fit[0][1] -= size[nm]
    z = dict(calls)
    for rnd in (0, 1):                                      # twice: the pieces call each other
        z0 = dict(z if rnd else dict(calls, **{x: BASE for x in own}))
        for nm, t in texts:
            code, z0 = D.assemble(t, where[nm], z0)
            if rnd: img[at(where[nm]):at(where[nm]) + len(code)] = code
        z = z0
    assert W(site) == jal(drawknob); struct.pack_into("<I", img, at(site), jal(z["wknob"])); sites[site] = jal(z["wknob"])
    return bytes(img), dict(lab, wave={k: z[k] for k in own}, wave_sites=sites, wave_places={nm: (where[nm], size[nm]) for nm in size}, wave_zones=zones, wave_room=sorted((r[1] for r in room if r[1]), reverse=True)), n
def changed(): out = FP.changed(); out.update({a: "wave" for a in build()[1]["wave_sites"]}); return out
def question(number): i = PICS + number; return bytes([0xF0, 1, 0x28, 0x5A, i >> 7, i & 127, 0xF7])
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img); p = lab["wave_places"]
    print("%s; %d word changed in place; %d bytes in %d pieces; sha256 %s" % (", ".join("%s %d at %X" % (k, p[k][1], p[k][0]) for k in p), len(lab["wave_sites"]), sum(v[1] for v in p.values()), len(p), hashlib.sha256(img).hexdigest()))
    print("room left in the zones looked at: %d bytes, the largest %s" % (sum(lab["wave_room"]), lab["wave_room"][:6]))
