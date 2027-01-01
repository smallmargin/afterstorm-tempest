#!/usr/bin/env python3
"""Make the sample manager a double-click application for the Mac: no Terminal window, its own icon.

  make_app.py [--out DIR]      DIR: where the two applications go (default: next to this file)
Makes "Tempest Sample Manager.app" and "Tempest Sample Manager (demo).app". Each is a small folder that starts manager.py
from THIS directory, so the files here stay the program; make the applications again if this directory moves.
The applications may be dragged anywhere (Applications, the Dock). Opened a second time they show the window of the
manager that already runs. Stop it with Quit in the window. What it prints goes to ~/Library/Logs/Tempest Sample Manager.log.
Needs only what macOS brings (iconutil, sips, codesign) and Python 3. The .command files next to this one keep working.
"""
import argparse, json, math, os, plistlib, shutil, struct, subprocess, sys, tempfile, zlib
HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = json.load(open(os.path.join(HERE, "../patcher/changes.json")))["version"]
LAUNCHER = r'''#!/bin/zsh
# Tempest Sample Manager%(tag)s: starts the manager without a Terminal window. Made by make_app.py; do not edit, make it again.
DIR=%(dir)s
LOG="$HOME/Library/Logs/Tempest Sample Manager.log"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
tell() { /usr/bin/osascript -e 'on run a' -e 'display dialog (item 1 of a) with title "Tempest Sample Manager" buttons {"OK"} default button 1 with icon caution' -e 'end run' "$1" >/dev/null 2>&1 }
[[ -f "$DIR/manager.py" ]] || { tell "The sample manager's files are no longer at $DIR. Make the application again with make_app.py."; exit 1 }
cd "$DIR" || exit 1
mkdir -p "${LOG:h}"; print -r -- "--- $(date '+%%Y-%%m-%%d %%H:%%M:%%S') started%(tag)s" >> "$LOG"
if [[ ! -x .venv/bin/python ]] || ! .venv/bin/python -c "import mido, rtmidi, sounddevice" 2>/dev/null; then
  /usr/bin/osascript -e 'display notification "First start: installing the libraries for MIDI and recording. This needs the internet once." with title "Tempest Sample Manager"' >/dev/null 2>&1
  { python3 -m venv .venv && .venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt } >> "$LOG" 2>&1 || { tell "Installing the libraries for MIDI and recording did not work. Is Python 3 installed? Details: $LOG"; exit 1 }
fi
TEMPEST_LOG=1 .venv/bin/python manager.py %(args)s"$@" >> "$LOG" 2>&1 &
pid=$!; trap 'kill $pid 2>/dev/null' TERM INT HUP
wait $pid; rc=$?
if kill -0 $pid 2>/dev/null; then wait $pid; rc=0; fi          # we were asked to end: the manager stops cleanly
(( rc == 0 )) || tell "The sample manager stopped: $(tail -n 1 "$LOG" | cut -c 1-400)   (More in $LOG)"
exit $rc
'''
def png(w, h, px):
    """px: bytes, RGBA rows. -> a PNG file."""
    raw = b"".join(b"\0" + px[y * w * 4:(y + 1) * w * 4] for y in range(h)); ck = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return b"\x89PNG\r\n\x1a\n" + ck(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + ck(b"IDAT", zlib.compress(raw, 9)) + ck(b"IEND", b"")
def box(x, y, cx, cy, hw, hh, r):
    """Distance from (x, y) to a rounded box (negative inside)."""
    dx, dy = abs(x - cx) - (hw - r), abs(y - cy) - (hh - r)
    return math.hypot(max(dx, 0), max(dy, 0)) + min(max(dx, dy), 0) - r
BARS = (.16, .30, .52, .78, 1.0, .64, .86, .44, .58, .30, .20, .12)                       # a drum hit: fast up, slow down
def icon(n=1024, demo=False):
    """The picture: a dark tile with a sound's outline in bars, the played part bright between two trim lines."""
    s = n / 1024; half, rad = 412 * s, 185 * s; c = n / 2; out = bytearray(n * n * 4)
    top, bot = (38, 40, 48), (20, 21, 26); warm, dull, line = ((120, 200, 255) if demo else (255, 176, 46)), (92, 96, 110), (236, 238, 244)
    bw, gap = 34 * s, 22 * s; x0 = c - (len(BARS) * bw + (len(BARS) - 1) * gap) / 2; span = 250 * s
    bars = [(x0 + i * (bw + gap) + bw / 2, max(v * span, bw / 2 + 2 * s), 2 <= i <= 8) for i, v in enumerate(BARS)]
    marks = [bars[2][0] - bw / 2 - gap / 2, bars[8][0] + bw / 2 + gap / 2]
    for y in range(n):
        py = y + .5; t = min(max((py - (c - half)) / (2 * half), 0), 1); bg = [top[k] + (bot[k] - top[k]) * t for k in range(3)]
        for x in range(n):
            px = x + .5; a = min(max(.5 - box(px, py, c, c, half, half, rad), 0), 1)
            if a <= 0: continue
            col = bg
            for bx, bh, lit in bars:
                if abs(px - bx) <= bw / 2 + 1:
                    k = min(max(.5 - box(px, py, bx, c, bw / 2, bh, bw / 2), 0), 1)
                    if k > 0: f = warm if lit else dull; col = [col[j] + (f[j] - col[j]) * k for j in range(3)]
                    break
            for mx in marks:
                if abs(px - mx) <= 4 * s + 1:
                    k = min(max(.5 - box(px, py, mx, c, 3 * s, 300 * s, 3 * s), 0), 1) * .9
                    if k > 0: col = [col[j] + (line[j] - col[j]) * k for j in range(3)]
            o = (y * n + x) * 4; out[o:o + 4] = bytes((round(col[0]), round(col[1]), round(col[2]), round(a * 255)))
    return bytes(out)
def icns(path, demo):
    with tempfile.TemporaryDirectory() as d:
        big = os.path.join(d, "big.png"); open(big, "wb").write(png(1024, 1024, icon(1024, demo))); st = os.path.join(d, "icon.iconset"); os.mkdir(st)
        for size in (16, 32, 128, 256, 512):
            for mul, name in ((1, "icon_%dx%d.png" % (size, size)), (2, "icon_%dx%d@2x.png" % (size, size))):
                px = size * mul; f = os.path.join(st, name)
                if px == 1024: shutil.copy(big, f)
                else: subprocess.run(["/usr/bin/sips", "-z", str(px), str(px), big, "--out", f], check=True, capture_output=True)
        subprocess.run(["/usr/bin/iconutil", "-c", "icns", st, "-o", path], check=True, capture_output=True)
SIGN = "Tempest Sample Manager: this application folder was made by make_app.py and may be replaced by it.\n"
def make(out, demo):
    name = "Tempest Sample Manager (demo)" if demo else "Tempest Sample Manager"; app = os.path.join(out, name + ".app"); c = os.path.join(app, "Contents")
    ident = "local.tempest.sample-manager" + (".demo" if demo else ""); sign = os.path.join(c, "Resources", "made-by-make_app.txt")
    if os.path.lexists(app):                                   # replaced only if this script made it: its own note inside, and its own name in the property list
        try: ours = not os.path.islink(app) and open(sign).read() == SIGN and plistlib.load(open(os.path.join(c, "Info.plist"), "rb")).get("CFBundleIdentifier") == ident
        except Exception: ours = False
        if not ours: sys.exit("%s is there already and was not made by this version of the program. Nothing was changed. Move it away first." % app)
        shutil.rmtree(app)
    os.makedirs(os.path.join(c, "MacOS")); os.makedirs(os.path.join(c, "Resources")); quote = "'" + HERE.replace("'", "'\\''") + "'"
    f = os.path.join(c, "MacOS", "launcher"); open(f, "w").write(LAUNCHER % dict(dir=quote, tag=" (demo)" if demo else "", args="--demo " if demo else "")); os.chmod(f, 0o755)
    plistlib.dump(dict(CFBundleName=name, CFBundleDisplayName=name, CFBundleIdentifier=ident, CFBundleExecutable="launcher", CFBundleIconFile="icon",
                       CFBundlePackageType="APPL", CFBundleShortVersionString=VERSION, CFBundleVersion=VERSION, CFBundleInfoDictionaryVersion="6.0", LSMinimumSystemVersion="11.0", LSUIElement=True, NSHighResolutionCapable=True,
                       NSMicrophoneUsageDescription="The sample manager records the Tempest's sound through an input of your audio interface."), open(os.path.join(c, "Info.plist"), "wb"))
    icns(os.path.join(c, "Resources", "icon.icns"), demo); open(sign, "w").write(SIGN)
    r = subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", app], capture_output=True, text=True)          # signed for this Mac only, so that macOS can remember what the application may do
    return app, r.returncode == 0
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--out", default=HERE); a = ap.parse_args()
    if sys.platform != "darwin": sys.exit("This makes applications for the Mac only.")
    os.makedirs(a.out, exist_ok=True)
    for demo in (False, True):
        app, signed = make(a.out, demo); print("made %s%s" % (app, "" if signed else " (not signed: macOS may ask more often what it may do)"))
if __name__ == "__main__": main()
