import {
  FACETS, emptyState, facetCounts, filterItems, isExpired, sortItems, stateFromHash, stateToHash, yearOf,
} from './filter.js';
import { LANGS, categoryLabel, detectLang, intlLocale, t as tr } from './i18n.js';

// Safety: the DOM is built only with createElement/textContent — never innerHTML — so nothing
// coming from a certificate (titles, skills, ...) can ever be interpreted as markup.

const FACET_KEY = { categories: 'fArea', kinds: 'fKind', issuers: 'fIssuer', years: 'fYear', skills: 'fSkills' };
const KINDS = ['certificate', 'course', 'specialization', 'professional-certificate', 'badge', 'recognition'];
const UNKNOWN_ISSUER = 'Institución desconocida';
const UNTITLED = 'Sin título';

let lang = 'es';
const t = (key, vars) => tr(lang, key, vars);
const kindLabel = (k) => t(KINDS.includes(k) ? k : 'certificate');
const issuerLabel = (v) => (v === UNKNOWN_ISSUER ? t('unknownIssuer') : v);
const titleLabel = (v) => (v === UNTITLED ? t('untitled') : v);
const facetValueLabel = (facet, v) => (facet === 'kinds' ? kindLabel(v) : facet === 'categories' ? categoryLabel(lang, v) : facet === 'issuers' ? issuerLabel(v) : v);
const LANG_KEY = 'certfolio-lang';
const COLLAPSED_AT = 8;
const THUMB_RE = /^assets\/thumbs\/[0-9a-f]{12}\.webp$/;
const FILE_RE = /^assets\/files\/[0-9a-f]{12}\.(pdf|png|jpe?g|webp)$/;
const ID_RE = /^[0-9a-f]{12}$/;

const $ = (id) => document.getElementById(id);
const SVG_NS = 'http://www.w3.org/2000/svg';

let items = [];
let meta = { site: {}, demo: false, count: 0 };
let state = emptyState();
const expanded = new Set();
let byId = new Map();
let childrenOf = new Map(); // parent id -> child items
let lastOpenId = null; // validated by ID_RE before use in a selector

function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'text') el.textContent = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const c of children.flat()) if (c != null) el.append(c);
  return el;
}

function icon(paths, size = 18) {
  const svg = document.createElementNS(SVG_NS, 'svg');
  for (const [k, v] of Object.entries({ width: size, height: size, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': 2, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true' })) svg.setAttribute(k, v);
  for (const d of paths) {
    const p = document.createElementNS(SVG_NS, 'path');
    p.setAttribute('d', d);
    svg.append(p);
  }
  return svg;
}
const ICON_EXTERNAL = ['M15 3h6v6', 'M10 14 21 3', 'M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6'];
const ICON_CLOSE = ['M18 6 6 18', 'm6 6 12 12'];
const ICON_FILE = ['M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z', 'M14 3v5h5'];

// ---------- data ----------
const str = (v, max = 400) => (typeof v === 'string' ? v.slice(0, max) : null);

function sanitizeItem(raw) {
  if (!raw || typeof raw !== 'object' || !ID_RE.test(raw.id)) return null;
  const https = (u) => (typeof u === 'string' && /^https:\/\/[^\s]+$/.test(u) ? u : null);
  return {
    id: raw.id,
    title: str(raw.title, 200) || UNTITLED,
    issuer: str(raw.issuer, 150) || UNKNOWN_ISSUER,
    issue_date: str(raw.issue_date, 10),
    expiry_date: str(raw.expiry_date, 10),
    category: str(raw.category, 60) || 'Otro',
    kind: KINDS.includes(raw.kind) ? raw.kind : 'certificate',
    parents: Array.isArray(raw.parents) ? raw.parents.filter((p) => typeof p === 'string' && ID_RE.test(p)).slice(0, 10) : [],
    skills: Array.isArray(raw.skills) ? raw.skills.map((s) => str(s, 80)).filter(Boolean).slice(0, 25) : [],
    tools: Array.isArray(raw.tools) ? raw.tools.map((s) => str(s, 80)).filter(Boolean).slice(0, 25) : [],
    credential_id: str(raw.credential_id, 80),
    verification_url: https(raw.verification_url),
    language: str(raw.language, 5),
    summary: str(raw.summary, 280),
    thumbnail: typeof raw.thumbnail === 'string' && THUMB_RE.test(raw.thumbnail) ? raw.thumbnail : null,
    original: typeof raw.original === 'string' && FILE_RE.test(raw.original) ? raw.original : null,
  };
}

async function loadData() {
  const res = await fetch('data/certificates.json', { cache: 'no-cache' });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const json = await res.json();
  items = (Array.isArray(json.items) ? json.items : []).map(sanitizeItem).filter(Boolean);
  byId = new Map(items.map((i) => [i.id, i]));
  childrenOf = new Map();
  for (const it of items) {
    for (const p of it.parents) {
      if (!byId.has(p)) continue;
      if (!childrenOf.has(p)) childrenOf.set(p, []);
      childrenOf.get(p).push(it);
    }
  }
  for (const list of childrenOf.values()) list.sort((a, b) => a.title.localeCompare(b.title, intlLocale(lang)));
  meta = { site: json.meta?.site || {}, demo: json.meta?.demo === true, count: items.length };
}

// ---------- formatting ----------
function fmtDate(value) {
  if (!value) return null;
  const [y, m, d] = value.split('-').map(Number);
  const opts = { timeZone: 'UTC', year: 'numeric' };
  if (m) opts.month = 'short';
  if (d) opts.day = 'numeric';
  return new Intl.DateTimeFormat(intlLocale(lang), opts).format(new Date(Date.UTC(y, (m || 1) - 1, d || 1)));
}


// ---------- header ----------
function renderHeader() {
  const site = meta.site;
  const title = str(site.title, 80) || t('siteTitle');
  $('site-title').textContent = title;
  document.title = title;
  $('site-subtitle').textContent = str(site.subtitle, 160) || '';
  $('demo-banner').hidden = !meta.demo;

  const owner = str(site.owner, 80);
  const links = [['GitHub', site.github], ['LinkedIn', site.linkedin]].filter(([, u]) => typeof u === 'string' && /^https:\/\//.test(u));
  $('owner-row').hidden = !owner && !links.length;
  $('owner').textContent = owner || '';
  $('owner-links').replaceChildren(...links.map(([label, url]) =>
    h('a', { href: url, rel: 'noopener noreferrer nofollow', target: '_blank' }, label, icon(ICON_EXTERNAL, 14))));

  const issuers = new Set(items.map((i) => i.issuer));
  const skills = new Set(items.flatMap((i) => i.skills.map((s) => s.toLowerCase())));
  const years = items.map(yearOf).filter(Boolean).sort();
  const span = years.length ? (years[0] === years.at(-1) ? years[0] : `${years[0]}–${years.at(-1)}`) : '—';
  const stat = (v, l) => h('div', { class: 'stat' }, h('div', { class: 'stat-value', text: String(v) }), h('div', { class: 'stat-label', text: l }));
  $('stats').replaceChildren(stat(items.length, t('credentials')), stat(issuers.size, t('institutions')), stat(skills.size, t('skills')), stat(span, t('period')));
}

// ---------- filters ----------
function activeFilterCount() {
  return FACETS.reduce((n, f) => n + state[f].length, 0) + (state.q ? 1 : 0);
}

function renderFacets() {
  const root = $('filters');
  root.replaceChildren(...FACETS.map((facet) => {
    const counts = facetCounts(items, state, facet);
    const byValue = new Map(counts.map((c) => [c.value, c.count]));
    for (const v of state[facet]) if (!byValue.has(v)) counts.push({ value: v, count: 0 });
    if (!counts.length) return null;
    const isExp = expanded.has(facet);
    const shown = isExp ? counts : counts.filter((c, i) => i < COLLAPSED_AT || state[facet].includes(c.value));
    const list = h('div', { role: 'group', 'aria-label': t(FACET_KEY[facet]) }, shown.map(({ value, count }) => {
      const selected = state[facet].includes(value);
      const input = h('input', { type: 'checkbox', checked: selected, 'data-facet': facet, 'data-value': value });
      input.checked = selected;
      return h('label', { class: `option${selected ? ' is-selected' : ''}${count === 0 ? ' is-zero' : ''}` },
        input, h('span', { class: 'option-label', text: facetValueLabel(facet, value) }), h('span', { class: 'option-count', text: String(count) }));
    }));
    const more = counts.length > shown.length || (isExp && counts.length > COLLAPSED_AT)
      ? h('button', { class: 'more-btn', type: 'button', 'data-more': facet, 'aria-expanded': String(isExp), text: isExp ? t('seeLess') : t('seeMore', { n: counts.length - shown.length }) })
      : null;
    return h('section', { class: 'facet' }, h('h2', { text: t(FACET_KEY[facet]) }), list, more);
  }));
  const n = activeFilterCount();
  $('filters-active').textContent = n ? t('active', { n }) : '';
}

// ---------- cards ----------
function tintOf(text) {
  let n = 0;
  for (const ch of text) n = (n * 31 + ch.codePointAt(0)) % 997;
  return n % 6;
}

const kindPrefix = (item) => (item.kind === 'certificate' ? '' : `${kindLabel(item.kind)} · `);

function thumb(item) {
  return h('div', { class: 'thumb' }, item.thumbnail
    ? h('img', { src: item.thumbnail, alt: '', width: 480, height: 360, loading: 'lazy', decoding: 'async' })
    : h('div', { class: `thumb-fallback tint-${tintOf(item.issuer)}`, 'aria-hidden': 'true', text: (item.issuer[0] || '?').toUpperCase() }));
}

function card(item) {
  const date = fmtDate(item.issue_date);
  const nCourses = (childrenOf.get(item.id) || []).length;
  const chips = item.skills.slice(0, 3).map((s) => h('li', { class: 'chip', text: s }));
  if (item.skills.length > 3) chips.push(h('li', { class: 'chip', text: `+${item.skills.length - 3}` }));
  return h('li', {}, h('button', { class: 'card', type: 'button', 'data-open': item.id, 'aria-haspopup': 'dialog' },
    thumb(item),
    h('div', { class: 'card-body' },
      h('span', { class: 'kicker', text: `${kindPrefix(item)}${categoryLabel(lang, item.category)}` }),
      h('h3', { text: titleLabel(item.title) }),
      h('p', { class: 'meta', text: [issuerLabel(item.issuer), date, nCourses ? t(nCourses === 1 ? 'course1' : 'courseN', { n: nCourses }) : null].filter(Boolean).join(' · ') }),
      isExpired(item) ? h('span', { class: 'badge-expired', text: t('expired') }) : null,
      chips.length ? h('ul', { class: 'chips', 'aria-label': t('skills') }, chips) : null)));
}

const nestedItems = () => items.filter((i) => i.parents.length);

function renderResults() {
  const nestedCount = nestedItems().length;
  const visible = sortItems(filterItems(items, state), state.sort);
  const n = activeFilterCount();
  $('count').textContent = items.length ? `${t(visible.length === 1 ? 'cred1' : 'credN', { n: visible.length })}${n || !state.showNested && nestedCount ? t('ofTotal', { n: items.length }) : ''}` : '';
  $('nested-wrap').hidden = nestedCount === 0;
  $('nested').checked = state.showNested;
  $('nested-label').textContent = t('nested', { n: nestedCount });
  $('clear').hidden = n === 0;
  const root = $('results');
  if (!items.length) {
    root.replaceChildren(h('div', { class: 'empty' },
      h('h2', { text: t('emptyTitle') }),
      h('p', {}, t('emptyA'), h('code', { text: 'inbox/' }), t('emptyB'))));
    return;
  }
  if (!visible.length) {
    root.replaceChildren(h('div', { class: 'empty' },
      h('h2', { text: t('noResults') }), h('p', { text: t('noResultsBody') })));
    return;
  }
  root.replaceChildren(h('ul', { class: 'grid' }, visible.map(card)));
}

// ---------- detail dialog ----------
function fact(label, value, wide = false) {
  if (!value) return null;
  return h('div', { class: wide ? 'wide' : '' }, h('dt', { text: label }), h('dd', {}, value));
}

function links(label, list) {
  if (!list.length) return null;
  return h('section', { class: 'related' }, h('h3', { text: label }),
    h('ul', {}, list.map((c) => h('li', {}, h('button', { class: 'link-btn', type: 'button', 'data-goto': c.id, text: c.title })))));
}

function renderDetail() {
  const dlg = $('detail');
  const item = state.open && items.find((i) => i.id === state.open);
  if (!item) {
    if (dlg.open) dlg.close();
    return;
  }
  const exp = fmtDate(item.expiry_date);
  const close = h('button', { class: 'detail-close', type: 'button', 'aria-label': t('close'), onclick: () => dlg.close() }, icon(ICON_CLOSE, 20));
  const actions = [];
  if (item.verification_url) actions.push(h('a', { class: 'btn btn-primary', href: item.verification_url, target: '_blank', rel: 'noopener noreferrer nofollow' }, t('verify'), icon(ICON_EXTERNAL, 16)));
  if (item.original) actions.push(h('a', { class: 'btn btn-secondary', href: item.original, target: '_blank', rel: 'noopener noreferrer' }, t('viewDoc'), icon(ICON_FILE, 16)));
  dlg.replaceChildren(...[
    close,
    item.thumbnail ? h('div', { class: 'detail-media' }, h('img', { src: item.thumbnail, alt: t('preview', { t: item.title }), width: 480, height: 360 })) : null,
    h('div', { class: 'detail-body' },
      h('span', { class: 'kicker', text: `${kindPrefix(item)}${categoryLabel(lang, item.category)}` }),
      h('h2', { id: 'detail-title', text: titleLabel(item.title) }),
      item.summary ? h('p', { class: 'detail-summary', text: item.summary }) : null,
      h('dl', { class: 'facts' },
        fact(t('issuer'), issuerLabel(item.issuer)),
        fact(t('type'), kindLabel(item.kind)),
        fact(t('issued'), fmtDate(item.issue_date)),
        fact(t('expires'), exp ? (isExpired(item) ? `${exp} (${t('expiredParen')})` : exp) : null),
        fact(t('credId'), item.credential_id),
        fact(t('lang'), item.language && item.language.toUpperCase()),
        item.skills.length ? fact(t('skills'), h('ul', { class: 'chips chips-flat' }, item.skills.map((s) => h('li', { class: 'chip', text: s }))), true) : null,
        item.tools.length ? fact(t('tools'), h('ul', { class: 'chips chips-flat' }, item.tools.map((s) => h('li', { class: 'chip', text: s }))), true) : null),
      links(t('partOf'), item.parents.map((p) => byId.get(p)).filter(Boolean)),
      links(t('includes', { n: (childrenOf.get(item.id) || []).length }), childrenOf.get(item.id) || []),
      actions.length ? h('div', { class: 'detail-actions' }, actions) : null),
  ].filter(Boolean));
  if (dlg.open) close.focus();
  else dlg.showModal();
}

// ---------- state / events ----------
function commit({ push = false } = {}) {
  const hash = stateToHash(state);
  const url = location.pathname + location.search + hash;
  if (url !== location.pathname + location.search + location.hash) history[push ? 'pushState' : 'replaceState'](null, '', url);
}

function applyStatic() {
  document.documentElement.lang = lang; // permite también el traductor automático del navegador
  for (const el of document.querySelectorAll('[data-i18n]')) el.textContent = t(el.dataset.i18n);
  for (const el of document.querySelectorAll('[data-i18n-aria]')) el.setAttribute('aria-label', t(el.dataset.i18nAria));
  for (const el of document.querySelectorAll('[data-i18n-ph]')) el.setAttribute('placeholder', t(el.dataset.i18nPh));
  document.querySelector('meta[name="description"]')?.setAttribute('content', t('metaDesc'));
  document.title = str(meta.site?.title, 80) || t('siteTitle');
  $('lang').value = lang;
}

function setLang(next) {
  lang = next;
  try { localStorage.setItem(LANG_KEY, next); } catch { /* storage may be unavailable */ }
  const u = new URL(location.href);
  u.searchParams.set('lang', next);
  history.replaceState(null, '', u.pathname + u.search + u.hash);
  for (const list of childrenOf.values()) list.sort((a, b) => a.title.localeCompare(b.title, intlLocale(lang)));
  applyStatic();
  renderHeader();
  render();
}

function render() {
  $('q').value = state.q;
  $('sort').value = state.sort;
  renderFacets();
  renderResults();
  renderDetail();
}

function update(patch, opts) {
  state = { ...state, ...patch };
  commit(opts);
  render();
}

function syncFiltersOpen() {
  $('filters-wrap').open = window.matchMedia('(min-width: 900px)').matches || $('filters-wrap').open;
}

function bind() {
  let timer;
  $('q').addEventListener('input', (e) => {
    clearTimeout(timer);
    const q = e.target.value.slice(0, 100);
    timer = setTimeout(() => {
      state = { ...state, q: q.trim() };
      commit();
      renderFacets();
      renderResults();
    }, 120);
  });
  $('lang').addEventListener('change', (e) => { if (Object.hasOwn(LANGS, e.target.value)) setLang(e.target.value); });
  $('sort').addEventListener('change', (e) => update({ sort: e.target.value }));
  $('clear').addEventListener('click', () => update({ q: '', categories: [], kinds: [], issuers: [], years: [], skills: [] }));
  $('filters').addEventListener('change', (e) => {
    const { facet, value } = e.target.dataset;
    if (!FACETS.includes(facet)) return;
    const cur = new Set(state[facet]);
    e.target.checked ? cur.add(value) : cur.delete(value);
    update({ [facet]: [...cur] });
  });
  $('filters').addEventListener('click', (e) => {
    const facet = e.target.closest('[data-more]')?.dataset.more;
    if (!facet) return;
    expanded.has(facet) ? expanded.delete(facet) : expanded.add(facet);
    renderFacets();
  });
  $('results').addEventListener('click', (e) => {
    const btn = e.target.closest('[data-open]');
    if (!btn) return;
    lastOpenId = btn.dataset.open;
    update({ open: btn.dataset.open }, { push: true });
  });
  $('detail').addEventListener('close', () => {
    if (state.open) { state = { ...state, open: null }; commit(); }
    // the grid may have been re-rendered while the dialog was open, so look the card up again
    if (lastOpenId) document.querySelector(`[data-open="${lastOpenId}"]`)?.focus();
  });
  $('detail').addEventListener('click', (e) => {
    if (e.target === $('detail')) { $('detail').close(); return; }
    const id = e.target.closest('[data-goto]')?.dataset.goto;
    if (id && ID_RE.test(id)) update({ open: id }, { push: true });
  });
  $('nested').addEventListener('change', (e) => update({ showNested: e.target.checked }));
  window.addEventListener('popstate', () => { state = stateFromHash(location.hash); render(); });
  window.matchMedia('(min-width: 900px)').addEventListener('change', syncFiltersOpen);
}

async function init() {
  let saved = null;
  try { saved = localStorage.getItem(LANG_KEY); } catch { /* ignore */ }
  lang = detectLang({ query: location.search, saved, navigatorLangs: navigator.languages || [navigator.language] });
  $('lang').replaceChildren(...Object.entries(LANGS).map(([code, name]) => h('option', { value: code, text: name })));
  applyStatic();
  bind();
  syncFiltersOpen();
  try {
    await loadData();
  } catch {
    $('results').replaceChildren(h('div', { class: 'empty' }, h('h2', { text: t('loadFail') }), h('p', { text: t('retry') })));
    return;
  }
  state = stateFromHash(location.hash);
  applyStatic();
  renderHeader();
  render();
}

init();
