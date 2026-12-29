import test from 'node:test';
import assert from 'node:assert/strict';
import { LANGS, detectLang, t, categoryLabel, uiKeys, dictFor } from '../../site/js/i18n.js';

test('every language defines exactly the Spanish keys', () => {
  const base = uiKeys().sort();
  for (const l of Object.keys(LANGS)) assert.deepEqual(Object.keys(dictFor(l)).sort(), base, l);
});

test('placeholders are preserved across languages', () => {
  for (const k of uiKeys()) {
    const ph = (l) => (dictFor(l)[k].match(/\{\w+\}/g) || []).sort().join();
    for (const l of Object.keys(LANGS)) assert.equal(ph(l), ph('es'), `${l}.${k}`);
  }
});

test('detectLang: query > saved > navigator > default', () => {
  assert.equal(detectLang({ query: '?lang=fr', saved: 'en', navigatorLangs: ['pt-BR'] }), 'fr');
  assert.equal(detectLang({ query: '?lang=xx', saved: 'en', navigatorLangs: ['pt-BR'] }), 'en');
  assert.equal(detectLang({ saved: 'zz', navigatorLangs: ['de-DE', 'pt-BR'] }), 'pt');
  assert.equal(detectLang({ navigatorLangs: ['ja'] }), 'es');
  assert.equal(detectLang({ query: '?lang=__proto__' }), 'es');
});

test('t interpolates and falls back safely', () => {
  assert.equal(t('en', 'seeMore', { n: 3 }), 'Show 3 more');
  assert.equal(t('xx', 'close'), 'Cerrar');
  assert.equal(t('en', 'nope'), 'nope');
});

test('categoryLabel translates known values and keeps unknown ones', () => {
  assert.equal(categoryLabel('en', 'Ciberseguridad'), 'Cybersecurity');
  assert.equal(categoryLabel('es', 'Ciberseguridad'), 'Ciberseguridad');
  assert.equal(categoryLabel('fr', 'Inventada'), 'Inventada');
});
