# The sample manager as a web page

The same Python as in the application, run in the browser. Tested in Chrome on a Mac against a Tempest in memory, and on one real Tempest: reading its samples and sending a sound, with a slightly older build of this page (1 January 2027).

- **Put it together:** `python3 build_web.py OUTDIR --pyodide DIR`. DIR is the folder `package` of Pyodide from the npm registry (tested with 314.0.8). OUTDIR goes onto any web host as it is; it needs https, or localhost.
- **Browsers:** needs Web MIDI, so not Safari. Tested: Chrome 159.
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
