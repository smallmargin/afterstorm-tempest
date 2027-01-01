#!/usr/bin/env python3
"""Main OS FETCH = LABEL.STREAM (build_stream_patch.py) + command 5Dh: many blocks of the sample chip's memory in one answer. Flashes nothing.

The fast way for reading (backups, the check after a write), main system side. The chip's part is the read command that every chip
build of ours has (20h: 128 bytes from its read pointer); no new chip build is needed.

  F0 01 28 5D b3 b2 b1 b0 n F7      block number (b3 b2 b1 b0, 7 bits each, high first; a block is 64 words, so the word address
                                    is 64 times the number) and n = 1 to 127 blocks, all within one page of 64k words
  -> F0 01 28 52 st n <n x 147 bytes> c0 c1 c2 c3 F7
      st 0  the n blocks follow. A block: its 128 bytes packed 7 in 8 on its own (18 groups of 8 bytes, then the top bits and
            the low 7 bits of the last 2 bytes: 147 bytes, 49 USB events). If the chip stops answering on the way, the message
            ends early, with fewer blocks than n says: the length tells.
         1  the chip did not take the address or did not answer the first read (a chip build without the read command, or a
            chip that is busy too long); no blocks, n = 0
         6  the request was not as above (too short, too long, or not in threes); no blocks
         7  n = 0, the blocks not within one page, or the address beyond 32 bits; no blocks
      c0 c1 = the block number plus all the blocks' bytes, 14 bits, low 7 first; c2 c3 = the sum of that sum after every
      byte, the same way. The block number is in it so that an answer cannot be taken for that of another request (the tool
      sends requests ahead). Both 0 when st is not 0.

Why it is quick. The read command 53h answers 1,024 bytes through the stock sender, which hands a packet to the computer when the
timer routine comes by: about one packet a millisecond, 35 KB/s (measured on the unit). PROBE's sender, which
makes each packet ready itself as soon as the one before is gone, reached 12 to 15 packets a millisecond on the computer it was tried with.
This build sends that way: a packet is built in one of two buffers of ours while the other one is on its way,
and is made ready under the same lock and through the same stock routine as the timer routine uses. The chip hands over 128
bytes in 0.33 ms (PROBE), so chip and USB together allow about 230 KB/s.

How it stays out of the stock code's way:
  the stock buffer for packets to the computer (A000EDD8h) and its index are not touched. The handle of the newest packet
      is stored where the stock code keeps it (gp-7FA8h), so the timer routine and the stock sender wait for ours as for their own.
  clock bytes and notes that the Tempest itself has waiting for the computer (the two queues the timer routine empties, gp-7E8Eh /
      gp-7E90h and gp-7E6Eh / gp-7E62h) go first: while either holds something, no packet of ours is made ready.
  a wait that the computer does not end (about half a second) stops the answer; nothing more is tried for that request.
  the chip is asked block by block with the exchange routine of the read relay (interrupts off for one block, 0.33 ms), after
      the eight address messages and a version query that shows it has taken them.
  the request's last event (F7) stays in the queue for the stock parser, as with our other commands. While the handler works,
      the timer routine therefore takes no further packet from the computer; a request sent ahead waits in the USB buffer.

RAM: two packet buffers of 64 bytes at A001DC00h and A001DC40h (the first is STREAM's copy of a received packet; the two commands
never run at the same time). Stack: 150h bytes for the block and its packed form.

5Dh is not one of the stock parser's commands (5Ch, 5Eh to 63h, 70h to 74h by its bit mask at 9D023548h), so a Tempest without
this build ignores the request. 52h, the answer, is below 5Ch like all our answers.

One word of STREAM changes in place (the jump back to the stock code in its test for 5Bh); the new code lies in zones of unused
DSI code (study_room.py), in pieces of at most 196 bytes, because that is what is left.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, re, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_stream_patch as SP
from build_stream_patch import *                           # the constants, for the tests
A, D = SP.A, SP.D; OUT = SP.OUT.replace("STREAM.bin", "STREAM.FETCH.bin"); CMD, RCMD, UB, MOST = 0x5D, 0x52, SP.UB, 127
BLOCK, PACKED = 128, 147; PATIENCE = 0x18                  # 65,536s of tries for one packet: about half a second
ENTRY = """
# from STREAM's test, in place of its jump back to the stock code: the command 5Dh is ours, everything else goes on as before
ftest:
    ori   $t9, $zero, CMD
    beq   $t1, $t9, fgo
    nop
    j     HOOK_BACK
    nop
fgo:
    jal   fetch
    move  $a0, $t1
    j     EPILOGUE
    move  $a1, $zero
"""
# registers of the handler: s0 blocks still to send, s1 the block's number (later: place in the packed block), s2 status (later:
# end of the packed block), s3 and s4 the two sums, s5 not 0 = the USB port failed, s6 the packet buffer being filled, s7 the
# place in it. Stack: 10h the block (128 bytes), 90h its packed form (147), 128h to 148h the saved registers.
FETCH = """
fetch:
    addiu $sp, $sp, -0x150
    sw    $ra, 0x148($sp)
    sw    $s0, 0x128($sp)
    sw    $s1, 0x12c($sp)
    sw    $s2, 0x130($sp)
    sw    $s3, 0x134($sp)
    sw    $s4, 0x138($sp)
    sw    $s5, 0x13c($sp)
    sw    $s6, 0x140($sp)
    sw    $s7, 0x144($sp)
    move  $s0, $zero               # no blocks unless the request is good
    jal   qwait2                   # the event at the head: 04 5D b3 b2
    addiu $s2, $zero, 6            # status so far: the request is not as it should be
    andi  $t0, $v0, 0xf
    addiu $t1, $zero, 4
    bne   $t0, $t1, fbad1
    srl   $t2, $v0, 16
    andi  $t2, $t2, 0x7f
    srl   $s1, $v0, 24
    andi  $s1, $s1, 0x7f
    sll   $t2, $t2, 7
    or    $s1, $s1, $t2
    jal   ADVANCE
    move  $a0, $zero
    j     fetchb
    nop
fbad1:
    j     fdrain
    nop
"""
FETCHB = """
fetchb:
    jal   qwait2                   # 04 b1 b0 n
    nop
    andi  $t0, $v0, 0xf
    addiu $t1, $zero, 4
    bne   $t0, $t1, fbad2
    srl   $t2, $v0, 8
    andi  $t2, $t2, 0x7f
    sll   $s1, $s1, 7
    or    $s1, $s1, $t2
    srl   $t2, $v0, 16
    andi  $t2, $t2, 0x7f
    sll   $s1, $s1, 7
    or    $s1, $s1, $t2            # the block's number
    srl   $s7, $v0, 24
    andi  $s7, $s7, 0x7f           # blocks asked for; in s0 only when all checks are passed
    jal   ADVANCE
    move  $a0, $zero
    j     fetch2
    nop
fbad2:
    j     fdrain
    nop
"""
FETCH2 = """
fetch2:
    jal   qwait2                   # the end, 05 F7: it stays in the queue for the stock parser
    nop
    andi  $t0, $v0, 0xffff
    ori   $t1, $zero, 0xf705
    bne   $t0, $t1, fbad3
    addiu $s2, $zero, 7            # from here: a request that cannot be met
    beqz  $s7, fhead3
    andi  $t0, $s1, 0x3ff
    addu  $t0, $t0, $s7
    sltiu $t0, $t0, 0x401          # all within one page of 64k words: the chip's read pointer does not go past its end
    beqz  $t0, fhead3
    srl   $t0, $s1, 26             # the word address must fit in 32 bits
    bnez  $t0, fhead3
    nop
    j     fnibs
    nop
fbad3:
    j     fdrain
    addiu $s2, $zero, 6
fhead3:
    j     fhead
    nop
"""
DRAIN = """
# fdrain: the request is not as it should be. What is left of it is dropped, at most a queue full; its end stays in the queue.
fdrain:
    addiu $s3, $zero, 64
fdr:
    jal   qwait2
    nop
    beqz  $v0, fdend               # nothing more came
    andi  $t0, $v0, 0xf
    addiu $t0, $t0, -5             # kinds 5, 6, 7: the message ends in this event
    sltiu $t0, $t0, 3
    bnez  $t0, fdend
    addiu $s3, $s3, -1
    beqz  $s3, fdend
    nop
    jal   ADVANCE
    move  $a0, $zero
    b     fdr
    nop
fdend:
    j     fhead
    nop
"""
NIBS = """
# the address for the chip: eight messages F0 01 28 3n F7, high nibble first; then the version query, which it answers when
# it has taken them all
fnibs:
    addiu $s2, $zero, 1            # from here a failure is the chip's
    sll   $s3, $s1, 6              # the address in words
    addiu $s4, $zero, 8
fnib:
    srl   $a0, $s3, 28
    ori   $a0, $a0, 0x30
    move  $a1, $zero
    move  $a2, $zero
    jal   xfer
    move  $a3, $zero
    bnez  $v0, fhead1
    sll   $s3, $s3, 4
    addiu $s4, $s4, -1
    bnez  $s4, fnib
    nop
    addiu $a1, $sp, 0x10
    jal   sync
    addiu $a3, $zero, 0x100
    bnez  $v0, fhead1
    nop
    jal   fread                    # the first block before the answer begins: a chip without the read command gives status 1
    nop
    bnez  $v0, fhead1
    nop
    move  $s0, $s7                 # the request stands
    move  $s2, $zero
fhead1:
    j     fhead
    nop
# fread: a block of 128 bytes from the chip into the frame of the handler (which is the caller: no frame of its own here).
# v0 = 0 when it came
fread:
    addiu $a0, $zero, 0x20
    addiu $a1, $sp, 0x10
    addiu $a2, $zero, 0x80
    j     xfer
    addiu $a3, $zero, 1
"""
HEAD = """
# the answer begins: F0 01 28, then 52 st n
fhead:
    lui   $s6, UBHI
    addiu $s6, $s6, UBLO           # packets are built in two buffers of ours by turns
    move  $s7, $s6
    move  $s3, $zero               # the two sums
    bnez  $s2, fhsum
    move  $s4, $zero
    move  $s3, $s1                 # the first starts at the block's number, so that an answer cannot be taken for that of another request
fhsum:
    move  $s5, $zero
    lui   $a0, 0x2801
    jal   fput
    ori   $a0, $a0, 0xf004
    sll   $a0, $s0, 24
    sll   $t0, $s2, 16
    or    $a0, $a0, $t0
    jal   fput
    ori   $a0, $a0, RCMD4
    beqz  $s0, fend1
    nop
    j     fpack
    nop
fend1:
    j     fend
    nop
"""
LOOP = """
# the block's 147 bytes: for every 7 bytes one byte with their top bits in front (bit i = byte i); the two sums on the way
fpack:
    addiu $t0, $sp, 0x10
    addiu $t1, $sp, 0x90
    move  $t2, $t1                 # the end of the block
fgrp:
    move  $t3, $zero
    addiu $t4, $t1, 1
    move  $t5, $zero
fbyte:
    lbu   $t6, 0($t0)
    addiu $t0, $t0, 1
    addu  $s3, $s3, $t6
    addu  $s4, $s4, $s3
    srl   $t7, $t6, 7
    sllv  $t7, $t7, $t5
    or    $t3, $t3, $t7
    andi  $t6, $t6, 0x7f
    sb    $t6, 0($t4)
    addiu $t4, $t4, 1
    beq   $t0, $t2, fgend          # the block's last byte
    addiu $t5, $t5, 1
    sltiu $t7, $t5, 7
    bnez  $t7, fbyte
    nop
fgend:
    sb    $t3, 0($t1)
    bne   $t0, $t2, fgrp
    move  $t1, $t4
    j     fevs
    nop
"""
EVS = """
# the packed block as 49 events of three bytes
fevs:
    addiu $s1, $sp, 0x90
    addiu $s2, $sp, 0x123
fev:
    lbu   $t0, 0($s1)
    lbu   $t1, 1($s1)
    lbu   $t2, 2($s1)
    sll   $t0, $t0, 8
    sll   $t1, $t1, 16
    sll   $t2, $t2, 24
    or    $a0, $t0, $t1
    or    $a0, $a0, $t2
    addiu $s1, $s1, 3
    jal   fput
    ori   $a0, $a0, 4
    bne   $s1, $s2, fev
    nop
    bnez  $s5, fend3               # the computer does not take packets: no more blocks
    addiu $s0, $s0, -1
    beqz  $s0, fend3
    nop
    jal   fread                    # the next block
    nop
    bnez  $v0, fend3               # the chip stopped answering: the answer ends short
    nop
    j     fpack
    nop
fend3:
    j     fend
    nop
"""
END = """
# the two sums and F7
fend:
    andi  $t0, $s3, 0x7f
    srl   $t1, $s3, 7
    andi  $t1, $t1, 0x7f
    andi  $t2, $s4, 0x7f
    sll   $t0, $t0, 8
    sll   $t1, $t1, 16
    sll   $t2, $t2, 24
    or    $a0, $t0, $t1
    or    $a0, $a0, $t2
    jal   fput
    ori   $a0, $a0, 4
    srl   $a0, $s4, 7
    andi  $a0, $a0, 0x7f
    sll   $a0, $a0, 8
    lui   $t0, 0xf7
    or    $a0, $a0, $t0
    jal   fput
    ori   $a0, $a0, 6
    j     ftail
    nop
"""
TAIL = """
# the last packet is filled up with empty events, as the stock sender does, and goes; then the wait until the computer has it
ftail:
    andi  $t0, $s7, 0x3f
    beqz  $t0, flast
    nop
    jal   fput
    move  $a0, $zero
    b     ftail
    nop
flast:
    jal   fsend
    move  $a0, $zero
    lhu   $t0, -0x7e50($gp)        # queue empty (the request was cut off): one event back, as our other handlers do
    lhu   $t1, -0x7e1a($gp)
    bne   $t0, $t1, fout
    addiu $t0, $t0, -1
    andi  $t0, $t0, 0x3f
    sh    $t0, -0x7e50($gp)
fout:
    lw    $ra, 0x148($sp)
    lw    $s0, 0x128($sp)
    lw    $s1, 0x12c($sp)
    lw    $s2, 0x130($sp)
    lw    $s3, 0x134($sp)
    lw    $s4, 0x138($sp)
    lw    $s5, 0x13c($sp)
    lw    $s6, 0x140($sp)
    lw    $s7, 0x144($sp)
    jr    $ra
    addiu $sp, $sp, 0x150
"""
PUT = """
# fput(a0 = an event): into the packet; a full packet goes to the computer and the other buffer is next. Once the sending has
# failed (s5) nothing is stored any more: the other buffer may still be the packet that waits for the computer.
fput:
    bnez  $s5, fpgo
    nop
    sw    $a0, 0($s7)
fpgo:
    addiu $s7, $s7, 4
    andi  $t0, $s7, 0x3f
    bnez  $t0, fpret
    nop
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    jal   fsend
    move  $a0, $s6
    addiu $t0, $zero, 0x40
    xor   $s6, $s6, $t0
    move  $s7, $s6
    lw    $ra, 0x14($sp)
    addiu $sp, $sp, 0x18
fpret:
    jr    $ra
    nop
"""
SEND = """
# fsend(a0 = a packet of 64 bytes, or 0): waits until the newest packet for the computer is gone and the Tempest's own clock
# bytes and notes are out, then makes this one ready and stores its handle where the stock code keeps it. With 0 it only waits
# for the newest packet. The look and the making ready are one step with interrupts off, as in the timer routine, which
# does the same work. Sets s5 when the wait runs out or the port is not set up; then nothing more is tried.
fsend:
    addiu $sp, $sp, -0x20
    sw    $ra, 0x1c($sp)
    sw    $s0, 0x18($sp)
    sw    $s1, 0x14($sp)
    move  $s1, $a0
    bnez  $s5, fsret
    lui   $s0, PATIENCE
fstry:
    jal   DI
    nop
    sw    $v0, 0x10($sp)
    lw    $t0, -0x7d64($gp)        # set up by the computer?
    sltiu $t0, $t0, 0x20
    bnez  $t0, fsstop
    lw    $t1, -0x7fa8($gp)        # the newest packet must be gone
    beqz  $t1, fsfree
    nop
    lbu   $t2, 0($t1)
    andi  $t2, $t2, 0x80
    bnez  $t2, fsbusy
    nop
fsfree:
    beqz  $s1, fsdone
    nop
    j     fsend2
    nop
fsbusy:
    jal   EI
    lw    $a0, 0x10($sp)
    addiu $s0, $s0, -1
    bnez  $s0, fstry
    nop
    b     fsfail
    nop
fsstop:
    jal   EI
    lw    $a0, 0x10($sp)
fsfail:
    b     fsret
    addiu $s5, $zero, 1
fsdone:
    jal   EI
    lw    $a0, 0x10($sp)
fsret:
    lw    $ra, 0x1c($sp)
    lw    $s0, 0x18($sp)
    lw    $s1, 0x14($sp)
    jr    $ra
    addiu $sp, $sp, 0x20
"""
SEND2 = """
# the second half of fsend, interrupts still off: the Tempest's own bytes first, else the packet is made ready
fsend2:
    lhu   $t2, -0x7e8e($gp)        # clock bytes waiting: the timer routine sends them
    lhu   $t3, -0x7e90($gp)
    bne   $t2, $t3, fswait
    lhu   $t2, -0x7e6e($gp)        # notes and controllers waiting: the same
    lhu   $t3, -0x7e62($gp)
    bne   $t2, $t3, fswait
    addiu $a0, $zero, 1
    addiu $a1, $zero, 1
    move  $a2, $s1
    jal   USBARM
    addiu $a3, $zero, 0x40
    sw    $v0, -0x7fa8($gp)
    j     fsdone
    nop
fswait:
    j     fsbusy
    nop
"""
TEXTS = (("entry", ENTRY), ("fetch", FETCH), ("fetchb", FETCHB), ("fetch2", FETCH2), ("drain", DRAIN), ("nibs", NIBS), ("head", HEAD), ("loop", LOOP), ("evs", EVS), ("end", END), ("tail", TAIL), ("put", PUT), ("send", SEND), ("send2", SEND2))
def fix(t):
    hi = lambda v: "%#x" % ((v + 0x8000) >> 16); lo = lambda v: str((v & 0xFFFF) - (0x10000 if v & 0x8000 else 0))
    for k, v in (("RCMD4", "%#x" % (RCMD << 8 | 4)), ("CMD", "%#x" % CMD), ("UBHI", hi(UB)), ("UBLO", lo(UB)), ("PATIENCE", "%#x" % PATIENCE)): t = t.replace(k, v)
    return t
def build():
    raw, lab, n = SP.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; sites = {}
    j = lambda to: 2 << 26 | to >> 2 & 0x3FFFFFF; s = lab["stream"]; hook = s["stest"] + 12
    assert (W(hook - 12), W(hook), W(hook + 4)) == (0x34190000 | SP.CMD, j(D.HOOK_BACK), 0), "STREAM's test is not as read"      # ori $t9, $zero, 5Bh ... j HOOK_BACK; nop
    names = set(re.findall(r"^(\w+):", "".join(fix(t) for _, t in TEXTS), re.M)); assert not names & set(s), "a name of STREAM's used again: %s" % (names & set(s))
    sync = s["sync"]; assert W(sync + 16) >> 26 == 3 and W(sync + 20) == 0x24060001, "sync is not as read"; xfer = BASE & 0xF0000000 | (W(sync + 16) & 0x3FFFFFF) << 2
    assert W(xfer) == 0x27BDFFC0 and W(xfer + 4 * 10) == 0xAFA7003C, "the exchange routine is not as read"                      # addiu $sp, $sp, -0x40 ... sw $a3, 0x3c($sp): the quiet polls
    sym = dict(D.SYMBOLS, DI=A.DI, EI=A.EI, USBARM=A.USBARM, ADVANCE=0x9D064558, qwait2=s["qwait2"], sync=sync, xfer=xfer)
    texts = [(nm, fix(t).splitlines()) for nm, t in TEXTS]; assert UB & 0x3F == 0 and UB & 0x8000 and SP.FBUF >= UB + 0x80, "the two packet buffers must be 64 bytes each, in a row, on a 64-byte border"
    size = {nm: len(D.assemble(t, BASE, dict(sym, **{x: BASE for x in names}))[0]) for nm, t in texts}
    zones = SP.free_zones(raw); room = [[a, n_] for a, n_ in zones]; where = {}
    for nm in sorted(size, key=lambda x: -size[x]):         # the largest piece into the smallest zone that takes it
        fit = sorted((z for z in room if z[1] >= size[nm]), key=lambda z: z[1]); assert fit, "no zone for %s (%d bytes); zones left: %s" % (nm, size[nm], sorted((z[1] for z in room), reverse=True))
        where[nm] = fit[0][0]; fit[0][0] += size[nm]; fit[0][1] -= size[nm]
    z = dict(sym)
    for rnd in (0, 1):                                      # twice: the pieces call each other
        z0 = dict(z if rnd else dict(sym, **{x: BASE for x in names}))
        for nm, t in texts: code, z0 = D.assemble(t, where[nm], z0); img[at(where[nm]):at(where[nm]) + len(code)] = code if rnd else img[at(where[nm]):at(where[nm]) + len(code)]
        z = z0
    def put_(a, old, new): assert W(a) == old, ("not as read", hex(a), hex(W(a)), hex(old)); struct.pack_into("<I", img, at(a), new); sites[a] = new
    put_(hook, j(D.HOOK_BACK), j(z["ftest"]))               # the word behind it is this jump's own delay slot, a nop
    places = {nm: (where[nm], size[nm]) for nm in size}
    return bytes(img), dict(lab, fetch=z, fetch_sites=sites, fetch_places=places, fetch_zones=zones), n
def changed(): out = SP.changed(); out.update({a: "fetch" for a in build()[1]["fetch_sites"]}); return out
def request(block, n):
    """The 5Dh message: n blocks of 64 words from word address 64 * block."""
    assert 0 <= block < 1 << 28 and 0 <= n < 128; return bytes([0xF0, 1, 0x28, CMD, block >> 21 & 127, block >> 14 & 127, block >> 7 & 127, block & 127, n, 0xF7])
def pack_block(b):
    """128 bytes as the answer carries them: 147 bytes."""
    assert len(b) == BLOCK; out = bytearray()
    for i in range(0, BLOCK, 7): g = b[i:i + 7]; out += bytes([sum((x >> 7) << k for k, x in enumerate(g))]) + bytes(x & 127 for x in g)
    assert len(out) == PACKED; return bytes(out)
def sums(data, block):
    s1, s2 = block, 0
    for x in data: s1 += x; s2 += s1
    return s1 & 0x3FFF, s2 & 0x3FFF
def reply(st, n, data=b"", block=0):
    """The answer the build must give for these blocks' bytes."""
    s1, s2 = sums(data, block); return bytes([0xF0, 1, 0x28, RCMD, st, n]) + b"".join(pack_block(data[i:i + BLOCK]) for i in range(0, len(data), BLOCK)) + bytes([s1 & 127, s1 >> 7, s2 & 127, s2 >> 7, 0xF7])
def answer(r, block=0):
    """-> (status, blocks announced, the bytes of the blocks that came, sums right and nothing odd in the message)."""
    if len(r) < 11 or r[:4] != bytes([0xF0, 1, 0x28, RCMD]) or r[-1] != 0xF7 or (len(r) - 11) % PACKED or max(r[1:-1]) > 127: return None, 0, b"", False
    body, out = r[6:-5], bytearray()
    for i in range(0, len(body), PACKED):
        p = body[i:i + PACKED]
        for k in range(0, PACKED, 8): g = p[k:k + 8]; out += bytes(x | (g[0] >> q & 1) << 7 for q, x in enumerate(g[1:]))
    s1, s2 = sums(out, block); return r[4], r[5], bytes(out), bytes(r[-5:-1]) == bytes([s1 & 127, s1 >> 7, s2 & 127, s2 >> 7])
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img); p = lab["fetch_places"]
    print("%s; %d word changed in place; %d bytes in %d zones; sha256 %s" % (", ".join("%s %d at %X" % (k, p[k][1], p[k][0]) for k in p), len(lab["fetch_sites"]), sum(v[1] for v in p.values()), len({v[0] for v in p.values()}), hashlib.sha256(img).hexdigest()))
    left = sorted((n for a, n in SP.free_zones(img)), reverse=True); print("room left in unused zones: %d bytes in %d zones, the largest %s" % (sum(left), len(left), left[:5]))
