import assert from 'node:assert/strict';
import test from 'node:test';
import { createDemoHistory } from '../sentinel/demo_history.mjs';

test('demo history shows an outage and later recovery without real checks', () => {
  const rows = createDemoHistory(new Date('2026-12-15T13:00:00.000Z'));
  assert.equal(rows.length, 6);
  assert.deepEqual(rows.map((row) => row.healthy), [true, true, false, false, true, true]);
  assert.equal(rows[2].status_code, 503);
  assert.equal(rows[1].url, 'https://demo.example/health');
  assert.ok(rows.every((row) => row.id.startsWith('demo-')));
  assert.ok(rows.every((row) => row.checked_at.endsWith('Z')));
  assert.deepEqual(rows.map((row) => row.checked_at.slice(0, 10)), [
    '2026-12-15', '2026-12-14', '2026-12-13',
    '2026-12-12', '2026-12-11', '2026-12-10',
  ]);
});

test('demo checks stay in the past across UTC day and year changes', () => {
  for (const now of ['2026-12-17T01:20:30.000Z', '2027-01-01T00:00:00.000Z']) {
    const rows = createDemoHistory(new Date(now));
    assert.equal(rows[0].checked_at, now.slice(0, 13) + ':00:00.000Z');
    assert.ok(rows.every(row => Date.parse(row.checked_at) <= Date.parse(now)));
    for (let i = 1; i < rows.length; i++) {
      assert.equal(Date.parse(rows[i - 1].checked_at) - Date.parse(rows[i].checked_at), 86400000);
    }
  }
});
