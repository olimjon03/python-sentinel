import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const asModule = (source) => 'data:text/javascript,' + encodeURIComponent(source);
const fixture = asModule(readFileSync(new URL('../sentinel/demo_history.mjs', import.meta.url), 'utf8'));
const dashboard = readFileSync(new URL('../sentinel/dashboard.js', import.meta.url), 'utf8')
  .replace("'/demo-history.mjs'", JSON.stringify(fixture));

function element() {
  return {
    children: [], events: {}, value: '', textContent: '',
    set innerHTML(html) { this.html = html; this.children = []; },
    get innerHTML() { return this.html ?? ''; },
    append(...nodes) { this.children.push(...nodes); },
    replaceChildren(...nodes) { this.children = nodes; this.html = ''; },
    addEventListener(name, handler) { this.events[name] = handler; },
    querySelector() { return element(); },
    querySelectorAll() { return []; },
    setAttribute() {},
  };
}

async function setup(t) {
  const nodes = new Map();
  const get = (id) => {
    if (!nodes.has(id)) nodes.set(id, element());
    return nodes.get(id);
  };
  get('state-filter').value = 'all';
  const pending = [];
  t.mock.method(globalThis, 'fetch', () => new Promise(resolve => pending.push(resolve)));
  globalThis.document = { getElementById: get, createElement: element, createElementNS: element };
  t.after(() => { delete globalThis.document; });
  await import(asModule(dashboard + '\n// ' + t.name));
  return { get, pending };
}

const flush = () => new Promise(resolve => setImmediate(resolve));
const response = (url) => ({
  ok: true,
  json: async () => [{ url, healthy: true, status_code: 200, response_ms: 10 }],
});
const firstUrl = (get) => get('results').children[0].children[0].children[0].children[1].textContent;

test('a slow history response does not replace the visible demo', async (t) => {
  const { get, pending } = await setup(t);
  get('demo-toggle').events.click();
  pending[0](response('https://saved.example'));
  await flush();
  assert.equal(firstUrl(get), 'https://demo.example/health');
});

test('the results table distinguishes a timeout, an HTTP error, and a success', async (t) => {
  const { get, pending } = await setup(t);
  const saved = { url: 'https://saved.example', response_ms: 10 };
  pending[0]({ ok: true, json: async () => [
    { ...saved, healthy: false, status_code: null, error: 'Connection timed out' },
    { ...saved, healthy: false, status_code: 503 },
    { ...saved, healthy: true, status_code: 200 },
  ] });
  await flush();
  const table = get('results').children[0];
  assert.match(table.innerHTML, /Failure reason/);
  assert.deepEqual(table.children[0].children.map(row => row.children[5].textContent),
    ['Connection timed out', 'HTTP 503', '—']);
});

test('an older refresh cannot overwrite a newer result', async (t) => {
  const { get, pending } = await setup(t);
  get('refresh').events.click();
  pending[1](response('https://newest.example'));
  await flush();
  pending[0](response('https://older.example'));
  await flush();
  assert.equal(firstUrl(get), 'https://newest.example');
});

test('filtering after a failed refresh cannot resurrect stale results', async (t) => {
  const { get, pending } = await setup(t);
  pending[0](response('https://saved.example'));
  await flush();
  get('refresh').events.click();
  pending[1]({ ok: false });
  await flush();
  get('search').events.input();
  assert.match(get('results').innerHTML, /History unavailable/);
  assert.equal(get('total').textContent, '—');
});
