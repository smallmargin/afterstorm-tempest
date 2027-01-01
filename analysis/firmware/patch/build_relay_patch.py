#!/usr/bin/env python3
"""Main OS 1.5.0.2 patch: relay the SAM3716 read command to USB. Flashes nothing.

Request (host -> Tempest)    Reply
  F0 01 28 3n F7   n=0..F    F0 01 28 54 st F7            address nibble passed to the SAM, high first
  F0 01 28 53 F7             F0 01 28 55 pack7(1024) F7   8 SAM blocks from the current address
                             F0 01 28 54 st F7            on failure (st 1 = SAM never ready or silent)
The SAM advances its address after each block but not past a 64k-word page: resend it per page.
Port rules (datasheet 02/11): status bit 7 TE = 0 when a byte waits, bit 6 RF = 1 when not to write.
The stock reader checks RF only and strobes the data port twice, so it is not used here.
Every wait shares one poll budget, and interrupts are off only within one SAM exchange.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
CLI = sys.argv[1:]; sys.argv = sys.argv[:1]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_dump_patch as D
OUT = D.IMG_IN.replace("1.5.0.2.bin", "1.5.0.2.RELAY.bin")
TRAMP, RELAY, FREE_END = 0x9D079648, 0x9D079680, 0x9D07D000
SYM = dict(D.SYMBOLS, DI=0x9D06AD8C, EI=0x9D06AD94, tramp=TRAMP, relay=RELAY)
SRC_TRAMP = """
    addiu $t9, $t1, -0x30
    sltiu $t9, $t9, 0x10
    bnez  $t9, go
    ori   $t9, $zero, 0x53
    beq   $t1, $t9, go
    addiu $v0, $t1, -0x5c          # displaced insn 1
    j     HOOK_BACK
    sltiu $t7, $v0, 0x19           # displaced insn 2
go:
    jal   relay
    move  $a0, $t1
    j     EPILOGUE
    move  $a1, $zero
"""
WAIT = """
w%d:
    lw    $t0, 0x7010($s6)
    andi  $t0, $t0, 0x8000
    bnez  $t0, w%d
    nop
"""
SRC = """
    addiu $sp, $sp, -0x440
    sw    $ra, 0x430($sp)
    sw    $s0, 0x410($sp)
    sw    $s1, 0x414($sp)
    sw    $s2, 0x418($sp)
    sw    $s3, 0x41c($sp)
    move  $s0, $a0
    addiu $t0, $zero, 0x53
    beq   $a0, $t0, read
    nop
    move  $a1, $zero               # nibble: pass it on, expect no bytes back
    jal   xfer
    move  $a2, $zero
    b     status
    move  $s3, $v0
read:
    addiu $s1, $sp, 0x10
    addiu $s2, $zero, 8
block:
    addiu $a0, $zero, 0x20
    move  $a1, $s1
    jal   xfer
    addiu $a2, $zero, 0x80
    bnez  $v0, status
    move  $s3, $v0
    addiu $s1, $s1, 0x80
    addiu $s2, $s2, -1
    bnez  $s2, block
    nop
    addiu $a0, $zero, 2            # all 1024 bytes in hand: send them
    jal   FUN_HDR
    addiu $a1, $zero, 0x55
    sh    $zero, -0x7f06($gp)
    addiu $s1, $sp, 0x10
    addiu $s2, $zero, 0x400
pack:
    lbu   $a1, 0($s1)
    jal   FUN_PACK
    addiu $a0, $zero, 2
    addiu $s1, $s1, 1
    addiu $s2, $s2, -1
    bnez  $s2, pack
    nop
flush:
    lhu   $v0, -0x7f06($gp)
    beqz  $v0, finish
    move  $a1, $zero
    jal   FUN_PACK
    addiu $a0, $zero, 2
    b     flush
    nop
status:
    addiu $a0, $zero, 2
    jal   FUN_HDR
    addiu $a1, $zero, 0x54
    addiu $a0, $zero, 2
    jal   FUN_BYTE
    move  $a1, $s3
finish:
    addiu $a0, $zero, 2
    jal   FUN_BYTE
    addiu $a1, $zero, 0xf7
    jal   FUN_TXFLUSH
    nop
    lw    $ra, 0x430($sp)
    lw    $s0, 0x410($sp)
    lw    $s1, 0x414($sp)
    lw    $s2, 0x418($sp)
    lw    $s3, 0x41c($sp)
    jr    $ra
    addiu $sp, $sp, 0x440
# xfer(a0 = SAM command, a1 = buffer, a2 = byte count) -> 0 ok, 1 gave up
xfer:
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
    move  $s1, $a1
    move  $s2, $a2
    lui   $t0, 0x28                # bytes F0 01 28 cc F7 on the stack
    ori   $t0, $t0, 0x01f0
    sll   $t1, $a0, 24
    or    $t0, $t0, $t1
    sw    $t0, 0x10($sp)
    addiu $t0, $zero, 0xf7
    sw    $t0, 0x14($sp)
    addiu $s3, $sp, 0x10
    addiu $s4, $zero, 5
    lui   $s5, %BUDGET%            # status polls allowed for the whole exchange
    jal   DI
    lui   $s6, 0xbf80
    move  $s0, $v0
    lui   $s7, 0xbf88
    ori   $t0, $zero, 0x8000
    sw    $t0, 0x6024($s7)         # select the SAM
    @WAIT
    addiu $t0, $zero, 1
    sw    $t0, 0x7020($s6)
    lw    $t0, 0x7040($s6)         # start a status read
    addiu $s7, $zero, 0x800        # stale bytes: want this many quiet polls first
drain:
    beqz  $s2, send
    nop
    jal   stat
    nop
    bnez  $v1, fail
    andi  $t0, $v0, 0x80
    bnez  $t0, quiet
    nop
    jal   data
    nop
    b     drain
    addiu $s7, $zero, 0x800
quiet:
    addiu $s7, $s7, -1
    bnez  $s7, drain
    nop
send:
    jal   stat
    nop
    bnez  $v1, fail
    andi  $t0, $v0, 0x40
    bnez  $t0, send
    nop
    sw    $zero, 0x7020($s6)
    lbu   $t0, 0($s3)
    sw    $t0, 0x7040($s6)
    @WAIT
    addiu $t0, $zero, 1
    sw    $t0, 0x7020($s6)
    lw    $t0, 0x7040($s6)
    addiu $s3, $s3, 1
    addiu $s4, $s4, -1
    bnez  $s4, send
    nop
recv:
    beqz  $s2, done
    move  $v0, $zero
    jal   stat
    nop
    bnez  $v1, fail
    andi  $t0, $v0, 0x80
    bnez  $t0, recv
    nop
    jal   data
    nop
    sb    $v0, 0($s1)
    addiu $s1, $s1, 1
    b     recv
    addiu $s2, $s2, -1
fail:
    addiu $v0, $zero, 1
done:
    move  $s1, $v0
    @WAIT
    sw    $zero, 0x7020($s6)
    lui   $s7, 0xbf88
    ori   $t0, $zero, 0x8000
    sw    $t0, 0x6028($s7)         # deselect
    jal   EI
    move  $a0, $s0
    move  $v0, $s1
    lw    $ra, 0x38($sp)
    lw    $s0, 0x18($sp)
    lw    $s1, 0x1c($sp)
    lw    $s2, 0x20($sp)
    lw    $s3, 0x24($sp)
    lw    $s4, 0x28($sp)
    lw    $s5, 0x2c($sp)
    lw    $s6, 0x30($sp)
    lw    $s7, 0x34($sp)
    jr    $ra
    addiu $sp, $sp, 0x40
# stat -> v0 = status, v1 = 1 when the poll budget is spent. Leaves another status read running.
stat:
    @WAIT
    lw    $v0, 0x7040($s6)
    @WAIT
    addiu $s5, $s5, -1
    jr    $ra
    sltiu $v1, $s5, 1
# data -> v0 = byte, with exactly one strobe of the data port
data:
    @WAIT
    sw    $zero, 0x7020($s6)
    lw    $v0, 0x7040($s6)         # starts the data strobe; value returned is old
    @WAIT
    addiu $t0, $zero, 1
    sw    $t0, 0x7020($s6)         # back to status before collecting the byte,
    lw    $v0, 0x7040($s6)         # because collecting it starts the next strobe
    @WAIT
    jr    $ra
    andi  $v0, $v0, 0xff
"""
def expand(src, budget):
    out, n = [], 0
    for l in src.replace("%BUDGET%", hex(budget)).splitlines():
        if l.strip() == "@WAIT": n += 1; out += (WAIT % (n, n)).splitlines()
        else: out.append(l)
    return out
def build(budget=4):
    lab = dict(SYM); relay, lab = D.assemble(expand(SRC, budget), RELAY, lab)
    tramp, lab = D.assemble(SRC_TRAMP.splitlines(), TRAMP, lab); hook, lab = D.assemble(D.HOOK.splitlines(), D.ADDR_HOOK, lab)
    img = bytearray(open(D.IMG_IN, "rb").read()); o = D.ADDR_HOOK - D.BASE
    assert bytes(img[o:o + 8]).hex() == "a4ff222519004f2c" and TRAMP + len(tramp) <= RELAY and RELAY + len(relay) < FREE_END
    for a, b in ((TRAMP, tramp), (RELAY, relay)):
        assert all(x == 0xFF for x in img[a - D.BASE:a - D.BASE + len(b)]), "area not free"
        img[a - D.BASE:a - D.BASE + len(b)] = b
    img[o:o + 8] = hook
    return bytes(img), lab, len(relay)
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img)
    print("relay %d bytes at %#x, sha256 %s" % (n, RELAY, hashlib.sha256(img).hexdigest()))
