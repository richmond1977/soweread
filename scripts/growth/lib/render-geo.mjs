// GEO（Generative Engine Optimization）章節渲染：把最新一筆已完成的
// CitationBatchJob.resultsJson 轉成週報裡的一段 Markdown。
//
// 兩種資料格式：
//   method === 'grounded'（2026-11-23 起，scripts/growth/geo_citations.mjs）：
//     同步 generateContent + google_search grounding，量「Gemini 即時搜尋後，
//     拿潤讀網頁當依據」的引用率，另計文字提及率。
//   舊格式（無 method，Batch API、不帶 grounding）：只有提及率，量的是模型
//     既有知識。保留渲染，避免歷史資料讀不出來。
//
// 若沒有已完成的 job，呼叫端（analyze.mjs）就整段不放這個章節——不渲染空章節。

import { readableUrl } from './report-metrics.mjs';
import { topCompetitorDomains, compareCitations, sourceCategoryShare, fanoutCoverage, diagnoseQueries, DIAGNOSIS } from './geo-citations.mjs';

const FANOUT_MAX_QUESTIONS = 12;
const FANOUT_MAX_PER_QUESTION = 5;
const TREND_WEEKS = 8;

function fmtPct(n, d) {
  if (!d) return '—';
  return `${((n / d) * 100).toFixed(1)}%`;
}

function escapeCell(s) {
  return String(s ?? '').replace(/\|/g, '｜').replace(/\n/g, ' ');
}

const ymd = (d) => new Date(d).toISOString().slice(0, 10);

/** 有上網查的題目數：作答時至少有一個 grounding 來源。沒有來源的題目不可能引用任何網站。 */
export function searchedCount(r) {
  return (r.perQuery ?? []).filter((q) => q.answered && (q.sourceDomains ?? []).length > 0).length;
}

// 一天只算一期：同一天手動重跑多次時取最後一次，避免趨勢表和前後期比較變成同日抽樣比較。
// history 由新到舊，所以每天第一個出現的就是當天最後一次。
function onePerDay(job, history) {
  const seen = new Set();
  return history
    .filter((h) => h.resultsJson?.method === 'grounded' && new Date(h.completedAt) <= new Date(job.completedAt))
    .filter((h) => {
      const day = ymd(h.completedAt);
      if (seen.has(day)) return false;
      seen.add(day);
      return true;
    });
}

// 近幾期的引用率／提及率。history 由新到舊，渲染時改成由舊到新。
function renderTrend(job, history) {
  const rows = onePerDay(job, history).slice(0, TREND_WEEKS).reverse();
  if (rows.length < 2) return ['_趨勢：目前只有 1 期資料，下一期起顯示（同一天重跑只算最後一次）。_', ''];
  const lines = ['**近期趨勢**（每期單次抽樣，看方向不看單期起伏；同一天重跑只算最後一次）：', ''];
  lines.push('| 執行日 | 作答 | 有上網查 | 引用 | 提及 | 模型 |');
  lines.push('|---|--:|--:|--:|--:|---|');
  for (const h of rows) {
    const x = h.resultsJson;
    lines.push(
      `| ${ymd(h.completedAt)} | ${x.answeredCount}/${x.totalQueries} | ${searchedCount(x)} | ${x.citedCount}（${fmtPct(x.citedCount, x.answeredCount)}） | ` +
        `${x.mentionedCount}（${fmtPct(x.mentionedCount, x.answeredCount)}） | ${escapeCell(x.model)} |`
    );
  }
  lines.push('');
  return lines;
}

function renderChanges(job, r, history) {
  const prev = onePerDay(job, history).find((h) => ymd(h.completedAt) < ymd(job.completedAt));
  if (!prev) return [];
  const { gained, lost } = compareCitations(prev.resultsJson.perQuery, r.perQuery);
  const lines = [`**與上一期（${ymd(prev.completedAt)}）相比**：`, ''];
  if (gained.length === 0 && lost.length === 0) {
    lines.push('_兩期都有作答的題目裡，引用狀態沒有變化。_');
  } else {
    if (gained.length) lines.push(`- 新被引用（${gained.length}）：${gained.map((q) => escapeCell(q.query)).join('、')}`);
    if (lost.length) lines.push(`- 不再被引用（${lost.length}）：${lost.map((q) => escapeCell(q.query)).join('、')}`);
    lines.push('');
    lines.push('_單次抽樣，單題升降可能只是搜尋結果浮動；連續兩期以上同方向才值得追。_');
  }
  lines.push('');
  return lines;
}

function renderSourceCategories(r, categories) {
  const share = sourceCategoryShare(r.perQuery, categories);
  if (share.length === 0) return [];
  const lines = ['**答案依據的來源類型**（出現在幾題的參考來源裡，一題可含多類）：', ''];
  lines.push('| 來源類型 | 題數 | 佔作答題 |');
  lines.push('|---|--:|--:|');
  for (const [label, n] of share) lines.push(`| ${escapeCell(label)} | ${n} | ${fmtPct(n, r.answeredCount)} |`);
  lines.push('');
  lines.push(
    '_官方來源佔多數的題目，多寫文章未必能取代官方，較實際的是引用官方並補上實務解讀；' +
      '同類資訊站佔多數的題目才是直接的內容競爭。分類規則在 config/growth.json 的 citationSourceCategories。_'
  );
  lines.push('');
  return lines;
}

function renderFanout(r, gscQueries) {
  const lines = ['**AI 拆出的子搜尋**（沒有引用潤讀的題目）：', ''];
  const recorded = (r.perQuery ?? []).some((q) => Array.isArray(q.fanoutQueries));
  if (!recorded) {
    lines.push('_本期資料沒有記錄子搜尋（判定版本 2 起才保存）。_', '');
    return lines;
  }
  const items = fanoutCoverage(r.perQuery, gscQueries);
  if (items.length === 0) {
    lines.push('_沒有可列的子搜尋（題目都已引用潤讀，或模型沒有回傳子搜尋）。_', '');
    return lines;
  }
  const all = items.flatMap((q) => q.fanout);
  const covered = all.filter((f) => f.hasImpressions).length;
  lines.push(
    `Gemini 回答時實際送出的 Google 搜尋。共 ${all.length} 個子搜尋，其中 ${covered} 個在 GSC 有相近的搜尋詞曝光（✓）；` +
      '✗ 代表潤讀在這個子題上還沒有搜尋曝光，可評估補頁面或段落。比對是粗略的字串相近，✗ 不等於站上沒有相關內容。'
  );
  lines.push('');
  for (const q of items.slice(0, FANOUT_MAX_QUESTIONS)) {
    const subs = q.fanout.slice(0, FANOUT_MAX_PER_QUESTION).map((f) => `${f.hasImpressions ? '✓' : '✗'} ${escapeCell(f.query)}`);
    const more = q.fanout.length > FANOUT_MAX_PER_QUESTION ? `（另 ${q.fanout.length - FANOUT_MAX_PER_QUESTION} 個）` : '';
    lines.push(`- ${escapeCell(q.query)}：${subs.join('；')}${more}`);
  }
  if (items.length > FANOUT_MAX_QUESTIONS) lines.push(`- _另有 ${items.length - FANOUT_MAX_QUESTIONS} 題未列出，完整資料在 CitationBatchJob.resultsJson。_`);
  lines.push('');
  return lines;
}

const shortUrl = (url) => readableUrl(url);

// 依題庫的 intent 欄位分組，看哪一類問題比較難被引用。題庫沒填 intent 就不列。
function renderIntent(r, queries) {
  const intentOf = new Map(queries.map((q) => [q.id, q.intent]));
  const stats = new Map();
  for (const q of r.perQuery ?? []) {
    const intent = intentOf.get(q.id);
    if (!intent || !q.answered) continue;
    const s = stats.get(intent) ?? { answered: 0, cited: 0 };
    s.answered += 1;
    if (q.cited) s.cited += 1;
    stats.set(intent, s);
  }
  if (stats.size === 0) return [];
  const lines = ['**依提問意圖**（題庫 intent 欄位，看哪一類問題比較難被引用）：', '', '| 提問意圖 | 引用 |', '|---|--:|'];
  for (const [intent, s] of stats) lines.push(`| ${escapeCell(intent)} | ${s.cited}/${s.answered}（${fmtPct(s.cited, s.answered)}） |`);
  lines.push('');
  return lines;
}

function renderDiagnosis(diagnoses) {
  if (diagnoses.length === 0) return [];
  const lines = ['**沒被引用的原因**（規則判定，依序檢查：有沒有對應頁 → 對應頁收錄了沒 → 答案是否被官方來源佔據）：', ''];
  lines.push('| 原因 | 題數 | 建議方向 |');
  lines.push('|---|--:|---|');
  for (const [code, d] of Object.entries(DIAGNOSIS)) {
    const n = diagnoses.filter((x) => x.code === code).length;
    if (n) lines.push(`| ${d.label} | ${n} | ${d.action} |`);
  }
  lines.push('');
  lines.push('| 題目 | 原因 | 對應頁 | 說明 |');
  lines.push('|---|---|---|---|');
  for (const x of diagnoses) {
    const pages = x.pages.length ? x.pages.map((p) => escapeCell(shortUrl(p.url))).join('<br>') : '—';
    lines.push(`| ${escapeCell(x.query)} | ${x.label} | ${pages} | ${escapeCell(x.detail) || '—'} |`);
  }
  lines.push('');
  lines.push(
    '_對應頁取自 config/growth.json 的 citationQueries[].targetPages，新增或改寫文章後要回來補。' +
      '收錄狀態來自各站本期的 URL Inspection 抽驗，沒抽到的頁面記為未知、不判未收錄。_'
  );
  lines.push('');
  return lines;
}

function renderGrounded(job, r, { history = [], categories = [], gscQueries = [], queries = [], pageIndex } = {}) {
  const lines = [];
  lines.push('## 🤖 GEO：AI 引用能見度');
  lines.push('');
  lines.push(
    '> 本節用 Gemini 搭配 Google 即時搜尋（google_search grounding）回答題庫裡的問題，' +
      '看它列出的參考來源裡有沒有潤讀網頁（**引用**），以及回答文字有沒有點名潤讀（**提及**）。' +
      '這是 AI 搜尋情境的代理指標：單一模型、單次抽樣，結果會隨搜尋結果浮動，看趨勢比看單週數字可靠；' +
      '不代表 ChatGPT、Perplexity 或 Google AI Overview 的實際引用率。'
  );
  lines.push('');
  lines.push(`資料來源：${job.completedAt.toISOString().slice(0, 10)} 執行・模型：${r.model}`);
  lines.push('');
  lines.push(
    `**引用率**：${r.citedCount}/${r.answeredCount} 題（${fmtPct(r.citedCount, r.answeredCount)}）・` +
      `**提及率**：${r.mentionedCount}/${r.answeredCount} 題（${fmtPct(r.mentionedCount, r.answeredCount)}）` +
      (r.answeredCount < r.totalQueries ? `・另有 ${r.totalQueries - r.answeredCount} 題無回應` : '')
  );
  lines.push('');
  // Gemini 每題自己決定要不要上網查；沒查的題目任何網站都不會被引用，所以另列
  // 「有上網查的題目裡被引用幾題」，比較能反映內容本身的競爭力。
  const searched = searchedCount(r);
  if (searched < r.answeredCount) {
    lines.push(
      `**有上網查的題目**：${searched}/${r.answeredCount} 題，其中引用潤讀 ${r.citedCount} 題（${fmtPct(r.citedCount, searched)}）。` +
        `另外 ${r.answeredCount - searched} 題 Gemini 直接用模型知識回答、沒有參考任何網站；要不要搜尋由 Gemini 每次自己決定，這也是每期數字浮動的主因之一。`
    );
    lines.push('');
  }
  lines.push(...renderTrend(job, history));
  lines.push(...renderChanges(job, r, history));

  const clusters = Object.entries(r.byCluster ?? {});
  if (clusters.length > 0) {
    lines.push('| 主題分群 | 引用 | 提及 |');
    lines.push('|---|--:|--:|');
    for (const [cluster, s] of clusters) {
      lines.push(`| ${escapeCell(cluster)} | ${s.cited}/${s.answered}（${fmtPct(s.cited, s.answered)}） | ${s.mentioned}/${s.answered} |`);
    }
    lines.push('');
  }

  const cited = (r.perQuery ?? []).filter((q) => q.cited);
  if (cited.length > 0) {
    lines.push('**有引用潤讀的題目**：');
    lines.push('');
    for (const q of cited) {
      // 判定版本 3 起有 resolvedUri（實際頁面）；舊資料只有網域。
      const pages = q.ownSources.map((s) => (s.resolvedUri ? readableUrl(s.resolvedUri) : s.title || s.uri)).filter(Boolean);
      lines.push(`- ${escapeCell(q.query)}${pages.length ? `（${escapeCell([...new Set(pages)].join('、'))}）` : ''}`);
    }
    lines.push('');
  }

  const top = topCompetitorDomains(r.perQuery, { limit: 8 });
  if (top.length > 0) {
    lines.push('**Gemini 最常拿來當依據的其他網域**（出現題數）：' + top.map(([d, n]) => `${escapeCell(d)}（${n}）`).join('、'));
    lines.push('');
  }
  lines.push(...renderIntent(r, queries));
  lines.push(...renderDiagnosis(diagnoseQueries(r.perQuery, queries, { pageIndex, categories })));
  lines.push(...renderSourceCategories(r, categories));
  lines.push(...renderFanout(r, gscQueries));

  if (Array.isArray(r.errors) && r.errors.length > 0) {
    lines.push(`_註：${r.errors.length} 題呼叫失敗未計入統計，詳見資料庫 CitationBatchJob.resultsJson。_`);
    lines.push('');
  }
  return lines;
}

function renderLegacy(job, r) {
  const lines = [];
  lines.push('## 🤖 GEO：AI 知識能見度');
  lines.push('');
  lines.push(
    '> 本節量的是 Gemini 模型「既有知識」裡是否已經提及潤讀（Batch API、**不帶即時搜尋**），' +
      '不是 AI 即時檢索並引用潤讀網頁後的引用率。'
  );
  lines.push('');
  lines.push(
    `資料來源：${job.completedAt.toISOString().slice(0, 10)} 完成的批次（batch job ${job.batchJobId}）` +
      (r.model ? `・模型：${r.model}` : '')
  );
  lines.push('');
  lines.push(
    `**整體提及率**：${r.mentionedCount}/${r.answeredCount} 題（${fmtPct(r.mentionedCount, r.answeredCount)}）` +
      (r.answeredCount < r.totalQueries ? `・另有 ${r.totalQueries - r.answeredCount} 題無回應` : '')
  );
  lines.push('');
  const clusters = Object.entries(r.byCluster ?? {});
  if (clusters.length > 0) {
    lines.push('| 主題分群 | 提及率 |');
    lines.push('|---|--:|');
    for (const [cluster, stat] of clusters) {
      lines.push(`| ${cluster} | ${stat.mentioned}/${stat.total}（${fmtPct(stat.mentioned, stat.total)}） |`);
    }
    lines.push('');
  }
  if (Array.isArray(r.parseErrors) && r.parseErrors.length > 0) {
    lines.push(`_註：${r.parseErrors.length} 題因回應解析失敗未計入統計，詳見資料庫 CitationBatchJob.resultsJson。_`);
    lines.push('');
  }
  return lines;
}

/**
 * @param {{resultsJson: object, completedAt: Date, batchJobId: string}} job 已完成的 CitationBatchJob
 * @param {{history?: object[], categories?: Array<{label: string, domains: string[]}>, gscQueries?: string[], queries?: object[], pageIndex?: Map}} [ctx]
 *   history：近期已完成的 job（由新到舊，可含 job 本身），用於趨勢與前後期比較；
 *   categories：config.citationSourceCategories；gscQueries：各站 GSC 搜尋詞，用於 fan-out 比對；
 *   queries：config.citationQueries（intent／targetPages）；pageIndex：buildPageIndex() 的收錄與頁面曝光查表。
 * @returns {string[]} 要接在週報 Markdown 後面的行陣列
 */
export function renderGeoSection(job, ctx = {}) {
  const r = job.resultsJson ?? {};
  return r.method === 'grounded' ? renderGrounded(job, r, ctx) : renderLegacy(job, r);
}
