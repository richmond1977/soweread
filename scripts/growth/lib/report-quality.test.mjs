// 2026-11-30 週報驗收修正的回歸測試：轉址誤判互搶、網址可讀性、子搜尋比對、
// 被引用頁面、來源分類、點擊落差門檻。
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

import { resolveRedirects, splitRedirectCannibals } from './redirects.mjs';
import { readablePath, readableUrl } from './report-metrics.mjs';
import { fanoutCoverage, categorizeDomain, attachResolvedUris, classifyAnswer } from './geo-citations.mjs';
import { renderGeoSection } from './render-geo.mjs';
import { renderReport } from '../analyze.mjs';

const config = JSON.parse(readFileSync(new URL('../../../config/growth.json', import.meta.url), 'utf8'));
const OLD = 'https://soweread.com/%E5%8F%B0%E7%81%A3%E5%9C%9F%E9%9B%9E/';
const NEW = 'https://soweread.com/taiwan-native-chicken-guide/';

function fakeFetch(map, calls = []) {
  return async (url, init) => {
    calls.push(`${init.method} ${url}`);
    if (map[url] instanceof Error) throw map[url];
    const loc = map[url];
    return { status: loc ? 301 : 200, headers: { get: (h) => (h === 'location' ? loc ?? null : null) } };
  };
}

test('resolveRedirects：只追一跳、相對位址轉成絕對網址，連不上時回 null', async () => {
  const calls = [];
  const r = await resolveRedirects([OLD, NEW, OLD, 'https://x.test/rel', 'https://down.test/'], {
    fetchFn: fakeFetch({ [OLD]: NEW, 'https://x.test/rel': '/target', 'https://down.test/': new Error('ECONNRESET') }, calls),
  });
  assert.equal(r.get(OLD), NEW);
  assert.equal(r.get(NEW), null);
  assert.equal(r.get('https://x.test/rel'), 'https://x.test/target');
  assert.equal(r.get('https://down.test/'), null);
  assert.equal(calls.filter((c) => c.endsWith(OLD)).length, 1, '重複網址只查一次');
});

test('splitRedirectCannibals：新舊網址轉址到同一頁不算互搶，真的兩頁才留下', () => {
  const cannibals = [
    { query: '紅羽土雞', pages: [{ page: OLD }, { page: NEW }] },
    { query: '東北大蔥', pages: [{ page: 'https://soweread.com/a/' }, { page: 'https://soweread.com/b/' }] },
  ];
  const { cannibals: kept, migrations } = splitRedirectCannibals(cannibals, new Map([[OLD, NEW]]));
  assert.deepEqual(kept.map((c) => c.query), ['東北大蔥']);
  assert.deepEqual(migrations, [{ query: '紅羽土雞', to: NEW }]);
});

test('readablePath／readableUrl：中文 slug 解碼，過長截斷，壞編碼原樣保留', () => {
  assert.equal(readablePath(OLD), '/台灣土雞/');
  assert.equal(readableUrl(OLD), 'soweread.com/台灣土雞');
  assert.equal(readableUrl('https://www.soweread.com/'), 'soweread.com');
  assert.equal(readablePath('https://a.test/%E5%8F'), '/%E5%8F');
  assert.ok(readablePath(`https://a.test/${'長'.repeat(60)}`).endsWith('…'));
});

test('fanoutCoverage：子搜尋包住一個短的 GSC 詞不算有承接', () => {
  const [item] = fanoutCoverage(
    [{ answered: true, cited: false, fanoutQueries: ['食品標示 無添加 法規', 'TAP標章 吉園圃標章 區別', '無添加', '吉園圃標章'] }],
    ['食品標示', 'tap標章吉園圃標章', '無添加的定義是什麼', '吉園圃']
  );
  assert.deepEqual(
    item.fanout.map((f) => [f.query, f.hasImpressions]),
    [
      ['食品標示 無添加 法規', false], // 「食品標示」只佔子搜尋的一小段
      ['TAP標章 吉園圃標章 區別', true], // GSC 詞佔子搜尋大半
      ['無添加', false], // 太短（< 4 字），不做包含比對
      ['吉園圃標章', true], // 整個子搜尋包含在 GSC 詞「tap標章吉園圃標章」裡（「吉園圃」則太短，不會單獨命中）
    ]
  );
});

test('categorizeDomain：港澳星澳等政府網域與上下游新聞有歸類', () => {
  const cats = config.citationSourceCategories;
  assert.equal(categorizeDomain('cfs.gov.hk', cats), '政府與官方');
  assert.equal(categorizeDomain('www.sfa.gov.sg', cats), '政府與官方');
  assert.equal(categorizeDomain('agriharvest.tw', cats), '新聞媒體');
});

test('被引用的自家來源追到實際頁面後，GEO 章節列出網址而不只是網域', () => {
  const redirect = 'https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc';
  const [result] = attachResolvedUris(
    [{ key: 'q', text: 't', sources: [{ uri: redirect, title: 'soweread.com' }, { uri: 'https://fda.gov.tw/x', title: 'fda.gov.tw' }] }],
    new Map([[redirect, 'https://soweread.com/%E8%BE%B2%E8%97%A5/']])
  );
  const c = classifyAnswer(result, { brandTerms: [] });
  assert.equal(c.cited, true);
  assert.equal(c.ownSources[0].resolvedUri, 'https://soweread.com/%E8%BE%B2%E8%97%A5/');
  const md = renderGeoSection({
    completedAt: new Date('2026-12-07T00:00:00Z'),
    resultsJson: { method: 'grounded', model: 'm', totalQueries: 1, answeredCount: 1, citedCount: 1, mentionedCount: 0, byCluster: {},
      perQuery: [{ id: 'q', query: 'MRL 是什麼？', answered: true, cited: true, ownSources: c.ownSources, sourceDomains: c.sourceDomains }] },
  }).join('\n');
  assert.match(md, /- MRL 是什麼？（soweread\.com\/農藥）/);
});

test('renderReport：轉址造成的互搶另外說明、小額點擊落差只計數、意圖表有標題', () => {
  const site = { site: 'primary', label: '主站', domain: 'https://soweread.com' };
  const row = { query: '蔥產季', impressions: 12, clicks: 0, ctr: 0, position: 4.3, expectedCtr: 0.07, missedClicks: 1, landingPages: [] };
  const geoJob = {
    completedAt: new Date('2026-12-07T00:00:00Z'),
    resultsJson: { method: 'grounded', model: 'm', totalQueries: 1, answeredCount: 1, citedCount: 0, mentionedCount: 0, byCluster: {},
      perQuery: [{ id: 'cite-a1', cluster: 'c', query: 'q', answered: true, cited: false, sourceDomains: ['heho.com.tw'] }] },
  };
  const report = renderReport(
    [{ site, snapshot: { startDate: '2026-11-01', endDate: '2026-11-28', rawRows: { byQuery: [], byPage: [] } },
      result: { striking: [], ctrGap: [], ctrGapSmall: [row], content: [] },
      signals: { declines: [], cannibals: [], migrations: [{ query: '紅羽土雞', to: NEW }], experiments: [], hasPrevSnapshot: true } }],
    [], config, geoJob, [geoJob]
  );
  assert.match(report, /另有 1 個詞（紅羽土雞）的多個頁面，其實是舊網址轉址到新網址（\/taiwan-native-chicken-guide\/）/);
  assert.match(report, /沒有基準差額達 3 的詞/);
  assert.match(report, /另有 1 個詞（蔥產季）CTR 也低於基準，但基準差額不到 3/);
  assert.match(report, /\*\*依提問意圖\*\*/);
});
