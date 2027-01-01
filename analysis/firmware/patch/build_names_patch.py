#!/usr/bin/env python3
"""Main OS 1.5.0.2 patch: USER2 (build_user_patch.py) + quick block write + names read from the sample chip. Flashes nothing.

  F0 01 28 58 <152 bytes> F7   a block message for the SAM (build_sam_bulk_patch.py), passed on as it is
  -> F0 01 28 59 st n n n n w F7    as for 56h: st 0 done, 1 the SAM did not answer, 2 bad message, 4 refused or failed
                                    (nnnn = 5A05 when the SAM found the message damaged)
Names: when the display writes the name of a sample it asks the SAM (5Ah) for a stored one, also for replaced factory
sounds. An answer with a valid sum and only printable characters is shown, cut to 18 characters (the longest factory
name). Otherwise the built-in name: factory name or "User n".
Needs the FLASH4 SAM firmware for both; without it 58h gives st 1 and the names stay the built-in ones.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_user_patch as UP
FP = UP.FP; R, D, sub = FP.R, FP.D, FP.sub; OUT = D.IMG_IN.replace("1.5.0.2.bin", "1.5.0.2.NAMES.bin"); BASE = D.BASE
SHOWN = 18; RELAY = R.RELAY + 0x10          # the entry code is two tests longer than in the FAST build
TRAMP = sub(FP.TRAMP, "    ori   $t9, $zero, 0x56\n    beq   $t1, $t9, go\n", "    ori   $t9, $zero, 0x56\n    beq   $t1, $t9, go\n    ori   $t9, $zero, 0x58\n    beq   $t1, $t9, go\n")
MAIN = sub(FP.BASE, "    addiu $t0, $zero, 0x56\n    beq   $a0, $t0, fast\n    nop\n", "    addiu $t0, $zero, 0x56\n    beq   $a0, $t0, fast\n    addiu $t0, $zero, 0x58\n    beq   $a0, $t0, fast\n    nop\n")
MAIN = sub(MAIN, "    lui   $s5, %BUDGET%            # status polls allowed for the whole exchange\n", "    lui   $s5, %BUDGET%            # status polls allowed for the whole exchange\nxgo:\n")
FAST = sub(FP.FAST, "    sw    $s5, 0x1f4($sp)\n    sw    $zero, 0x150($sp)", "    sw    $s5, 0x1f4($sp)\n    sw    $a0, 0x1f8($sp)          # command, 56h or 58h\n    sw    $zero, 0x150($sp)")
FAST = sub(FAST, "    addiu $a0, $zero, 2\n    jal   FUN_HDR\n    addiu $a1, $zero, 0x57\n", "    lw    $a1, 0x1f8($sp)\n    addiu $a0, $zero, 2\n    jal   FUN_HDR\n    addiu $a1, $a1, 1\n")
FAST = sub(FAST, "    addiu $t0, $sp, 0x21           # unpack 19 groups of 8 into 133 bytes\n", "    addiu $t0, $sp, 0x21           # unpack 19 groups of 8 into 133 bytes\n    lw    $t1, 0x1f8($sp)\n    addiu $t2, $zero, 0x58\n    beq   $t1, $t2, block58\n    nop\n")
MORE = """
block58:
    move  $t7, $zero
    addiu $t1, $zero, 152
bchk:
    lbu   $t3, 0($t0)
    or    $t7, $t7, $t3
    addiu $t1, $t1, -1
    bnez  $t1, bchk
    addiu $t0, $t0, 1
    andi  $t7, $t7, 0x80           # a status byte inside the data
    bnez  $t7, freply
    nop
    addiu $s2, $zero, 1            # from here a failure is the SAM's
    ori   $t0, $zero, 0xf0
    sb    $t0, 0x1d($sp)
    addiu $t0, $zero, 1
    sb    $t0, 0x1e($sp)
    addiu $t0, $zero, 0x28
    sb    $t0, 0x1f($sp)           # the command byte follows at 0x20, then the data
    ori   $t0, $zero, 0xf7
    sb    $t0, 0xb9($sp)
    addiu $a0, $sp, 0x1d
    addiu $a1, $zero, 157
    addiu $a2, $sp, 0x154
    lui   $t8, %BUDGET%
    jal   xmsg
    addiu $a3, $zero, 4
    bnez  $v0, freply
    nop
    lbu   $t0, 0x154($sp)
    lbu   $t1, 0x155($sp)
    lbu   $t2, 0x156($sp)
    lbu   $t3, 0x157($sp)
    addu  $t4, $t0, $t1
    addu  $t4, $t4, $t2
    andi  $t4, $t4, 0xff
    bne   $t4, $t3, freply
    ori   $t5, $zero, 0xa5
    bne   $t0, $t5, freply
    ori   $t5, $t1, 0x5a00
    sh    $t5, 0x150($sp)
    sh    $t2, 0x152($sp)
    bnez  $t1, freply
    addiu $s2, $zero, 4
    b     freply
    move  $s2, $zero
# xmsg(a0 = message, a1 = its length, a2 = buffer, a3 = byte count, t8 = poll budget) -> as xfer
xmsg:
    addiu $sp, $sp, -0x40
    sw    $ra, 0x38($sp)
    sw    $s0, 0x18($sp)
    sw    $s1, 0x1c($sp)
    sw    $s2, 0x20($sp)
    sw    $s3, 0x24($sp)
    sw    $s4, 0x28($sp)
    sw    $s5, 0x2c($sp)
    sw    $s6, 0x30($sp)
    sw    $s7, 0x34($sp)
    addiu $t0, $zero, 8
    sw    $t0, 0x3c($sp)           # quiet polls
    move  $s3, $a0
    move  $s4, $a1
    move  $s1, $a2
    move  $s2, $a3
    b     xgo
    move  $s5, $t8
# sname(a0 = sample index): add its name to the display text
sname:
    addiu $sp, $sp, -0x60
    sw    $ra, 0x5c($sp)
    sw    $s0, 0x58($sp)
    lui   $t0, %NHI%
    addiu $t0, $t0, %NLO%
    sll   $t1, $a0, 2
    addu  $t0, $t0, $t1
    lw    $s0, 0($t0)              # the built-in name
    lui   $t2, 0x5a28              # F0 01 28 5A hh ll F7
    ori   $t2, $t2, 0x01f0
    sw    $t2, 0x10($sp)
    srl   $t3, $a0, 7
    sb    $t3, 0x14($sp)
    andi  $t3, $a0, 0x7f
    sb    $t3, 0x15($sp)
    ori   $t3, $zero, 0xf7
    sb    $t3, 0x16($sp)
    addiu $a0, $sp, 0x10
    addiu $a1, $zero, 7
    addiu $a2, $sp, 0x1f           # text word-aligned at 0x20
    addiu $t8, $zero, 0x7000
    jal   xmsg
    addiu $a3, $zero, 32
    bnez  $v0, ncat
    nop
    lbu   $t0, 0x1f($sp)
    ori   $t1, $zero, 0xa5
    bne   $t0, $t1, ncat
    addiu $t0, $sp, 0x20
    addiu $t1, $zero, 30
    move  $t2, $zero
nsum:
    lbu   $t3, 0($t0)
    addu  $t2, $t2, $t3
    addiu $t1, $t1, -1
    bnez  $t1, nsum
    addiu $t0, $t0, 1
    andi  $t2, $t2, 0xff
    lbu   $t3, 0($t0)
    bne   $t2, $t3, ncat
    lbu   $t3, 0x20($sp)
    beqz  $t3, ncat
    addiu $t0, $sp, 0x20
    sb    $zero, %SHOWNAT%($sp)
nchr:
    lbu   $t3, 0($t0)
    beqz  $t3, nown
    addiu $t3, $t3, -0x20
    sltiu $t3, $t3, 0x5f
    beqz  $t3, ncat
    addiu $t0, $t0, 1
    b     nchr
    nop
nown:
    addiu $s0, $sp, 0x20
ncat:
    lui   $t0, 0x9d07
    lw    $a0, -0xb20($t0)
    jal   STRCAT
    move  $a1, $s0
    lw    $ra, 0x5c($sp)
    lw    $s0, 0x58($sp)
    jr    $ra
    addiu $sp, $sp, 0x60
"""
# display code: index in s2 / s4 when the ". " has been written; afterwards everything goes on at 9D004B34
SITES = ((0x9D004BC0, "$s2"), (0x9D004C48, "$s4")); NEXT = 0x9D004B34
def build(budget=4):
    """The build under test: this one, or the later one named by MAINFW in the environment (TRIM, PAGE4, MOD, LOOP, FX, LIVE, TOUCH, DOT, SWEEP, ENDS, SHARE, LABEL)."""
    return later().build() if later() else build_names(budget)
def later(): m = {"TRIM": "build_trim_patch", "PAGE4": "build_page4_patch", "MOD": "build_mod_patch", "LOOP": "build_loop_patch", "FX": "build_fx_patch", "LIVE": "build_live_patch", "TOUCH": "build_touch_patch", "DOT": "build_dot_patch", "SWEEP": "build_sweep_patch", "ENDS": "build_ends_patch", "SHARE": "build_share_patch", "LABEL": "build_label_patch"}.get(os.environ.get("MAINFW")); return __import__(m) if m else None
def build_names(budget=4):
    text = MAIN + FAST + MORE.replace("%NHI%", "%#x" % (UP.NAMES + 0x8000 >> 16)).replace("%NLO%", str((UP.NAMES & 0xFFFF) - (0x10000 if UP.NAMES & 0x8000 else 0))).replace("%SHOWNAT%", "%#x" % (0x20 + SHOWN))
    lab = dict(R.SYM, relay=RELAY, ADVANCE=0x9D064558, STRCAT=0x9D065FF4, NEXT=NEXT); code, lab = D.assemble(R.expand(text, budget), RELAY, lab)
    tramp, lab = D.assemble(TRAMP.splitlines(), R.TRAMP, lab); hook, lab = D.assemble(D.HOOK.splitlines(), D.ADDR_HOOK, lab)
    img = bytearray(open(D.IMG_IN, "rb").read()); o = D.ADDR_HOOK - BASE
    assert bytes(img[o:o + 8]).hex() == "a4ff222519004f2c" and R.TRAMP + len(tramp) <= RELAY and RELAY + len(code) <= UP.CATS
    for a, b in ((R.TRAMP, tramp), (RELAY, code)):
        assert all(x == 0xFF for x in img[a - BASE:a - BASE + len(b)]), "area not free"
        img[a - BASE:a - BASE + len(b)] = b
    img[o:o + 8] = hook; img = bytearray(UP.build(bytes(img))[0])
    for a, reg in SITES:
        j, lab = D.assemble(("    jal   sname\n    move  $a0, %s\n    b     NEXT\n    nop\n" % reg).splitlines(), a, lab); assert len(j) == 16; img[a - BASE:a - BASE + 16] = j
    return bytes(img), lab, len(code)
def sites():
    out = names_sites()
    if later():
        import build_trim_patch as TP; out |= set(TP.changed()) | set(later().changed()) | set(range(getattr(later(), "ROWS2", 0), getattr(later(), "ROOM2", 0), 4)); old, new = open(D.IMG_IN, "rb").read(), later().build()[0]
        out = {a for a in out if old[a - BASE:a - BASE + 4] != new[a - BASE:a - BASE + 4]}      # PAGE4 lists whole table rows, some of their values stay
    return out
def names_sites(): return UP.sites() | {a + 4 * k for a, _ in SITES for k in range(4)}
if __name__ == "__main__":
    img, lab, n = build_names(); open(OUT, "wb").write(img); print("code %#x-%#x, sha256 %s" % (RELAY, RELAY + n, hashlib.sha256(img).hexdigest()))
