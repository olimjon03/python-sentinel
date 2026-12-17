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
  get('period-filter').value = 'all';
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

test('period combines with result filtering and keeps exact cutoff rows', async (t) => {
  t.mock.method(Date, 'now', () => Date.parse('2026-12-18T06:00:00Z'));
  const { get, pending } = await setup(t);
  const makeRow = (checked_at, healthy = false) => ({
    checked_at, healthy, url: 'https://saved.example', status_code: healthy ? 200 : 503, response_ms: 10,
  });
  pending[0]({ ok: true, json: async () => [
    makeRow('2026-12-18T07:00:00Z'),
    makeRow('2026-12-18T05:00:00Z', true),
    makeRow('2026-12-17T06:00:00Z'),
    makeRow('2026-12-17T05:59:59Z'),
    makeRow('2026-12-11T06:00:00Z'),
    makeRow('invalid'),
  ] });
  await flush();
  assert.equal(get('shown').textContent, '6 of 6 shown');
  get('period-filter').value = '24';
  get('period-filter').events.change();
  assert.equal(get('shown').textContent, '2 of 6 shown');
  get('state-filter').value = 'down';
  get('state-filter').events.change();
  assert.equal(get('shown').textContent, '1 of 6 shown');
  get('period-filter').value = '168';
  get('period-filter').events.change();
  assert.equal(get('shown').textContent, '3 of 6 shown');
  assert.equal(pending.length, 1);
});
