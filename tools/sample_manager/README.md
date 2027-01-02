# Tempest Sample Manager

Part of [Afterstorm](../../README.md). All 640 sound numbers of the Tempest in one window. New here? Start with the [guide](GUIDE.md).

- **On a Mac:** double-click `Tempest Sample Manager.command`. The first start installs `mido`, `python-rtmidi` and `sounddevice` into `.venv` next to it; that needs the internet once. The window opens in your browser. Stop it with Quit in the window.
- **As an application with an icon:** `python3 make_app.py` makes it. The first time, macOS may ask whether it may use files in this folder: choose Allow.
- **As a web page, nothing to install:** open https://smallmargin.github.io/afterstorm-web/ in Chrome on a computer (tried on a Mac; not yet on Windows, where it hands you one firmware file to send with MIDI-OX, nor on Linux, where a long MIDI message can lose parts on its way and the page tells you to go by the Tempest's screen). How it is made: [`web`](web). Use the page or the application, never both at the same time: each would take the other's answers from the Tempest.

The application's window is a page served by your own computer only. The web page is fetched from its address; your files and sounds are worked on in your browser. Either way nothing of yours is uploaded.

## What it does
- Lists, searches and plays all sounds, with their waveforms.
- Adds or replaces sounds from dropped files, with start and end handles. Uses a sound, or a part of it, on another number. Renames, removes, undoes.
- Chops a loop into up to 64 sounds at its hits. Lets a sound last as long as the note, from a point you choose.
- Uses a file as one cycle of a wave. Raises a sound to the level of the factory sounds.
- Repairs 94 short factory waveforms that buzz. This is a choice of yours: it changes how they sound.
- Backs up to a zip of WAV files, and restores only what differs.
- Records the Tempest through an audio interface (application only): one pad, or the beat with its exact length. This needs a cable from the Tempest's outputs, because its USB carries MIDI only.

## Its rules
- No sound is changed before a complete, checked copy of the sample memory is on your computer. The firmware comes first; it does not change the sample memory.
- Factory sounds are never erased.
- The old sounds stay valid until everything new has been written and read back.

| File | What |
|------|------|
| `manager.py`, `page.html` | the program and its window: a page served on this computer only, at a private address that changes at every start; keep that address to yourself |
| `first.py`, `first.html` | the first start, and the firmware window |
| `recorder.py` | recording |
| `web/` | the same program as a web page |
| `demo.py` | a Tempest in memory, to practise with `--demo`; filled with the sounds of your own safety copy |
| `make_app.py` | makes the applications |
| `CREDITS.md` | whose work is used, and the licences |
