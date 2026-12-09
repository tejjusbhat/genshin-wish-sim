'use strict';

/* Typical recommendations: a table of precomputed costs from /api/recommendations. */

const START_NOTE = {
  fresh: 'Pity 0, on a 50/50 (counter at its starting value). Weapons: Epitomized Path set, no fate point.',
  guaranteed: 'Pity 0 with the guarantee: the next featured 5★ is yours. Weapons: holding the fate point, so the next 5★ is your chosen weapon.',
};

const $ = (sel) => document.querySelector(sel);
const fmt = (n) => Number(n).toLocaleString('en-GB');
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

let data = null;

function cell(wishes, gold) {
  return `<td${gold ? ' class="gold"' : ''}>${fmt(wishes * data.primogems_per_fate)}` +
         `<span class="unit"> (${fmt(wishes)} wishes)</span></td>`;
}

function render() {
  const start = document.querySelector('input[name=start]:checked').value;
  $('#start-note').textContent = START_NOTE[start];
  const groups = [...new Set(data.rows.map((r) => r.group))];
  const stale = data.stale
    ? '<p class="panel lead">These numbers were built by an older version of the simulator. Run <code>python -m wishsim.precompute</code> to refresh them.</p>'
    : '';
  $('#rec').innerHTML = stale + groups.map((g) => `
    <div class="panel card">
      <h3>${esc(g)}</h3>
      <p class="caption">${g === 'Character + weapon' || g === 'Two characters'
        ? 'Pull order: each character to C0 and weapon to R1 first, then up to the goal'
        : 'Primogems, with wishes in brackets'}</p>
      <table class="data rec"><thead><tr><th>Goal</th><th>Lucky</th><th>Typical</th><th>Unlucky</th></tr></thead><tbody>
        ${data.rows.filter((r) => r.group === g).map((r) => {
          const v = r[start];
          return `<tr><td>${esc(r.label)}</td>${cell(v.lucky)}${cell(v.typical, true)}${cell(v.unlucky)}</tr>`;
        }).join('')}
      </tbody></table>
    </div>`).join('') +
    `<p class="hint">${fmt(data.trials)} simulations per row · built ${esc(data.generated)}</p>`;
}

async function init() {
  document.querySelectorAll('input[name=start]').forEach((el) => el.addEventListener('change', render));
  try {
    const res = await apiFetch('/api/recommendations');
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.detail || `Request failed (${res.status})`);
    data = body;
    render();
  } catch (err) {
    $('#rec').innerHTML = `<div class="empty panel"><h2>Not available</h2><p>${esc(err.message)}</p></div>`;
  }
}

init();
