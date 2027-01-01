#!/usr/bin/env python3
"""Main OS 1.5.0.2 patch: NAMES (build_names_patch.py) + a start and an end point for the samples of each sound. Flashes nothing.

On the Tempest: oscillator screen of osc 3 or 4, second page. Knob 1 "Trim Start", knob 4 "Trim End" (both empty in stock),
0-255 in steps of 1/256 of the sample, 0 = nothing cut. They work like every other setting: per sound, copied, swapped, saved.
  - Setting rows 94h-97h (start 3, end 3, start 4, end 4). Stock never uses these rows; editing, labels and drawing are stock code,
    and the value text (four entries of its jump table) becomes the plain number.
  - RAM record of a sound: bytes 94h-97h, unused in stock. The loops that fill, copy, swap and store a record go on to 97h.
  - Saved sound (128 bytes): bytes 60h-63h and a check byte 64h, written as zero by stock. A sound with nothing cut is saved
    exactly as in stock; files from stock have no check byte and load as 0. Stock ignores the bytes.
  - Note start: after the program change, where stock sends Reverse, the values that are not 0 go to the SAM as controllers
    66h/67h (start) and 68h/69h (end) on the oscillator's channel; lowest bit in the controller number.
Needs the FLASH5 SAM firmware (build_sam_trim_patch.py). Older SAM firmware ignores the controllers.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from layout import put
import build_names_patch as NP
D = NP.D; BASE = D.BASE; OUT = D.IMG_IN.replace("1.5.0.2.bin", "1.5.0.2.TRIM.bin"); CODE, END = put((0x9D07C000, 0x9D07D000), (0x9D07DC60, 0x9D07DF00))
ROWS, FIRST = 0x9D0736EC, 0x94; TOP = 255
LIMITS = {0x9D031FD0: 0x93, 0x9D040E74: 0x93, 0x9D041B90: 0x93, 0x9D044CE4: 0x93, 0x9D045088: 0x93, 0x9D045280: 0x93, 0x9D034890: 0x92, 0x9D035AA8: 0x92}
UNPACK, PACK, DRAW, GET, PEEK = 0x9D031C20, 0x9D032FBC, 0x9D013A88, 0x9D0444E0, 0x9D04458C; SEND = 0x9D03A98C; SCREEN = 0x9D018F64
TEXTS, PLAIN = 0x9D06F25C, 0x9D004B04                      # value text: jump table by setting, and its entry "write the number"
SRC = """
# drawing the oscillator screen: a0 = screen; the two empty knobs of page 2, osc 3 and osc 4
ids:
    lw    $t0, 0x168($a0)
    ori   $t1, $zero, 0x9e
    bne   $t0, $t1, draw
    lw    $t0, 0x160($a0)
    ori   $t1, $zero, 0x79         # Reverse of osc 3
    beq   $t0, $t1, set
    ori   $t2, $zero, 0x94
    ori   $t1, $zero, 0x7a         # Reverse of osc 4
    bne   $t0, $t1, draw
    ori   $t2, $zero, 0x96
set:
    sw    $t2, 0x15c($a0)
    addiu $t2, $t2, 1
    sw    $t2, 0x168($a0)
draw:
    j     DRAW
    nop
# in the place of the stock unpack routine: a0 = saved sound, a1 = record
load:
    addiu $sp, $sp, -0x20
    sw    $ra, 0x1c($sp)
    sw    $a0, 0x18($sp)
    jal   UNPACK
    sw    $a1, 0x14($sp)
    lw    $a0, 0x18($sp)
    lw    $a1, 0x14($sp)
    lbu   $t0, 0x60($a0)
    lbu   $t1, 0x61($a0)
    lbu   $t2, 0x62($a0)
    lbu   $t3, 0x63($a0)
    addu  $t4, $t0, $t1
    addu  $t4, $t4, $t2
    addu  $t4, $t4, $t3
    addiu $t4, $t4, 0xa5
    andi  $t4, $t4, 0xff
    lbu   $t5, 0x64($a0)
    beq   $t4, $t5, keep
    lw    $ra, 0x1c($sp)
    move  $t0, $zero
    move  $t1, $zero
    move  $t2, $zero
    move  $t3, $zero
keep:
    sb    $t0, 0x94($a1)
    sb    $t1, 0x95($a1)
    sb    $t2, 0x96($a1)
    sb    $t3, 0x97($a1)
    jr    $ra
    addiu $sp, $sp, 0x20
# in the place of the stock pack routine: a0 = project, a1 = sound, a2 = 128 bytes
save:
    addiu $sp, $sp, -0x30
    sw    $ra, 0x2c($sp)
    sw    $s0, 0x28($sp)
    sw    $s1, 0x24($sp)
    sw    $a0, 0x20($sp)
    sw    $a1, 0x1c($sp)
    jal   PACK
    sw    $a2, 0x18($sp)
    move  $s0, $zero
    move  $s1, $zero               # sum
snext:
    lw    $a0, 0x20($sp)
    lw    $a1, 0x1c($sp)
    jal   GET
    addiu $a2, $s0, 0x94
    lw    $t0, 0x18($sp)
    addu  $t0, $t0, $s0
    sb    $v0, 0x60($t0)
    andi  $v0, $v0, 0xff
    addu  $s1, $s1, $v0
    addiu $s0, $s0, 1
    sltiu $t1, $s0, 4
    bnez  $t1, snext
    nop
    beqz  $s1, sdone               # nothing cut: as stock
    lw    $t0, 0x18($sp)
    addiu $s1, $s1, 0xa5
    sb    $s1, 0x64($t0)
sdone:
    lw    $ra, 0x2c($sp)
    lw    $s0, 0x28($sp)
    lw    $s1, 0x24($sp)
    jr    $ra
    addiu $sp, $sp, 0x30
# voice task, note start: s2 = voice, s4 = its number. Gives back t5, t8 as the two stock loads would
send:
    addiu $sp, $sp, -0x40
    sw    $ra, 0x3c($sp)
    sw    $a1, 0x38($sp)
    sw    $a2, 0x34($sp)
    sw    $a3, 0x30($sp)
    sw    $s0, 0x2c($sp)
    sw    $s1, 0x28($sp)
    sw    $s3, 0x24($sp)
    move  $s0, $zero
tnext:
    lhu   $a0, -0x7e12($gp)        # project
    lbu   $a1, 0xc($s2)            # sound
    jal   PEEK
    addiu $a2, $s0, 0x94
    beqz  $v0, tskip
    andi  $s1, $v0, 0xff
    lui   $s3, 0xbf88
    ori   $t0, $zero, 0x8000
    sw    $t0, 0x6024($s3)         # select the SAM
    sll   $a0, $s4, 1
    srl   $t1, $s0, 1
    addu  $a0, $a0, $t1
    jal   byte
    ori   $a0, $a0, 0xb0
    andi  $a0, $s0, 1
    sll   $a0, $a0, 1
    andi  $t1, $s1, 1
    addu  $a0, $a0, $t1
    jal   byte
    addiu $a0, $a0, 0x66
    jal   byte
    srl   $a0, $s1, 1
    ori   $t0, $zero, 0x8000
    sw    $t0, 0x6028($s3)
tskip:
    addiu $s0, $s0, 1
    sltiu $t0, $s0, 4
    bnez  $t0, tnext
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
# one byte to the SAM, step by step as the stock code around it does
byte:
    lui   $t9, 0xbf80
w1:
    lw    $t0, 0x7010($t9)
    andi  $t0, $t0, 0x8000
    bnez  $t0, w1
    addiu $t1, $zero, 1
    sw    $t1, 0x7020($t9)
w2:
    lw    $t0, 0x7010($t9)
    andi  $t0, $t0, 0x8000
    bnez  $t0, w2
    nop
    lw    $t0, 0x7040($t9)         # starts the first status read
w3:
    lw    $t0, 0x7010($t9)
    andi  $t0, $t0, 0x8000
    bnez  $t0, w3
    nop
    lw    $t0, 0x7040($t9)
    andi  $t0, $t0, 0x40           # SAM not ready for a byte
    bnez  $t0, w3
    nop
w4:
    lw    $t0, 0x7010($t9)
    andi  $t0, $t0, 0x8000
    bnez  $t0, w4
    nop
    sw    $zero, 0x7020($t9)
w5:
    lw    $t0, 0x7010($t9)
    andi  $t0, $t0, 0x8000
    bnez  $t0, w5
    nop
    sw    $a0, 0x7040($t9)
w6:
    lw    $t0, 0x7010($t9)
    andi  $t0, $t0, 0x8000
    bnez  $t0, w6
    nop
    jr    $ra
    nop
"""
def calls(img, target):
    w = struct.unpack("<%dI" % (0x71000 // 4), img[:0x71000]); return [BASE + 4 * i for i, x in enumerate(w) if x == 3 << 26 | target >> 2 & 0x3FFFFFF]
def changed():
    """Address -> what: every stock instruction or value changed, apart from the free space used."""
    img = open(D.IMG_IN, "rb").read(); out = {a: "loop limit" for a in LIMITS}; out.update({a: "load" for a in calls(img, UNPACK)}); out.update({a: "save" for a in calls(img, PACK)}); out[SEND], out[SCREEN] = "send", "screen"
    for k in range(4): out.update({ROWS + 20 * (FIRST + k) + 4 * j: "row" for j in (0, 1, 3, 4)}); out[TEXTS + 4 * (FIRST + k)] = "text"
    return out
def build():
    img = bytearray(NP.build_names()[0]); stock = open(D.IMG_IN, "rb").read(); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; put = lambda a, v: struct.pack_into("<I", img, at(a), v)
    code, lab = D.assemble(SRC.splitlines(), CODE, dict(UNPACK=UNPACK, PACK=PACK, DRAW=DRAW, GET=GET, PEEK=PEEK)); text = b""; names = []
    for s in (b"Trim Start", b"Trim End"): names.append(CODE + len(code) + len(text)); text += s + b"\0" * (4 - len(s) % 4)
    blob = code + text; assert CODE + len(blob) <= END and all(x == 0xFF for x in img[at(CODE):at(CODE) + len(blob)]), "area not free"; img[at(CODE):at(CODE) + len(blob)] = blob
    jal = lambda a: 3 << 26 | a >> 2 & 0x3FFFFFF; a = calls(stock, UNPACK), calls(stock, PACK); assert [len(x) for x in a] == [5, 5], a
    for site in changed():
        if site < ROWS: assert img[at(site):at(site) + 4] == stock[at(site):at(site) + 4], "changed before: %#x" % site
    for x in a[0]: put(x, jal(lab["load"]))
    for x in a[1]: put(x, jal(lab["save"]))
    assert W(SCREEN) == jal(DRAW); put(SCREEN, jal(lab["ids"])); assert W(SEND) == 0x924D0020 and W(SEND + 4) == 0x92580016; put(SEND, jal(lab["send"]))
    for x, old in LIMITS.items(): assert W(x) & 0xFFFF == old; put(x, W(x) + 5)
    for k in range(4): put(TEXTS + 4 * (FIRST + k), PLAIN)
    assert W(TEXTS + 4 * 0x93) == PLAIN and W(TEXTS + 4 * 0x9E - 4) == 0x9D004B60
    for k in range(5): assert W(ROWS + 20 * (0x93 + k) + 8) == 0, "default not 0"
    for k in range(4): r = ROWS + 20 * (FIRST + k); assert W(r) == 7; [put(r + 4 * j, v) for j, v in enumerate((8, TOP, 0, names[k & 1], names[k & 1]))]
    return bytes(img), lab, len(blob)
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img); print("code %#x-%#x, sha256 %s" % (CODE, CODE + n, hashlib.sha256(img).hexdigest()))
