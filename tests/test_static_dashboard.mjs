import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import test from 'node:test';

test('exported dashboard renders the sample without fetching history', async () => {
  const temp = mkdtempSync(join(tmpdir(), 'sentinel-demo-'));
  const previousFetch = globalThis.fetch;
  const previousDocument = globalThis.document;
  try {
    const output = join(temp, 'nested', 'demo');
    mkdirSync(join(temp, 'nested'));
    execFileSync('python3', ['-m', 'sentinel.static_demo', output]);
    // Browsers use the module script tag; Node needs an explicit module type.
    writeFileSync(join(output, 'package.json'), '{"type":"module"}');
    const node = () => ({
      value: 'all', children: [], hidden: true,
      addEventListener() {}, setAttribute() {}, querySelector: () => ({}),
      querySelectorAll: () => [], append(...items) { this.children.push(...items); },
      replaceChildren(...items) { this.children = items; },
    });
    const elements = new Map();
    globalThis.document = {
      body: { hasAttribute: (name) => name === 'data-static-demo' },
      createElement: node, createElementNS: node,
      getElementById(id) {
        if (id === 'demo-toggle' || id === 'refresh') return null;
        if (!elements.has(id)) elements.set(id, { ...node(), value: id === 'search' ? '' : 'all' });
        return elements.get(id);
      },
    };
    let networkCalls = 0;
    globalThis.fetch = () => { networkCalls++; throw new Error('Unexpected fetch'); };
    await import(pathToFileURL(join(output, 'dashboard.js')).href);
    assert.equal(networkCalls, 0);
    assert.equal(elements.get('demo-panel').hidden, false);
    assert.equal(elements.get('total').textContent, 6);
    assert.equal(elements.get('unhealthy').textContent, 2);
    assert.equal(elements.get('shown').textContent, '6 of 6 shown');
  } finally {
    globalThis.fetch = previousFetch;
    globalThis.document = previousDocument;
    rmSync(temp, { recursive: true, force: true });
  }
});
