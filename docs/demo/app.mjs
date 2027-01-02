import { createDemoHistory } from './demo_history.mjs';

const rows = createDemoHistory();
const timeline = document.querySelector('#timeline');
const search = document.querySelector('#search');
const filter = document.querySelector('#filter');
for (const row of [...rows].reverse()) {
  const item = document.createElement('li');
  item.className = row.healthy ? 'up' : 'down';
  item.textContent = `${row.checked_at.slice(0, 10)} · ${row.healthy ? 'Healthy' : 'Unhealthy'}`;
  timeline.append(item);
}
function render() {
  const term = search.value.trim().toLowerCase();
  const state = filter.value;
  const selected = rows.filter(row => row.url.toLowerCase().includes(term) &&
    (state === 'all' || (state === 'up') === row.healthy));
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
  document.querySelector('#count').textContent = selected.length
    ? `${selected.length} of ${rows.length} shown`
    : 'No matching sample checks. Reset filters to show all results.';
}
search.addEventListener('input', render);
filter.addEventListener('change', render);
document.querySelector('#reset-filters').addEventListener('click', () => {
  search.value = '';
  filter.value = 'all';
  render();
});
render();
