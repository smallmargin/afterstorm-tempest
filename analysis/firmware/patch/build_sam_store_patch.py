#!/usr/bin/env python3
# The Afterstorm sample-chip program in this file has an additional
# permission under GNU GPLv3 section 7. See ADDITIONAL-PERMISSION.md
# at the repository root.
"""FLASH18 = FLASH17 (build_sam_sum_patch.py) + quicker storing of a block. Flashes nothing.

Two changes to the way a block of 64 words gets into the sample memory (operation B and the block message 58h):

1. The memory's write buffer. Up to FLASH17 every word is its own program command (S29GL-P datasheet: 60 us a word, typical,
   so about 3.8 ms a block). Now each half of a block goes as one buffer of 32 words (480 us typical, so about 1 ms a block):
   unlock, 25h and the count (1Fh) at the sector address, 32 words, 29h. A buffer must lie in one 32-word page of the memory;
   blocks start on multiples of 64, so each half is exactly one. The last word loaded shows when it is done (bit 7 inverted
   until then); the wait ends early when the memory shows its own time limit (bit 5) or an abort (bit 1), and has a limit of
   its own. Afterwards all 32 words are read back and compared. A half that already holds what is
   wanted is not stored at all, as before word by word. On a time-out or a word that reads back wrong: abort reset and reset,
   status 5A04.

2. The block message is answered before it is stored. Everything that can be refused is checked first, as before (damaged
   message 5A05, address 5A02, a 0 bit that would have to become 1: 5A03); then the four answer bytes go out with status 0,
   and then the block is stored. So the Main OS has its answer about a millisecond earlier and brings the next block while
   this one is being stored; the chip's port takes those bytes by itself in the meantime.
   If storing fails after the answer, the chip remembers it (RAM word STICKY = FAILED) and the next block that gets as far
   as storing is refused with the new status 8 (5A08: "a block before this one was not stored"), is not stored, and clears the
   memory of it. The computer checks everything it wrote at the end in any case (sums or read-back), so a block lost this way
   cannot go unnoticed; 5A08 only tells it earlier.
   Operation B (blocks loaded nibble by nibble, the older commands) answers after storing, as before, with its status block.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import build_sam_sum_patch as U
T, B = U.T, U.B; OUT = B.OUT.replace("FLASH4", "FLASH18"); END = 0x3F00
STICKY, FAILED, TAKEN = 0x11C1, 0xF41D, 0x5BB6            # RAM page 0900h (11C0h is the last word used up to FLASH17); state "answered, storing"
SRC = """
store:                      ; from the old loop: R2 = offset in the page, R3 = BUF, R7 = 40h, DP1 = page:0000; all checks passed
    LI R1,{PTR}
    LX R4,DP0+R1+5
    CPI R4,{INBULK}
    JNZ @half               ; operation B: its answer comes after storing
    LI R1,{STICKY}
    LX R4,DP0+R1
    CPI R4,{FAILED}
    JNZ @early
    CLRW R4                 ; a block before this one was answered as taken and then not stored: say so now, store nothing
    STX R4,DP0+R1
    LI R6,5A08h
    LJMP {STATUS}
early:
    LI R1,{PTR}
    LI R4,{TAKEN}
    STX R4,DP0+R1+5
    LI R3,A5h               ; the answer: A5h, status 0, 0 words left, sum
    LCALL {SEND}
    CLRW R3
    LCALL {SEND}
    CLRW R3
    LCALL {SEND}
    LI R3,A5h
    LCALL {SEND}
    LI R3,{BUF}
half:                       ; R6 = 0 once this half has been stored
    LI R6,5A04h
again:
    LI R5,20h
cmp:
    LX R0,DP1+R2++
    LX R4,DP0+R3++
    CMP R0,R4
    JNZ @differ
    DJNZ R5,@cmp
    SBI R7,20h
    JRNZ R7,@half
    LI R6,5A00h
leave:                      ; R6 = status, R7 = words left
    LI R1,{PTR}
    LX R4,DP0+R1+5
    CPI R4,{TAKEN}
    JZ @quiet
    LJMP {STATUS}
quiet:                      ; answered already: remember a failure, and leave as the answer routine does
    CLRW R4
    STX R4,DP0+R1+5
    CPI R6,5A00h
    JZ @clean
    LI R1,{STICKY}
    LI R4,{FAILED}
    STX R4,DP0+R1
clean:
    CLRW DP1L
    CLRW DP1H
    LJMP {EXIT}
differ:
    JRZ R6,@fail            ; stored, and still not what was wanted
    LI R0,21h               ; back to the first word of this half
    SUB R0,R5
    SUB R2,R0
    SUB R3,R0
    LI R1,0555h
    LI R0,AAh
    STX R0,DP1+R1
    LI R1,02AAh
    LI R0,55h
    STX R0,DP1+R1
    LI R0,25h               ; write buffer load, at the sector address
    STX R0,DP1
    LI R0,1Fh               ; 32 words
    STX R0,DP1
    LI R5,20h
fill:
    LX R4,DP0+R3++
    STX R4,DP1+R2++
    DJNZ R5,@fill
    LI R0,29h               ; program buffer to flash
    STX R0,DP1
    DECW R2                 ; the last word loaded: bit 7 reads inverted until the buffer is stored
    LI R1,08h               ; 8 x 65,535 looks, over three million instructions, against 480 us typical
wait0:
    LI R5,FFFFh
wait:
    LX R0,DP1+R2
    CMP R0,R4
    JZ @stored
    ANI R0,22h              ; bit 5: the memory's own time limit has passed. Bit 1: it has aborted the buffer. Both are 0 while it stores
    JRNZ R0,@gaveup
    DJNZ R5,@wait
    DJNZ R1,@wait0
    SJMP @fail
gaveup:                     ; or it is done and the word read was caught changing over, or is simply another word: look again
    LX R0,DP1+R2
    LX R0,DP1+R2
    CMP R0,R4
    JZ @stored
fail:
    LI R1,0555h             ; out of whatever state the memory is in: abort reset, then reset
    LI R0,AAh
    STX R0,DP1+R1
    LI R1,02AAh
    LI R0,55h
    STX R0,DP1+R1
    LI R1,0555h
    LI R0,F0h
    STX R0,DP1+R1
    STX R0,DP1
    LI R6,5A04h
    SJMP @leave
stored:
    CLRW R6
    SBI R2,1Fh              ; from the first word again: all 32 must read back
    SBI R3,20h
    SJMP @again
"""
def build():
    img, lab, items0, code0 = U.build(); img = list(img); o = lambda a: a + 0x80; w = lab["word"]
    old, _, _ = T.assemble(list(img), w, "    LX R4,DP0+R3++\n    LX R0,DP1+R2\n", {})
    assert img[o(w):o(w) + 2] == old and img[o(w) - 2:o(w)] == [T.assemble(list(img), 0, "    LI R3,{BUF}\n", dict(BUF=B.BUF))[0][0], B.BUF], "the word loop is not where it was"
    new = max(a for a in range(END) if img[o(a)]) + 1
    sym = dict(PTR=B.PTR, INBULK=B.INBULK, STICKY=STICKY, FAILED=FAILED, TAKEN=TAKEN, STATUS=lab["status"], SEND=lab["send"], EXIT=B.EXIT, BUF=B.BUF)
    code, lab18, items = T.assemble(list(img), new, SRC, sym); assert new + len(code) <= END and not any(img[o(new):o(new) + len(code)]), "area not empty"
    img[o(new):o(new) + len(code)] = code; img[o(w):o(w) + 2] = [0xD0CE, lab18["store"]]
    return img, dict(lab, **{"b_" + k: v for k, v in lab18.items()}, storecode=new), items, code
if __name__ == "__main__":
    img, lab, items, code = build(); out = struct.pack("<%dH" % len(img), *img); open(OUT, "wb").write(out); top = max(a for a in range(END) if img[a + 0x80])
    print("%d words at %04Xh; %d words of room left; sha256 %s" % (len(code), lab["storecode"], END - 1 - top, hashlib.sha256(out).hexdigest()))
    if "-l" in sys.argv:
        for a, l, n in items: print("%04X  %-10s %s" % (a, " ".join("%04X" % x for x in code[a - lab["storecode"]:a - lab["storecode"] + n]), l))
