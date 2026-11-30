import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

import { normalizePageUrl, buildPageIndex, diagnoseQueries, AUTHORITY_HELD_SHARE } from './geo-citations.mjs';
import { loadCitationQueries, CITATION_INTENTS } from './load-config.mjs';
import { renderGeoSection } from './render-geo.mjs';

const config = JSON.parse(readFileSync(new URL('../../../config/growth.json', import.meta.url), 'utf8'));
const CATS = config.citationSourceCategories;
const K = 'https://knowledge.soweread.com';

const pq = (id, over = {}) => ({ id, cluster: 'c', query: `題目 ${id}`, answered: true, cited: false, mentioned: false, sourceDomains: ['heho.com.tw'], ...over });

test('normalizePageUrl：去 www、結尾斜線與查詢字串，主機小寫', () => {
  assert.equal(normalizePageUrl('https://WWW.Soweread.com/glyphosate-in-taiwan/?utm=x#a'), 'soweread.com/glyphosate-in-taiwan');
  assert.equal(normalizePageUrl(`${K}/`), 'knowledge.soweread.com/');
  assert.equal(normalizePageUrl(`${K}/entities/%E5%98%89`), 'knowledge.soweread.com/entities/嘉');
});

test('buildPageIndex：合併收錄抽驗與頁面曝光，查詢失敗的列不算', () => {
  const idx = buildPageIndex([
    {
      coverage: { results: [
        { url: `${K}/a`, verdict: 'PASS', coverageState: 'Submitted and indexed' },
        { url: `${K}/b`, verdict: 'NEUTRAL', coverageState: 'Discovered - currently not indexed' },
        { url: `${K}/c`, error: 'HTTP 500' },
      ] },
      rawRows: { byPage: [{ page: `${K}/a/`, impressions: 12 }] },
    },
    { coverage: { error: 'x' }, rawRows: { byPage: [{ page: 'https://soweread.com/p/', impressions: 3 }] } },
  ]);
  assert.deepEqual(idx.get('knowledge.soweread.com/a'), { inSitemap: true, indexed: true, coverageState: 'Submitted and indexed', impressions: 12 });
  assert.equal(idx.get('knowledge.soweread.com/b').indexed, false);
  // 查詢失敗的頁面仍在 sitemap 裡，只是收錄狀態不明。
  assert.deepEqual(idx.get('knowledge.soweread.com/c'), { inSitemap: true });
  assert.deepEqual(idx.get('soweread.com/p'), { impressions: 3 });
  // 只有全數抽驗、沒出錯的站才算「查得出頁面不在 sitemap」。
  assert.deepEqual([...idx.coveredHosts], ['knowledge.soweread.com']);
  assert.equal(buildPageIndex([{ coverage: { truncated: true, results: [{ url: `${K}/a`, verdict: 'PASS' }] } }]).coveredHosts.size, 0);
});

test('diagnoseQueries：依序判定四類原因，已引用與未作答的題目不列', () => {
  const queries = [
    { id: 'no', targetPages: [] },
    { id: 'ni', targetPages: [`${K}/b`] },
    { id: 'auth', targetPages: [`${K}/a`] },
    { id: 'sel', targetPages: [`${K}/a`] },
    { id: 'unk', targetPages: ['https://soweread.com/unknown/'] },
    { id: 'cited', targetPages: [] },
    { id: 'err', targetPages: [] },
    { id: 'gone', targetPages: [`${K}/gone`] },
    { id: 'part', targetPages: [`${K}/a`, `${K}/gone`] },
  ];
  const pageIndex = buildPageIndex([{
    coverage: { results: [
      { url: `${K}/a`, verdict: 'PASS' },
      { url: `${K}/b`, verdict: 'NEUTRAL', coverageState: 'Crawled - currently not indexed' },
    ] },
    rawRows: { byPage: [{ page: `${K}/a`, impressions: 40 }] },
  }]);
  const perQuery = [
    pq('no', { sourceDomains: ['fda.gov.tw', 'who.int'] }),
    // 未收錄優先於官方佔據：頁面不在索引裡，談不上被選用。
    pq('ni', { sourceDomains: ['fda.gov.tw'] }),
    pq('auth', { sourceDomains: ['fda.gov.tw', 'en.wikipedia.org', 'heho.com.tw'] }),
    pq('sel'),
    pq('unk'),
    pq('cited', { cited: true }),
    pq('err', { answered: false, sourceDomains: [] }),
    pq('gone'),
    pq('part', { sourceDomains: ['heho.com.tw', 'knowledge.soweread.com', 'dcard.tw', 'udn.com'] }),
  ];
  const d = Object.fromEntries(diagnoseQueries(perQuery, queries, { pageIndex, categories: CATS }).map((x) => [x.id, x]));
  assert.deepEqual(Object.keys(d).sort(), ['auth', 'gone', 'ni', 'no', 'part', 'sel', 'unk']);
  // 該站 sitemap 全數抽驗過、卻沒有這個網址：多半是沒發布或填錯。
  assert.equal(d.gone.code, 'page-missing');
  assert.equal(d.gone.label, '對應頁不在 sitemap');
  assert.equal(d.part.code, 'not-selected');
  assert.match(d.part.detail, /1 頁不在 sitemap/);
  // 改引用只列他站前兩個，不含自家。
  assert.match(d.part.detail, /Gemini 改引用：heho\.com\.tw、dcard\.tw；/);
  assert.equal(d.no.code, 'no-page');
  assert.match(d.no.detail, /官方來源為主/);
  assert.equal(d.ni.code, 'not-indexed');
  assert.match(d.ni.detail, /Crawled - currently not indexed/);
  assert.equal(d.auth.code, 'authority-held');
  assert.ok(d.auth.authorityShare >= AUTHORITY_HELD_SHARE);
  assert.match(d.auth.detail, /67%/);
  assert.equal(d.sel.code, 'not-selected');
  assert.match(d.sel.detail, /對應頁總曝光 40（全部搜尋詞，非本題）/);
  // 收錄狀態查不到時不判未收錄。
  assert.equal(d.unk.code, 'not-selected');
  assert.match(d.unk.detail, /收錄狀態未知（本期抽驗沒查到）/);
});

test('diagnoseQueries：題庫沒有 targetPages 欄位視為沒有對應頁', () => {
  const [x] = diagnoseQueries([pq('q1')], [{ id: 'q1' }], { categories: CATS });
  assert.equal(x.code, 'no-page');
  assert.equal(x.detail, '');
});

test('config：citationQueries 的 intent 與 targetPages 都合法', () => {
  const queries = loadCitationQueries(config);
  for (const q of queries) {
    assert.ok(CITATION_INTENTS.includes(q.intent), `${q.id} intent`);
    assert.ok(Array.isArray(q.targetPages), `${q.id} targetPages`);
    assert.ok(q.source, `${q.id} source`);
    for (const u of q.targetPages) assert.match(u, /^https:\/\/(knowledge\.)?soweread\.com\//, `${q.id} ${u}`);
  }
});

test('loadCitationQueries：intent 拼錯或 targetPages 不是網址時直接報錯', () => {
  const base = { id: 'x', cluster: 'c', query: 'q' };
  assert.throws(() => loadCitationQueries({ citationQueries: [{ ...base, intent: '定意' }] }), /intent/);
  assert.throws(() => loadCitationQueries({ citationQueries: [{ ...base, targetPages: '/a' }] }), /陣列/);
  assert.throws(() => loadCitationQueries({ citationQueries: [{ ...base, targetPages: ['/articles/a'] }] }), /完整網址/);
  assert.equal(loadCitationQueries({ citationQueries: [base] }).length, 1);
});

test('renderGeoSection：列出提問意圖與沒被引用的原因', () => {
  const job = {
    completedAt: new Date('2026-12-07T03:00:00Z'),
    resultsJson: {
      method: 'grounded', analysisVersion: 2, model: 'm', totalQueries: 3, answeredCount: 3, citedCount: 1, mentionedCount: 0,
      byCluster: {}, errors: [],
      perQuery: [
        pq('q1', { cited: true, ownSources: [{ uri: '', title: 'soweread.com' }] }),
        pq('q2'),
        pq('q3', { sourceDomains: ['fda.gov.tw'] }),
      ],
    },
  };
  const queries = [
    { id: 'q1', intent: '定義', targetPages: [`${K}/a`] },
    { id: 'q2', intent: '定義', targetPages: [`${K}/a`] },
    { id: 'q3', intent: '比較', targetPages: [] },
  ];
  const md = renderGeoSection(job, { queries, categories: CATS, pageIndex: buildPageIndex([]) }).join('\n');
  assert.match(md, /\| 定義 \| 1\/2（50\.0%） \|/);
  assert.match(md, /\| 比較 \| 0\/1（0\.0%） \|/);
  assert.match(md, /沒被引用的原因/);
  assert.match(md, /\| 有頁但沒被選用 \| 1 \|/);
  assert.match(md, /\| 沒有對應頁 \| 1 \|/);
  assert.match(md, /\| 題目 q2 \| 有頁但沒被選用 \| knowledge\.soweread\.com\/a \|/);
});

test('renderGeoSection：沒傳題庫時不列意圖表，也不把題目誤判成缺頁以外的原因', () => {
  const job = {
    completedAt: new Date('2026-12-07T03:00:00Z'),
    resultsJson: { method: 'grounded', model: 'm', totalQueries: 1, answeredCount: 1, citedCount: 0, mentionedCount: 0, byCluster: {}, perQuery: [pq('q1')] },
  };
  const md = renderGeoSection(job, {}).join('\n');
  assert.doesNotMatch(md, /提問意圖/);
  assert.match(md, /\| 沒有對應頁 \| 1 \|/);
});
