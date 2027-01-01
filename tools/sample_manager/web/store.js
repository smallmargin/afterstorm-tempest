// Keeps the sample manager's files in the browser's own file store, in the order they come. The number of the last finished order lies in shared memory.
let ctl, line = Promise.resolve(), root; const PART = ".part~";
const folder = async (path, create) => { let d = root ??= await (await navigator.storage.getDirectory()).getDirectoryHandle("tempest", { create: true }); for (const n of path) d = await d.getDirectoryHandle(n, { create }); return d; };
async function one({ path, size, parts, body, to }) {
  const p = path.split("/"), name = p.pop(), dir = await folder(p, size >= 0);
  if (to) { const q = to.split("/"), last = q.pop(); return (await dir.getFileHandle(name)).move(await folder(q, true), last); }
  if (size < 0) return dir.removeEntry(name).catch(e => { if (e.name !== "NotFoundError") throw e; });
  const whole = parts.reduce((n, [, m]) => n + m, 0) === size && size < 4e6, f = await dir.getFileHandle(whole ? name + PART : name, { create: true }), h = await f.createSyncAccessHandle();      // a small file is written beside the old one and takes its place at the end: a tab closed in between leaves the old one
  try { h.truncate(size); let i = 0; for (const [at, n] of parts) { if (h.write(body.subarray(i, i + n), { at }) !== n) throw Error("not written whole"); i += n; } h.flush(); } finally { h.close(); }
  if (whole) await f.move(dir, name);
}
onmessage = ({ data: { shared, port } }) => {
  ctl = new Int32Array(shared, 0, 16);
  port.onmessage = ({ data }) => { line = line.then(() => one(data)).catch(e => { console.error("store", data.path, e); Atomics.compareExchange(ctl, 6, 0, data.n); }).then(() => { Atomics.store(ctl, 5, data.n); Atomics.add(ctl, 0, 1); Atomics.notify(ctl, 0); }); };
};
