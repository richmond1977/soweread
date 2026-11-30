import test from 'node:test';
import assert from 'node:assert/strict';

import { readFileSync } from 'node:fs';
import {
  classifyAnswer,
  summarizeCitations,
  sourceDomain,
  topCompetitorDomains,
  buildEvidence,
  replaySummary,
  compareCitations,
  categorizeDomain,
  sourceCategoryShare,
  fanoutCoverage,
  ANALYSIS_VERSION,
} from './geo-citations.mjs';

const BRAND = ['潤讀', 'so we read', 'soweread'];
const REDIRECT = 'https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc';

test('classifyAnswer：轉址連結靠 title 認出自家子網域 → cited', () => {
  const c = classifyAnswer(
    { text: 'MRL 是農藥殘留容許量。', sources: [{ uri: REDIRECT, title: 'knowledge.soweread.com' }, { uri: REDIRECT, title: 'fda.gov.tw' }] },
    { brandTerms: BRAND }
  );
  assert.equal(c.cited, true);
  assert.equal(c.mentioned, false);
  assert.deepEqual(c.sourceDomains, ['knowledge.soweread.com', 'fda.gov.tw']);
});

test('classifyAnswer：文字點名品牌但來源沒有 → mentioned 不 cited', () => {
  const c = classifyAnswer({ text: '根據潤讀的整理…', sources: [{ uri: 'https://www.fda.gov.tw/x', title: '食藥署' }] }, { brandTerms: BRAND });
  assert.equal(c.cited, false);
  assert.equal(c.mentioned, true);
  assert.deepEqual(c.sourceDomains, ['fda.gov.tw']);
});

test('classifyAnswer：不把 notsoweread.com 這類網域誤判成自家', () => {
  const c = classifyAnswer({ text: 'x', sources: [{ uri: REDIRECT, title: 'notsoweread.com' }] }, { brandTerms: [] });
  assert.equal(c.cited, false);
});

test('classifyAnswer：錯誤回應不算作答', () => {
  const c = classifyAnswer({ error: 'HTTP 429' }, { brandTerms: BRAND });
  assert.deepEqual(c, { answered: false, cited: false, mentioned: false, ownSources: [], sourceDomains: [], fanoutQueries: [] });
});

test('sourceDomain：真實主機去掉 www，轉址連結退回 title', () => {
  assert.equal(sourceDomain({ uri: 'https://www.mohw.gov.tw/a', title: '衛福部' }), 'mohw.gov.tw');
  assert.equal(sourceDomain({ uri: REDIRECT, title: 'www.Example.com' }), 'example.com');
});

test('summarizeCitations：分群彙總、錯誤另列、缺回應記為未作答', () => {
  const queries = [
    { id: 'a', cluster: 'X', query: 'qa' },
    { id: 'b', cluster: 'X', query: 'qb' },
    { id: 'c', cluster: 'Y', query: 'qc' },
  ];
  const results = [
    { key: 'a', text: 't', sources: [{ uri: REDIRECT, title: 'soweread.com' }] },
    { key: 'b', error: 'HTTP 500' },
  ];
  const s = summarizeCitations(queries, results, { model: 'm', brandTerms: BRAND });
  assert.equal(s.totalQueries, 3);
  assert.equal(s.answeredCount, 1);
  assert.equal(s.citedCount, 1);
  assert.deepEqual(s.byCluster.X, { total: 2, answered: 1, cited: 1, mentioned: 0 });
  assert.deepEqual(s.byCluster.Y, { total: 1, answered: 0, cited: 0, mentioned: 0 });
  assert.deepEqual(s.errors.map((e) => e.id), ['b', 'c']);
});

test('topCompetitorDomains：排除自家，依出現題數排序', () => {
  const top = topCompetitorDomains([
    { sourceDomains: ['fda.gov.tw', 'soweread.com'] },
    { sourceDomains: ['fda.gov.tw', 'wikipedia.org'] },
  ]);
  assert.deepEqual(top, [['fda.gov.tw', 2], ['wikipedia.org', 1]]);
});

test('renderGeoSection：grounded 格式列出引用率、引用題目與其他網域', async () => {
  const { renderGeoSection } = await import('./render-geo.mjs');
  const queries = [{ id: 'a', cluster: 'X', query: 'MRL 是什麼？' }, { id: 'b', cluster: 'X', query: 'qb' }];
  const resultsJson = summarizeCitations(
    queries,
    [
      { key: 'a', text: 't', sources: [{ uri: REDIRECT, title: 'knowledge.soweread.com' }, { uri: REDIRECT, title: 'fda.gov.tw' }] },
      { key: 'b', text: 't', sources: [{ uri: REDIRECT, title: 'fda.gov.tw' }] },
    ],
    { model: 'gemini-x', brandTerms: BRAND }
  );
  const md = renderGeoSection({ resultsJson, completedAt: new Date('2026-11-23T00:00:00Z'), batchJobId: 'sync-1' }).join('\n');
  assert.match(md, /AI 引用能見度/);
  assert.match(md, /\*\*引用率\*\*：1\/2 題（50\.0%）/);
  assert.match(md, /- MRL 是什麼？（knowledge\.soweread\.com）/);
  assert.match(md, /fda\.gov\.tw（2）/);
});

const CATEGORIES = [
  { label: '政府與官方', domains: ['gov.tw', 'who.int'] },
  { label: '百科', domains: ['wikipedia.org'] },
];

test('classifyAnswer：記錄 fan-out 子查詢，去重去空白', () => {
  const c = classifyAnswer({ text: 't', sources: [], webSearchQueries: [' MRL 定義 ', 'MRL 定義', '', '農藥殘留標準'] }, { brandTerms: BRAND });
  assert.deepEqual(c.fanoutQueries, ['MRL 定義', '農藥殘留標準']);
});

test('summarizeCitations：標上判定版本，perQuery 帶 fan-out', () => {
  const s = summarizeCitations([{ id: 'a', cluster: 'X', query: 'q' }], [{ key: 'a', text: 't', sources: [], webSearchQueries: ['sub'] }], {
    model: 'm',
    brandTerms: BRAND,
  });
  assert.equal(s.analysisVersion, ANALYSIS_VERSION);
  assert.deepEqual(s.perQuery[0].fanoutQueries, ['sub']);
});

test('buildEvidence + replaySummary：改品牌詞後用保存的原文重算，不需重問', () => {
  const queries = [{ id: 'a', cluster: 'X', query: 'qa' }, { id: 'b', cluster: 'X', query: 'qb' }];
  const results = [
    { key: 'a', text: '知食潤讀整理的說法', sources: [{ uri: REDIRECT, title: 'fda.gov.tw' }], webSearchQueries: ['sub'], modelVersion: 'v1' },
    { key: 'b', error: 'HTTP 500' },
  ];
  const evidence = buildEvidence(queries, results);
  assert.equal(evidence[0].text, '知食潤讀整理的說法');
  assert.equal(evidence[0].modelVersion, 'v1');
  assert.equal(evidence[1].error, 'HTTP 500');

  const job = { queriesJson: queries, resultsJson: { ...summarizeCitations(queries, results, { model: 'm', brandTerms: ['不相干'] }), evidence } };
  assert.equal(job.resultsJson.mentionedCount, 0);
  const next = replaySummary(job, { brandTerms: BRAND });
  assert.equal(next.mentionedCount, 1);
  assert.equal(next.answeredCount, 1);
  assert.equal(next.model, 'm');
  assert.deepEqual(next.perQuery[0].fanoutQueries, ['sub']);
  assert.equal(next.evidence, evidence);
});

test('replaySummary：沒有原始證據的舊資料回傳 null', () => {
  assert.equal(replaySummary({ queriesJson: [], resultsJson: { citedCount: 0 } }, { brandTerms: BRAND }), null);
});

test('compareCitations：只比兩期都有作答的題目', () => {
  const prev = [
    { id: 'a', answered: true, cited: false },
    { id: 'b', answered: true, cited: true },
    { id: 'c', answered: false, cited: false },
    { id: 'd', answered: true, cited: true },
  ];
  const cur = [
    { id: 'a', answered: true, cited: true },
    { id: 'b', answered: true, cited: false },
    { id: 'c', answered: true, cited: true },
    { id: 'd', answered: false, cited: false },
  ];
  const { gained, lost } = compareCitations(prev, cur);
  assert.deepEqual(gained.map((q) => q.id), ['a']);
  assert.deepEqual(lost.map((q) => q.id), ['b']);
});

test('categorizeDomain：後綴比對、自家固定歸潤讀、非網域歸其他', () => {
  assert.equal(categorizeDomain('fda.gov.tw', CATEGORIES), '政府與官方');
  assert.equal(categorizeDomain('zh.wikipedia.org', CATEGORIES), '百科');
  assert.equal(categorizeDomain('knowledge.soweread.com', CATEGORIES), '潤讀');
  assert.equal(categorizeDomain('notgov.tw', CATEGORIES), '其他');
  assert.equal(categorizeDomain('食藥署 - 首頁', CATEGORIES), '其他');
});

test('sourceCategoryShare：同題同類只算一次，未作答不計', () => {
  const share = sourceCategoryShare(
    [
      { answered: true, sourceDomains: ['fda.gov.tw', 'mohw.gov.tw', 'zh.wikipedia.org'] },
      { answered: true, sourceDomains: ['fda.gov.tw', 'example.com'] },
      { answered: false, sourceDomains: ['fda.gov.tw'] },
    ],
    CATEGORIES
  );
  assert.deepEqual(share, [['政府與官方', 2], ['其他', 1], ['百科', 1]]);
});

test('fanoutCoverage：只列未引用的題目，忽略空白標點比對 GSC 搜尋詞', () => {
  const items = fanoutCoverage(
    [
      { id: 'a', answered: true, cited: false, fanoutQueries: ['MRL 是什麼', '農藥殘留 容許量 標準'] },
      { id: 'b', answered: true, cited: true, fanoutQueries: ['x'] },
      { id: 'c', answered: true, cited: false, fanoutQueries: [] },
    ],
    ['mrl是什麼？', '蔬菜 清洗']
  );
  assert.equal(items.length, 1);
  assert.deepEqual(items[0].fanout, [
    { query: 'MRL 是什麼', hasImpressions: true },
    { query: '農藥殘留 容許量 標準', hasImpressions: false },
  ]);
});

test('config：citationSourceCategories 每類都有名稱與網域清單', () => {
  const config = JSON.parse(readFileSync(new URL('../../../config/growth.json', import.meta.url), 'utf8'));
  assert.ok(Array.isArray(config.citationSourceCategories) && config.citationSourceCategories.length > 0);
  for (const c of config.citationSourceCategories) {
    assert.ok(c.label && c.label !== '潤讀' && c.label !== '其他', `分類名稱不可用保留字：${c.label}`);
    assert.ok(Array.isArray(c.domains) && c.domains.every((d) => /^[a-z0-9.-]+$/.test(d)), `網域格式：${c.label}`);
  }
});

test('renderGeoSection：趨勢、前後期變化、來源類型、fan-out', async () => {
  const { renderGeoSection } = await import('./render-geo.mjs');
  const queries = [{ id: 'a', cluster: 'X', query: 'MRL 是什麼？' }, { id: 'b', cluster: 'X', query: '亞硝酸鹽安全嗎？' }];
  const prevJob = {
    completedAt: new Date('2026-11-23T00:00:00Z'),
    resultsJson: summarizeCitations(
      queries,
      [
        { key: 'a', text: 't', sources: [{ uri: REDIRECT, title: 'fda.gov.tw' }] },
        { key: 'b', text: 't', sources: [{ uri: REDIRECT, title: 'soweread.com' }] },
      ],
      { model: 'gemini-x', brandTerms: BRAND }
    ),
  };
  const job = {
    completedAt: new Date('2026-11-30T00:00:00Z'),
    batchJobId: 'sync-2',
    resultsJson: summarizeCitations(
      queries,
      [
        { key: 'a', text: 't', sources: [{ uri: REDIRECT, title: 'soweread.com' }] },
        { key: 'b', text: 't', sources: [{ uri: REDIRECT, title: 'zh.wikipedia.org' }], webSearchQueries: ['亞硝酸鹽 致癌', '加工肉品 亞硝酸鹽 標準'] },
      ],
      { model: 'gemini-x', brandTerms: BRAND }
    ),
  };
  const md = renderGeoSection(job, { history: [job, prevJob], categories: CATEGORIES, gscQueries: ['亞硝酸鹽致癌'] }).join('\n');
  assert.match(md, /\| 2026-11-23 \| 2\/2 \| 2 \| 1（50\.0%）/);
  assert.match(md, /\| 2026-11-30 \| 2\/2 \| 2 \| 1（50\.0%）/);
  assert.match(md, /新被引用（1）：MRL 是什麼？/);
  assert.match(md, /不再被引用（1）：亞硝酸鹽安全嗎？/);
  assert.match(md, /\| 百科 \| 1 \| 50\.0% \|/);
  assert.match(md, /- 亞硝酸鹽安全嗎？：✓ 亞硝酸鹽 致癌；✗ 加工肉品 亞硝酸鹽 標準/);
});

test('renderGeoSection：只有一期、且沒有 fan-out 欄位的舊資料要誠實說明', async () => {
  const { renderGeoSection } = await import('./render-geo.mjs');
  const resultsJson = summarizeCitations([{ id: 'a', cluster: 'X', query: 'q' }], [{ key: 'a', text: 't', sources: [] }], { model: 'm', brandTerms: BRAND });
  for (const q of resultsJson.perQuery) delete q.fanoutQueries;
  const job = { completedAt: new Date('2026-11-23T00:00:00Z'), batchJobId: 's', resultsJson };
  const md = renderGeoSection(job, { history: [job] }).join('\n');
  assert.match(md, /目前只有 1 期資料/);
  assert.match(md, /沒有記錄子搜尋/);
  assert.doesNotMatch(md, /與上一期/);
});

test('renderGeoSection：舊 Batch 格式仍可渲染', async () => {
  const { renderGeoSection } = await import('./render-geo.mjs');
  const md = renderGeoSection({
    resultsJson: { model: 'm', totalQueries: 2, answeredCount: 2, mentionedCount: 1, byCluster: { X: { mentioned: 1, total: 2 } } },
    completedAt: new Date('2026-09-01T00:00:00Z'),
    batchJobId: 'batches/1',
  }).join('\n');
  assert.match(md, /AI 知識能見度/);
  assert.match(md, /1\/2 題（50\.0%）/);
});
