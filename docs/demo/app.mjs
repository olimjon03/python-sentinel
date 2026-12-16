import { createDemoHistory } from './demo_history.mjs';

const rows = createDemoHistory();
const timeline = document.querySelector('#timeline');
for (const row of [...rows].reverse()) {
  const item = document.createElement('li');
  item.className = row.healthy ? 'up' : 'down';
  item.textContent = `${row.checked_at.slice(0, 10)} · ${row.healthy ? 'Healthy' : 'Unhealthy'}`;
  timeline.append(item);
}
function render() {
  const term = document.querySelector('#search').value.trim().toLowerCase();
  const filter = document.querySelector('#filter').value;
  const selected = rows.filter(row => row.url.toLowerCase().includes(term) &&
    (filter === 'all' || (filter === 'up') === row.healthy));
  const body = document.querySelector('#rows');
  body.replaceChildren();
  for (const row of selected) {
    const tr = document.createElement('tr');
    for (const value of [row.checked_at, row.url, row.healthy ? 'Healthy' : 'Unhealthy', row.status_code, `${row.response_ms} ms`]) {
      const td = document.createElement('td');
      td.textContent = value;
      tr.append(td);
    }
    body.append(tr);
  }
  document.querySelector('#count').textContent = `${selected.length} of ${rows.length} shown`;
}
document.querySelector('#search').addEventListener('input', render);
document.querySelector('#filter').addEventListener('change', render);
render();
