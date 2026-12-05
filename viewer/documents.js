// Documents panel: a nation's documents (its memory) at the current turn,
// compared with the previous turn, plus the tool calls its leader made.
// Document names and text are model-written: DOM calls only, never innerHTML.

import { h, clear } from './util.js';

const isObj = (x) => x !== null && typeof x === 'object' && !Array.isArray(x);
const MAX_DIFF_LINES = 600;

// Which document is open, per nation. Survives turn changes.
const openDoc = new Map();

function docText(d) { return d && typeof d.text === 'string' ? d.text : ''; }

/** Sorted [{name, status, cur, prev}] comparing this turn's documents with the last. */
export function compareDocs(cur, prev, haveBaseline) {
  const c = isObj(cur) ? cur : {}, p = isObj(prev) ? prev : {};
  const names = new Set([...Object.keys(c), ...(haveBaseline ? Object.keys(p) : [])]);
  return [...names].sort().map((name) => {
    const inC = Object.prototype.hasOwnProperty.call(c, name), inP = haveBaseline && Object.prototype.hasOwnProperty.call(p, name);
    let status = 'same';
    if (inC && !inP) status = haveBaseline ? 'new' : 'same';
    else if (!inC && inP) status = 'deleted';
    else if (inC && inP && docText(c[name]) !== docText(p[name])) status = 'changed';
    return { name, status, cur: inC ? c[name] : null, prev: inP ? p[name] : null };
  });
}

function sizeText(text) {
  const n = text.length;
  return n >= 1000 ? `${(n / 1000).toFixed(1)}k chars` : `${n} chars`;
}

/** Line diff by longest common subsequence: [{kind: 'same'|'add'|'del', text}]. */
export function lineDiff(a, b) {
  const x = a.split('\n'), y = b.split('\n');
  if (x.length > MAX_DIFF_LINES || y.length > MAX_DIFF_LINES) return null;
  const m = x.length, n = y.length;
  const t = Array.from({ length: m + 1 }, () => new Array(n + 1).fill(0));
  for (let i = m - 1; i >= 0; i--) for (let j = n - 1; j >= 0; j--) {
    t[i][j] = x[i] === y[j] ? t[i + 1][j + 1] + 1 : Math.max(t[i + 1][j], t[i][j + 1]);
  }
  const out = [];
  let i = 0, j = 0;
  while (i < m && j < n) {
    if (x[i] === y[j]) { out.push({ kind: 'same', text: x[i] }); i++; j++; }
    else if (t[i + 1][j] >= t[i][j + 1]) out.push({ kind: 'del', text: x[i++] });
    else out.push({ kind: 'add', text: y[j++] });
  }
  while (i < m) out.push({ kind: 'del', text: x[i++] });
  while (j < n) out.push({ kind: 'add', text: y[j++] });
  return out;
}

function textBox(text, diff, keep) {
  const pre = h('pre', { class: 'doc-text' });
  if (!diff) { pre.textContent = text; return pre; }
  for (const d of diff) {
    if (d.kind !== 'same' && d.kind !== keep) continue;
    pre.appendChild(h('span', { class: 'dl' + (d.kind === 'same' ? '' : ' ' + d.kind) }, d.text || ' '));
  }
  return pre;
}

function docView(entry, turnN) {
  const { status, cur, prev } = entry;
  if (status === 'changed') {
    const a = docText(prev), b = docText(cur), diff = lineDiff(a, b);
    return h('div', { class: 'doc-view two' },
      h('div', null, h('div', { class: 'doc-pane-h' }, 'Before (turn ' + (turnN - 1) + ')'), textBox(a, diff, 'del')),
      h('div', null, h('div', { class: 'doc-pane-h' }, 'After (turn ' + turnN + ')'), textBox(b, diff, 'add')));
  }
  if (status === 'deleted') {
    return h('div', { class: 'doc-view' },
      h('div', { class: 'doc-pane-h' }, 'Deleted this turn; last text'), textBox(docText(prev), null));
  }
  return h('div', { class: 'doc-view' }, textBox(docText(cur), null));
}

const q = (name) => `“${typeof name === 'string' || typeof name === 'number' ? String(name) : '?'}”`;

/** One tool call in plain words, or null if it is not an object. */
export function callText(c) {
  if (!isObj(c)) return null;
  const tool = typeof c.tool === 'string' ? c.tool : String(c.tool);
  const bad = c.error === true;
  const fail = bad ? ' (failed)' : '';
  switch (tool) {
    case 'read_document': return { bad, text: bad ? `tried to read ${q(c.name)}${fail}` : `read ${q(c.name)}` };
    case 'write_document': return { bad, text: bad ? `tried to write ${q(c.name)}${fail}` : `wrote ${q(c.name)}` };
    case 'append_document': return { bad, text: bad ? `tried to add to ${q(c.name)}${fail}` : `added to ${q(c.name)}` };
    case 'delete_document': return { bad, text: bad ? `tried to delete ${q(c.name)}${fail}` : `deleted ${q(c.name)}` };
    case 'past_turn': return { bad, text: bad ? `tried to look back at turn ${c.turn ?? '?'}${fail}` : `looked back at turn ${c.turn ?? '?'}` };
    case 'submit_orders': return { bad, text: bad ? `tried to submit orders${fail}` : 'submitted orders' };
    default: return { bad, text: tool + (c.name !== undefined ? ' ' + q(c.name) : '') + fail };
  }
}

/** Appends the Documents panel to host. Does nothing when memory is off. */
export function renderDocuments(host, ctx, rec) {
  const { view, nid, lens } = ctx;
  if (!view.workspaces) return;
  // In a nation's own view only that nation's documents are shown.
  if (lens === undefined || lens === null) { /* truth view: both nations */ }
  else if (lens !== nid) return;
  const cur = view.workspaces[nid];
  if (!isObj(cur)) return;
  const haveBaseline = view.n > 0 && !!view.prevWorkspaces;
  const entries = compareDocs(cur, haveBaseline ? view.prevWorkspaces[nid] : null, haveBaseline);

  const panel = h('div', { class: 'docs' });
  const body = h('div');
  const mark = { new: 'NEW', changed: 'CHANGED', deleted: 'DELETED', same: '' };
  const draw = () => {
    clear(body);
    if (!entries.length) body.appendChild(h('div', { class: 'doc-none' }, 'No documents.'));
    const ul = h('ul', { class: 'doc-list' });
    const openName = openDoc.get(nid);
    let openEntry = null;
    for (const e of entries) {
      const isOpen = e.name === openName;
      if (isOpen) openEntry = e;
      const written = e.cur && e.cur.written_turn !== undefined ? e.cur.written_turn : e.prev && e.prev.written_turn;
      const meta = (written !== undefined && written !== null ? `turn ${written} · ` : '') + sizeText(docText(e.cur || e.prev));
      ul.appendChild(h('li', null, h('button', {
        type: 'button', class: `doc-row ${e.status}${isOpen ? ' open' : ''}`, 'aria-expanded': isOpen ? 'true' : 'false',
        onclick: () => { if (openDoc.get(nid) === e.name) openDoc.delete(nid); else openDoc.set(nid, e.name); draw(); },
      }, h('span', { class: `doc-mark ${e.status}` }, mark[e.status] || ' '),
         h('span', { class: 'doc-name' }, e.name), h('span', { class: 'doc-meta' }, meta))));
      if (isOpen) ul.appendChild(h('li', null, docView(e, view.n)));
    }
    body.appendChild(ul);
    void openEntry;
  };
  panel.appendChild(h('div', { class: 'docs-h' }, 'Documents'));
  draw();
  panel.appendChild(body);

  const calls = rec && Array.isArray(rec.tool_calls) ? rec.tool_calls.map(callText).filter(Boolean) : null;
  if (calls) {
    const steps = Number.isInteger(rec.steps) ? rec.steps : null;
    panel.appendChild(h('div', { class: 'calls' },
      h('div', { class: 'docs-h' }, 'This turn’s tool calls'),
      calls.length ? h('ol', null, calls.map((c) => h('li', { class: c.bad ? 'failed' : null }, c.text)))
                   : h('div', { class: 'doc-none' }, 'None.'),
      steps !== null ? h('div', { class: 'calls-n' }, `${steps} model call${steps === 1 ? '' : 's'}`) : null));
  }
  host.appendChild(panel);
}
