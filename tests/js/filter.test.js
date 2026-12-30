import test from 'node:test';
import assert from 'node:assert/strict';
import {
  foldText, yearOf, isExpired, emptyState, filterItems, facetCounts, sortItems, stateToHash, stateFromHash,
} from '../../site/js/filter.js';

const item = (o) => ({
  id: 'aaaaaaaaaaaa', title: 'T', issuer: 'I', category: 'Otro', skills: [], issue_date: '2025-01-01',
  expiry_date: null, credential_id: null, summary: null, ...o,
});
const A = item({ id: 'a'.repeat(12), title: 'Análisis de Datos', issuer: 'UNAM', category: 'Matemáticas y estadística', skills: ['Python', 'Estadística'], issue_date: '2025-03-02' });
const B = item({ id: 'b'.repeat(12), title: 'Machine Learning', issuer: 'Coursera', category: 'Ciencia de datos e IA', skills: ['Python', 'Regresión'], issue_date: '2024-06' });
const C = item({ id: 'c'.repeat(12), title: 'Redes', issuer: 'Cisco', category: 'Ciberseguridad', skills: ['TCP/IP'], issue_date: null });
const ALL = [A, B, C];
const st = (o) => ({ ...emptyState(), ...o });

test('foldText removes accents and case', () => {
  assert.equal(foldText('Análisis DE Ñandú'), 'analisis de nandu');
  assert.equal(foldText(null), '');
});

test('yearOf handles full and partial dates', () => {
  assert.equal(yearOf({ issue_date: '2025-03-02' }), '2025');
  assert.equal(yearOf({ issue_date: '2024' }), '2024');
  assert.equal(yearOf({ issue_date: null }), null);
});

test('isExpired respects date precision', () => {
  const now = new Date('2026-12-14T12:00:00Z');
  assert.equal(isExpired({ expiry_date: '2025-01-01' }, now), true);
  assert.equal(isExpired({ expiry_date: '2026-11' }, now), true);
  assert.equal(isExpired({ expiry_date: '2026-12' }, now), false);
  assert.equal(isExpired({ expiry_date: '2026' }, now), false);
  assert.equal(isExpired({ expiry_date: '2025' }, now), true);
  assert.equal(isExpired({ expiry_date: '2026-12-13' }, now), true);
  assert.equal(isExpired({ expiry_date: null }, now), false);
});

test('query is accent-insensitive and requires every token', () => {
  assert.deepEqual(filterItems(ALL, st({ q: 'analisis' })), [A]);
  assert.deepEqual(filterItems(ALL, st({ q: 'python regresion' })), [B]);
  assert.deepEqual(filterItems(ALL, st({ q: 'python' })), [A, B]);
  assert.deepEqual(filterItems(ALL, st({ q: 'nope' })), []);
  assert.deepEqual(filterItems(ALL, st({ q: '   ' })), ALL);
});

test('facets are OR within a group and AND across groups', () => {
  assert.deepEqual(filterItems(ALL, st({ issuers: ['UNAM', 'Cisco'] })), [A, C]);
  assert.deepEqual(filterItems(ALL, st({ issuers: ['UNAM', 'Cisco'], skills: ['Python'] })), [A]);
  assert.deepEqual(filterItems(ALL, st({ years: ['2024'] })), [B]);
  assert.deepEqual(filterItems(ALL, st({ categories: ['Ciberseguridad'] })), [C]);
});

test('facetCounts ignore the facet being counted but honour the others', () => {
  const s = st({ skills: ['Python'], issuers: ['UNAM'] });
  const issuers = facetCounts(ALL, s, 'issuers');
  assert.deepEqual(issuers.map((f) => [f.value, f.count]), [['Coursera', 1], ['UNAM', 1]]);
  const skills = facetCounts(ALL, s, 'skills');
  assert.deepEqual(skills.map((f) => [f.value, f.count]), [['Estadística', 1], ['Python', 1]]);
});

test('facetCounts sorts by count then name and years desc', () => {
  const sk = facetCounts(ALL, emptyState(), 'skills');
  assert.equal(sk[0].value, 'Python');
  assert.equal(sk[0].count, 2);
  const years = facetCounts(ALL, emptyState(), 'years').map((f) => f.value);
  assert.deepEqual(years, ['2025', '2024']);
});

test('sortItems keeps undated last and does not mutate input', () => {
  const copy = [...ALL];
  assert.deepEqual(sortItems(ALL, 'date-desc').map((i) => i.id[0]), ['a', 'b', 'c']);
  assert.deepEqual(sortItems(ALL, 'date-asc').map((i) => i.id[0]), ['b', 'a', 'c']);
  assert.deepEqual(sortItems(ALL, 'title-asc').map((i) => i.id[0]), ['a', 'b', 'c']);
  assert.deepEqual(ALL, copy);
});

test('hash round-trips state', () => {
  const s = st({ q: 'ml básico', categories: ['Otro', 'Ciberseguridad'], issuers: ['A&B'], years: ['2025'], skills: ['C++'], sort: 'title-asc', open: 'a'.repeat(12) });
  assert.deepEqual(stateFromHash(stateToHash(s)), s);
});

test('empty state yields empty hash', () => {
  assert.equal(stateToHash(emptyState()), '');
});

test('stateFromHash sanitises hostile input', () => {
  const s = stateFromHash('#sort=__proto__&y=20x5&y=2024&c=../../etc&q=' + 'x'.repeat(500) + '&cat=' + 'y'.repeat(500));
  assert.equal(s.sort, 'date-desc');
  assert.deepEqual(s.years, ['2024']);
  assert.equal(s.open, null);
  assert.equal(s.q.length, 100);
  assert.equal(s.categories[0].length, 100);
});

const P = item({ id: 'd'.repeat(12), title: 'Especialización X', kind: 'specialization', issue_date: '2025-05-01' });
const K1 = item({ id: 'e'.repeat(12), title: 'Curso hijo', kind: 'course', parents: ['d'.repeat(12)], skills: ['Rust'] });
const NEST = [A, P, K1];

test('nested courses are hidden while browsing, unless showNested', () => {
  assert.deepEqual(filterItems(NEST, st({})), [A, P]);
  assert.deepEqual(filterItems(NEST, st({ showNested: true })), NEST);
});

test('a search or facet selection also reaches nested courses', () => {
  assert.deepEqual(filterItems(NEST, st({ q: 'hijo' })), [K1]);
  assert.deepEqual(filterItems(NEST, st({ skills: ['Rust'] })), [K1]);
});

test('kinds facet filters and defaults legacy items to certificate', () => {
  assert.deepEqual(filterItems([A, P], st({ kinds: ['specialization'] })), [P]);
  assert.deepEqual(filterItems([A, P], st({ kinds: ['certificate'] })), [A]);
  assert.deepEqual(facetCounts([A, P], st({}), 'kinds').map((x) => x.value).sort(), ['certificate', 'specialization']);
});

test('kinds and showNested round-trip through the hash and are validated', () => {
  const h = stateToHash(st({ kinds: ['course'], showNested: true }));
  assert.match(h, /k=course/);
  assert.match(h, /n=1/);
  const s = stateFromHash(h);
  assert.deepEqual(s.kinds, ['course']);
  assert.equal(s.showNested, true);
  const bad = stateFromHash('#k=%3Cscript%3E&k=badge&n=yes');
  assert.deepEqual(bad.kinds, ['badge']);
  assert.equal(bad.showNested, false);
  assert.equal(stateToHash(emptyState()), '');
});

test('search also matches tools', () => {
  const T = item({ id: 'd'.repeat(12), title: 'Fintech', skills: ['Finance'], tools: ['Blockchain'] });
  assert.deepEqual(filterItems([A, T], st({ q: 'blockchain' })).map((i) => i.id), [T.id]);
  assert.deepEqual(filterItems([A, T], st({ q: 'finance' })).map((i) => i.id), [T.id]);
});
