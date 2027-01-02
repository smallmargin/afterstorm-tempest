# The sample manager as a web page

The same Python as in the application, run in the browser. It is online at https://smallmargin.github.io/afterstorm-web/

Tested in Chrome on a Mac against a Tempest in memory. On one real Tempest the page of version 0.9.1 was used from that address. Not yet tried on Windows or Linux.

- **Put it together:** `python3 build_web.py OUTDIR --pyodide DIR`. DIR is the folder `package` of Pyodide from the npm registry (tested with 314.0.8). OUTDIR goes onto any web host as it is; it needs https, or localhost.
- **Browsers:** needs Web MIDI, so not Safari. Tested: Chrome 159.
- **Linux:** not tried; what follows is read in source. Chrome gives a long message to the kernel in events of 256 bytes, without waiting and without looking at the result (`SendMidiData` in its `media/midi/midi_manager_alsa.cc`). The kernel's bridge to the device drops an event that its output buffer has no room for at that moment (`dump_midi` in `sound/core/seq/seq_midi.c`; the kernel log then says "MIDI output buffer overrun"). The buffer is one memory page by default, often 4,096 bytes, and empties while the device takes data, so this is no fixed longest message; but a firmware file of 37 KB or 600 KB may well lose parts. The Tempest's updaters take in the whole file and check it before they write, so a file with holes stops the count on the screen and nothing is written; a file that did arrive is written, and the page cannot tell which happened. That is why the window on Linux says to go by the Tempest's screen. A sound goes in messages of about 5 KB; the answer to each says how much of it is stored, and the rest goes again, so a sound may still get across, more slowly. What is stored of an unfinished sound stays in the memory without being part of any sound. Reported to help by others, with other instruments: a larger `output_buffer_size` of the kernel module `snd_seq_midi` (for example 131072; the kernel allows at most 1048576). It is a setting for the whole system, read when an output is opened, so the Tempest's port has to be opened anew afterwards (close every program that uses it, or reconnect the Tempest); note the old value, found in `/sys/module/snd_seq_midi/parameters/output_buffer_size`, to put it back. Nobody has tried this with a Tempest: take it as an experiment.
- **Windows:** not tried; read in source. Chrome's usual MIDI code on Windows drops a message longer than 256 KB without a word (`kSysExSizeLimit` in its `media/midi/midi_manager_win.cc`; its other code for Windows, behind a switch that is off by default, has no such limit in its source, and whether a long message gets across that way is not known), and the main system's file is one message of about 600 KB. So on Windows the window keeps the buttons for that file and for going back disabled, whatever the browser: it gives the files to send with MIDI-OX and goes on after "Check the Tempest". As a second lock the page itself refuses a message over 256 KB there. Everything else uses short messages.
- **Not here:** recording from the Tempest.
- **Without internet:** after the first visit the page starts without it. All its files are kept in the browser, always of one version; a newer version is fetched in the background and used at the next start.
- **Page or application, not both at once:** each would take the other's answers from the Tempest. Each keeps its own safety copy and backups; the sounds on the Tempest are the same for both.
- Nothing is uploaded: files stay in the browser's store until they are saved as files.

| File | What |
|------|------|
| `index.html`, `shell.js` | the page: MIDI, sound file conversion, keeping the computer awake, the window in a frame |
| `worker.js`, `web.py` | the Python program and what the browser lacks: waiting, MIDI link, files |
| `store.js` | keeps the files in the browser's store, in order; small ones whole or not at all |
| `sw.js` | keeps the page's files for use without internet, and adds two headers that shared memory needs |
| `build_web.py` | the list of files that go in, and nothing else; checks Pyodide's files against fingerprints; gives every build its version |
| `about.html` | the page behind "Licences and source": our licence, where the source is, the runtime |
| `RUNTIME-LICENCES.txt` | what Pyodide is made of, with the source and the licence text of each part, as far as we know them; goes into the page |
| `test_store.py` | test of what `web.py` gives the store, without a browser |

The tests in a real browser are not in the public repository: they need a copy of a Tempest's sample memory.
