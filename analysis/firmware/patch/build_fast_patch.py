#!/usr/bin/env python3
"""Main OS 1.5.0.2 patch: the relay (build_relay_patch.py) plus a block write command. Flashes nothing.

  F0 01 28 56 <152 bytes> F7    152 = 7-in-8 packing of 133 bytes: address (4, high byte first), 64 words
                                (low byte first), sum of the first 132 bytes modulo 256
  -> F0 01 28 57 st n n n n w F7    st 0 done, 1 the SAM did not answer, 2 bad message, 3 the SAM's load buffer
                                does not match, 4 refused or failed; nnnn = SAM status word (nibbles, high
                                first), w = words left
Needs the FLASH3 SAM firmware, whose own address limits still apply. 3nh and 53h work as in the relay.
The message is taken from the USB event queue in place, as the stock updaters do, but with a time limit.
The last event (F7) is left in the queue: the stock parser steps over it when the handler returns.
After every 4 nibbles the SAM version query is used to wait until the SAM has caught up, so at most 5
messages are ever waiting (the depth of the SAM's input queue is not known).
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_relay_patch as R
D = R.D; OUT = D.IMG_IN.replace("1.5.0.2.bin", "1.5.0.2.FAST.bin")
def sub(src, a, b, n=1): assert src.count(a) == n, (src.count(a), a); return src.replace(a, b)
TRAMP = sub(R.SRC_TRAMP, "    beq   $t1, $t9, go\n", "    beq   $t1, $t9, go\n    ori   $t9, $zero, 0x56\n    beq   $t1, $t9, go\n")
BASE = sub(R.SRC, "    addiu $sp, $sp, -0x440\n", "    addiu $t0, $zero, 0x56\n    beq   $a0, $t0, fast\n    nop\n    addiu $sp, $sp, -0x440\n")
BASE = sub(BASE, "    addiu $a0, $zero, 0x20\n    move  $a1, $s1\n", "    addiu $a0, $zero, 0x20\n    addiu $a3, $zero, 0x800\n    move  $a1, $s1\n")
BASE = sub(BASE, "    sw    $s7, 0x34($sp)\n    move  $s1, $a1\n", "    sw    $s7, 0x34($sp)\n    sw    $a3, 0x3c($sp)\n    move  $s1, $a1\n")
BASE = sub(BASE, "    addiu $s7, $zero, 0x800        # stale bytes: want this many quiet polls first\n", "    lw    $s7, 0x3c($sp)           # stale bytes: want this many quiet polls first\n")
BASE = sub(BASE, "    b     drain\n    addiu $s7, $zero, 0x800\n", "    b     drain\n    lw    $s7, 0x3c($sp)\n")
FAST = """
fast:
    addiu $sp, $sp, -0x220
    sw    $ra, 0x200($sp)
    sw    $s0, 0x1e0($sp)
    sw    $s1, 0x1e4($sp)
    sw    $s2, 0x1e8($sp)
    sw    $s3, 0x1ec($sp)
    sw    $s4, 0x1f0($sp)
    sw    $s5, 0x1f4($sp)
    sw    $zero, 0x150($sp)        # status block, sent even when never filled
    addiu $s0, $sp, 0x20           # packed bytes; [0] is the command byte itself
    addiu $s1, $zero, 51           # events of three bytes
    addiu $s2, $zero, 2
fget:
    jal   qwait
    nop
    andi  $t0, $v0, 0xf
    addiu $t1, $zero, 4
    bne   $t0, $t1, freply         # also when nothing came in time
    srl   $t0, $v0, 8
    sb    $t0, 0($s0)
    srl   $t0, $v0, 16
    sb    $t0, 1($s0)
    srl   $t0, $v0, 24
    sb    $t0, 2($s0)
    addiu $s0, $s0, 3
    jal   ADVANCE
    move  $a0, $zero
    addiu $s1, $s1, -1
    bnez  $s1, fget
    nop
    jal   qwait
    nop
    andi  $t0, $v0, 0xff0f
    ori   $t1, $zero, 0xf705
    bne   $t0, $t1, freply
    addiu $t0, $sp, 0x21           # unpack 19 groups of 8 into 133 bytes
    addiu $t1, $sp, 0xc0
    addiu $t2, $zero, 19
    move  $t7, $zero
fgroup:
    lbu   $t3, 0($t0)
    or    $t7, $t7, $t3
    addiu $t4, $zero, 7
fbyte:
    addiu $t0, $t0, 1
    lbu   $t5, 0($t0)
    or    $t7, $t7, $t5
    andi  $t6, $t3, 1
    sll   $t6, $t6, 7
    or    $t5, $t5, $t6
    sb    $t5, 0($t1)
    addiu $t1, $t1, 1
    srl   $t3, $t3, 1
    addiu $t4, $t4, -1
    bnez  $t4, fbyte
    nop
    addiu $t2, $t2, -1
    bnez  $t2, fgroup
    addiu $t0, $t0, 1
    andi  $t7, $t7, 0x80           # a status byte inside the data
    bnez  $t7, freply
    addiu $t0, $sp, 0xc0           # checksum
    addiu $t1, $zero, 132
    move  $t2, $zero
fsum:
    lbu   $t3, 0($t0)
    addu  $t2, $t2, $t3
    addiu $t1, $t1, -1
    bnez  $t1, fsum
    addiu $t0, $t0, 1
    lbu   $t3, 0($t0)
    andi  $t2, $t2, 0xff
    bne   $t2, $t3, freply
    lbu   $s3, 0xc0($sp)           # address
    lbu   $t0, 0xc1($sp)
    sll   $s3, $s3, 8
    or    $s3, $s3, $t0
    lbu   $t0, 0xc2($sp)
    sll   $s3, $s3, 8
    or    $s3, $s3, $t0
    lbu   $t0, 0xc3($sp)
    sll   $s3, $s3, 8
    or    $s3, $s3, $t0
    addiu $s2, $zero, 1            # from here a failure is the SAM's
    addiu $a0, $zero, 0xa          # open a load
    jal   doop
    addiu $a1, $zero, 0x800
    bnez  $v0, fclear
    addiu $s0, $sp, 0xc4
    addiu $s1, $zero, 64
fword:
    lhu   $s4, 0($s0)
    addiu $s5, $zero, 4
fnib:
    srl   $a0, $s4, 12
    andi  $a0, $a0, 0xf
    ori   $a0, $a0, 0x30
    move  $a1, $zero
    jal   xfer
    move  $a2, $zero
    bnez  $v0, fclear
    sll   $s4, $s4, 4
    addiu $s5, $s5, -1
    bnez  $s5, fnib
    andi  $s4, $s4, 0xffff
    addiu $s0, $s0, 2
    addiu $s1, $s1, -1
    addiu $a1, $sp, 0x150          # wait until the SAM has caught up
    jal   sync
    addiu $a3, $zero, 1
    bnez  $v0, fclear
    nop
    bnez  $s1, fword
    nop
    addiu $a0, $zero, 0xe          # read the load buffer back and compare
    jal   doop
    addiu $a1, $zero, 1
    bnez  $v0, fclear
    nop
    addiu $s2, $zero, 3
    addiu $t0, $sp, 0xc4
    addiu $t1, $sp, 0x150
    addiu $t2, $zero, 32
fcmp:
    lw    $t3, 0($t0)
    lw    $t4, 0($t1)
    bne   $t3, $t4, fclear
    addiu $t0, $t0, 4
    addiu $t2, $t2, -1
    bnez  $t2, fcmp
    addiu $t1, $t1, 4
    addiu $s2, $zero, 1
    addiu $a0, $zero, 0xb          # program
    jal   doop
    addiu $a1, $zero, 1
    bnez  $v0, fclear
    nop
    addiu $s2, $zero, 4
    lhu   $t0, 0x150($sp)
    ori   $t1, $zero, 0x5a00
    bne   $t0, $t1, freply
    nop
    b     freply
    move  $s2, $zero
fclear:
    sw    $zero, 0x150($sp)
freply:
    lhu   $t0, -0x7e50($gp)        # queue empty (message cut off): step back one event, because the
    lhu   $t1, -0x7e1a($gp)        # stock parser will step forward once when this handler returns
    bne   $t0, $t1, fhave
    addiu $t0, $t0, -1
    andi  $t0, $t0, 0x3f
    sh    $t0, -0x7e50($gp)
fhave:
    addiu $a0, $zero, 2
    jal   FUN_HDR
    addiu $a1, $zero, 0x57
    addiu $a0, $zero, 2
    jal   FUN_BYTE
    move  $a1, $s2
    lhu   $s4, 0x150($sp)
    addiu $s5, $zero, 4
fstat:
    srl   $a1, $s4, 12
    addiu $a0, $zero, 2
    jal   FUN_BYTE
    andi  $a1, $a1, 0xf
    sll   $s4, $s4, 4
    addiu $s5, $s5, -1
    bnez  $s5, fstat
    andi  $s4, $s4, 0xffff
    lhu   $a1, 0x152($sp)
    addiu $a0, $zero, 2
    jal   FUN_BYTE
    andi  $a1, $a1, 0x7f
    addiu $a0, $zero, 2
    jal   FUN_BYTE
    addiu $a1, $zero, 0xf7
    jal   FUN_TXFLUSH
    nop
    lw    $ra, 0x200($sp)
    lw    $s0, 0x1e0($sp)
    lw    $s1, 0x1e4($sp)
    lw    $s2, 0x1e8($sp)
    lw    $s3, 0x1ec($sp)
    lw    $s4, 0x1f0($sp)
    lw    $s5, 0x1f4($sp)
    jr    $ra
    addiu $sp, $sp, 0x220
# doop(a0 = operation, a1 = quiet polls): pointer = operation:address (s3), then one block into fast's buffer
doop:
    addiu $sp, $sp, -0x28
    sw    $ra, 0x20($sp)
    sw    $s0, 0x18($sp)
    sw    $s1, 0x1c($sp)
    move  $a3, $a1
    sll   $s0, $s3, 4
    srl   $s0, $s0, 4
    sll   $t0, $a0, 28
    or    $s0, $s0, $t0
    addiu $s1, $zero, 8
dowait:
    jal   sync
    addiu $a1, $sp, 0x178          # 0x28 + 0x150
    bnez  $v0, doret
    nop
    beqz  $s1, dogo
    nop
donib:
    srl   $a0, $s0, 28
    ori   $a0, $a0, 0x30
    move  $a1, $zero
    jal   xfer
    move  $a2, $zero
    bnez  $v0, doret
    sll   $s0, $s0, 4
    addiu $s1, $s1, -1
    andi  $t0, $s1, 3
    bnez  $t0, donib
    nop
    b     dowait
    addiu $a3, $zero, 1
dogo:
    addiu $a0, $zero, 0x20
    addiu $a1, $sp, 0x178
    addiu $a3, $zero, 1
    jal   xfer
    addiu $a2, $zero, 0x80
doret:
    lw    $ra, 0x20($sp)
    lw    $s0, 0x18($sp)
    lw    $s1, 0x1c($sp)
    jr    $ra
    addiu $sp, $sp, 0x28
# sync(a1 = buffer, a3 = quiet polls) -> v0 = 0 when the SAM has answered the version query (11h), so every
# message sent before it has been handled
sync:
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    sw    $a1, 0x10($sp)
    addiu $a0, $zero, 0x13
    jal   xfer
    addiu $a2, $zero, 1
    bnez  $v0, syret
    lw    $a1, 0x10($sp)
    lbu   $v0, 0($a1)
    addiu $v0, $v0, -0x11
syret:
    lw    $ra, 0x14($sp)
    jr    $ra
    addiu $sp, $sp, 0x18
# qwait -> v0 = the event at the head of the USB queue, or 0 when none came in time. Does not remove it.
qwait:
    lui   $t2, 0x20
qloop:
    lhu   $t0, -0x7e50($gp)
    lhu   $t1, -0x7e1a($gp)
    bne   $t0, $t1, qgot
    addiu $t2, $t2, -1
    bnez  $t2, qloop
    nop
    jr    $ra
    move  $v0, $zero
qgot:
    lui   $t1, 0xa001
    sll   $t0, $t0, 2
    addu  $t1, $t1, $t0
    jr    $ra
    lw    $v0, -0x11e8($t1)
"""
def build(budget=4, fast=FAST):
    lab = dict(R.SYM, ADVANCE=0x9D064558); code, lab = D.assemble(R.expand(BASE + fast, budget), R.RELAY, lab)
    tramp, lab = D.assemble(TRAMP.splitlines(), R.TRAMP, lab); hook, lab = D.assemble(D.HOOK.splitlines(), D.ADDR_HOOK, lab)
    img = bytearray(open(D.IMG_IN, "rb").read()); o = D.ADDR_HOOK - D.BASE
    assert bytes(img[o:o + 8]).hex() == "a4ff222519004f2c" and R.TRAMP + len(tramp) <= R.RELAY and R.RELAY + len(code) < R.FREE_END
    for a, b in ((R.TRAMP, tramp), (R.RELAY, code)):
        assert all(x == 0xFF for x in img[a - D.BASE:a - D.BASE + len(b)]), "area not free"
        img[a - D.BASE:a - D.BASE + len(b)] = b
    img[o:o + 8] = hook
    return bytes(img), lab, len(code)
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img)
    print("relay + block write %d bytes at %#x, sha256 %s" % (n, R.RELAY, hashlib.sha256(img).hexdigest()))
