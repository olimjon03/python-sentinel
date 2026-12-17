import { createDemoHistory } from '/demo-history.mjs';

const root = document.getElementById('results');
const demoToggle = document.getElementById('demo-toggle');
const demoPanel = document.getElementById('demo-panel');
const chart = document.getElementById('demo-chart');
let displayedRows = null;
let historyRequest = 0;
let demoMode = false;

function safeText(value) {
  return String(value ?? '—');
}

function renderTable() {
  if (displayedRows === null) return;
  const term = document.getElementById('search').value.trim().toLowerCase();
  const state = document.getElementById('state-filter').value;
  const period = document.getElementById('period-filter').value;
  const now = Date.now();
  const earliest = now - Number(period) * 3_600_000;
  const inPeriod = (row) => {
    if (period === 'all') return true;
    const timestamp = Date.parse(row.checked_at);
    return timestamp >= earliest && timestamp <= now;
  };
  const rows = displayedRows.filter((row) =>
    inPeriod(row) &&
    (state === 'all' || (state === 'up' && row.healthy) || (state === 'down' && !row.healthy)) &&
    safeText(row.url).toLowerCase().includes(term));
  document.getElementById('shown').textContent = `${rows.length} of ${displayedRows.length} shown`;

  if (!displayedRows.length) {
    root.innerHTML = '<div class="empty"><h3>No saved checks yet</h3><p>Run an authorized check from the terminal with <code>--save</code>. Then refresh this page to review its result.</p></div>';
    return;
  }
  if (!rows.length) {
    root.innerHTML = '<div class="empty"><h3>No matching checks</h3><p>Try a different website, result, or time period.</p></div>';
    return;
  }

  const table = document.createElement('table');
  table.className = 'history-table';
  table.innerHTML = '<thead><tr><th scope="col">Checked (UTC)</th><th scope="col">Website</th><th scope="col">Result</th><th scope="col">Status</th><th scope="col">Response time</th></tr></thead>';
  const body = document.createElement('tbody');
  for (const row of rows) {
    const tr = document.createElement('tr');
    const values = [safeText(row.checked_at), safeText(row.url), row.healthy ? 'UP' : 'DOWN', row.status_code ?? '—', `${Number(row.response_ms).toFixed(2)} ms`];
    values.forEach((value, index) => {
      const td = document.createElement('td');
      td.textContent = value;
      if (index === 2) td.className = `state ${row.healthy ? 'up' : 'down'}`;
      tr.append(td);
    });
    body.append(tr);
  }
  table.append(body);
  root.replaceChildren(table);
}

function renderChart(rows) {
  const svgNS = 'http://www.w3.org/2000/svg';
  const chronology = rows.slice().reverse();
  const description = chart.querySelector('desc');
  description.textContent = 'Synthetic outage and recovery sample. The chart bars are also listed in the accessible results table below.';
  chart.querySelectorAll(':scope > g, :scope > line').forEach((node) => node.remove());

  const baseline = document.createElementNS(svgNS, 'line');
  baseline.setAttribute('x1', '32'); baseline.setAttribute('x2', '570');
  baseline.setAttribute('y1', '112'); baseline.setAttribute('y2', '112');
  baseline.setAttribute('stroke', '#dce4df');
  chart.append(baseline);

  chronology.forEach((row, index) => {
    const group = document.createElementNS(svgNS, 'g');
    const height = row.healthy ? 70 : 28;
    const x = 52 + index * 87;
    const bar = document.createElementNS(svgNS, 'rect');
    bar.setAttribute('class', 'chart-bar'); bar.setAttribute('x', String(x));
    bar.setAttribute('y', String(112 - height)); bar.setAttribute('width', '48');
    bar.setAttribute('height', String(height)); bar.setAttribute('fill', row.healthy ? '#16784a' : '#ad3b3b');
    const outcome = document.createElementNS(svgNS, 'text');
    outcome.setAttribute('x', String(x + 24)); outcome.setAttribute('y', String(101 - height));
    outcome.setAttribute('text-anchor', 'middle'); outcome.setAttribute('class', 'chart-label');
    outcome.textContent = row.healthy ? 'UP' : 'DOWN';
    const date = document.createElementNS(svgNS, 'text');
    date.setAttribute('x', String(x + 24)); date.setAttribute('y', '137');
    date.setAttribute('text-anchor', 'middle'); date.setAttribute('class', 'chart-label');
    date.textContent = safeText(row.checked_at).slice(5, 10);
    group.append(bar, outcome, date);
    chart.append(group);
  });
}

function render(rows) {
  displayedRows = rows;
  const healthy = rows.filter((row) => row.healthy).length;
  document.getElementById('total').textContent = rows.length;
  document.getElementById('healthy').textContent = healthy;
  document.getElementById('unhealthy').textContent = rows.length - healthy;
  renderTable();
}

async function load() {
  const request = ++historyRequest;
  displayedRows = null;
  for (const id of ['total', 'healthy', 'unhealthy']) {
    document.getElementById(id).textContent = '—';
  }
  document.getElementById('shown').textContent = '';
  root.innerHTML = '<div class="empty"><h3>Loading local history</h3></div>';
  try {
    const response = await fetch('/api/history?limit=100', { cache: 'no-store' });
    if (!response.ok) throw new Error('Unable to read local history.');
    const rows = await response.json();
    if (!demoMode && request === historyRequest) render(rows);
  } catch {
    if (demoMode || request !== historyRequest) return;
    root.innerHTML = '<div class="empty" role="alert"><h3>History unavailable</h3><p>Check that the local database is readable, then try again.</p></div>';
  }
}

function showDemo() {
  const rows = createDemoHistory();
  demoMode = true;
  demoToggle.textContent = 'Show saved history';
  demoToggle.setAttribute('aria-pressed', 'true');
  document.getElementById('history-heading').textContent = 'Example results (demo)';
  document.getElementById('history-description').textContent = 'Synthetic outage and recovery · newest first';
  demoPanel.hidden = false;
  renderChart(rows);
  render(rows);
}

function showSavedHistory() {
  demoMode = false;
  demoToggle.textContent = 'Show outage demo';
  demoToggle.setAttribute('aria-pressed', 'false');
  document.getElementById('history-heading').textContent = 'Recent results';
  document.getElementById('history-description').textContent = 'Newest first · up to 100 saved checks';
  demoPanel.hidden = true;
  load();
}

demoToggle.addEventListener('click', () => (demoMode ? showSavedHistory() : showDemo()));
document.getElementById('refresh').addEventListener('click', () => (demoMode ? showDemo() : load()));
document.getElementById('search').addEventListener('input', renderTable);
document.getElementById('state-filter').addEventListener('change', renderTable);
document.getElementById('period-filter').addEventListener('change', renderTable);
load();
