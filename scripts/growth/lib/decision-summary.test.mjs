import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

import { buildDecisions, renderDecisionSummary } from './decision-summary.mjs';
import { renderReport } from '../analyze.mjs';

const config = JSON.parse(readFileSync(new URL('../../../config/growth.json', import.meta.url), 'utf8'));
const TODAY = '2026-12-07';

function site(over = {}) {
  return {
    site: { site: 'growth', label: '成長站', domain: 'https://knowledge.soweread.com' },
    result: { striking: [], ctrGap: [], content: [] },
    signals: { declines: [], cannibals: [], experiments: [], hasPrevSnapshot: true },
    ...over,
  };
}

const ctrRow = (query, missedClicks) => ({
  query, page: `https://knowledge.soweread.com/articles/${query}`, impressions: 200, clicks: 2, ctr: 0.01, position: 3, expectedCtr: 0.11, missedClicks,
});
const strikingRow = (query, opportunity) => ({ query, page: `https://knowledge.soweread.com/entities/${query}`, impressions: 90, clicks: 1, position: 8.2, opportunity });
const decline = (query, prevClicks, clicks, prevImpressions = 300, impressions = 120) =>
  ({ query, prevPosition: 4, position: 9, prevClicks, clicks, prevImpressions, impressions });

// 改版日 10-01；基準與比較窗口等長、都不含改版日，canCompare 會過。
const comparableExperiment = {
  status: 'running', changedAt: '2026-10-01', reviewAfterDays: 28, page: '/articles/x', change: '改標題', queriesJson: [],
  baselineJson: { startDate: '2026-09-03', endDate: '2026-09-30' },
};
const COMPARABLE_SNAPSHOT = { startDate: '2026-10-02', endDate: '2026-10-29', rawRows: { byQuery: [], byPage: [] } };

test('buildDecisions：到期但還不能比較的實驗、沒少點擊的小幅下滑都不進摘要', () => {
  const bySite = [site({
    signals: {
      // 比較窗口從改版前開始（本週實際情況），報告會寫「暫不比較」。
      experiments: [{ ...comparableExperiment }],
      // 「紅羽」：點擊 0 → 0、曝光 20 → 11。
      declines: [decline('紅羽', 0, 0, 20, 11)],
    },
    snapshot: { startDate: '2026-09-20', endDate: '2026-10-17', rawRows: {} },
  })];
  assert.deepEqual(buildDecisions(bySite, config, {}, { today: TODAY }), []);
  // 點擊沒少，但曝光少了 50 以上，仍算明顯下滑。
  const big = [site({ signals: { experiments: [], declines: [decline('大跌', 0, 0, 200, 120)] } })];
  assert.deepEqual(buildDecisions(big, config, {}, { today: TODAY }).map((x) => x.kind), ['decline']);
});

test('buildDecisions：對應頁不在 sitemap 排在點擊落差之前，網址解碼成中文', () => {
  const bySite = [site({ result: { striking: [], ctrGap: [ctrRow('big', 20)], content: [] } })];
  const diagnoses = [{ code: 'page-missing', query: 'Q', pages: [{ url: 'https://soweread.com/%E5%9C%9F%E9%9B%9E/' }] }];
  const d = buildDecisions(bySite, config, { diagnoses }, { today: TODAY });
  assert.deepEqual(d.map((x) => x.kind), ['geo-page-missing', 'ctr-gap']);
  assert.match(d[0].basis, /soweread\.com\/土雞/);
});

test('buildDecisions：依優先順序取最多 3 件，同類只取最大的一件', () => {
  const bySite = [site({
    result: { striking: [strikingRow('s1', 50)], ctrGap: [ctrRow('small', 3), ctrRow('big', 20)], content: [] },
    signals: {
      declines: [decline('d-small', 10, 8), decline('d-big', 30, 5)],
      experiments: [comparableExperiment],
    },
    snapshot: COMPARABLE_SNAPSHOT,
  })];
  const diagnoses = [
    { code: 'not-indexed', query: 'Q1', pages: [{ url: 'https://knowledge.soweread.com/entities/iarc' }] },
    { code: 'no-page', query: 'Q2', pages: [] },
  ];
  const d = buildDecisions(bySite, config, { diagnoses }, { today: TODAY });
  assert.deepEqual(d.map((x) => x.kind), ['experiment', 'decline', 'geo-not-indexed']);
  assert.match(d[0].title, /1 個已到期/);
  assert.match(d[1].title, /d-big/);
  assert.match(d[1].basis, /共 2 個明顯下滑詞/);
  assert.match(d[2].basis, /knowledge\.soweread\.com\/entities\/iarc/);
});

test('buildDecisions：沒有實驗與下滑時，往下取點擊落差、改善候選與補頁面', () => {
  const bySite = [site({ result: { striking: [strikingRow('s-low', 10), strikingRow('s-high', 70)], ctrGap: [ctrRow('big', 20)], content: [] } })];
  const d = buildDecisions(bySite, config, { diagnoses: [{ code: 'no-page', query: 'Q2', pages: [] }] }, { today: TODAY });
  assert.deepEqual(d.map((x) => x.kind), ['ctr-gap', 'striking', 'geo-no-page']);
  assert.match(d[0].title, /articles\/big/);
  assert.match(d[0].basis, /非損失估計/);
  assert.match(d[1].title, /s-high/);
  assert.match(d[2].basis, /「Q2」/);
});

test('buildDecisions：未到期實驗與僅觀察站的 SEO 訊號不列', () => {
  const observed = site({
    site: { site: 'primary', label: '主站', domain: 'https://soweread.com' },
    result: { striking: [strikingRow('obs', 99)], ctrGap: [ctrRow('obs', 99)], content: [] },
  });
  const running = site({ signals: { declines: [], experiments: [{ status: 'running', changedAt: '2026-12-01', reviewAfterDays: 28, page: '/a', change: 'x' }] } });
  const d = buildDecisions([running, observed], { ...config, observationOnlySites: ['primary'] }, {}, { today: TODAY });
  assert.deepEqual(d, []);
});

test('renderDecisionSummary：沒有待辦時明說，有待辦時附依據與章節', () => {
  assert.match(renderDecisionSummary([]).join('\n'), /沒有規則觸發的待辦/);
  const md = renderDecisionSummary([{ kind: 'x', title: '做某事', basis: '因為某數字', section: '點擊落差' }]).join('\n');
  assert.match(md, /1\. \*\*做某事\*\*\n {3}依據：因為某數字（見〈點擊落差〉）/);
});

test('renderReport：決策摘要排在各站章節之前，並吃到 GEO 的原因判定', () => {
  const rawRows = { byQuery: [], byQueryPage: [], byPage: [] };
  const geoJob = {
    completedAt: new Date('2026-12-07T03:00:00Z'),
    resultsJson: {
      method: 'grounded', model: 'm', totalQueries: 1, answeredCount: 1, citedCount: 0, mentionedCount: 0, byCluster: {}, errors: [],
      perQuery: [{ id: 'cite-b1', cluster: '食品添加物', query: '食品添加物與加工助劑差在哪裡？', answered: true, cited: false, sourceDomains: ['heho.com.tw'] }],
    },
  };
  const report = renderReport(
    [{ site: { site: 'growth', label: '成長站', domain: 'https://knowledge.soweread.com' },
      snapshot: { startDate: '2026-11-01', endDate: '2026-11-28', rawRows },
      result: { striking: [], ctrGap: [], content: [] },
      signals: { declines: [], cannibals: [], experiments: [], hasPrevSnapshot: false } }],
    [], config, geoJob, [geoJob]
  );
  const summaryAt = report.indexOf('## 📌 本週決策摘要');
  assert.ok(summaryAt > 0 && summaryAt < report.indexOf('## 成長站'));
  assert.match(report, /評估為 1 個 GEO 題目補頁面/);
  assert.match(report, /\| 食品添加物與加工助劑差在哪裡？ \| 沒有對應頁 \| — \|/);
});

test('buildDecisions：點擊落差已列的搜尋詞，不再出現在既有頁面改善候選', () => {
  const bySite = [site({ result: { striking: [strikingRow('same', 90), strikingRow('other', 10)], ctrGap: [ctrRow('same', 20)], content: [] } })];
  const d = buildDecisions(bySite, config, {}, { today: TODAY });
  assert.deepEqual(d.map((x) => x.kind), ['ctr-gap', 'striking']);
  assert.match(d[1].title, /other/);
});
