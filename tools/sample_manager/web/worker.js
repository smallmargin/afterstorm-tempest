// Runs the sample manager's Python (web.py). Python never gives this worker back, so everything for it comes through shared memory:
// ring 0 MIDI messages, ring 1 requests of the window and answers of the page. What goes out are ordinary messages.
import { loadPyodide } from "./pyodide/pyodide.mjs";
onmessage = async ({ data: { shared, sizes, store, base, space } }) => {
  const ctl = new Int32Array(shared, 0, 16), rings = []; let at = 64; for (const n of sizes) { rings.push(new Uint8Array(shared, at, n)); at += n; }      // ctl: 0 bell, 1/2 and 3/4 written/read of the rings, 5 orders done by the store, 6 the first of them that failed
  const have = r => (Atomics.load(ctl, 1 + 2 * r) - Atomics.load(ctl, 2 + 2 * r)) >>> 0, waiting = [null, null]; let orders = 0;
  const take = (r, n) => { const g = rings[r], p = Atomics.load(ctl, 2 + 2 * r) >>> 0, i = p % g.length, o = new Uint8Array(n), k = Math.min(n, g.length - i); o.set(g.subarray(i, i + k)); o.set(g.subarray(0, n - k), k); Atomics.store(ctl, 2 + 2 * r, p + n | 0); return o; };
  const whole = r => {                                      // the next message of a ring, once all of it is there; a long one comes in parts
    let w = waiting[r]; if (!w) { if (have(r) < 4) return false; const n = new DataView(take(r, 4).buffer).getUint32(0, true); w = waiting[r] = { b: new Uint8Array(n), got: 0 }; }
    while (w.got < w.b.length && have(r)) { const b = take(r, Math.min(have(r), w.b.length - w.got)); w.b.set(b, w.got); w.got += b.length; } return w.got === w.b.length;
  };
  const next = r => { if (!whole(r)) return undefined; const b = waiting[r].b; waiting[r] = null; return b; };
  const bridge = {
    wait(ms, midi) { for (const end = performance.now() + ms; ;) { const bell = Atomics.load(ctl, 0), k = (midi && whole(0) ? 1 : 0) | (whole(1) ? 2 : 0), left = end - performance.now(); if (k || left <= 0) return k; Atomics.wait(ctl, 0, bell, left); } },
    request: () => next(1), message: () => next(0), clear() { while (next(0)) ; },
    midi(b) { postMessage({ midi: b.toJs ? b.toJs() : b }); }, close() { postMessage({ close: 1 }); },
    call(n, what, args, b) { postMessage({ call: n, what, args: JSON.parse(args), body: b.toJs ? b.toJs() : b }); },
    reply(n, code, kind, b) { postMessage({ reply: n, code, kind, body: b.toJs ? b.toJs() : b }); },
    store(path, size, parts, b) { store.postMessage({ n: ++orders, path, size, parts: JSON.parse(parts), body: b.toJs ? b.toJs() : b }); },
    move(path, to) { store.postMessage({ n: ++orders, path, to }); },
    orders: () => orders, kept: () => Atomics.load(ctl, 5), failed: () => Atomics.load(ctl, 6), again() { Atomics.store(ctl, 6, 0); }, space: () => space, ready() { postMessage({ ready: 1 }); },
  };
  try {
    const py = await loadPyodide({ indexURL: new URL("./pyodide/", base).href, stdout: t => console.log(t), stderr: t => console.warn(t) });
    const get = async n => { const r = await fetch(new URL("./app/" + n, base)); if (!r.ok) throw Error(n + " is missing on the web host"); return r; };
    await Promise.all((await (await get("files.json")).json()).map(async n => { const b = new Uint8Array(await (await get(n)).arrayBuffer()); py.FS.mkdirTree("/app/" + n.slice(0, n.lastIndexOf("/"))); py.FS.writeFile("/app/" + n, b); }));
    py.registerJsModule("bridge", bridge); py.FS.mkdirTree("/data");
    const load = async (dir, path) => { for await (const [name, e] of dir.entries()) if (name.endsWith(".part~")) continue; else if (e.kind === "directory") { py.FS.mkdirTree(path + "/" + name); await load(e, path + "/" + name); } else { const f = await e.getFile(); py.FS.writeFile(path + "/" + name, new Uint8Array(await f.arrayBuffer())); py.FS.utime(path + "/" + name, f.lastModified, f.lastModified); } };
    await load(await (await navigator.storage.getDirectory()).getDirectoryHandle("tempest", { create: true }), "/data");
    py.runPython("import sys; sys.path.insert(0, '/app/tools/sample_manager/web'); import web; web.main()");
  } catch (e) { postMessage({ broken: String(e.message || e) }); }
};
