// The page around the sample manager's window: MIDI, the worker with the Python program, the store, and the window itself in a frame.
const $ = i => document.getElementById(i), say = (t, bad) => { $("text").textContent = t; $("wait").hidden = false; $("wait").classList.toggle("bad", !!bad); };
const SIZES = [4 << 20, 8 << 20], shared = new SharedArrayBuffer(64 + SIZES[0] + SIZES[1]), ctl = new Int32Array(shared, 0, 16), rings = [new Uint8Array(shared, 64, SIZES[0]), new Uint8Array(shared, 64 + SIZES[0], SIZES[1])], queue = [[], []];
function pump(r) {
  const g = rings[r], q = queue[r]; let moved = false;
  while (q.length) {
    const w = Atomics.load(ctl, 1 + 2 * r) >>> 0, free = g.length - ((w - Atomics.load(ctl, 2 + 2 * r)) >>> 0), b = q[0], n = Math.min(free, b.length); if (!n) break;
    const i = w % g.length, k = Math.min(n, g.length - i); g.set(b.subarray(0, k), i); g.set(b.subarray(k, n), 0); Atomics.store(ctl, 1 + 2 * r, w + n | 0); moved = true;
    if (n === b.length) q.shift(); else q[0] = b.subarray(n);
  }
  if (moved) { Atomics.add(ctl, 0, 1); Atomics.notify(ctl, 0); } if (q.length) setTimeout(pump, 2, r);
}
const put = (r, ...bs) => { const n = new Uint8Array(4); new DataView(n.buffer).setUint32(0, bs.reduce((a, b) => a + b.length, 0), true); queue[r].push(n, ...bs.filter(b => b.length)); pump(r); };
const tell = (head, body = new Uint8Array(0)) => { const h = new TextEncoder().encode(JSON.stringify(head)), n = new Uint8Array(4); new DataView(n.buffer).setUint32(0, h.length, true); put(1, n, h, body); };

/* the window */
const open = new Map(); let count = 0, sending = false;
window.tempest = {
  async ask(url, o = {}) { const n = ++count, post = o.method === "POST", body = post && o.body != null ? new Uint8Array(await new Response(o.body).arrayBuffer()) : undefined; return new Promise(done => { open.set(n, done); tell({ n, path: String(url), post }, body); }); },
  async show() {
    const t = await (await tempest.ask("/")).text(), own = "<script>window.tempest = parent.tempest; window.fetch = (u, o) => tempest.ask(u, o);<\/script><style>#record,#quit{display:none!important}</style>";
    const f = document.createElement("iframe"); f.title = "Tempest Sample Manager"; f.allow = "autoplay"; f.srcdoc = t.replace("<head>", () => "<head>" + own); $("frame").replaceChildren(f); $("wait").hidden = true;
  },
};

/* what the program asks of this page */
let midi = null, inp = null, out = null, lock = null, gone = false;
const WINDOWS = /^win/i.test(navigator.userAgentData?.platform || navigator.platform || ""), LONGEST = 256 * 1024;      // Chrome on Windows drops a longer MIDI message without a word (kSysExSizeLimit in its midi_manager_win.cc); the window has no button for such a file there, this is the second lock
const close = () => { if (inp) { inp.onmidimessage = null; inp.close(); } if (out) out.close(); inp = out = null; };
const calls = {
  async open({ name }) {
    close(); try { midi ??= await navigator.requestMIDIAccess({ sysex: true }); } catch { throw Error("The browser may not use MIDI on this page. Allow it (the symbol beside the address), then try again."); }
    const find = m => { const all = [...m.values()].filter(p => p.state === "connected"); return all.find(p => p.name === name) || all.find(p => p.name.includes(name)); }, i = find(midi.inputs), o = find(midi.outputs); if (!i || !o) return { found: false };
    try { await i.open(); await o.open(); } catch { throw Error("Another program uses the Tempest. Close it, then try again."); }
    inp = i; out = o; gone = false; i.onmidimessage = e => put(0, e.data.slice()); midi.onstatechange = e => { if (out && e.port.name === out.name && e.port.state === "disconnected") gone = true; }; return { found: true };
  },
  async send(_, body) { if (WINDOWS && body.length > LONGEST) throw Error("Nothing was sent: Chrome on Windows passes on no MIDI message longer than 256 KB. Save the files and send this one with MIDI-OX, as the window says.");
    try { out.send(body); } catch (e) { throw Error("Nothing was sent, the browser refused it (" + e.message + "). Connect the Tempest again, then try once more."); } return {}; },
  async there() { return { gone }; },
  async awake({ on }) {
    if (!on) { sending = false; lock?.release().catch(() => 0); lock = null; return {}; }
    try { lock = await navigator.wakeLock.request("screen"); } catch { throw Error("The browser cannot keep this computer awake, so nothing was started. Keep this tab in front and the computer on power, then try again."); }
    sending = true; return {};
  },
  async decode(_, body) {
    const a = await new OfflineAudioContext(1, 1, 44100).decodeAudioData(body.slice().buffer), n = a.length, pcm = new Int16Array(n), ch = [...Array(a.numberOfChannels).keys()].map(c => a.getChannelData(c));
    for (let i = 0; i < n; i++) { let v = 0; for (const c of ch) v += c[i]; pcm[i] = Math.max(-32768, Math.min(32767, Math.round(v / ch.length * 32768))); } return { body: new Uint8Array(pcm.buffer) };
  },
};
document.addEventListener("visibilitychange", async () => { if (sending && document.visibilityState === "visible" && (!lock || lock.released)) lock = await navigator.wakeLock.request("screen").catch(() => null); });
addEventListener("beforeunload", e => { if (sending) e.preventDefault(); });

/* start */
async function start() {
  if (!navigator.requestMIDIAccess) return say("This browser cannot talk to MIDI devices. Please use a current Chrome on a computer.", true);
  if (!await new Promise(ok => navigator.locks.request("tempest-sample-manager", { ifAvailable: true }, l => { ok(!!l); return l ? new Promise(() => 0) : null; }))) return say("The sample manager is open in another tab already. Use that one, or close it and load this page again.", true);
  say("Loading. The first time this takes a little longer."); navigator.storage.persist?.().catch(() => 0); const { quota = 1e9, usage = 0 } = await navigator.storage.estimate();
  const ch = new MessageChannel(), store = new Worker("store.js"), w = new Worker("worker.js", { type: "module" }); store.postMessage({ shared, port: ch.port2 }, [ch.port2]);
  w.onmessage = async ({ data: m }) => {
    if (m.midi) { try { out.send(m.midi); } catch (e) { console.warn("midi", e.message); } }
    else if (m.reply) { open.get(m.reply)?.(new Response(m.body, { status: m.code, headers: { "Content-Type": m.kind } })); open.delete(m.reply); }
    else if (m.call) { let r; try { r = await calls[m.what](m.args, m.body); } catch (e) { r = { error: e.message || String(e) }; } const { body, ...head } = r; tell({ answer: m.call, ...head }, body); }
    else if (m.close) close();
    else if (m.ready) { await tempest.show(); const may = await navigator.permissions?.query({ name: "midi", sysex: true }).catch(() => null); if (may?.state === "granted") tempest.ask("/api/connect", { method: "POST", body: "{}" }); }      // allowed before: connect by itself
    else if (m.broken) { console.error(m.broken); say("The program could not start: " + m.broken.trim().split("\n").pop(), true); }
  };
  w.onerror = e => say("The program could not be loaded. " + (e.message || ""), true); w.postMessage({ shared, sizes: SIZES, store: ch.port1, base: location.href, space: quota - usage }, [ch.port1]);
}
start();
