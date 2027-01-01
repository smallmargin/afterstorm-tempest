"""Where our pieces of the Main OS go. BASEOS=1.5.6.0: into the room Tempester OS 1.5.6.0 leaves free, on top of its image
(a folder beside the original's, made by a tool that is not part of this repository); every test then takes that image as "stock". Unset: DSI's 1.5.0.2."""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os
BASEOS = os.environ.get("BASEOS", ""); assert BASEOS in ("", "1.5.6.0"), "no layout for " + BASEOS
FOLDER = "tempester_" + BASEOS if BASEOS else "tempest_os_1.5.0.2"
def put(stock, over): return over if BASEOS else stock
def mark(img, *spans):
    """Fingerprint of stretches (offset, bytes) of an image. A stretch of the original of three instructions or more is known in
    these scripts by this alone, not by its values; the values come from the user's own copy."""
    return hashlib.sha256(b"".join(bytes(img[o:o + n]) for o, n in spans)).hexdigest()[:16]
def free(k, base, lo=0x79648, hi=0x7D000):
    """Is offset k room for us? In DSI's image one area, on top of Tempester every blank word below the updater's page."""
    return 0x79648 <= k < 0x7F000 and base[k:k + 4] == b"\xFF" * 4 if BASEOS else lo <= k < hi
