import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

function element() {
  return {
    children: [], events: {}, value: '', textContent: '',
    append(child) { this.children.push(child); },
    replaceChildren(...children) { this.children = children; },
    addEventListener(name, callback) { this.events[name] = callback; },
  };
}

test('demo reset restores all samples after search yields no matches', async (t) => {
  const html = readFileSync(new URL('../docs/demo/index.html', import.meta.url), 'utf8');
  assert.match(html, /<button type="button" id="reset-filters">Reset filters<\/button>/);
  const nodes = Object.fromEntries(
    ['#timeline', '#search', '#filter', '#rows', '#count', '#reset-filters'].map((id) => [id, element()]),
  );
  const { '#rows': rows, '#count': count, '#search': search, '#filter': filter } = nodes;
  filter.value = 'all';
  globalThis.document = { querySelector: (id) => nodes[id], createElement: element };
  t.after(() => { delete globalThis.document; });
  await import('../docs/demo/app.mjs');
  assert.equal(rows.children.length, 6);
  filter.value = 'down';
  filter.events.change();
  assert.equal(rows.children.length, 2);
  search.value = 'missing.example';
  search.events.input();
  assert.equal(rows.children.length, 0);
  assert.match(count.textContent, /No matching sample checks/);
  nodes['#reset-filters'].events.click();
  assert.equal(search.value, '');
  assert.equal(filter.value, 'all');
  assert.equal(rows.children.length, 6);
  assert.equal(count.textContent, '6 of 6 shown');
  assert.equal(nodes['#timeline'].children.length, 6);
});
