// Real pictures of battles for the list of runs. The battle page draws one itself (battle/main.js, `cover`) in a frame out
// of sight, one battle at a time; the browser keeps it, so that it is made only once. Without one the drawn ground stays.

const SIZE = [1280, 720], PATIENCE_MS = 40000, LOOK = 3;       // LOOK goes up when pictures are framed in another way: old ones are made anew

const wait = (request) => new Promise((done, fail) => { request.onsuccess = () => done(request.result); request.onerror = () => fail(request.error); });
let opened = null, queue = Promise.resolve();

async function store(mode) {
  opened = opened || new Promise((done, fail) => {
    const ask = indexedDB.open('frontlines', 1);
    ask.onupgradeneeded = () => ask.result.createObjectStore('covers');
    ask.onsuccess = () => done(ask.result); ask.onerror = () => fail(ask.error);
  });
  return (await opened).transaction('covers', mode).objectStore('covers');
}

function make(id) {
  return new Promise((done) => {
    const frame = document.createElement('iframe');
    const end = (blob) => { clearTimeout(late); window.removeEventListener('message', hear); frame.remove(); done(blob); };
    const hear = (e) => { if (e.source === frame.contentWindow && e.data && e.data.cover === id) end(e.data.blob); }, late = setTimeout(() => end(null), PATIENCE_MS);
    window.addEventListener('message', hear);
    frame.setAttribute('aria-hidden', 'true'); frame.tabIndex = -1;
    frame.style.cssText = `position: fixed; left: -${SIZE[0] + 50}px; top: 0; width: ${SIZE[0]}px; height: ${SIZE[1]}px; border: 0; pointer-events: none;`;
    frame.src = `battle/index.html?cover=1&run=${encodeURIComponent(id)}`;
    document.body.appendChild(frame);
  });
}

const made = new Map();

/** The address of a picture of a battle that is over, or null. */
export function cover(run) {
  if (typeof indexedDB === 'undefined') return Promise.resolve(null);
  const id = run.run_id, stamp = `${LOOK} ${run.created} ${run.latest_turn}`;
  if (!made.has(id)) {
    made.set(id, (async () => {
      const kept = await store('readonly').then((s) => wait(s.get(id))).catch(() => null);
      let blob = kept && kept.stamp === stamp ? kept.blob : null;
      if (!blob) {
        blob = await (queue = queue.then(() => make(id)));
        if (blob) await store('readwrite').then((s) => wait(s.put({ stamp, blob }, id))).catch(() => { /* made again next time */ });
      }
      return blob ? URL.createObjectURL(blob) : null;
    })());
  }
  return made.get(id);
}
