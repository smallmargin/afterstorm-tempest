#!/usr/bin/env python3
"""
tempest_sample_dump.py — host-side receiver for the dump of the first step (build_dump_patch.py).

Part of Afterstorm (own samples for the Tempest). It receives the raw 4 MB memory chip of the
main processor from a Tempest running our *dump patch*, reassembles and 7-bit-unpacks the
stream, verifies it, and writes a raw chip image. When this was written that chip was taken
for the sample memory; it is the store of sounds, beats and projects. The tools that read the
sample memory (tempest_sam_dump.py, the sample manager) use the packing from here.
The dump command used by this receiver is absent from Afterstorm 0.9.

This script is also the authoritative definition of the DUMP WIRE FORMAT v1 that the
firmware side must implement. The firmware reuses the stock SysEx TX primitives
(FUN_9d060678 header, FUN_9d043404 7-in-8 packer, FUN_9d0434f0 flush, FUN_9d060608
literal byte, FUN_9d061150 port flush) — so the packing here is the exact inverse of
the stock packer FUN_9d043404.

Live MIDI needs `mido` + a backend (`pip install mido python-rtmidi`). The --selftest
and --decode modes are pure Python and need no MIDI and no hardware.

================================  DUMP WIRE FORMAT v1  ========================
All messages are DSI SysEx:  F0 01 28 <cmd> ... F7   (mfr id 01 28).
Data bytes are 7-bit; chip bytes are carried 7-in-8 packed (see pack7/unpack7).

  Host -> Tempest   request:   F0 01 28 50 F7
  Tempest -> Host   data:      F0 01 28 51 <seqH> <seqL> <packed...> F7
                                 seq = seqH<<7 | seqL   (0-based message index)
                                 <packed> = pack7 of up to BYTES_PER_MSG raw chip bytes
  Tempest -> Host   trailer:   F0 01 28 52 <tw0 tw1 tw2 tw3> <ck0 ck1 ck2 ck3 ck4> F7
                                 total_words = tw0 | tw1<<7 | tw2<<14 | tw3<<21   (septets, LSB first)
                                 checksum32  = ck0 | ck1<<7 | ... | ck4<<28       (low 32 bits used)

- Chip bytes are sent in the order the PIC32 reads them: each 16-bit word low byte
  then high byte (little-endian). The output file is that raw image verbatim.
- checksum32 = (sum of all data bytes) mod 2**32. It is a transport sanity check;
  the real integrity check is dumping twice and comparing, plus the SHA-256 printed.
- Message k carries chip bytes [k*BYTES_PER_MSG : k*BYTES_PER_MSG + len_k], where
  len_k = min(BYTES_PER_MSG, total_bytes - k*BYTES_PER_MSG). The packer zero-pads its
  final 7-byte group, so the receiver keeps only len_k bytes per message.
==============================================================================
"""

import argparse
import hashlib
import sys
import time

MFR = (0x01, 0x28)
CMD_REQUEST = 0x50
CMD_DATA = 0x51
CMD_TRAILER = 0x52
BYTES_PER_MSG = 1024          # 512 words; matches the stock 0x200-word block
CHIP_WORDS = 0x200000         # 4 MiB / 2; selftest size only (live size comes from the trailer)
CHIP_BYTES = CHIP_WORDS * 2


# ----------------------------------------------------------------------------
# 7-in-8 packing — exact inverse of firmware FUN_9d043404 (+ FUN_9d0434f0 padding)
# ----------------------------------------------------------------------------
def pack7(data: bytes) -> bytes:
    """Pack raw bytes 7-in-8: each group of 7 input bytes -> 8 output bytes
    [highbits, b0&7F .. b6&7F], highbits bit k = bit7 of input byte k. The final
    partial group is zero-padded to 7 (as FUN_9d0434f0 does)."""
    out = bytearray()
    for i in range(0, len(data), 7):
        g = bytes(data[i:i + 7])
        g = g + bytes(7 - len(g))              # zero-pad final group
        h = 0
        for k in range(7):
            h |= ((g[k] >> 7) & 1) << k
        out.append(h)
        out.extend(g[k] & 0x7f for k in range(7))
    return bytes(out)


def unpack7(packed: bytes, raw_len: int) -> bytes:
    """Inverse of pack7. Returns exactly raw_len bytes (drops the group padding)."""
    out = bytearray()
    for i in range(0, len(packed) - 7, 8):
        grp = packed[i:i + 8]
        h = grp[0]
        for k in range(7):
            out.append((grp[1 + k] & 0x7f) | (((h >> k) & 1) << 7))
    if len(out) < raw_len:
        raise ValueError(f"packed payload too short: got {len(out)} raw bytes, "
                         f"need {raw_len}")
    return bytes(out[:raw_len])


def septets_le(value: int, n: int) -> list:
    return [(value >> (7 * i)) & 0x7f for i in range(n)]


def from_septets_le(vals) -> int:
    v = 0
    for i, s in enumerate(vals):
        v |= (s & 0x7f) << (7 * i)
    return v


def checksum32(data: bytes) -> int:
    return sum(data) & 0xFFFFFFFF


# ----------------------------------------------------------------------------
# Message building / parsing
# ----------------------------------------------------------------------------
def build_request() -> bytes:
    return bytes([0xF0, MFR[0], MFR[1], CMD_REQUEST, 0xF7])


def build_data_msg(seq: int, chip_bytes: bytes) -> bytes:
    """Build one 0x51 data message (used by --selftest to synthesise a stream)."""
    body = [0xF0, MFR[0], MFR[1], CMD_DATA, (seq >> 7) & 0x7f, seq & 0x7f]
    body += list(pack7(chip_bytes))
    body.append(0xF7)
    return bytes(body)


def build_trailer(total_words: int, cksum: int) -> bytes:
    body = [0xF0, MFR[0], MFR[1], CMD_TRAILER]
    body += septets_le(total_words, 4)
    body += septets_le(cksum, 5)
    body.append(0xF7)
    return bytes(body)


class DumpAssembler:
    """Collects 0x51 data messages and a 0x52 trailer, then assembles + verifies."""

    def __init__(self):
        self.chunks = {}          # seq -> packed payload bytes
        self.total_words = None
        self.cksum = None
        self.done = False

    def feed(self, sysex: bytes) -> bool:
        """Feed one complete SysEx message (F0..F7). Returns True if it was ours."""
        if len(sysex) < 5 or sysex[0] != 0xF0 or sysex[-1] != 0xF7:
            return False
        if (sysex[1], sysex[2]) != MFR:
            return False
        cmd = sysex[3]
        payload = sysex[4:-1]
        if cmd == CMD_DATA:
            seq = (payload[0] << 7) | payload[1]
            self.chunks[seq] = bytes(payload[2:])
            return True
        if cmd == CMD_TRAILER:
            self.total_words = from_septets_le(payload[0:4])
            self.cksum = from_septets_le(payload[4:9])
            self.done = True
            return True
        return False

    def missing(self):
        if self.total_words is None:
            return None
        total_bytes = self.total_words * 2
        n = (total_bytes + BYTES_PER_MSG - 1) // BYTES_PER_MSG
        return [s for s in range(n) if s not in self.chunks]

    def assemble(self) -> bytes:
        if self.total_words is None:
            raise ValueError("no trailer received; dump incomplete")
        total_bytes = self.total_words * 2
        miss = self.missing()
        if miss:
            raise ValueError(f"missing {len(miss)} message(s): "
                             f"{miss[:8]}{'...' if len(miss) > 8 else ''}")
        buf = bytearray()
        n = (total_bytes + BYTES_PER_MSG - 1) // BYTES_PER_MSG
        for seq in range(n):
            want = min(BYTES_PER_MSG, total_bytes - seq * BYTES_PER_MSG)
            buf += unpack7(self.chunks[seq], want)
        if len(buf) != total_bytes:
            raise ValueError(f"assembled {len(buf)} bytes, trailer says {total_bytes}")
        got = checksum32(buf)
        if got != self.cksum:
            raise ValueError(f"checksum mismatch: computed {got:#010x}, "
                             f"trailer {self.cksum:#010x}")
        return bytes(buf)


# ----------------------------------------------------------------------------
# SysEx stream splitting (for --decode on a captured byte stream)
# ----------------------------------------------------------------------------
def split_sysex(stream: bytes):
    msgs, cur, inmsg = [], bytearray(), False
    for b in stream:
        if b == 0xF0:
            cur, inmsg = bytearray([b]), True
        elif b == 0xF7 and inmsg:
            cur.append(b)
            msgs.append(bytes(cur))
            cur, inmsg = bytearray(), False
        elif inmsg:
            cur.append(b)
    return msgs


def finalize(asm: DumpAssembler, outfile: str):
    img = asm.assemble()
    with open(outfile, "wb") as f:
        f.write(img)
    sha = hashlib.sha256(img).hexdigest()
    print(f"  wrote {outfile}  ({len(img)} bytes = {len(img)/1048576:.2f} MiB)")
    print(f"  SHA-256: {sha}")
    print(f"  checksum32 (verified): {asm.cksum:#010x}")
    print("  Keep this file safe, and note its SHA-256 beside it.")
    return img


# ----------------------------------------------------------------------------
# Modes
# ----------------------------------------------------------------------------
def mode_selftest():
    import os
    print("[selftest] pack7/unpack7 round-trip ...")
    for n in (0, 1, 6, 7, 8, 13, 14, 1024, 4095):
        data = os.urandom(n)
        assert unpack7(pack7(data), n) == data, f"round-trip failed at n={n}"
    # Known-vector: verify the high-bits layout matches the firmware exactly.
    v = bytes([0x80, 0x01, 0xFF, 0x00, 0x7F, 0x80, 0x00])
    p = pack7(v)
    assert p[0] == 0b0100101, f"highbits byte wrong: {p[0]:#04x}"   # bits set for bytes 0,2,5
    assert p[1:8] == bytes([0x00, 0x01, 0x7f, 0x00, 0x7f, 0x00, 0x00])
    print("  pack7/unpack7 OK (incl. high-bits layout vector)")

    print("[selftest] synthesise a full 4 MiB stream and decode it ...")
    img = bytes((i * 2654435761) & 0xff for i in range(CHIP_BYTES))  # deterministic
    stream = bytearray()
    n = (len(img) + BYTES_PER_MSG - 1) // BYTES_PER_MSG
    for seq in range(n):
        stream += build_data_msg(seq, img[seq * BYTES_PER_MSG:(seq + 1) * BYTES_PER_MSG])
    stream += build_trailer(CHIP_WORDS, checksum32(img))
    asm = DumpAssembler()
    for m in split_sysex(bytes(stream)):
        asm.feed(m)
    out = asm.assemble()
    assert out == img, "synthetic round-trip mismatch"
    print(f"  {n} data messages + trailer -> {len(out)} bytes, checksum + content match")
    print("[selftest] PASS")
    return 0


def mode_decode(path: str, outfile: str):
    print(f"[decode] reading captured stream {path} ...")
    stream = open(path, "rb").read()
    msgs = split_sysex(stream)
    asm = DumpAssembler()
    ours = sum(asm.feed(m) for m in msgs)
    print(f"  {len(msgs)} SysEx messages, {ours} ours, "
          f"{len(asm.chunks)} data + {'trailer' if asm.done else 'NO trailer'}")
    finalize(asm, outfile)
    return 0


def mode_list():
    mido = _need_mido()
    print("Input ports:")
    for p in mido.get_input_names():
        print("  ", p)
    print("Output ports:")
    for p in mido.get_output_names():
        print("  ", p)
    return 0


def mode_dump(in_port, out_port, outfile, timeout, save_raw):
    mido = _need_mido()
    asm = DumpAssembler()
    raw = bytearray()
    print(f"[dump] opening in={in_port!r} out={out_port!r}")
    with mido.open_input(in_port) as inp, mido.open_output(out_port) as outp:
        outp.send(mido.Message('sysex', data=list(build_request()[1:-1])))
        print("  request sent; receiving (Ctrl-C to abort) ...")
        last = time.time()
        while True:
            for msg in inp.iter_pending():
                if msg.type != 'sysex':
                    continue
                full = bytes([0xF0]) + bytes(msg.data) + bytes([0xF7])
                if save_raw:
                    raw += full
                if asm.feed(full):
                    last = time.time()
                    if len(asm.chunks) % 256 == 0:
                        print(f"    {len(asm.chunks)} messages ...")
                if asm.done:
                    break
            if asm.done:
                break
            if time.time() - last > timeout:
                print(f"  ! timeout ({timeout}s) with no new data; "
                      f"{len(asm.chunks)} messages, trailer={asm.done}")
                break
            time.sleep(0.002)
    if save_raw:
        open(save_raw, "wb").write(raw)
        print(f"  raw capture saved: {save_raw}")
    if not asm.done:
        print("  ! incomplete (no trailer). Re-run, or --decode the raw capture.")
        return 2
    finalize(asm, outfile)
    return 0


def _need_mido():
    try:
        import mido
        return mido
    except ImportError:
        sys.exit("mido not installed. `pip install mido python-rtmidi`, "
                 "or use --selftest / --decode which need no MIDI.")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Receiver for the dump of the first step: the main processor's memory chip (wire format v1).")
    ap.add_argument("--list", action="store_true", help="list MIDI ports and exit")
    ap.add_argument("--selftest", action="store_true", help="offline pack/unpack + stream round-trip")
    ap.add_argument("--decode", metavar="CAPTURE", help="decode a captured SysEx byte stream")
    ap.add_argument("--in", dest="in_port", metavar="PORT", help="MIDI input port (live dump)")
    ap.add_argument("--out", dest="out_port", metavar="PORT", help="MIDI output port (live dump)")
    ap.add_argument("--outfile", default="main_chip_dump.bin", help="output image path")
    ap.add_argument("--save-raw", metavar="FILE", help="also save the raw SysEx capture")
    ap.add_argument("--timeout", type=float, default=15.0, help="seconds of silence before giving up")
    a = ap.parse_args(argv)

    if a.selftest:
        return mode_selftest()
    if a.list:
        return mode_list()
    if a.decode:
        return mode_decode(a.decode, a.outfile)
    if a.in_port and a.out_port:
        return mode_dump(a.in_port, a.out_port, a.outfile, a.timeout, a.save_raw)
    ap.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
