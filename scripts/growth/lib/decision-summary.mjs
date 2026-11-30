// 週報開頭的「本週決策摘要」：從各章節已算好的結果裡，依固定優先順序挑最多 3 件事，
// 每件附上依據，讀的人不必自己翻完整份週報才知道先做什麼。
//
// 純規則、不呼叫 AI。順序的理由：
//   1. 到期的改版實驗：不決定就學不到東西，也擋住下一輪改版。
//   2. 下滑警示：已經在流失的流量優先止血。
//   3. GEO 對應頁未收錄、或不在 sitemap：頁面已經寫好，只差收錄或發布，成本最低。
//   4. 點擊落差：排名已在前 5，只改標題與描述。
//   5. 既有頁面改善候選：排名 4–20，需要改內容。
//   6. GEO 沒有對應頁：要寫新頁面，成本最高。
// 同一類只取一件（最大的那件），避免三件都是同一種事。排序分數不是收益預測。

import { isDue, canCompare } from './experiments.mjs';
import { isObservationOnly } from './render-observation.mjs';
import { readableUrl } from './report-metrics.mjs';

export const DECISION_LIMIT = 3;

// 下滑詞要「真的掉了東西」才進摘要：少了點擊，或曝光少了這麼多。
// 點擊本來就是 0、曝光小幅波動的詞仍會列在〈下滑警示〉，只是不佔摘要名額。
export const DECISION_DECLINE_MIN_IMPRESSIONS_LOST = 50;

const pathOf = (url) => readableUrl(url);

function fmtPct(x) {
  return `${(x * 100).toFixed(1)}%`;
}

function list(items, max = 3) {
  const shown = items.slice(0, max).join('、');
  return items.length > max ? `${shown} 等 ${items.length} 項` : shown;
}

/**
 * @param {Array<{site: object, result: object, signals: object}>} bySite analyze.mjs 的各站結果
 * @param {object} config growth.json
 * @param {{diagnoses?: Array<{code: string, query: string, pages: Array<{url: string}>}>}} [geo]
 * @param {{today?: string, limit?: number}} [opts]
 * @returns {Array<{kind: string, title: string, basis: string, section: string}>}
 */
export function buildDecisions(bySite, config, { diagnoses = [] } = {}, { today = new Date().toISOString().slice(0, 10), limit = DECISION_LIMIT } = {}) {
  const editable = bySite.filter((s) => !isObservationOnly(s.site.site, config));
  const candidates = [];
  // 點擊落差與既有頁面改善候選常是同一個搜尋詞，已經列過的詞不再重複列。
  const usedQueries = new Set();

  // 到期但資料還不能比較（例如比較窗口混入改版前資料）的實驗，本週沒有東西可決定，不列。
  const due = editable.flatMap((s) =>
    (s.signals?.experiments ?? [])
      .filter((e) => e.status === 'running' && isDue(e, today))
      .filter((e) => canCompare({ changedAt: e.changedAt, page: e.page, queries: e.queriesJson, baseline: e.baselineJson }, s.snapshot).ok)
      .map((e) => ({ s, e }))
  );
  if (due.length) {
    candidates.push({
      kind: 'experiment',
      title: `決定 ${due.length} 個已到期的改版實驗要保留、還原或再改`,
      basis: `已到期：${list(due.map(({ e }) => `${e.page}（${e.change}）`))}`,
      section: '改版成效追蹤',
    });
  }

  const declines = editable
    .flatMap((s) => (s.signals?.declines ?? []).map((d) => ({ s, d })))
    .filter(({ d }) => d.prevClicks > d.clicks || d.prevImpressions - d.impressions >= DECISION_DECLINE_MIN_IMPRESSIONS_LOST)
    .sort((a, b) => b.d.prevClicks - b.d.clicks - (a.d.prevClicks - a.d.clicks) || b.d.prevImpressions - a.d.prevImpressions);
  if (declines.length) {
    const { s, d } = declines[0];
    const pos = d.position === null ? '消失' : d.position.toFixed(1);
    candidates.push({
      kind: 'decline',
      title: `查「${d.query}」為什麼下滑`,
      basis:
        `${s.site.label}：排名 ${d.prevPosition.toFixed(1)} → ${pos}、點擊 ${d.prevClicks} → ${d.clicks}、曝光 ${d.prevImpressions} → ${d.impressions}` +
        (declines.length > 1 ? `；本期共 ${declines.length} 個明顯下滑詞` : ''),
      section: '下滑警示',
    });
  }

  const notIndexed = diagnoses.filter((x) => x.code === 'not-indexed');
  if (notIndexed.length) {
    const pages = [...new Set(notIndexed.flatMap((x) => x.pages.map((p) => pathOf(p.url))))];
    candidates.push({
      kind: 'geo-not-indexed',
      title: `讓 ${pages.length} 個 GEO 對應頁被 Google 收錄`,
      basis: `頁面已寫好但未收錄：${list(pages)}；對應題目：${list(notIndexed.map((x) => `「${x.query}」`))}`,
      section: 'GEO：沒被引用的原因',
    });
  }

  const missingPages = diagnoses.filter((x) => x.code === 'page-missing');
  if (missingPages.length) {
    const pages = [...new Set(missingPages.flatMap((x) => x.pages.map((p) => pathOf(p.url))))];
    candidates.push({
      kind: 'geo-page-missing',
      title: `確認 ${pages.length} 個 GEO 對應頁有沒有發布`,
      basis: `題庫填了這些頁面，但 sitemap 裡沒有：${list(pages)}`,
      section: 'GEO：沒被引用的原因',
    });
  }

  // 有進行中實驗的頁面先別動：改了會污染實驗的前後比較。實驗的 page 是路徑，GSC 的 page 是完整網址。
  const pathKey = (url) => {
    try {
      return decodeURI(new URL(url, 'https://x.invalid').pathname).replace(/\/+$/, '') || '/';
    } catch {
      return String(url);
    }
  };
  const experimenting = new Set(
    editable.flatMap((s) => (s.signals?.experiments ?? []).filter((e) => e.status === 'running').map((e) => `${s.site.site}|${pathKey(e.page)}`))
  );
  const free = ({ s, r }) => !r.page || !experimenting.has(`${s.site.site}|${pathKey(r.page)}`);

  const ctrGap = editable
    .flatMap((s) => (s.result?.ctrGap ?? []).map((r) => ({ s, r })))
    .filter(free)
    .sort((a, b) => b.r.missedClicks - a.r.missedClicks || b.r.impressions - a.r.impressions);
  if (ctrGap.length) {
    const { s, r } = ctrGap[0];
    usedQueries.add(r.query);
    candidates.push({
      kind: 'ctr-gap',
      title: r.page ? `改 ${pathOf(r.page)} 的標題與描述` : `改「${r.query}」承接頁的標題與描述`,
      basis: `${s.site.label}「${r.query}」排名 ${r.position.toFixed(1)}、CTR ${fmtPct(r.ctr)}，低於基準 ${fmtPct(r.expectedCtr)}（基準差額 ${r.missedClicks} 次點擊，非損失估計）`,
      section: '點擊落差',
    });
  }

  const striking = editable
    .flatMap((s) => (s.result?.striking ?? []).map((r) => ({ s, r })))
    .filter(({ r }) => !usedQueries.has(r.query))
    .filter(free)
    .sort((a, b) => b.r.opportunity - a.r.opportunity || b.r.impressions - a.r.impressions);
  if (striking.length) {
    const { s, r } = striking[0];
    candidates.push({
      kind: 'striking',
      title: r.page ? `加強 ${pathOf(r.page)} 對「${r.query}」的內容` : `評估「${r.query}」要由哪一頁承接`,
      basis: `${s.site.label}：平均排名 ${r.position.toFixed(1)}、曝光 ${r.impressions}、點擊 ${r.clicks}，是排序分數最高的既有頁面候選`,
      section: '既有頁面改善候選',
    });
  }

  const noPage = diagnoses.filter((x) => x.code === 'no-page');
  if (noPage.length) {
    candidates.push({
      kind: 'geo-no-page',
      title: `評估為 ${noPage.length} 個 GEO 題目補頁面`,
      basis: `Gemini 作答時沒有潤讀頁面可引用，站上也沒有對應頁：${list(noPage.map((x) => `「${x.query}」`))}`,
      section: 'GEO：沒被引用的原因',
    });
  }

  return candidates.slice(0, limit);
}

/** @returns {string[]} Markdown 行陣列 */
export function renderDecisionSummary(decisions) {
  const lines = ['## 📌 本週決策摘要', ''];
  lines.push('_依固定規則從下方各章節挑出最多 3 件事，每類只取最大的一件；排序不是收益預測，做不做由人決定。_');
  lines.push('');
  if (decisions.length === 0) {
    lines.push('_本週沒有規則觸發的待辦。_');
    lines.push('');
    return lines;
  }
  decisions.forEach((d, i) => {
    lines.push(`${i + 1}. **${d.title}**`);
    lines.push(`   依據：${d.basis}（見〈${d.section}〉）`);
  });
  lines.push('');
  return lines;
}
