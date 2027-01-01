#!/usr/bin/env python3
# The Afterstorm sample-chip program in this file has an additional
# permission under GNU GPLv3 section 7. See ADDITIONAL-PERMISSION.md
# at the repository root.
"""FLASH19 = FLASH18 (build_sam_store_patch.py) + blocks that come as plain bytes ("raw sessions"). Flashes nothing.

Why: a block message 58h reaches the chip as 157 MIDI bytes, and the chip's stock code works on every one of them: it takes the
byte from the input ring, switches to the message parser, builds packets of three, and our code then unpacks 7 bits out of 8.
Per stored block the control CPU runs 8,579 instructions from the packet on (counted in emulation), and the stock steps before
the packet come on top: about 2 ms a block, which is most of what a block costs on the unit. Here the chip reads the bytes of a
block straight from its input ring: seven instructions a byte.

  F0 01 28 4n F7          n = 1 to 7: a session of n frames. The chip answers with one byte, A6h ("go"). When the sender has
                          taken that byte, and only then, the chip takes the next n * 134 bytes from the port as they are,
                          not as MIDI. A go byte that is not taken within about 43 ms opens nothing (the byte stays in the
                          port for whoever reads next). Any other n: no answer, nothing changes.
  frame, 134 bytes        67 words, low byte first:
                            word 0       two check bytes, chosen so that both sums over the 134 bytes come out 0
                                         (s0 += byte, s1 += s0, low 8 bits of each; the sums of 58h, closed to zero)
                            word 1, 2    block number (address / 64): high word, low word
                            words 3-66   the 64 words of the block
                          Each frame is checked and stored like a block of 58h: the same address rules, never a 0 bit to 1,
                          the memory's write buffer, every word read back (FLASH18). While a frame is stored the chip's port
                          keeps taking the bytes of the next one into the ring (1,024 entries; seven frames are 938 bytes).
  answer, 4 bytes         after the last frame: A5h, status of the first frame that was not stored (0 = all stored, else as
                          58h: 2 address, 3 a 0 bit would have to become 1, 4 the memory did not store it, 5 damaged frame),
                          number of frames not stored, low byte of the sum of the three. After the first frame that is not
                          stored the rest of the session is read and thrown away, so the count of bytes always holds.
  time limit              when no byte comes for about 43 ms (65,535 looks into the empty ring) the session ends with
                          status 4 and the number of frames still missing. The sender must then send nothing that is not
                          MIDI: it knows by the answer, which it has to wait for.

What the sender (the Main OS) has to keep to, because bytes of sound must never reach the stock MIDI parser (five of them in a
row, F0 01 28 12 F7, would make the chip declare its own firmware invalid, and others would play notes):
  - nothing else may go to the chip between the 4nh message and the last byte of the session (interrupts off: the Main OS
    sends controllers to the chip from its timer routines);
  - no byte of a frame before A6h has come back; if it does not come, no frame at all;
  - exactly n * 134 bytes, then wait for the four answer bytes.
An older chip build does not know 4nh: it sends no A6h, so nothing raw is ever sent to it.

The ring (as the stock loop at 23CEh uses it): the port's bytes are put into it between two instructions of the control CPU, whatever code runs, so bytes keep coming
in while a frame is stored. With 1,023 entries waiting the port stops taking bytes until software clears bit 7 of I/O register
1; the stock loop does that, the frame reader does not. It need not: the ring is empty when a session opens (the sender sends
nothing between the 4nh message and the go byte) and a session is 938 bytes at most.

Two instructions of the older code change: the test for command 20h (now: 20h, or 4nh) and the start of the status routine
(a frame of a session comes back here in place of sending a status). State word 1039h = INRAW while a frame is being stored.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import build_sam_store_patch as S
T, B = S.T, S.B; OUT = B.OUT.replace("FLASH4", "FLASH19"); END = S.END
INRAW, GO, FRAMES, FRAME = 0x5BB7, 0xA6, 7, 134           # state "a frame of a session is being stored"; the go byte; most frames in a session; bytes in a frame
SLEFT = S.STICKY + 1                                       # RAM page 0900h: frames still to come, first refusal, frames not stored (11C2h-11C4h)
FIRST = B.BUF - 3                                          # where a frame's 67 words go: 103Dh-103Fh are cells of the 58h collector, free between messages; then the load buffer
SRC = """
rawq:                       ; in place of the old test for 20h: R5 = packet type and command, R1 = PTR, the packet ends F7 00
    CPI R5,0620h
    JNZ @rawq2
    LJMP {OLD20}
rawq2:
    LW R4,R5
    ANI R4,FFF0h
    CPI R4,0640h
    JNZ @rawno
    ANI R5,0Fh              ; frames in this session
    JRZ R5,@rawno
    CPI R5,{TOOMANY}
    JC @rawno               ; carry: not below
    LI R1,{SLEFT}
    STX R5,DP0+R1
    CLRW R4
    STX R4,DP0+R1+1         ; first refusal: none
    STX R4,DP0+R1+2         ; frames not stored: 0
    LI R3,{GO}              ; only after this byte does the sender send anything that is not MIDI
    LCALL {SEND}
    JRZ R5,@rawno           ; R5 = 0: the port still held an older byte, so no go byte went out
    LI R5,FFFFh
    LI R0,01h
gone:                       ; the session opens only when the sender has taken the go byte (about 43 ms of patience)
    RDIO R4
    JBNZ R4L,4,@frame
    DJNZ R5,@gone
rawno:
    LJMP {EXIT}
frame:                      ; 67 words from the ring; R1, R2 = the two sums, R6 = looks into the empty ring that are left
    LI R3,{FIRST}
    LI R5,43h
    CLRW R1
    CLRW R2
    LI R6,FFFFh
lo:
    RDFIFO
    JZ @ilo
    ANI R7,FFh
    ADD R1,R7
    ADD R2,R1
    LW R4,R7
hi:
    RDFIFO
    JZ @ihi
    ANI R7,FFh
    ADD R1,R7
    ADD R2,R1
    SHL R7,8
    ADD R4,R7
    STX R4,DP0+R3++
    DJNZ R5,@lo
    LI R6,5A05h             ; damaged, unless both sums are 0
    ANI R1,FFh
    JRNZ R1,@rfail
    ANI R2,FFh
    JRNZ R2,@rfail
    LI R1,{SLEFT}
    LX R4,DP0+R1+1
    JRNZ R4,@rcount         ; a frame before this one was not stored: this one is not looked at
    LI R1,{PTR}
    LI R4,{INRAW}
    STX R4,DP0+R1+5
    LX R2,DP0+R1+10         ; block number, high word and low word (words 1 and 2 of the frame)
    LX R3,DP0+R1+11
    LJMP {ADDR}             ; the address, the rules and the storing of a block message; it ends in the status routine, below
ilo:
    DJNZ R6,@lo
    SJMP @rtmo
ihi:
    DJNZ R6,@hi
rtmo:                       ; the bytes stopped coming: the session is over
    LI R6,5A04h
    LI R1,{SLEFT}
    LX R7,DP0+R1
    LJMP {SHORT}
rstat:                      ; in place of the first instruction of the status routine: R6 = status, R7 = words left
    LI R3,{PTR}
    LX R4,DP0+R3+5
    CPI R4,{INRAW}
    JZ @rdone
    LJMP {STATUS2}
rdone:
    CPI R6,5A00h
    JZ @rnext
rfail:                      ; R6 = why this frame is not stored
    LI R1,{SLEFT}
    LX R4,DP0+R1+1
    JRNZ R4,@rcount
    STX R6,DP0+R1+1
rcount:                     ; R1 = SLEFT
    LX R4,DP0+R1+2
    INCW R4
    STX R4,DP0+R1+2
rnext:
    LI R1,{SLEFT}
    LX R4,DP0+R1
    DECW R4
    STX R4,DP0+R1
    JRZ R4,@rend
    LJMP @frame
rend:
    LX R6,DP0+R1+1          ; the answer: A5h, first refusal (0 = none), frames not stored, sum; it also clears the state and DP1
    LX R7,DP0+R1+2
    LJMP {SHORT}
"""
def build():
    img, lab, items0, code0 = S.build(); img = list(img); o = lambda a: a + 0x80
    nn, st = lab["notnib"], lab["status"]
    assert img[o(nn):o(nn) + 3] == [0xD549, 0x0620, 0xE300 | (lab["out"] - (nn + 3)) & 0xFF], "the test for command 20h is not as read"       # CPI R5,0620h; JNZ out
    assert img[o(st):o(st) + 3] == [0xD348, B.PTR, 0xC4B5], "the status routine is not as read"                                       # LI R3,PTR; LX R4,DP0+R3+5
    pat = [0xF296, 0x8403, 0xF4D8, 0xF4D2, 0x9204, 0xF396, 0x3A0B, 0xD548, B.FULL, 0xD0CE, lab["prog"]]                                 # SHL R2,6 ... STW R2,DP1H; LI R5,FULL; LJMP prog
    at = [a for a in range(lab["ending"], lab["bad"]) if img[o(a):o(a) + len(pat)] == pat]; assert len(at) == 1, "the address part of the block message is not as read"
    assert img[o(lab["short"]):o(lab["short"]) + 2] == [0x7A0A, 0x7A0B], "the short answer is not as read"                           # CLRW DP1L; CLRW DP1H
    assert FIRST + 1 == B.PTR + 10 and SLEFT > S.STICKY and FRAMES * FRAME < 1024
    new = max(a for a in range(END) if img[o(a)]) + 1
    sym = dict(PTR=B.PTR, EXIT=B.EXIT, SEND=lab["send"], SHORT=lab["short"], OLD20=nn + 3, STATUS2=st + 2, ADDR=at[0], INRAW=INRAW, GO=GO, SLEFT=SLEFT, FIRST=FIRST, TOOMANY=FRAMES + 1)
    code, lab19, items = T.assemble(list(img), new, SRC, sym); assert new + len(code) <= END and not any(img[o(new):o(new) + len(code)]), "area not empty (%d words, %d free)" % (len(code), END - new)
    img[o(new):o(new) + len(code)] = code; img[o(nn):o(nn) + 2] = [0xD0CE, lab19["rawq"]]; img[o(st):o(st) + 2] = [0xD0CE, lab19["rstat"]]
    return img, dict(lab, **{"r_" + k: v for k, v in lab19.items()}, rawcode=new, rawsites=(nn, nn + 1, st, st + 1)), items, code
def frame(a, words):
    """The 134 bytes of a frame for the block at word address a (a multiple of 64)."""
    assert a % 64 == 0 and len(words) == 64; bn = a // 64; body = [bn >> 16, bn & 0xFFFF] + list(words); b = bytes(x for w in body for x in (w & 255, w >> 8))
    for c0 in range(256):                                    # the two check bytes that close both sums to zero
        s0 = c0; s1 = c0; c1 = (-(sum(b) + c0)) & 255; s0 += c1; s1 += s0
        for x in b: s0 += x; s1 += s0
        if s0 & 255 == 0 and s1 & 255 == 0: return bytes([c0, c1]) + b
    raise AssertionError("no check bytes")
def sums(data):
    s0 = s1 = 0
    for x in data: s0 = (s0 + x) & 255; s1 = (s1 + s0) & 255
    return s0, s1
if __name__ == "__main__":
    img, lab, items, code = build(); out = struct.pack("<%dH" % len(img), *img); open(OUT, "wb").write(out); top = max(a for a in range(END) if img[a + 0x80])
    print("%d words at %04Xh; %d words of room left; sha256 %s" % (len(code), lab["rawcode"], END - 1 - top, hashlib.sha256(out).hexdigest()))
    if "-l" in sys.argv:
        for a, l, n in items: print("%04X  %-10s %s" % (a, " ".join("%04X" % x for x in code[a - lab["rawcode"]:a - lab["rawcode"] + n]), l))
