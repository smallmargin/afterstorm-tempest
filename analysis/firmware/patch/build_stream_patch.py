#!/usr/bin/env python3
"""Main OS STREAM = LABEL.AHEAD + command 5Bh: sound for the sample chip as frames, passed on as raw sessions. Flashes nothing.

The fast way for writing, main system side. It needs the chip build FLASH19 (build_sam_raw_patch.py); with an older chip build
the command answers "the chip did not answer" and sends the chip nothing but two short MIDI messages.

  F0 01 28 5B k nh nl 00 00 <n x 156 bytes> F7       n = nh * 128 + nl frames (1 to 16,383), k = frames per session, 1 to 7
      a frame: the 134 bytes that the chip wants (build_sam_raw_patch.frame: two check bytes, block number, 64 words),
      packed 7 in 8 on its own (154 bytes), then two bytes 00.
  -> F0 01 28 5A st dh dl F7                         dh * 128 + dl = frames stored, counted from the first
      st 0  all n frames stored
         1  the chip did not answer as it should (older build, or busy too long): nothing of the session went to it
         2, 3, 4, 5  the chip's status for the first frame it did not store (address, a 0 bit to 1, memory, damaged)
         6  the message ended early, stopped coming, or something that is not SysEx data was in it
      After status 1 or 6 the count can be one session short of what the chip has stored; sending those frames again does
      no harm (the chip answers 0 for a block that already holds the same words).
         7  k or n out of range, the USB port not set up, or the stack too low for the frame buffer
         8  a USB buffer descriptor was not free in its turn

What it does differently from the block command 58h:
  USB    it takes the packets itself (the stock code fetches one packet a millisecond; measured on the unit with PROBE:
         the computer delivers 2.1 a millisecond to code that takes them itself, with one buffer
         ready or two). So one buffer, DSI's own: each packet is copied out and the buffer made ready again at once, which
         lets the next packet arrive while this one is worked on. The stock code's handle is right at every moment, so
         the stock code can take over wherever the handler stops. (A first draft kept two buffers ready by turns. When a
         message stopped early, the second could stay ready where the stock code never looks.) Events already in the
         queue behind the command are used first; the last 47 bytes or fewer come through the queue again, so the
         stock parser sees the end of the message as always.
  bytes  the message is read as a stream of MIDI bytes, whatever events the computer packs them into. The same computer sends
         long SysEx messages in threes for 750 bytes and then some bytes singly (found with PROBE: its filler count
         stopped after 250 events every time). The emulation's computer did only threes until then.
  chip   k frames at a time go to the chip as a raw session: F0 01 28 4k F7, wait for the go byte A6h, then the bytes as they
         are. Interrupts are off from the announcement to the last byte, because the stock timer routines send to the chip
         too, and anything between would be read as sound. The session's answer is fetched later, while the next
         frames come in from USB: the chip stores meanwhile. It holds an answer byte out for about 40 ms and then gives
         up, so the port is looked at for every packet, and four times a millisecond while none comes (also while the end
         of the message is waited for).
  order  a session is only announced when the chip is known to have nothing waiting: at the start of a message it has
         answered the version query (the stock `sync`), within a message it has sent the answer of the session before.
         After any failure nothing more is sent to the chip in that message; the rest of the message is taken and dropped.

RAM: the copy of a USB packet at A001DC00h (64 bytes) and the frame buffer at A001DC80h (7 x 134 = 938 bytes, up to
A001E02Ah). Start-up clears memory up to A001D940h and puts the stack at A0020000h; nothing of DSI's lives between (scan of
the image). The command refuses to work (status 7) when its stack pointer is not at least 1 KB
above the buffer. How deep the stack really goes on the unit is what PROBE's op 5 measures.

5Bh (the command) and 5Ah (the reply) are below 5Ch, where the stock parser's own commands start (5Ch, 5Eh to 63h, 70h to
74h by its bit mask at 9D023548h): a Tempest without this build ignores the message, and the reply means nothing to one
that receives it. The first nine bytes of the message must come in three events of three bytes, as with all our commands.

One word of AHEAD changes in place, the same one PROBE uses (the jump back in our entry code); the new code lies in zones of
unused DSI code (study_room.py). PROBE's command 50h is not in this build.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, re, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_ahead_patch as A, study_room
from build_ahead_patch import *                            # the constants, for the tests
D = A.D; OUT = A.OUT.replace("AHEAD.bin", "STREAM.bin"); RCMD = 0x5A; CMD, UB, FBUF, FRAME, MOST = 0x5B, 0xA001DC00, 0xA001DC80, 134, 7; NEAR = 48
SAFE = FBUF + MOST * FRAME + 0x400 + 6 & ~7                # the stack pointer must be above this
GOWAIT, ANSWAIT = 0x4000, 6                                # status polls for the go byte; 65,536s of looks for a session's answer
STOCK = os.path.join(os.path.dirname(A.OUT), "Tempest_Main_1.5.0.2.bin")
# the handler's own data, at s3: 00 first failure, 04 frames stored, 08 frames whose answer is awaited, 0C frames still to
# fill, 10 write pointer, 14 end of this session's bytes, 18 place in the frame's 156 bytes, 1C the byte with the top bits,
# 20 k, 24 frames in the session being filled, 28 answer (4 bytes), 2C announcement (8 bytes), 34 and 38 handle and buffer
# of the stock USB buffer, 3C and 40 of ours, 44 answer bytes in so far, 48 the end of the message has been seen, 4C data bytes
# of the message still to come
ENTRY = """
# from our entry code, in place of its jump back to the stock code: the command 5Bh is ours, everything else goes on as before
stest:
    ori   $t9, $zero, CMD
    beq   $t1, $t9, sgo
    nop
    j     HOOK_BACK
    nop
sgo:
    jal   stream
    move  $a0, $t1
    j     EPILOGUE
    move  $a1, $zero
"""
STREAM = """
stream:
    addiu $sp, $sp, -0x90
    sw    $ra, 0x88($sp)
    sw    $s0, 0x68($sp)
    sw    $s1, 0x6c($sp)
    sw    $s2, 0x70($sp)
    sw    $s3, 0x74($sp)
    sw    $s4, 0x78($sp)
    sw    $s5, 0x7c($sp)
    sw    $s6, 0x80($sp)
    sw    $s7, 0x84($sp)
    addiu $s3, $sp, 0x10
    move  $t1, $s3
    addiu $t0, $zero, 20
mclr:
    sw    $zero, 0($t1)
    addiu $t0, $t0, -1
    bnez  $t0, mclr
    addiu $t1, $t1, 4
    jal   qwait2                   # the event at the head: 04 5B k nh
    nop
    andi  $t0, $v0, 0xf
    addiu $t1, $zero, 4
    bne   $t0, $t1, mshort1        # the message ends here, or nothing came
    srl   $t2, $v0, 16
    andi  $t2, $t2, 0x7f
    sw    $t2, 0x20($s3)
    srl   $s1, $v0, 24
    andi  $s1, $s1, 0x7f
    jal   ADVANCE
    move  $a0, $zero
    jal   qwait2                   # 04 nl 00 00: stays at the head while packets are taken here
    nop
    andi  $t0, $v0, 0xf
    addiu $t1, $zero, 4
    bne   $t0, $t1, mshort1
    srl   $t0, $v0, 8
    andi  $t0, $t0, 0x7f
    sll   $s1, $s1, 7
    or    $s1, $s1, $t0            # frames in this message
    lw    $t2, 0x20($s3)
    addiu $t3, $t2, -1
    sltiu $t3, $t3, MOST
    beqz  $t3, mwrong1
    lui   $t4, SAFEHI
    beqz  $s1, mwrong1
    addiu $t4, $t4, SAFELO
    sltu  $t4, $t4, $sp
    beqz  $t4, mwrong1
    lw    $t0, -0x7d64($gp)
    sltiu $t0, $t0, 0x20
    bnez  $t0, mwrong1
    nop
    j     mready
    nop
mwrong1:
    j     mwrong
    nop
mshort1:
    j     mshort
    nop
"""
STREAM2 = """
mready:
    sw    $s1, 0x0c($s3)
    sll   $t0, $s1, 7              # 156 bytes a frame
    sll   $t1, $s1, 4
    addu  $t0, $t0, $t1
    sll   $t1, $s1, 3
    addu  $t0, $t0, $t1
    sll   $t1, $s1, 2
    addu  $t0, $t0, $t1
    jal   snew
    sw    $t0, 0x4c($s3)
    addiu $a1, $s3, 0x28           # the chip has dealt with all that was sent to it before, and nothing waits in its port
    jal   sync
    addiu $a3, $zero, 0x100
    beqz  $v0, mtake
    nop
    jal   fail
    addiu $a0, $zero, 1
mtake:
    jal   intake
    nop
mtail:                             # what is left of the message comes through the queue
    lw    $t0, 0x48($s3)
    bnez  $t0, mreply              # its end has been seen: that event stays for the stock parser
    lui   $s0, QTIME               # the wait of qwait2, and a look for answer bytes every 256 turns: the chip gives a byte
mtwait:                            # up after about 40 ms, so the wait for an event must not go without looks
    lhu   $t0, -0x7e50($gp)
    lhu   $t1, -0x7e1a($gp)
    bne   $t0, $t1, mtgot
    andi  $t2, $s0, 0xff
    bnez  $t2, mtpull
    nop
    jal   spoll
    nop
mtpull:
    jal   pull
    nop
    addiu $s0, $s0, -1
    bnez  $s0, mtwait
    nop
    b     mshort                   # nothing came in time
    nop
mtgot:
    lui   $t1, 0xa001
    sll   $t0, $t0, 2
    addu  $t1, $t1, $t0
    jal   devent
    lw    $a0, -0x11e8($t1)
    lw    $t0, 0x48($s3)
    bnez  $t0, mreply
    nop
    jal   ADVANCE
    move  $a0, $zero
    b     mtail
    nop
mwrong:
    jal   fail
    addiu $a0, $zero, 7
    b     mtail                    # the rest of the message is taken and dropped
    nop
mshort:
    jal   fail
    addiu $a0, $zero, 6
mreply:
    jal   sans                     # the answer of the last session
    nop
    j     sreply
    nop
"""
REPLY = """
sreply:
    lhu   $t0, -0x7e50($gp)        # queue empty (message cut off): one event back, as our other handlers do
    lhu   $t1, -0x7e1a($gp)
    bne   $t0, $t1, mhave
    addiu $t0, $t0, -1
    andi  $t0, $t0, 0x3f
    sh    $t0, -0x7e50($gp)
mhave:
    addiu $a0, $zero, 2
    jal   FUN_HDR
    addiu $a1, $zero, CMD1
    lw    $a1, 0($s3)
    jal   FUN_BYTE
    addiu $a0, $zero, 2
    lw    $a1, 4($s3)
    srl   $a1, $a1, 7
    andi  $a1, $a1, 0x7f
    jal   FUN_BYTE
    addiu $a0, $zero, 2
    lw    $a1, 4($s3)
    andi  $a1, $a1, 0x7f
    jal   FUN_BYTE
    addiu $a0, $zero, 2
    addiu $a0, $zero, 2
    jal   FUN_BYTE
    addiu $a1, $zero, 0xf7
    jal   FUN_TXFLUSH
    nop
    lw    $ra, 0x88($sp)
    lw    $s0, 0x68($sp)
    lw    $s1, 0x6c($sp)
    lw    $s2, 0x70($sp)
    lw    $s3, 0x74($sp)
    lw    $s4, 0x78($sp)
    lw    $s5, 0x7c($sp)
    lw    $s6, 0x80($sp)
    lw    $s7, 0x84($sp)
    jr    $ra
    addiu $sp, $sp, 0x90
# fail(a0): the first failure is kept
fail:
    lw    $t0, 0($s3)
    bnez  $t0, failret
    nop
    sw    $a0, 0($s3)
failret:
    jr    $ra
    nop
# snew: the frame buffer is empty again; the next session has k frames, or as many as the message still has
snew:
    lui   $t0, FBUFHI
    addiu $t0, $t0, FBUFLO
    sw    $t0, 0x10($s3)
    lw    $t1, 0x0c($s3)
    lw    $t2, 0x20($s3)
    sltu  $t3, $t1, $t2
    beqz  $t3, snk
    nop
    move  $t2, $t1
snk:
    sw    $t2, 0x24($s3)
    sll   $t3, $t2, 7              # x 134
    sll   $t4, $t2, 2
    addu  $t3, $t3, $t4
    sll   $t4, $t2, 1
    addu  $t3, $t3, $t4
    addu  $t3, $t3, $t0
    jr    $ra
    sw    $t3, 0x14($s3)
"""
INTAKE = """
# intake: the events in the queue behind the one at the head are used; then the packets are taken here from the stock
# buffer, as long as the next packet cannot hold the end of the message (NEAR data bytes or more still to come). The
# stock code's handle (gp-7FACh) is the right one at every moment, so the stock code can carry on wherever this stops.
# Uses s1.
intake:
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    lhu   $s1, -0x7e50($gp)
ihead:
    lhu   $t0, -0x7e1a($gp)
    addiu $s1, $s1, 1
    andi  $s1, $s1, 0x3f
    beq   $s1, $t0, iheadend
    lui   $t1, 0xa001
    sll   $t0, $s1, 2
    addu  $t1, $t1, $t0
    jal   devent
    lw    $a0, -0x11e8($t1)
    lw    $t0, 0x48($s3)
    beqz  $t0, ihead
    nop
    b     iback                    # the message ends here already: this event stays in the queue for the code behind
    nop
iheadend:
    lw    $t0, 0x4c($s3)
    slti  $t0, $t0, NEAR           # too short to be worth it
    bnez  $t0, iback
    lw    $t0, -0x7fac($gp)        # the receive that is under way, into the stock buffer
    beqz  $t0, iback
    nop
iwait:
    addiu $t2, $zero, 0x600        # about 0.4 s
    sw    $t2, 0x10($sp)
iwo:
    jal   spoll                    # an answer byte of the session before, if one waits
    nop
    lw    $t0, -0x7fac($gp)
    ori   $t2, $zero, 0x1000
iwt:
    lbu   $t1, 0($t0)
    andi  $t1, $t1, 0x80
    beqz  $t1, igot
    addiu $t2, $t2, -1
    bnez  $t2, iwt
    nop
    lw    $t2, 0x10($sp)
    addiu $t2, $t2, -1
    bnez  $t2, iwo
    sw    $t2, 0x10($sp)
    jal   fail                     # the computer stopped sending
    addiu $a0, $zero, 6
    b     iback
    nop
igot:
    jal   staked                   # copied out, the buffer ready again, its events used
    nop
    bnez  $v0, iback               # the buffer could not be made ready: the stock code will do it
    lw    $t0, 0x48($s3)
    bnez  $t0, iback               # the message ended in a packet taken here (it was shorter than announced)
    lw    $t0, 0x4c($s3)
    slti  $t0, $t0, NEAR
    beqz  $t0, iwait               # else the next packet may hold the end: it comes through the queue
    nop
iback:
    jal   DI                       # the events used here leave the queue, so that the stock code takes packets again
    nop
    lhu   $t0, -0x7e1a($gp)
    sh    $s1, -0x7e50($gp)
    subu  $t0, $t0, $s1
    andi  $t0, $t0, 0x3f
    sh    $t0, -0x7e16($gp)
    jal   EI
    move  $a0, $v0
    lw    $ra, 0x14($sp)
    jr    $ra
    addiu $sp, $sp, 0x18
"""
PARTS = """
# sarm: the stock buffer is made ready for a packet from the computer and its handle stored where the stock code keeps it.
# v0 = 0; or 1 when the descriptor whose turn it is was not free (failure 8): the stock code's handle then stays as it is,
# on a finished descriptor, and its timer routine makes the buffer ready.
sarm:
    addiu $sp, $sp, -0x20
    sw    $ra, 0x1c($sp)
    jal   DI
    nop
    sw    $v0, 0x14($sp)
    lui   $t1, 0xa002
    lw    $t1, -0x29e0($t1)        # the descriptor whose turn it is must be free
    lbu   $t1, 0($t1)
    andi  $t1, $t1, 0x80
    bnez  $t1, sarmbad
    .same 0x9D053170 6 f92bcecb410c63e4      # the stock buffer (A000939Ch) is made ready for 64 bytes from the computer: the original's own call, with its arguments
    beqz  $v0, sarmbad
    nop
    sw    $v0, -0x7fac($gp)
    b     sarmend
    sw    $zero, 0x18($sp)
sarmbad:
    jal   fail
    addiu $a0, $zero, 8
    addiu $t0, $zero, 1
    sw    $t0, 0x18($sp)
sarmend:
    jal   EI
    lw    $a0, 0x14($sp)
    lw    $v0, 0x18($sp)
    lw    $ra, 0x1c($sp)
    jr    $ra
    addiu $sp, $sp, 0x20
"""
TAKE = """
# staked: the packet in the stock buffer is copied out, the buffer cleared as the stock code leaves it and made ready again
# at once (the next packet can then arrive while this one is worked on, a session with interrupts off included); then
# the copy's events go through devent. v0 as sarm gives it.
staked:
    addiu $sp, $sp, -0x28
    sw    $ra, 0x24($sp)
    sw    $s1, 0x20($sp)
    sw    $s4, 0x1c($sp)
    sw    $s0, 0x18($sp)
    lw    $t0, -0x7fac($gp)
    lbu   $s1, 2($t0)
    lbu   $t3, 3($t0)
    andi  $t3, $t3, 3
    sll   $t3, $t3, 8
    or    $s1, $s1, $t3
    srl   $s1, $s1, 2              # events in the packet
    lui   $t4, 0xa001
    addiu $t4, $t4, -0x6c64
    lui   $s4, UBHI
    addiu $s4, $s4, UBLO
    move  $t5, $s4
    addiu $t6, $zero, 16
tkcopy:
    lw    $t7, 0($t4)
    sw    $zero, 0($t4)
    sw    $t7, 0($t5)
    addiu $t4, $t4, 4
    addiu $t6, $t6, -1
    bnez  $t6, tkcopy
    addiu $t5, $t5, 4
    jal   sarm
    nop
    move  $s0, $v0
tkloop:
    beqz  $s1, tkend
    nop
    lw    $a0, 0($s4)
    addiu $s4, $s4, 4
    jal   devent
    addiu $s1, $s1, -1
    b     tkloop
    nop
tkend:
    move  $v0, $s0
    lw    $ra, 0x24($sp)
    lw    $s1, 0x20($sp)
    lw    $s4, 0x1c($sp)
    lw    $s0, 0x18($sp)
    jr    $ra
    addiu $sp, $sp, 0x28
"""
DEC = """
# devent(a0 = a USB MIDI event): its MIDI bytes are taken one by one, as many as the event's kind says (3 for kinds 4, 7 and
# 3; 2 for 6 and 2; 1 for 5 and F; none for 0 and 1). The computer need not send SysEx data in threes: the computer used here sends
# single bytes after every 750 (measured).
#   a data byte    goes through the 7-in-8 unpacking into the frame buffer. A frame is 156 bytes: 154 that carry 134, and two
#                  of padding. When the frames of a session are in, the session is sent. After a failure, and beyond what
#                  the message announced, data bytes are only counted.
#   F7             the message ends: the mark at 48 is set. If data was still to come, that is failure 6.
#   F8 to FF       dropped (MIDI clock)
#   anything else  (another status byte, or a channel message by the event's kind): failure 6, and the mark at 48
devent:
    addiu $sp, $sp, -0x20
    sw    $ra, 0x1c($sp)
    sw    $s0, 0x18($sp)
    sw    $s1, 0x14($sp)
    andi  $t0, $a0, 0xf            # the event's kind
    sltiu $t1, $t0, 8
    bnez  $t1, dvkind
    addiu $t1, $zero, 0xf
    bne   $t0, $t1, dvbad          # 8 to E: a channel message
    nop
dvkind:
    lui   $t1, 0x4000
    ori   $t1, $t1, 0xe7e0         # bytes by kind, two bits each
    sll   $t0, $t0, 1
    srlv  $t1, $t1, $t0
    andi  $s1, $t1, 3
    move  $s0, $a0
dvbyte:
    beqz  $s1, dvend
    srl   $s0, $s0, 8
    andi  $a0, $s0, 0xff
    sltiu $t0, $a0, 0x80
    bnez  $t0, dvdata
    addiu $t1, $zero, 0xf7
    beq   $a0, $t1, dvf7
    sltiu $t0, $a0, 0xf8
    beqz  $t0, dvnext              # a real-time byte: dropped
    nop
    b     dvbad
    nop
dvf7:
    lw    $t0, 0x4c($s3)
    beqz  $t0, dvstop              # all that was announced has come
    nop
dvbad:
    jal   fail
    addiu $a0, $zero, 6
dvstop:
    addiu $t0, $zero, 1
    b     dvend
    sw    $t0, 0x48($s3)
dvdata:
    lw    $t0, 0x4c($s3)           # data bytes of the message still to come
    beqz  $t0, dvnext              # none: more than was announced
    addiu $t0, $t0, -1
    sw    $t0, 0x4c($s3)
    lw    $t0, 0($s3)
    bnez  $t0, dvnext              # after a failure the rest is only counted
    lw    $t1, 0x18($s3)           # place in the frame's 156 bytes
    sltiu $t2, $t1, 154
    beqz  $t2, dvstep
    andi  $t3, $t1, 7
    bnez  $t3, dvput
    nop
    b     dvstep
    sw    $a0, 0x1c($s3)           # the byte with the top bits of the seven behind it
dvput:
    lw    $t4, 0x1c($s3)
    addiu $t3, $t3, -1
    srlv  $t4, $t4, $t3
    andi  $t4, $t4, 1
    sll   $t4, $t4, 7
    or    $a0, $a0, $t4
    lw    $t5, 0x10($s3)
    sb    $a0, 0($t5)
    addiu $t5, $t5, 1
    sw    $t5, 0x10($s3)
dvstep:
    addiu $t1, $t1, 1
    sltiu $t2, $t1, 156
    bnez  $t2, dvnext
    sw    $t1, 0x18($s3)
    sw    $zero, 0x18($s3)         # the frame is complete
    lw    $t0, 0x0c($s3)
    addiu $t0, $t0, -1
    sw    $t0, 0x0c($s3)
    lw    $t5, 0x10($s3)
    lw    $t6, 0x14($s3)
    bne   $t5, $t6, dvnext
    nop
    jal   sess
    nop
dvnext:
    b     dvbyte
    addiu $s1, $s1, -1
dvend:
    lw    $ra, 0x1c($sp)
    lw    $s0, 0x18($sp)
    lw    $s1, 0x14($sp)
    jr    $ra
    addiu $sp, $sp, 0x20
"""
SESS = """
# sess: the frames in the buffer go to the chip as one session, after the answer of the session before has been fetched.
sess:
    addiu $sp, $sp, -0x20
    sw    $ra, 0x1c($sp)
    sw    $s0, 0x18($sp)
    jal   sans
    nop
    lw    $t0, 0($s3)
    bnez  $t0, seend               # a failure before: nothing more goes to the chip
    lw    $t1, 0x24($s3)
    ori   $t0, $t1, 0x40
    sll   $t0, $t0, 24
    lui   $t2, 0x28
    ori   $t2, $t2, 0x01f0
    or    $t0, $t0, $t2
    sw    $t0, 0x2c($s3)           # F0 01 28 4k
    ori   $t0, $zero, 0xf7
    sw    $t0, 0x30($s3)
    jal   DI                       # nothing else may reach the chip from the announcement to the last byte
    nop
    move  $s0, $v0
    addiu $a0, $s3, 0x2c
    addiu $a1, $zero, 5
    addiu $a2, $s3, 0x28
    addiu $t8, $zero, GOWAIT
    jal   xmsg
    addiu $a3, $zero, 1
    bnez  $v0, senogo
    lbu   $t0, 0x28($s3)
    ori   $t1, $zero, 0xa6
    bne   $t0, $t1, senogo         # no go byte: no byte of sound is sent
    lui   $a0, FBUFHI
    addiu $a0, $a0, FBUFLO
    lw    $t1, 0x14($s3)
    subu  $a1, $t1, $a0
    move  $a2, $zero
    lui   $t8, 4
    jal   xmsg
    move  $a3, $zero
    bnez  $v0, senogo
    lw    $t1, 0x24($s3)
    b     seei
    sw    $t1, 8($s3)              # its answer is awaited
senogo:
    jal   fail
    addiu $a0, $zero, 1
seei:
    jal   EI
    move  $a0, $s0
seend:
    jal   snew
    nop
    lw    $ra, 0x1c($sp)
    lw    $s0, 0x18($sp)
    jr    $ra
    addiu $sp, $sp, 0x20
"""
POLL = """
# spoll: answer bytes of the session before that wait in the chip's port are taken; it does not wait for them. With the
# fourth byte the outcome is noted. The chip gives up on a byte that is not taken within about 40 ms, so this is called
# often: for every packet, and four times a millisecond while no packet comes.
spoll:
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
spnext:
    lw    $t0, 8($s3)
    beqz  $t0, spout
    nop
    jal   look
    nop
    bltz  $v0, spout
    lw    $t1, 0x44($s3)
    addu  $t2, $s3, $t1
    sb    $v0, 0x28($t2)
    addiu $t1, $t1, 1
    sltiu $t2, $t1, 4
    bnez  $t2, spnext
    sw    $t1, 0x44($s3)
    lbu   $t0, 0x28($s3)           # A5, status, frames not stored, sum
    lbu   $t1, 0x29($s3)
    lbu   $t2, 0x2a($s3)
    lbu   $t3, 0x2b($s3)
    addu  $t4, $t0, $t1
    addu  $t4, $t4, $t2
    andi  $t4, $t4, 0xff
    bne   $t4, $t3, spfail
    ori   $t5, $zero, 0xa5
    bne   $t0, $t5, spfail
    lw    $t6, 8($s3)              # frames in that session
    sltu  $t7, $t6, $t2
    bnez  $t7, spfail
    subu  $t6, $t6, $t2
    lw    $t7, 4($s3)
    addu  $t7, $t7, $t6
    sw    $t7, 4($s3)              # stored so far
    bnez  $t1, spnote
    move  $a0, $t1
    beqz  $t2, spdone
    nop
spfail:
    addiu $a0, $zero, 1            # the chip did not answer as it should
spnote:
    jal   fail
    nop
spdone:
    sw    $zero, 8($s3)
    sw    $zero, 0x44($s3)
spout:
    lw    $ra, 0x14($sp)
    jr    $ra
    addiu $sp, $sp, 0x18
"""
SANS = """
# sans: waits until the answer of the session before is in, for about half a second at most
sans:
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    sw    $s0, 0x10($sp)
    lui   $s0, ANSWAIT
saloop:
    lw    $t0, 8($s3)
    beqz  $t0, saout
    nop
    jal   spoll
    nop
    addiu $s0, $s0, -1
    bnez  $s0, saloop
    nop
    lw    $t0, 8($s3)
    beqz  $t0, saout
    nop
    jal   fail                     # the chip did not answer
    addiu $a0, $zero, 1
    sw    $zero, 8($s3)
    sw    $zero, 0x44($s3)
saout:
    lw    $ra, 0x14($sp)
    lw    $s0, 0x10($sp)
    jr    $ra
    addiu $sp, $sp, 0x18
"""
LOOK = """
# look -> v0 = the byte that waits in the chip's port, or -1 when none does. Interrupts are off for the look only: a look
# is not something that a timer routine's own use of the port may cut in two.
look:
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    sw    $s4, 0x10($sp)
    jal   DI
    nop
    lui   $t6, 0xbf80
    lui   $t7, 0xbf88
    ori   $t0, $zero, 0x8000
    sw    $t0, 0x6024($t7)         # select the SAM
    @WAIT
    addiu $t0, $zero, 1
    sw    $t0, 0x7020($t6)
    lw    $t0, 0x7040($t6)         # start a status read
    @WAIT
    lw    $t1, 0x7040($t6)         # the status; another status read starts
    @WAIT
    andi  $t1, $t1, 0x80
    bnez  $t1, lknone              # nothing waits
    addiu $s4, $zero, -1
    sw    $zero, 0x7020($t6)
    lw    $t0, 0x7040($t6)         # starts the data strobe; the value is old
    @WAIT
    addiu $t0, $zero, 1
    sw    $t0, 0x7020($t6)         # back to status before collecting the byte, because collecting starts the next strobe
    lw    $s4, 0x7040($t6)
    @WAIT
    andi  $s4, $s4, 0xff
lknone:
    sw    $zero, 0x7020($t6)
    ori   $t0, $zero, 0x8000
    sw    $t0, 0x6028($t7)         # deselect
    jal   EI
    move  $a0, $v0
    move  $v0, $s4
    lw    $ra, 0x14($sp)
    lw    $s4, 0x10($sp)
    jr    $ra
    addiu $sp, $sp, 0x18
"""
WAIT = "sw%d:\n    lw    $t0, 0x7010($t6)\n    andi  $t0, $t0, 0x8000\n    bnez  $t0, sw%d\n    nop\n"
TEXTS = (("entry", ENTRY), ("stream", STREAM), ("stream2", STREAM2), ("reply", REPLY), ("intake", INTAKE), ("arm", PARTS), ("take", TAKE), ("dec", DEC), ("sess", SESS), ("poll", POLL), ("sans", SANS), ("look", LOOK))
def free_zones(raw):
    """The zones of the list that hold DSI's own words in this build and that nothing leads into, largest first."""
    stock = open(STOCK, "rb").read() if not A.layout.BASEOS else None; used = study_room.in_use(raw)
    assert stock is not None, "this build is made for DSI's base only"
    return sorted(((a, n) for a, n in study_room.zones() if a not in used and raw[a - BASE:a - BASE + n] == stock[a - BASE:a - BASE + n]), key=lambda z: -z[1])
def lo(v): return str((v & 0xFFFF) - (0x10000 if v & 0x8000 else 0))
def hi(v): return "%#x" % ((v + 0x8000) >> 16 & 0xFFFF)
def fix(t):
    n = [0]
    def wait(m): n[0] += 1; return WAIT % (n[0], n[0])
    t = re.sub(r"^    @WAIT\n", wait, t, flags=re.M)
    for k, v in (("CMD1", "%#x" % RCMD), ("CMD", "%#x" % CMD), ("SAFEHI", hi(SAFE)), ("SAFELO", lo(SAFE)), ("FBUFHI", hi(FBUF)), ("FBUFLO", lo(FBUF)), ("UBHI", hi(UB)), ("UBLO", lo(UB)), ("MOST", str(MOST)), ("NEAR", str(NEAR)), ("QTIME", str(A.QTIME)), ("GOWAIT", "%#x" % GOWAIT), ("ANSWAIT", "%#x" % ANSWAIT)): t = t.replace(k, v)
    return t
def build():
    raw, lab, n = A.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; sites = {}
    j = lambda to: 2 << 26 | to >> 2 & 0x3FFFFFF
    k = [a for a in range(BASE + 0x79648, BASE + 0x79700, 4) if (W(a), W(a + 4), W(a + 8)) == (0x2522FFA4, j(D.HOOK_BACK), 0x2C4F0019)]     # addiu $v0, $t1, -0x5c; j HOOK_BACK; sltiu $t7, $v0, 0x19
    assert len(k) == 1, "our entry code is not as read: %s" % [hex(a) for a in k]; hook = k[0]
    names = set(re.findall(r"^(\w+):", "".join(fix(t) for _, t in TEXTS), re.M))
    def one(*words):                                        # the one place in our own area with these words in a row
        m = [a for a in range(BASE + 0x79648, BASE + 0x7D000, 4) if all(W(a + 4 * i) == w for i, w in enumerate(words))]; assert len(m) == 1, ([hex(w) for w in words], [hex(a) for a in m]); return m[0]
    sync = one(0x27BDFFE8, 0xAFBF0014, 0xAFA50010, 0x24040013)                              # addiu $sp, $sp, -0x18; sw $ra, 0x14($sp); sw $a1, 0x10($sp); addiu $a0, $zero, 0x13
    assert W(sync + 16) >> 26 == 3 and W(sync + 20) == 0x24060001, "sync is not as read"
    xmsg = one(0x24080008, 0xAFA8003C, 0x00809821) - 40; assert W(xmsg) == 0x27BDFFC0, "the exchange routine is not as read"      # addiu $t0, $zero, 8; sw $t0, 0x3c($sp); move $s3, $a0
    sym = dict(D.SYMBOLS, DI=A.DI, EI=A.EI, USBARM=A.USBARM, ADVANCE=0x9D064558, qwait2=lab["ahead"]["qwait2"], pull=lab["ahead"]["pull"], sync=sync, xmsg=xmsg)
    texts = [(nm, fix(t).splitlines()) for nm, t in TEXTS]; assert UB & 0x8000 and FBUF & 0x8000 and FBUF >= UB + 0x40 and FBUF + MOST * FRAME <= SAFE - 0x400 and UB >= 0xA001D940 + 176 + 42
    size = {nm: len(D.assemble(t, BASE, dict(sym, **{x: BASE for x in names}))[0]) for nm, t in texts}
    zones = free_zones(raw); room = [[a, n_] for a, n_ in zones]; where = {}
    for nm in sorted(size, key=lambda x: -size[x]):         # the largest piece into the smallest zone that takes it
        fit = sorted((z for z in room if z[1] >= size[nm]), key=lambda z: z[1]); assert fit, "no zone for %s (%d bytes)" % (nm, size[nm])
        where[nm] = fit[0][0]; fit[0][0] += size[nm]; fit[0][1] -= size[nm]
    z = dict(sym)
    for rnd in (0, 1):                                      # twice: the pieces call each other
        z0 = dict(z if rnd else dict(sym, **{x: BASE for x in names}))
        for nm, t in texts: code, z0 = D.assemble(t, where[nm], z0); img[at(where[nm]):at(where[nm]) + len(code)] = code if rnd else img[at(where[nm]):at(where[nm]) + len(code)]
        z = z0
    def put_(a, old, new): assert W(a) == old, ("not as read", hex(a), hex(W(a)), hex(old)); struct.pack_into("<I", img, at(a), new); sites[a] = new
    put_(hook + 4, j(D.HOOK_BACK), j(z["stest"]))          # the word before it is the delay slot of the test in front and must stay; the word behind it is this jump's own delay slot
    places = {nm: (where[nm], size[nm]) for nm in size}
    return bytes(img), dict(lab, stream=z, stream_sites=sites, stream_places=places, stream_zones=zones), n
def changed(): out = A.changed(); out.update({a: "stream" for a in build()[1]["stream_sites"]}); return out
def pack7(b):
    out = bytearray()
    for i in range(0, len(b), 7): g = b[i:i + 7]; out += bytes([sum((x >> 7) << k for k, x in enumerate(g))]) + bytes(x & 127 for x in g)
    return bytes(out)
def message(frames, k):
    """The 5Bh message for these frames (each 134 bytes, as build_sam_raw_patch.frame makes them)."""
    n = len(frames); assert 1 <= n < 1 << 14 and all(len(f) == FRAME for f in frames); body = b"".join(pack7(f) + b"\0\0" for f in frames); assert len(body) == 156 * n
    return bytes([0xF0, 1, 0x28, CMD, k, n >> 7, n & 127, 0, 0]) + body + b"\xF7"
def answer(r):
    """-> (status, frames stored) from a 5Ah reply."""
    assert len(r) == 8 and r[:4] == bytes([0xF0, 1, 0x28, RCMD]) and r[7] == 0xF7, r.hex(); return r[4], r[5] << 7 | r[6]
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img); p = lab["stream_places"]
    print("%s; %d word changed in place; %d bytes in %d zones; sha256 %s" % (", ".join("%s %d at %X" % (k, p[k][1], p[k][0]) for k in p), len(lab["stream_sites"]), sum(v[1] for v in p.values()), len({v[0] for v in p.values()}), hashlib.sha256(img).hexdigest()))
