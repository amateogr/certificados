// Pure filtering / sorting / URL-state logic. No DOM access, fully unit-tested.

export const SORTS = ['date-desc', 'date-asc', 'title-asc'];
export const FACETS = ['categories', 'kinds', 'issuers', 'years', 'skills'];
export const KINDS = ['certificate', 'course', 'specialization', 'professional-certificate', 'badge', 'recognition'];
const HASH_KEYS = { categories: 'cat', kinds: 'k', issuers: 'iss', years: 'y', skills: 'sk' };
const MAX_LEN = 100;
const MAX_LIST = 30;

export const foldText = (s) =>
  String(s ?? '').normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();

export const yearOf = (item) => (item.issue_date ? item.issue_date.slice(0, 4) : null);

export function isExpired(item, now = new Date()) {
  const exp = item.expiry_date;
  if (!exp) return false;
  return exp < now.toISOString().slice(0, 10).slice(0, exp.length);
}

export const emptyState = () => ({
  q: '', categories: [], kinds: [], issuers: [], years: [], skills: [], showNested: false,
  sort: 'date-desc', open: null,
});

const haystack = (i) =>
  foldText([i.title, i.issuer, i.category, i.credential_id, i.summary, ...(i.skills || []), ...(i.tools || [])].join(' \u0000 '));

function valuesOf(item, facet) {
  switch (facet) {
    case 'categories': return [item.category];
    case 'kinds': return [item.kind || 'certificate'];
    case 'issuers': return [item.issuer];
    case 'years': return [yearOf(item)];
    case 'skills': return item.skills || [];
    default: return [];
  }
}

export function filterItems(items, state) {
  const tokens = foldText(state.q).split(/\s+/).filter(Boolean);
  const browsing = !tokens.length && FACETS.every((f) => !state[f].length);
  return items.filter((item) => {
    if (browsing && !state.showNested && item.parents && item.parents.length) return false;
    if (tokens.length) {
      const h = haystack(item);
      if (!tokens.every((t) => h.includes(t))) return false;
    }
    return FACETS.every((f) => {
      const wanted = state[f];
      if (!wanted.length) return true;
      const have = valuesOf(item, f);
      return wanted.some((w) => have.includes(w));
    });
  });
}

export function facetCounts(items, state, facet) {
  const visible = filterItems(items, { ...state, [facet]: [] });
  const counts = new Map();
  for (const item of visible) {
    for (const v of new Set(valuesOf(item, facet))) {
      if (v) counts.set(v, (counts.get(v) || 0) + 1);
    }
  }
  const out = [...counts].map(([value, count]) => ({ value, count }));
  if (facet === 'years') return out.sort((a, b) => b.value.localeCompare(a.value));
  return out.sort((a, b) => b.count - a.count || a.value.localeCompare(b.value, 'es'));
}

export function sortItems(items, sort) {
  const byTitle = (a, b) => foldText(a.title).localeCompare(foldText(b.title), 'es');
  const dated = (dir) => (a, b) => {
    if (!a.issue_date && !b.issue_date) return byTitle(a, b);
    if (!a.issue_date) return 1;
    if (!b.issue_date) return -1;
    return dir * a.issue_date.localeCompare(b.issue_date) || byTitle(a, b);
  };
  const cmp = sort === 'date-asc' ? dated(1) : sort === 'title-asc' ? byTitle : dated(-1);
  return [...items].sort(cmp);
}

export function stateToHash(state) {
  const p = new URLSearchParams();
  if (state.q) p.set('q', state.q);
  for (const f of FACETS) for (const v of state[f]) p.append(HASH_KEYS[f], v);
  if (state.showNested) p.set('n', '1');
  if (state.sort !== 'date-desc') p.set('sort', state.sort);
  if (state.open) p.set('c', state.open);
  const s = p.toString();
  return s ? `#${s}` : '';
}

export function stateFromHash(hash) {
  const p = new URLSearchParams(String(hash || '').replace(/^#/, ''));
  const s = emptyState();
  s.q = (p.get('q') || '').slice(0, MAX_LEN).trim();
  for (const f of FACETS) {
    s[f] = p.getAll(HASH_KEYS[f]).slice(0, MAX_LIST).map((v) => v.slice(0, MAX_LEN));
  }
  s.years = s.years.filter((y) => /^\d{4}$/.test(y));
  s.kinds = s.kinds.filter((k) => KINDS.includes(k));
  s.showNested = p.get('n') === '1';
  const sort = p.get('sort');
  s.sort = SORTS.includes(sort) ? sort : 'date-desc';
  const c = p.get('c');
  s.open = c && /^[0-9a-f]{12}$/.test(c) ? c : null;
  return s;
}
