#!/usr/bin/env python3
"""Main OS 1.5.0.2 "PAGE4" = TRIM (build_trim_patch.py) + a fourth oscillator page for the digital oscillators. Flashes nothing.

Oscillator screen of osc 3 or 4, page 4:  Length (of that oscillator) | Start Random | Crush | Rate
Start Random, Crush and Rate are for the whole sound (both sample oscillators). Everything at 0 = off, sound as before.
Osc 1, osc 2 and "all" keep their three pages: the number of pages is a table by screen, 0-3 = osc 1-4, 17 = all.
  - Setting rows 98h Length of osc 3, 99h Length of osc 4, 9Ah Start Random, 9Bh Crush (0-14 bits less), 93h Rate. Not used by stock.
  - RAM record: bytes 98h-9Bh and 93h. A record takes A0h bytes in the settings memory; stock uses 00h-92h.
  - Saved sound: bytes 65h-69h, check byte 6Ah; written only if something is set. Older firmware ignores them.
  - Loading: the buffer of the stock code ends at 98h, so the load routine leaves the distance to the saved sound in byte 93h, and the
    routine that copies the buffer to the settings memory fetches the five values from there.
  - Note start: after Trim Start / Trim End, what is not 0 goes to the SAM as controllers 6Ah-6Dh.
Needs the FLASH7 SAM firmware (build_sam_length_patch.py). Older SAM firmware ignores the controllers.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from layout import put
import build_trim_patch as TP
D = TP.D; BASE = TP.BASE; OUT = D.IMG_IN.replace("1.5.0.2.bin", "1.5.0.2.PAGE4.bin"); CODE, END = put((0x9D07C300, 0x9D07CF00), (0x9D07A620, 0x9D07B000))
SET, COPY, IMPORT, DRAWN, TAIL, PAGES = 0x9D044454, 0x9D031F44, 0x9D040DEC, 0x9D018C9C, 0x9D013BB8, 0x9D06E4AE; MARK = 0x9D00BDF0
IDS = (0x98, 0x99, 0x9A, 0x9B, 0x93); NAMES = ("Length", "Length", "Start Random", "Crush", "Rate"); TOPS = (127, 127, 127, 14, 127)
LIMITS = {0x9D044CE4: 0x9C, 0x9D045088: 0x9C, 0x9D045280: 0x9C}                       # new sound, copy, swap: straight in the settings memory
SENDS = ((0x98, 0x6C, 0, 0), (0x99, 0x6C, 1, 0), (0x9A, 0x6D, 0, 0), (0x9A, 0x6D, 1, 0), (0x9B, 0x6A, 0, 3), (0x93, 0x6B, 0, 0))      # setting, controller, oscillator, shift
SRC = """
# in the place of "draw the oscillator screen" for the last page: a0 = screen
page:
    lbu   $t0, 0x139($a0)
    ori   $t1, $zero, 3
    bne   $t0, $t1, pdraw
    lw    $t2, 8($a0)
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    sw    $a0, 0x10($sp)
    sw    $t2, 0xc($sp)
    ori   $t3, $t2, 0xf            # drawn like page 2 with all oscillators chosen: four plain values
    sw    $t3, 8($a0)
    ori   $t0, $zero, 1
    sb    $t0, 0x139($a0)
    ori   $t0, $zero, 0x9b
    sw    $t0, 0x164($a0)
    ori   $t0, $zero, 0x93
    sw    $t0, 0x168($a0)
    andi  $t2, $t2, 4              # as in stock: osc 3 before osc 4
    bnez  $t2, pset
    ori   $t0, $zero, 0x98
    ori   $t0, $zero, 0x99
pset:
    ori   $t1, $zero, 0x9a
    sw    $t0, 0x15c($a0)
    jal   DRAW
    sw    $t1, 0x160($a0)
    lw    $a0, 0x10($sp)
    lw    $t2, 0xc($sp)
    sw    $t2, 8($a0)
    lw    $ra, 0x14($sp)
    jr    $ra
    addiu $sp, $sp, 0x18
pdraw:
    j     DRAW
    nop
# end of that drawing, before the page marks: page 4 again
tail:
    lw    $t0, 0x164($a0)
    ori   $t1, $zero, 0x9b
    bne   $t0, $t1, tmark
    ori   $t0, $zero, 3
    sb    $t0, 0x139($a0)
    lw    $t0, 0xc($sp)            # the frame of "page": the oscillators that are really chosen
    sw    $t0, 8($a0)
tmark:
    j     MARK
    nop
# unpack a saved sound (a0) into a buffer (a1) and leave the distance between them / 8 in byte 93h
load2:
    addiu $sp, $sp, -0x20
    sw    $ra, 0x1c($sp)
    sw    $a0, 0x18($sp)
    jal   LOAD
    sw    $a1, 0x14($sp)
    lw    $a0, 0x18($sp)
    lw    $a1, 0x14($sp)
    subu  $t0, $a1, $a0
    srl   $t0, $t0, 3
    sb    $t0, 0x93($a1)
    lw    $ra, 0x1c($sp)
    jr    $ra
    addiu $sp, $sp, 0x20
# a0 = saved sound, a1 = buffer, a2 = twice the address of the record in the settings memory: put the five values there
fetch:
    addiu $sp, $sp, -0x28
    sw    $ra, 0x24($sp)
    sw    $s0, 0x20($sp)
    sw    $s1, 0x1c($sp)
    sw    $s2, 0x18($sp)
    sw    $s3, 0x14($sp)
    move  $s2, $a2
    move  $s3, $a0
    beqz  $a0, fnone
    ori   $s1, $zero, 0xa5
    move  $t0, $zero
fsum:
    addu  $t1, $a0, $t0
    lbu   $t2, 0x65($t1)
    addiu $t0, $t0, 1
    sltiu $t3, $t0, 5
    bnez  $t3, fsum
    addu  $s1, $s1, $t2
    lbu   $t2, 0x6a($a0)
    andi  $s1, $s1, 0xff
    beq   $s1, $t2, fgood
    nop
fnone:
    move  $s3, $zero
fgood:
    move  $t0, $zero
    beqz  $s3, frate
    nop
    lbu   $t0, 0x69($s3)
frate:
    sb    $t0, 0x93($a1)
    move  $s0, $zero
fnext:
    beqz  $s3, fput
    move  $a3, $zero
    addu  $t0, $s3, $s0
    lbu   $a3, 0x65($t0)
fput:
    addiu $a2, $s0, 0x98
    addu  $a2, $a2, $s2
    move  $a0, $zero
    jal   SET
    move  $a1, $zero
    addiu $s0, $s0, 1
    sltiu $t0, $s0, 4
    bnez  $t0, fnext
    lw    $ra, 0x24($sp)
    lw    $s0, 0x20($sp)
    lw    $s1, 0x1c($sp)
    lw    $s2, 0x18($sp)
    lw    $s3, 0x14($sp)
    jr    $ra
    addiu $sp, $sp, 0x28
# in the place of "copy a buffer (a1) to the settings memory at a0"
copy2:
    addiu $sp, $sp, -0x20
    sw    $ra, 0x1c($sp)
    sw    $a0, 0x18($sp)
    sw    $a1, 0x14($sp)
    lbu   $t0, 0x93($a1)
    sll   $t1, $t0, 3
    sll   $a2, $a0, 1
    beqz  $t0, cgo                 # filled with defaults, not loaded
    move  $a0, $zero
    subu  $a0, $a1, $t1
cgo:
    jal   fetch
    nop
    lw    $a0, 0x18($sp)
    jal   COPY
    lw    $a1, 0x14($sp)
    lw    $ra, 0x1c($sp)
    jr    $ra
    addiu $sp, $sp, 0x20
# a sound that comes in over MIDI: the stock code copies the buffer itself afterwards; fp = its frame
import2:
    addiu $sp, $sp, -0x20
    sw    $ra, 0x1c($sp)
    sw    $a0, 0x18($sp)
    jal   LOAD
    sw    $a1, 0x14($sp)
    lw    $t0, 0x148($fp)          # project * A00h + sound * 50h
    sll   $t1, $t0, 2
    addu  $t0, $t0, $t1
    sll   $t0, $t0, 9
    lw    $t1, 0x14c($fp)
    sll   $t2, $t1, 2
    addu  $t1, $t1, $t2
    sll   $t1, $t1, 4
    addu  $t0, $t0, $t1
    sll   $a2, $t0, 1
    lw    $a0, 0x18($sp)
    jal   fetch
    lw    $a1, 0x14($sp)
    lw    $ra, 0x1c($sp)
    jr    $ra
    addiu $sp, $sp, 0x20
# pack a sound: a0 = project, a1 = sound, a2 = 128 bytes
save2:
    addiu $sp, $sp, -0x30
    sw    $ra, 0x2c($sp)
    sw    $s0, 0x28($sp)
    sw    $s1, 0x24($sp)
    sw    $a0, 0x20($sp)
    sw    $a1, 0x1c($sp)
    jal   SAVE
    sw    $a2, 0x18($sp)
    move  $s0, $zero
    move  $s1, $zero
s2next:
    ori   $a2, $zero, 0x93
    sltiu $t0, $s0, 4
    beqz  $t0, s2get
    nop
    addiu $a2, $s0, 0x98
s2get:
    lw    $a0, 0x20($sp)
    jal   GET
    lw    $a1, 0x1c($sp)
    lw    $t0, 0x18($sp)
    addu  $t0, $t0, $s0
    sb    $v0, 0x65($t0)
    andi  $v0, $v0, 0xff
    addu  $s1, $s1, $v0
    addiu $s0, $s0, 1
    sltiu $t1, $s0, 5
    bnez  $t1, s2next
    nop
    beqz  $s1, s2done              # all off: as before
    lw    $t0, 0x18($sp)
    addiu $s1, $s1, 0xa5
    sb    $s1, 0x6a($t0)
s2done:
    lw    $ra, 0x2c($sp)
    lw    $s0, 0x28($sp)
    lw    $s1, 0x24($sp)
    jr    $ra
    addiu $sp, $sp, 0x30
# voice task, note start: s2 = voice, s4 = its number. TRIM's messages, then ours; gives back t5, t8 like the stock loads
send2:
    addiu $sp, $sp, -0x40
    sw    $ra, 0x3c($sp)
    jal   SEND
    sw    $a1, 0x38($sp)
    sw    $a2, 0x34($sp)
    sw    $a3, 0x30($sp)
    sw    $s0, 0x2c($sp)
    sw    $s1, 0x28($sp)
    sw    $s3, 0x24($sp)
    lui   $s0, TABHI
    ori   $s0, $s0, TABLO
s3next:
    lhu   $a0, -0x7e12($gp)        # project
    lbu   $a1, 0xc($s2)            # sound
    jal   PEEK
    lbu   $a2, 0($s0)
    beqz  $v0, s3skip
    andi  $s1, $v0, 0xff
    lui   $s3, 0xbf88
    ori   $t0, $zero, 0x8000
    sw    $t0, 0x6024($s3)         # select the SAM
    sll   $a0, $s4, 1
    lbu   $t1, 2($s0)
    addu  $a0, $a0, $t1
    jal   BYTE
    ori   $a0, $a0, 0xb0
    jal   BYTE
    lbu   $a0, 1($s0)
    lbu   $t1, 3($s0)
    beqz  $t1, s3put
    move  $a0, $s1
    sll   $a0, $s1, 3
s3put:
    jal   BYTE
    nop
    ori   $t0, $zero, 0x8000
    sw    $t0, 0x6028($s3)
s3skip:
    addiu $s0, $s0, 4
    lbu   $t0, 0($s0)
    bnez  $t0, s3next
    lw    $ra, 0x3c($sp)
    lw    $a1, 0x38($sp)
    lw    $a2, 0x34($sp)
    lw    $a3, 0x30($sp)
    lw    $s0, 0x2c($sp)
    lw    $s1, 0x28($sp)
    lw    $s3, 0x24($sp)
    lbu   $t5, 0x20($s2)
    lbu   $t8, 0x16($s2)
    jr    $ra
    addiu $sp, $sp, 0x40
"""
jal = lambda a: 3 << 26 | a >> 2 & 0x3FFFFFF
def changed():
    """Address -> what, for everything outside the free space."""
    stock = open(D.IMG_IN, "rb").read(); a = TP.calls(stock, TP.UNPACK); out = {x: "import" if x == IMPORT else "load" for x in a}; out.update({x: "save" for x in TP.calls(stock, TP.PACK)}); out.update({x: "copy" for x in TP.calls(stock, COPY)})
    out.update({x: "loop limit" for x in LIMITS}); out[TP.SEND], out[DRAWN], out[TAIL], out[PAGES & ~3] = "send", "page", "tail", "page count"
    for i in IDS: out.update({TP.ROWS + 20 * i + 4 * j: "row" for j in range(5)}); out[TP.TEXTS + 4 * i] = "text"
    return out
def build():
    raw, lab0, _ = TP.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; put = lambda a, v: struct.pack_into("<I", img, at(a), v)
    sym = dict(DRAW=TP.DRAW, MARK=MARK, LOAD=lab0["load"], SAVE=lab0["save"], SEND=lab0["send"], BYTE=lab0["byte"], SET=SET, GET=TP.GET, PEEK=TP.PEEK, COPY=COPY); src = lambda t: SRC.replace("TABHI", "%#x" % (t >> 16)).replace("TABLO", "%#x" % (t & 0xFFFF)).splitlines()
    n = len(D.assemble(src(CODE), CODE, dict(sym))[0]); table = b"".join(bytes(r) for r in SENDS) + bytes(4); code, lab = D.assemble(src(CODE + n), CODE, dict(sym)); assert len(code) == n; blob, names = code + table, []
    for s in NAMES: names.append(CODE + len(blob)); s = s.encode(); blob += s + b"\0" * (4 - len(s) % 4)
    assert CODE + len(blob) <= END and all(x == 0xFF for x in img[at(CODE):at(CODE) + len(blob)]), "area not free"; img[at(CODE):at(CODE) + len(blob)] = blob
    stock = open(D.IMG_IN, "rb").read(); loads, saves, copies = (TP.calls(stock, t) for t in (TP.UNPACK, TP.PACK, COPY)); assert (len(loads), len(saves), len(copies)) == (5, 5, 4) and IMPORT in loads
    for x in loads: assert W(x) == jal(lab0["load"]); put(x, jal(lab["import2" if x == IMPORT else "load2"]))
    for x in saves: assert W(x) == jal(lab0["save"]); put(x, jal(lab["save2"]))
    for x in copies: assert W(x) == jal(COPY); put(x, jal(lab["copy2"]))
    assert W(TP.SEND) == jal(lab0["send"]); put(TP.SEND, jal(lab["send2"])); assert W(DRAWN) == jal(TP.DRAW); put(DRAWN, jal(lab["page"])); assert W(TAIL) == 2 << 26 | MARK >> 2 & 0x3FFFFFF; put(TAIL, 2 << 26 | lab["tail"] >> 2 & 0x3FFFFFF)
    for x, top in LIMITS.items(): assert W(x) & 0xFFFF == 0x98; put(x, W(x) & 0xFFFF0000 | top)
    assert img[at(PAGES) - 2:at(PAGES) + 3] == bytes((2, 2, 2, 2, 1)); img[at(PAGES):at(PAGES) + 2] = b"\3\3"
    for i, name, top in zip(IDS, names, TOPS): r = TP.ROWS + 20 * i; assert W(r + 8) == 0; [put(r + 4 * j, v) for j, v in enumerate((7, top, 0, name, name))]; put(TP.TEXTS + 4 * i, TP.PLAIN)
    return bytes(img), dict(lab0, **lab), len(blob)
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img); print("code %#x-%#x, sha256 %s" % (CODE, CODE + n, hashlib.sha256(img).hexdigest()))
