'use strict';

/* ------------------------------------------------------------------ config */

const PRIMOS_PER_FATE = 160;
const STORE_KEY = 'wishsim.form.v1';

const copiesRange = (n, name) => Array.from({ length: n }, (_, i) => [i + 1, name(i)]);

const BANNERS = {
  character: {
    fate: 'intertwined', hard5: 90, hard4: 10,
    note: 'Uses Intertwined Fates. Primogems convert to fates at 160 each.',
    guar5: 'Lost the last 50/50 (next 5★ is the featured character)',
    ownedLabel: 'Featured 5★ character you own',
    ownedOptions: [[0, 'Not owned'], ...copiesRange(7, (i) => `C${i}`)],
    goalLabel: 'Target constellation',
    goalOptions: copiesRange(7, (i) => `C${i}`),
    target: 'featured 5★',
  },
  weapon: {
    fate: 'intertwined', hard5: 77, hard4: 9,
    note: 'Uses Intertwined Fates. Primogems convert to fates at 160 each.',
    guar5: 'Last 5★ was not a featured weapon (next one is)',
    ownedLabel: 'Chosen weapon you own',
    ownedOptions: [[0, 'Not owned'], ...copiesRange(5, (i) => `R${i + 1}`)],
    goalLabel: 'Target refinement',
    goalOptions: copiesRange(5, (i) => `R${i + 1}`),
    target: 'chosen weapon',
  },
  standard: {
    fate: 'acquaint', hard5: 90, hard4: 10,
    note: 'Uses Acquaint Fates. Primogems convert to fates at 160 each.',
    goalLabel: 'Number of 5★ items wanted',
    goalOptions: copiesRange(10, (i) => `${i + 1} × 5★`),
    target: '5★ item',
  },
  whale: {
    fate: 'intertwined', whale: true,
    note: 'Up to two characters and their signature weapons on one budget of Intertwined Fates.',
  },
};
// Wishes (fates + primogems / 160) one request may bring; must match api/schemas.py.
// Defaults until /api/meta answers (the server reads the C2 / R1 caps from precomputed data).
let MAX_WISHES = { character: 500, weapon: 500, standard: 500 };
let WHALE_MAX_WISHES = 1730;
const maxWishes = () => (BANNERS[banner()].whale ? WHALE_MAX_WISHES : MAX_WISHES[banner()]);

async function loadLimits() {
  try {
    const res = await apiFetch('/api/meta');
    if (!res.ok) return;
    const meta = await res.json();
    if (meta.max_wishes) MAX_WISHES = meta.max_wishes;
    if (meta.whale_max_wishes) WHALE_MAX_WISHES = meta.whale_max_wishes;
    updateTotal();
  } catch { /* keep the defaults */ }
}
const THIRD_4STAR_OPTIONS = [[0, 'Not owned'], ...copiesRange(6, (i) => `C${i}`)];
// Whale mode selects. Copies: 0 = not owned, 1 = C0 / R1.
const CHAR_OWNED_OPTIONS = [[0, 'Not owned'], ...copiesRange(7, (i) => `C${i}`)];
const CHAR_GOAL_OPTIONS = [[0, 'Skip'], ...copiesRange(7, (i) => `C${i}`)];
const WEAPON_OWNED_OPTIONS = [[0, 'Not owned'], ...copiesRange(5, (i) => `R${i + 1}`)];
const WEAPON_GOAL_OPTIONS = [[0, 'Skip'], ...copiesRange(5, (i) => `R${i + 1}`)];
const UNIT_SELECTS = [['char-owned', CHAR_OWNED_OPTIONS, 0], ['char-goal', CHAR_GOAL_OPTIONS, 1],
                      ['wep-owned', WEAPON_OWNED_OPTIONS, 0], ['wep-goal', WEAPON_GOAL_OPTIONS, 1]];

/* ----------------------------------------------------------------- helpers */

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const num = (id) => Math.max(0, Math.floor(Number($('#' + id).value) || 0));
const banner = () => $('input[name=banner]:checked').value;
const goalMode = () => $('input[name=goal-mode]:checked').value;

const fmt = (n, d = 0) => Number(n).toLocaleString('en-GB', { minimumFractionDigits: d, maximumFractionDigits: d });
const pct = (p) => (p >= 0.9995 ? '100%' : p < 0.0005 && p > 0 ? '<0.1%' : `${(p * 100).toFixed(1)}%`);
const signed = (n, d = 1, unit = '') => `${n >= 0 ? '+' : '−'}${fmt(Math.abs(n), d)}${unit}`;
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

function fillSelect(select, options, keep) {
  const prev = keep ?? select.value;
  select.innerHTML = options.map(([v, label]) => `<option value="${v}">${esc(label)}</option>`).join('');
  if (options.some(([v]) => String(v) === String(prev))) select.value = prev;
}

/* -------------------------------------------------------------------- form */

function availableFates() {
  const cfg = BANNERS[banner()];
  const owned = num(cfg.fate === 'acquaint' ? 'acquaint' : 'intertwined');
  return owned + Math.floor(num('primogems') / PRIMOS_PER_FATE);
}

function applyBanner() {
  const b = banner();
  const cfg = BANNERS[b];

  $$('[data-banners]').forEach((el) => { el.hidden = !el.dataset.banners.split(' ').includes(b); });
  $('#banner-note').textContent = cfg.note;

  for (const el of $$('[data-fate]')) {
    const off = el.dataset.fate !== cfg.fate;
    el.toggleAttribute('data-dim', off);
    $('input', el).disabled = off;
  }

  if (cfg.hard5) {
    $('#pity5').max = cfg.hard5 - 1;
    $('#pity4').max = cfg.hard4 - 1;
    for (const id of ['pity5', 'pity4']) {
      const input = $('#' + id);
      input.value = Math.min(num(id), Number(input.max));
    }
  }
  $('#unit-b-fields').hidden = !$('#unit-b').checked;

  if (cfg.guar5) $('#guar5-label').textContent = cfg.guar5;
  if (cfg.ownedOptions) {
    $('#owned-label').textContent = cfg.ownedLabel;
    fillSelect($('#owned'), cfg.ownedOptions);
  }
  fillSelect($('#third4'), THIRD_4STAR_OPTIONS);

  const needsPath = $('[data-needs=epitomized]');
  const pathOff = b !== 'weapon' || !$('#epitomized').checked;
  needsPath.toggleAttribute('data-dim', pathOff);
  $('#fatepoint').disabled = pathOff;

  applyGoal();
  updateTotal();
}

function applyGoal() {
  const cfg = BANNERS[banner()];
  if (cfg.whale) return;
  const owned = cfg.ownedOptions ? Number($('#owned').value) : 0;
  const options = cfg.goalOptions.filter(([v]) => v > owned);
  const reach = $('input[name=goal-mode][value=reach]');
  reach.disabled = options.length === 0;
  if (reach.disabled && reach.checked) $('input[name=goal-mode][value=spend]').checked = true;

  $('#goal-label').textContent = cfg.goalLabel;
  fillSelect($('#goal'), options.length ? options : cfg.goalOptions);
  $('#goal-field').hidden = goalMode() !== 'reach';
}

function updateTotal() {
  const fates = availableFates();
  const fromPrimos = Math.floor(num('primogems') / PRIMOS_PER_FATE);
  const label = BANNERS[banner()].fate === 'acquaint' ? 'Acquaint' : 'Intertwined';
  const over = fates > maxWishes();
  $('#wish-total').classList.toggle('over', over);
  $('#wish-total').innerHTML = `<b>${fmt(fates)}</b> ${label} Fates available` +
    (fromPrimos ? ` (${fmt(fromPrimos)} bought with primogems)` : '') +
    ` · max ${fmt(maxWishes())}` + (over && !BANNERS[banner()].whale ? '. Use Whale mode for more.' : '');
}

const radianceCounter = (id) => ($('#' + id).value === 'new' ? 1 : Number($('#' + id).value));

function planPayload() {
  const seed = $('#seed').value.trim();
  const unit = (p) => ({
    char_owned: Number($(`#${p}-char-owned`).value), char_goal: Number($(`#${p}-char-goal`).value),
    weapon_owned: Number($(`#${p}-wep-owned`).value), weapon_goal: Number($(`#${p}-wep-goal`).value),
  });
  const body = {
    resources: { primogems: num('primogems'), intertwined_fates: num('intertwined') },
    character_pity: {
      five_star: num('c-pity5'), four_star: num('c-pity4'), guaranteed_five_star: $('#c-guar5').checked,
      guaranteed_four_star: $('#c-guar4').checked, radiance_counter: radianceCounter('c-radiance'),
    },
    weapon_pity: {
      five_star: num('w-pity5'), four_star: num('w-pity4'), guaranteed_five_star: $('#w-guar5').checked,
      guaranteed_four_star: $('#w-guar4').checked, fate_point: $('#w-fatepoint').checked ? 1 : 0,
    },
    units: [unit('a'), ...($('#unit-b').checked ? [unit('b')] : [])],
    advanced: {
      trials: Number($('#trials').value),
      win_rate_5050: Number($('#win5050').value) / 100,
      radiance_chance_at_2: Number($('#radiance2').value) / 100,
    },
  };
  if (seed !== '') body.advanced.seed = Math.floor(Number(seed));
  return body;
}

function payload() {
  const b = banner();
  const seed = $('#seed').value.trim();
  const body = {
    banner: b,
    resources: { primogems: num('primogems'), intertwined_fates: num('intertwined'), acquaint_fates: num('acquaint') },
    pity: { five_star: num('pity5'), four_star: num('pity4') },
    collection: {},
    goal_copies: goalMode() === 'reach' ? Number($('#goal').value) : null,
    advanced: { trials: Number($('#trials').value) },
  };
  if (seed !== '') body.advanced.seed = Math.floor(Number(seed));
  if (b !== 'standard') {
    body.pity.guaranteed_five_star = $('#guar5').checked;
    body.pity.guaranteed_four_star = $('#guar4').checked;
    body.collection.featured_copies = Number($('#owned').value);
  }
  if (b === 'character') {
    body.pity.radiance_counter = radianceCounter('radiance');
    body.collection.third_banner_four_star_copies = Number($('#third4').value);
    body.advanced.win_rate_5050 = Number($('#win5050').value) / 100;
    body.advanced.radiance_chance_at_2 = Number($('#radiance2').value) / 100;
  }
  if (b === 'weapon') {
    body.pity.epitomized_path = $('#epitomized').checked;
    body.pity.fate_point = $('#epitomized').checked && $('#fatepoint').checked ? 1 : 0;
  }
  return body;
}

function saveForm() {
  try {
    const data = {};
    $$('#setup input, #setup select').forEach((el) => {
      if (el.type === 'radio') { if (el.checked) data[el.name] = el.value; }
      else if (el.id) data[el.id] = el.type === 'checkbox' ? el.checked : el.value;
    });
    localStorage.setItem(STORE_KEY, JSON.stringify(data));
  } catch { /* storage unavailable */ }
}

function loadForm() {
  try {
    const data = JSON.parse(localStorage.getItem(STORE_KEY) || 'null');
    if (!data) return;
    if (data.banner) $(`input[name=banner][value=${data.banner}]`).checked = true;
    if (data['goal-mode']) $(`input[name=goal-mode][value=${data['goal-mode']}]`).checked = true;
    applyBanner();
    for (const [id, v] of Object.entries(data)) {
      const el = document.getElementById(id);
      if (!el || el.type === 'radio') continue;
      if (el.type === 'checkbox') el.checked = !!v; else el.value = v;
    }
    applyBanner();
  } catch { /* ignore corrupt state */ }
}

/* ------------------------------------------------------------------ charts */

const ML = 46, MR = 10, MT = 14, MB = 34;
const geo = (W, H) => ({ W, H, IW: W - ML - MR, IH: H - MT - MB });

function niceMax(v) {
  if (v <= 0) return 1;
  const p = 10 ** Math.floor(Math.log10(v));
  const f = v / p;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * p;
}

/* Axis maximum and tick count with a round step (1, 2 or 5 x 10^k). */
function niceScale(v) {
  const raw = Math.max(v, 1e-9) / 4;
  const p = 10 ** Math.floor(Math.log10(raw));
  const f = raw / p;
  const step = (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p;
  const ticks = Math.max(1, Math.ceil(v / step - 1e-9));
  return { max: step * ticks, ticks };
}

function yAxis(g, max, format, ticks = 4) {
  let out = '';
  for (let i = 0; i <= ticks; i++) {
    const v = (max * i) / ticks;
    const y = MT + g.IH - (v / max) * g.IH;
    out += `<line class="grid" x1="${ML}" x2="${g.W - MR}" y1="${y}" y2="${y}"/>` +
           `<text x="${ML - 8}" y="${y + 3.5}" text-anchor="end">${format(v)}</text>`;
  }
  return out + `<line class="axis" x1="${ML}" x2="${g.W - MR}" y1="${MT + g.IH}" y2="${MT + g.IH}"/>`;
}

const svgWrap = (g, body, aria) =>
  `<svg class="chart" viewBox="0 0 ${g.W} ${g.H}" role="img" aria-label="${esc(aria)}">${body}</svg>`;

function legend(series) {
  return `<div class="legend">${series.map((s) => `<span><i class="sw sw-${s.cls}"></i>${esc(s.name)}</span>`).join('')}</div>`;
}

/* Grouped bars. cats: labels, series: [{name,color,values}] */
function barChart({ cats, series, yMax, yTicks = 4, yFormat, valFormat, marker, aria, w = 400, h = 230 }) {
  const g = geo(w, h);
  const n = cats.length;
  const gw = g.IW / n;
  const bw = Math.min(26, (gw * 0.76) / series.length - 2);
  const showVals = n <= (w > 500 ? 10 : 6) && series.length <= 2;
  const every = Math.ceil(n / 9);
  let svg = yAxis(g, yMax, yFormat, yTicks);

  cats.forEach((cat, i) => {
    const gx = ML + i * gw + gw / 2;
    const span = series.length * bw + (series.length - 1) * 2;
    series.forEach((s, j) => {
      const v = s.values[i] ?? 0;
      const bh = Math.max(0, (v / yMax) * g.IH);
      const x = gx - span / 2 + j * (bw + 2);
      const y = MT + g.IH - bh;
      svg += `<rect class="bar" x="${x}" y="${y}" width="${bw}" height="${bh}" rx="2" fill="${s.color}">` +
             `<title>${esc(s.name)}, ${esc(cat)}: ${valFormat(v)}</title></rect>`;
      if (showVals && j === series.length - 1 && v >= 0.01) svg += `<text class="val" x="${x + bw / 2}" y="${y - 4}">${valFormat(v)}</text>`;
    });
    if (i % every === 0) svg += `<text x="${gx}" y="${MT + g.IH + 16}" text-anchor="middle">${esc(cat)}</text>`;
  });

  if (marker) {
    const x = ML + marker.at * gw;
    svg += `<line class="marker" x1="${x}" x2="${x}" y1="${MT}" y2="${MT + g.IH}"/>` +
           `<text class="marker-label" x="${x + 6}" y="${MT + 10}">${esc(marker.label)}</text>`;
  }
  return svgWrap(g, svg, aria);
}

/* Lines with point markers over categorical x. */
function lineChart({ cats, series, yFormat, valFormat, aria, w = 400, h = 230 }) {
  const g = geo(w, h);
  const gw = g.IW / cats.length;
  const px = (i) => ML + i * gw + gw / 2;
  const py = (v) => MT + g.IH - v * g.IH;
  let svg = yAxis(g, 1, yFormat);
  cats.forEach((c, i) => { svg += `<text x="${px(i)}" y="${MT + g.IH + 16}" text-anchor="middle">${esc(c)}</text>`; });
  for (const s of series) {
    svg += `<polyline fill="none" stroke="${s.color}" stroke-width="2" points="${s.values.map((v, i) => `${px(i)},${py(v)}`).join(' ')}"/>`;
    s.values.forEach((v, i) => {
      svg += `<circle cx="${px(i)}" cy="${py(v)}" r="4" fill="${s.color}" stroke="var(--panel)" stroke-width="2">` +
             `<title>${esc(s.name)}, ${esc(cats[i])}: ${valFormat(v)}</title></circle>`;
    });
  }
  return svgWrap(g, svg, aria);
}

/* Cumulative distribution of the primogems needed. */
function cdfChart({ series, have, aria, w = 780, h = 300 }) {
  const g = geo(w, h);
  const trim = (s) => {
    const k = s.cdf.probability.findIndex((p) => p >= 0.999);
    const end = k === -1 ? s.cdf.fates.length : k + 1;
    return { x: s.cdf.fates.slice(0, end).map((f) => f * PRIMOS_PER_FATE), y: s.cdf.probability.slice(0, end) };
  };
  const data = series.map((s) => ({ ...s, ...trim(s) }));
  let xMax = Math.max(...data.map((d) => d.x[d.x.length - 1]));
  if (have > 0 && have < xMax * 1.4) xMax = Math.max(xMax, have);
  xMax = niceMax(xMax * 1.02);
  const px = (v) => ML + (v / xMax) * g.IW;
  const py = (v) => MT + g.IH - v * g.IH;

  let svg = yAxis(g, 1, (v) => `${Math.round(v * 100)}%`);
  for (let i = 0; i <= 5; i++) {
    const v = (xMax * i) / 5;
    svg += `<text x="${px(v)}" y="${MT + g.IH + 16}" text-anchor="middle">${fmt(v / 1000)}k</text>`;
  }
  for (const d of data) {
    let path = `M${px(0)},${py(0)}`;
    d.x.forEach((x, i) => { path += ` H${px(x)} V${py(d.y[i])}`; });
    svg += `<path d="${path}" fill="none" stroke="${d.color}" stroke-width="2" stroke-linejoin="round"><title>${esc(d.name)}</title></path>`;
  }
  if (have > 0 && have <= xMax) {
    svg += `<line class="marker" x1="${px(have)}" x2="${px(have)}" y1="${MT}" y2="${MT + g.IH}"/>` +
           (px(have) > ML + g.IW * 0.8   // keep the label inside the chart near the right edge
             ? `<text class="marker-label" x="${px(have) - 6}" y="${MT + g.IH - 8}" text-anchor="end">you have ${fmt(have)}</text>`
             : `<text class="marker-label" x="${px(have) + 6}" y="${MT + g.IH - 8}">you have ${fmt(have)}</text>`);
  }
  svg += `<text x="${ML + g.IW / 2}" y="${h - 2}" text-anchor="middle">primogems spent</text>`;
  return svgWrap(g, svg, aria);
}

/* ----------------------------------------------------------------- results */

const SERIES = {
  with: { name: 'With starglitter', color: 'var(--series-with)', cls: 'with' },
  without: { name: 'Without starglitter', color: 'var(--series-without)', cls: 'without' },
};
const LUCK_NOTE = {
  lucky: 'best 10% of runs',
  typical: 'half do better, half worse',
  unlucky: 'worst 10% of runs',
};

// Copies past C6 / R5 are capped server-side, so k never goes beyond the max level.
function levelName(d, total) {
  if (total === 0) return 'Not owned';
  return d.banner === 'weapon' ? `R${total}` : `C${total - 1}`;
}

const maxLevel = (d) => (d.banner === 'weapon' ? 'R5' : 'C6');

/* What you end with after k new copies. */
function resultLabel(d, k) {
  if (d.banner === 'standard') return k === 1 ? '1 × 5★' : `${k} × 5★`;
  if (k === 0 && !d.owned_copies) return 'No copy';
  return levelName(d, d.owned_copies + k);
}

function tile(label, value, sub, gold = false) {
  return `<div class="panel stat"><div class="label">${esc(label)}</div>` +
         `<div class="value${gold ? ' gold' : ''}">${value}</div><div class="sub">${sub}</div></div>`;
}

function luckTiles(fmtValue, values, fourth) {
  return `<div class="stats">${
    ['lucky', 'typical', 'unlucky'].map((key) =>
      tile(key[0].toUpperCase() + key.slice(1), fmtValue(values[key]), LUCK_NOTE[key], key === 'typical')).join('')
  }${fourth}</div>`;
}

function runHead(d, goal) {
  return `<div class="run-head"><h2>${esc(d.banner_label)}</h2>` +
         `<div class="meta"><b>${fmt(d.fates_available)}</b> ${esc(d.fate_label)}s (${fmt(d.primogem_value)} primogems)` +
         `${goal ? ` · goal: ${esc(goal)}` : ''} · ${fmt(d.trials)} simulations` +
         (d.trials_reduced ? ` (lowered from ${fmt(d.trials_requested)} to keep the request fast)` : '') +
         (d.cached ? ` · ${d.cached === 'precomputed' ? 'precomputed' : 'cached'}` : '') +
         `</div></div>`;
}

const lead = (html) => `<p class="panel lead">${html}</p>`;
const details = (inner) => `<details class="more"><summary>Details: starglitter and full breakdown</summary>` +
                           `<div class="chart-grid">${inner}</div></details>`;
const card = (title, caption, body, wide = false) =>
  `<div class="panel card${wide ? ' wide' : ''}"><h3>${esc(title)}</h3><p class="caption">${caption}</p>${body}</div>`;
const pctAxis = (v) => `${Math.round(v * 100)}%`;

function table(head, rows) {
  return `<table class="data"><thead><tr>${head.map((h) => `<th>${h}</th>`).join('')}</tr></thead><tbody>` +
         rows.map((r) => `<tr>${r.map((c, i) => `<td${i && r.gold === i ? ' class="gold"' : ''}>${c}</td>`).join('')}</tr>`).join('') +
         `</tbody></table>`;
}

/* -------------------------------------------------- single banner, spend */

function renderBudget(d) {
  const w = d.runs.with_starglitter;
  const wo = d.runs.without_starglitter;
  const o = w.outcomes;
  const capped = d.banner !== 'standard';
  const top = maxLevel(d);
  const room = d.copies_room ?? Infinity;
  const label = (k) => resultLabel(d, k);
  const b = (s) => `<b>${esc(s)}</b>`;

  let sentence;
  if (room === 0) {
    sentence = `You already have ${b(top)}, so every copy you pull only turns into starglitter. ` +
               `Expect about ${b(fmt(w.excess_copies.mean, 1))} extra copies from ${fmt(d.fates_available)} wishes.`;
  } else {
    sentence = `With ${fmt(d.fates_available)} wishes you most likely end with ${b(label(o.typical))}. ` +
               `Lucky (best 10%): ${b(label(o.lucky))}. Unlucky (worst 10%): ${b(label(o.unlucky))}.`;
    if (capped) sentence += ` Chance of reaching ${top}: ${b(pct(w.target.p_max))}.`;
  }

  const fourth = capped
    ? tile(`Chance of ${top}`, pct(w.target.p_max), `${fmt(w.excess_copies.mean, 1)} copies past ${top} on average`)
    : tile('Bonus wishes', fmt(w.bonus_wishes.mean, 1), 'won back with starglitter, on average');

  // Chance of ending with at least each result.
  const kMax = Math.min(room, Math.max(1, w.target.at_least.findLastIndex((p) => p >= 0.0005)));
  const ks = Array.from({ length: kMax }, (_, i) => i + 1);
  const atLeast = (r) => ks.map((k) => r.target.at_least[k] ?? 0);
  const main = room === 0 ? '' : card(
    capped ? 'Chance of reaching each level' : 'Chance of getting at least this many',
    capped ? `${top} is the max; copies past it only give starglitter` : 'With starglitter refunds included',
    barChart({ cats: ks.map(label), series: [{ ...SERIES.with, values: atLeast(w) }], yMax: 1, yTicks: 4,
               yFormat: pctAxis, valFormat: pct, aria: 'Chance of reaching at least each result', w: 780, h: 250 }), true);

  const e = w.expected, eo = wo.expected;
  const haul = d.banner === 'standard'
    ? [['5★ items', eo.five_star, e.five_star], ['4★ items', eo.four_star, e.four_star]]
    : [[`${BANNERS[d.banner].target} (up to ${top})`, wo.target.mean, w.target.mean],
       [`Copies past ${top}`, wo.excess_copies.mean, w.excess_copies.mean],
       ['Other 5★', eo.other_five_star, e.other_five_star],
       ['Featured 4★', eo.featured_four_star, e.featured_four_star],
       ...(d.banner === 'character' ? [['Non-max banner 4★', eo.third_banner_four_star, e.third_banner_four_star]] : []),
       ['Off-rate 4★ characters', eo.offrate_four_star_character, e.offrate_four_star_character],
       ['Off-rate 4★ weapons', eo.offrate_four_star_weapon, e.offrate_four_star_weapon]];
  const bonus = w.bonus_wishes.histogram;
  const bonusScale = niceScale(Math.max(...bonus.counts) / d.trials * 1.1);
  const luckRows = ['lucky', 'typical', 'unlucky'].map((key) =>
    Object.assign([key[0].toUpperCase() + key.slice(1), esc(label(wo.outcomes[key])), esc(label(w.outcomes[key]))], { gold: 2 }));

  return `${runHead(d)}${lead(sentence)}${luckTiles((k) => esc(label(k)), o, fourth)}
  <div class="chart-grid">${main}</div>
  ${details(
    card('With and without starglitter', 'Starglitter refunds turn into extra wishes',
         table(['', 'No glitter', 'Glitter'], [...luckRows,
           ...(capped ? [Object.assign([`Chance of ${top}`, pct(wo.target.p_max), pct(w.target.p_max)], { gold: 2 })] : [])])) +
    card('Expected haul', 'Average count per run',
         table(['', 'No glitter', 'Glitter'], haul.map(([l, a, c]) => Object.assign([esc(l), fmt(a, 2), fmt(c, 2)], { gold: 2 })))) +
    card('Starglitter refunds', `Extra wishes won back across ${fmt(d.fates_available)} wishes`,
         barChart({ cats: bonus.counts.map((_, i) => String(bonus.start + i)), series: [{ ...SERIES.with, values: bonus.counts.map((c) => c / d.trials) }],
                    yMax: bonusScale.max, yTicks: bonusScale.ticks, yFormat: pctAxis, valFormat: pct,
                    marker: { at: w.bonus_wishes.mean - bonus.start + 0.5, label: `mean ${fmt(w.bonus_wishes.mean, 1)}` },
                    aria: 'Distribution of bonus wishes from starglitter', w: 780, h: 230 }), true))}`;
}

/* --------------------------------------------------- single banner, goal */

function goalText(d) {
  return resultLabel(d, d.copies_needed);
}

function renderTarget(d) {
  const w = d.runs.with_starglitter;
  const wo = d.runs.without_starglitter;
  const p = w.primogems_needed, f = w.fates_needed;
  const within = w.p_within_budget;
  const b = (s) => `<b>${s}</b>`;

  const sentence = `Reaching ${b(esc(goalText(d)))} typically costs ${b(`${fmt(p.p50)} primogems`)} (${fmt(f.p50)} wishes). ` +
    `Lucky (best 10%): ${fmt(p.p10)}. Unlucky (worst 10%): ${fmt(p.p90)}.` +
    (within == null ? '' : ` With the ${fmt(d.primogem_value)} you have, the chance is ${b(pct(within))}.`);

  const values = { lucky: 'p10', typical: 'p50', unlucky: 'p90' };
  const fourth = tile('Chance with what you have', within == null ? '—' : pct(within),
                      within == null ? 'no fates entered' : `${fmt(d.fates_available)} wishes`);
  const rows = [['Lucky (10%)', 'p10'], ['25%', 'p25'], ['Typical (50%)', 'p50'], ['75%', 'p75'], ['Unlucky (90%)', 'p90'], ['99%', 'p99']];

  return `${runHead(d, goalText(d))}${lead(sentence)}
  ${luckTiles((q) => `${fmt(p[q])}<span class="unit"> primos</span>`, values, fourth)}
  <div class="chart-grid">
    ${card('Chance of reaching the goal by primogems spent', 'With starglitter refunds included',
           cdfChart({ series: [{ ...SERIES.with, cdf: w.cdf }], have: d.primogem_value, aria: 'Chance of reaching the goal by primogems spent' }), true)}
  </div>
  ${details(card('Primogems needed', 'Chance of reaching the goal within this much',
    table(['Chance', 'No glitter', 'Glitter', 'Wishes with glitter'], [
      ...rows.map(([l, q]) => Object.assign([l, fmt(wo.primogems_needed[q]), fmt(p[q]), fmt(f[q])], { gold: 2 })),
      Object.assign(['Average', fmt(wo.primogems_needed.mean), fmt(p.mean), fmt(f.mean, 1)], { gold: 2 }),
    ]) + `<p class="caption">Starglitter saves about ${fmt(Math.max(0, wo.primogems_needed.p50 - p.p50))} primogems at the typical cost (${fmt(w.bonus_wishes.mean, 1)} bonus wishes).</p>`, true))}`;
}

/* ------------------------------------------------------------ whale plan */

/* "A C6 R5 · B C0": the state after the first r milestones. */
function planState(d, r) {
  const ms = d.runs.with_starglitter.milestones;
  return d.units.map((u, i) => {
    let c = u.char_owned, wpn = u.weapon_owned;
    ms.slice(0, r).forEach((m) => {
      if (m.unit !== i) return;
      if (m.banner === 'character') c = Math.max(c, m.copies); else wpn = Math.max(wpn, m.copies);
    });
    const parts = [c ? `C${c - 1}` : 'no character', ...(wpn ? [`R${wpn}`] : [])];
    return `${u.name} ${parts.join(' ')}`;
  }).join(' · ');
}

function planGoal(d) {
  return d.units.map((u) => {
    const parts = [];
    if (u.char_goal > u.char_owned) parts.push(`C${u.char_goal - 1}`);
    if (u.weapon_goal > u.weapon_owned) parts.push(`R${u.weapon_goal}`);
    return parts.length ? `${u.name} ${parts.join(' ')}` : null;
  }).filter(Boolean).join(' · ');
}

function milestoneName(m) {
  return m.banner === 'character' ? `Character ${m.label}` : `Weapon ${m.label}`;
}

function renderPlan(d) {
  const w = d.runs.with_starglitter;
  const wo = d.runs.without_starglitter;
  const ms = w.milestones;
  const last = ms[ms.length - 1];
  const p = last.primogems_needed;
  const b = (s) => `<b>${s}</b>`;
  const goal = planGoal(d);

  let sentence = `Everything (${b(esc(goal))}) typically costs ${b(`${fmt(p.p50)} primogems`)} ` +
    `(${fmt(last.fates_needed.p50)} wishes). Lucky (best 10%): ${fmt(p.p10)}. Unlucky (worst 10%): ${fmt(p.p90)}.`;
  if (w.reached) {
    const o = w.reached.outcomes;
    sentence += ` With your ${fmt(d.fates_available)} wishes you typically get to ${b(esc(planState(d, o.typical)))}` +
      ` (lucky: ${esc(planState(d, o.lucky))}; unlucky: ${esc(planState(d, o.unlucky))}).`;
  }

  const values = { lucky: 'p10', typical: 'p50', unlucky: 'p90' };
  const within = last.p_within_budget;
  const fourth = tile('Chance to finish everything', within == null ? '—' : pct(within),
                      within == null ? 'no fates entered' : `with ${fmt(d.fates_available)} wishes`);

  const stepRows = ms.map((m) => [
    esc(milestoneName(m)), fmt(m.primogems_needed.p10), fmt(m.primogems_needed.p50), fmt(m.primogems_needed.p90),
    ...(w.reached ? [pct(m.p_within_budget)] : []),
  ]).map((r) => Object.assign(r, { gold: 2 }));

  const chart = w.reached
    ? card('Chance of reaching each step with your wishes', 'Steps are pulled in this order, left to right',
           barChart({ cats: ms.map((m) => m.label), series: [{ ...SERIES.with, values: ms.map((m) => m.p_within_budget) }],
                      yMax: 1, yTicks: 4, yFormat: pctAxis, valFormat: pct, aria: 'Chance of reaching each step', w: 780, h: 250 }), true)
    : card('Chance of finishing everything by primogems spent', 'With starglitter refunds included',
           cdfChart({ series: [{ ...SERIES.with, cdf: w.cdf }], have: 0, aria: 'Chance of finishing the plan by primogems spent' }), true);

  return `${runHead(d, goal)}${lead(sentence)}
  ${luckTiles((q) => `${fmt(p[q])}<span class="unit"> primos</span>`, values, fourth)}
  <div class="chart-grid">
    ${card('Cost of each step', 'Primogems spent in total by the time each step is reached, in pull order',
           table(['Step', 'Lucky', 'Typical', 'Unlucky', ...(w.reached ? ['Your chance'] : [])], stepRows), true)}
    ${chart}
  </div>
  ${details(card('With and without starglitter', 'Typical total primogems by each step',
    table(['Step', 'No glitter', 'Glitter'], ms.map((m, i) => Object.assign(
      [esc(milestoneName(m)), fmt(wo.milestones[i].primogems_needed.p50), fmt(m.primogems_needed.p50)], { gold: 2 }))) +
    `<p class="caption">${fmt(w.bonus_wishes.mean, 1)} bonus wishes from starglitter over the whole plan, on average.</p>`, true))}`;
}

/* ------------------------------------------------------------------- flow */

function showError(msg) {
  const el = $('#error');
  el.textContent = msg;
  el.hidden = !msg;
}

function detailText(detail) {
  if (!detail) return '';
  if (typeof detail === 'string') return detail;
  return detail.map((x) => `${(x.loc || []).slice(1).join(' › ')}: ${x.msg}`).join('; ');
}

async function onSubmit(event) {
  event.preventDefault();
  showError('');
  const whale = !!BANNERS[banner()].whale;
  if (availableFates() > maxWishes()) {
    showError(`At most ${fmt(maxWishes())} wishes here.` + (whale ? '' : ' Use Whale mode for more.'));
    return;
  }
  if (!whale && goalMode() === 'spend' && availableFates() < 1) {
    showError('Add primogems or fates first, or switch the goal to "Reach a goal".');
    return;
  }
  const button = $('#run');
  const results = $('#results');
  button.disabled = true;
  button.textContent = 'Running…';
  results.setAttribute('aria-busy', 'true');
  try {
    const res = await apiFetch(whale ? '/api/plan' : '/api/simulate', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(whale ? planPayload() : payload()),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(detailText(data.detail) || `Request failed (${res.status})`);
    const render = { plan: renderPlan, target: renderTarget, budget: renderBudget }[data.mode];
    results.innerHTML = render(data);
    saveForm();
  } catch (err) {
    showError(err.message || 'Could not reach the simulator.');
  } finally {
    button.disabled = false;
    button.textContent = 'Run simulation';
    results.setAttribute('aria-busy', 'false');
  }
}

function init() {
  const form = $('#setup');
  form.addEventListener('submit', onSubmit);
  form.addEventListener('change', (e) => {
    if (e.target.name === 'banner') applyBanner();
    else if (e.target.name === 'goal-mode' || e.target.id === 'owned') applyGoal();
    else if (e.target.id === 'epitomized' || e.target.id === 'unit-b') applyBanner();
    updateTotal();
    saveForm();
  });
  form.addEventListener('input', updateTotal);
  for (const p of ['a', 'b']) {
    for (const [id, options, value] of UNIT_SELECTS) fillSelect($(`#${p}-${id}`), options, value);
  }
  applyBanner();
  loadForm();
  applyGoal();
  updateTotal();
  loadLimits();
}

init();
