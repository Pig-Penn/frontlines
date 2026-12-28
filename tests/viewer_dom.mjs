// A page without a browser, as much of one as the viewer's panels need: elements with
// attributes, children, classes and listeners. Used by battle_panel_check.mjs and war_viewer_check.mjs.

const matches = (node, sel) => {
  const m = /^([\w-]*)((?:[.#][\w-]+)*)(?:\[([\w-]+)(?:="([^"]*)")?\])?$/.exec(sel.trim());
  if (!m) throw new Error(`selector ${sel}`);
  const [, tag, marks, attr, value] = m;
  return (!tag || node.tagName.toLowerCase() === tag)
    && (marks.match(/[.#][\w-]+/g) || []).every((x) => (x[0] === '.' ? node.classList.contains(x.slice(1)) : node.id === x.slice(1)))
    && (!attr || (node.getAttribute(attr) !== null && (value === undefined || node.getAttribute(attr) === value)));
};

export class Node {
  constructor() { this.childNodes = []; this.parentNode = null; }
  get firstChild() { return this.childNodes[0] || null; }
  get lastChild() { return this.childNodes[this.childNodes.length - 1] || null; }
  get isConnected() { return true; }
  contains(node) { for (let n = node; n; n = n.parentNode) if (n === this) return true; return false; }
  removeChild(kid) { this.childNodes.splice(this.childNodes.indexOf(kid), 1); kid.parentNode = null; return kid; }
  remove() { if (this.parentNode) this.parentNode.removeChild(this); }
  appendChild(kid) { kid.remove(); this.childNodes.push(kid); kid.parentNode = this; return kid; }
  prepend(kid) { kid.remove(); this.childNodes.unshift(kid); kid.parentNode = this; }
  append(...kids) { for (const k of kids) this.appendChild(k instanceof Node ? k : new Text(k)); }
  replaceChildren(...kids) { while (this.firstChild) this.removeChild(this.firstChild); this.append(...kids); }
  get textContent() { return this.childNodes.map((k) => k.textContent).join(''); }
  set textContent(text) { this.replaceChildren(...(String(text) ? [text] : [])); }
}

class Text extends Node {
  constructor(text) { super(); this.data = String(text); }
  get textContent() { return this.data; }
  set textContent(text) { this.data = String(text); }
}

export class Element extends Node {
  constructor(tag) {
    super();
    Object.assign(this, { tagName: tag.toUpperCase(), attributes: {}, listeners: {}, dataset: {}, hidden: false, open: false, value: '', clientWidth: 600 });
    this.style = { setProperty(k, v) { this[k] = v; } };
    const list = () => (this.attributes.class || '').split(/\s+/).filter(Boolean), put = (names) => { this.attributes.class = names.join(' '); };
    this.classList = { contains: (c) => list().includes(c), add: (c) => put([...new Set([...list(), c])]), remove: (c) => put(list().filter((x) => x !== c)),
      toggle: (c, on = !list().includes(c)) => (on ? this.classList.add(c) : this.classList.remove(c)) };
  }
  get id() { return this.attributes.id || ''; }
  setAttribute(k, v) {
    this.attributes[k] = String(v);
    if (k === 'hidden' || k === 'open') this[k] = true;
    if (k.startsWith('data-')) this.dataset[k.slice(5)] = String(v);
  }
  getAttribute(k) { return k in this.attributes ? this.attributes[k] : null; }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  click() {
    const e = { type: 'click', target: this, currentTarget: this, preventDefault() {}, stopPropagation() {} };
    for (const fn of this.listeners.click || []) fn(e);
    if (this.onclick) this.onclick(e);
  }
  blur() {}
  getClientRects() { return []; }
  getBoundingClientRect() { return { left: 0, top: 0, width: 600, height: 400 }; }
  querySelectorAll(sel) {
    const out = [], want = sel.split(',');
    const walk = (node) => { for (const k of node.childNodes) if (k instanceof Element) { if (want.some((x) => matches(k, x))) out.push(k); walk(k); } };
    walk(this);
    return out;
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
}

/** Put a page in the place of a browser's. An element is made when it is first asked for by its id. */
export function page() {
  const body = new Element('body'), known = new Map();
  const make = (id) => { const e = new Element('div'); e.setAttribute('id', id); body.appendChild(e); known.set(id, e); return e; };
  const document = { body, documentElement: new Element('html'), listeners: {}, createElement: (tag) => new Element(tag), createElementNS: (_, tag) => new Element(tag), createTextNode: (text) => new Text(text),
    getElementById: (id) => known.get(id) || make(id), querySelectorAll: (sel) => body.querySelectorAll(sel),
    addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); } };
  Object.assign(globalThis, { document, Node });
  return document;
}
