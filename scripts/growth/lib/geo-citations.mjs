// GEO 引用追蹤的純函式：判定一題回答有沒有引用／提及潤讀，並彙總成
// CitationBatchJob.resultsJson（render-geo.mjs 讀的就是這個格式）。
// 不碰網路、不碰資料庫；實際呼叫 Gemini 的部分在 gemini-grounded.mjs，
// 執行入口在 scripts/growth/geo_citations.mjs。
//
// 兩級判定：
//   cited     — grounding 來源（groundingChunks）裡有自家網域的網頁。這是「AI 即時
//               搜尋後拿潤讀當依據」的訊號，也是 GEO 真正要追的指標。
//   mentioned — 回答文字裡出現品牌詞（config.brandTerms）或自家網域字串。
// cited 不一定 mentioned（模型引用了卻沒在文字裡點名），反之亦然，兩者分開計。
//
// grounding 來源的 uri 通常是 vertexaisearch.cloud.google.com 的轉址連結，看不出
// 原站；Gemini 會把原站網域放在 title（例如 "soweread.com"），所以 uri 主機與
// title 兩者都要比對。

/** 自家網域（含所有子網域，例如 knowledge.soweread.com）。 */
export const OWN_DOMAINS = ['soweread.com'];

/**
 * 判定規則的版本。改了 classifyAnswer／summarizeCitations 的判定邏輯就加 1，
 * 用 `geo_citations.mjs --replay` 以保存的原始證據（resultsJson.evidence）重算
 * 歷史資料，不必再付費重問 Gemini。
 *   1：初版（只存判定結果，沒有原始證據，無法 replay）
 *   2：保存 evidence、記錄 fan-out 子查詢
 */
export const ANALYSIS_VERSION = 2;

function hostOf(uri) {
  try {
    return new URL(uri).hostname.toLowerCase();
  } catch {
    return '';
  }
}

function matchesDomain(value, domain) {
  const v = String(value ?? '').toLowerCase().trim();
  if (!v) return false;
  // title 可能是 "soweread.com"、"knowledge.soweread.com"，也可能是網頁標題全文。
  return v === domain || v.endsWith(`.${domain}`) || new RegExp(`(^|[^a-z0-9-])([a-z0-9-]+\\.)*${domain.replace(/\./g, '\\.')}($|[^a-z0-9-])`).test(v);
}

/** 一個 grounding 來源的「網域標籤」：優先用真實主機，轉址連結則退回 title。 */
export function sourceDomain(source) {
  const host = hostOf(source?.uri);
  if (host && !host.endsWith('vertexaisearch.cloud.google.com')) return host.replace(/^www\./, '');
  const title = String(source?.title ?? '').trim().toLowerCase();
  return /^[a-z0-9.-]+\.[a-z]{2,}$/.test(title) ? title.replace(/^www\./, '') : title || host;
}

/**
 * @param {{text?: string, sources?: Array<{uri?: string, title?: string}>, error?: string}} result
 * @param {{brandTerms: string[], ownDomains?: string[]}} opts
 */
export function classifyAnswer(result, { brandTerms, ownDomains = OWN_DOMAINS }) {
  if (result?.error) return { answered: false, cited: false, mentioned: false, ownSources: [], sourceDomains: [], fanoutQueries: [] };

  const sources = Array.isArray(result?.sources) ? result.sources : [];
  const ownSources = sources.filter((s) =>
    ownDomains.some((d) => matchesDomain(hostOf(s.uri), d) || matchesDomain(s.title, d))
  );
  const text = String(result?.text ?? '').toLowerCase();
  const mentioned =
    brandTerms.some((t) => t && text.includes(String(t).toLowerCase())) ||
    ownDomains.some((d) => text.includes(d));

  return {
    answered: Boolean(result?.text) || sources.length > 0,
    cited: ownSources.length > 0,
    mentioned,
    ownSources: ownSources.map((s) => ({ uri: s.uri ?? '', title: s.title ?? '' })),
    sourceDomains: [...new Set(sources.map(sourceDomain).filter(Boolean))],
    fanoutQueries: [...new Set((result?.webSearchQueries ?? []).map((q) => String(q ?? '').trim()).filter(Boolean))],
  };
}

/**
 * @param {Array<{id: string, cluster: string, query: string}>} queries
 * @param {Array<{key: string, text?: string, sources?: object[], error?: string}>} results askGroundedMany 的輸出，key = query id
 * @param {{model: string, brandTerms: string[], ownDomains?: string[]}} opts
 */
export function summarizeCitations(queries, results, { model, brandTerms, ownDomains = OWN_DOMAINS }) {
  const byKey = new Map(results.map((r) => [r.key, r]));
  const perQuery = [];
  const byCluster = {};
  const errors = [];
  let answeredCount = 0;
  let citedCount = 0;
  let mentionedCount = 0;

  for (const q of queries) {
    const r = byKey.get(q.id) ?? { error: '沒有回應' };
    const c = classifyAnswer(r, { brandTerms, ownDomains });
    const bucket = (byCluster[q.cluster] ??= { total: 0, answered: 0, cited: 0, mentioned: 0 });
    bucket.total += 1;
    if (r.error) errors.push({ id: q.id, error: String(r.error).slice(0, 300) });
    if (c.answered) {
      answeredCount += 1;
      bucket.answered += 1;
    }
    if (c.cited) {
      citedCount += 1;
      bucket.cited += 1;
    }
    if (c.mentioned) {
      mentionedCount += 1;
      bucket.mentioned += 1;
    }
    perQuery.push({
      id: q.id,
      cluster: q.cluster,
      query: q.query,
      answered: c.answered,
      cited: c.cited,
      mentioned: c.mentioned,
      ownSources: c.ownSources,
      sourceDomains: c.sourceDomains,
      fanoutQueries: c.fanoutQueries,
      ...(r.error ? { error: String(r.error).slice(0, 300) } : {}),
    });
  }

  return {
    method: 'grounded',
    analysisVersion: ANALYSIS_VERSION,
    model,
    totalQueries: queries.length,
    answeredCount,
    citedCount,
    mentionedCount,
    byCluster,
    perQuery,
    errors,
  };
}

/**
 * 原始證據：每題的回答全文、完整來源、fan-out 子查詢與模型版本。存在
 * CitationBatchJob.resultsJson.evidence（Neon，不進 public repo），判定規則或品牌詞
 * 改了之後可以 replay，不必重新付費查詢。
 * @param {Array<{id: string, query: string}>} queries
 * @param {Array<{key: string, text?: string, sources?: object[], webSearchQueries?: string[], modelVersion?: string|null, usage?: object|null, error?: string}>} results
 */
export function buildEvidence(queries, results) {
  const byKey = new Map(results.map((r) => [r.key, r]));
  return queries.map((q) => {
    const r = byKey.get(q.id) ?? { error: '沒有回應' };
    if (r.error) return { id: q.id, query: q.query, error: String(r.error).slice(0, 300) };
    return {
      id: q.id,
      query: q.query,
      text: r.text ?? '',
      sources: (r.sources ?? []).map((s) => ({ uri: s.uri ?? '', title: s.title ?? '' })),
      webSearchQueries: r.webSearchQueries ?? [],
      modelVersion: r.modelVersion ?? null,
      usage: r.usage ?? null,
    };
  });
}

/**
 * 用保存的原始證據重算一筆 job 的 resultsJson。沒有 evidence 的舊資料（analysisVersion 1、
 * 舊 Batch 格式）回傳 null——那些資料當初沒保存回答原文，無法重算。
 * @param {{queriesJson: Array<{id: string, cluster: string, query: string}>, resultsJson: object}} job
 * @param {{brandTerms: string[], ownDomains?: string[]}} opts
 */
export function replaySummary(job, { brandTerms, ownDomains = OWN_DOMAINS }) {
  const evidence = job?.resultsJson?.evidence;
  if (!Array.isArray(evidence) || evidence.length === 0) return null;
  const results = evidence.map((e) => ({ key: e.id, ...e }));
  const summary = summarizeCitations(job.queriesJson, results, { model: job.resultsJson.model, brandTerms, ownDomains });
  return { ...summary, evidence };
}

/**
 * 兩筆 job 之間引用狀態有變的題目。只比兩邊都有作答的題目——某週呼叫失敗不算「不再被引用」。
 * 單次抽樣，單題的升降可能只是搜尋結果浮動，渲染時要附註。
 */
export function compareCitations(prevPerQuery, curPerQuery) {
  const prev = new Map((prevPerQuery ?? []).map((q) => [q.id, q]));
  const gained = [];
  const lost = [];
  for (const q of curPerQuery ?? []) {
    const p = prev.get(q.id);
    if (!p || !p.answered || !q.answered) continue;
    if (q.cited && !p.cited) gained.push(q);
    if (!q.cited && p.cited) lost.push(q);
  }
  return { gained, lost };
}

/**
 * 依 config/growth.json 的 citationSourceCategories 把網域分類（第一個命中的分類勝出），
 * 自家網域固定歸「潤讀」。sourceDomain 退回網頁標題（不是網域）時歸「其他」。
 * @param {string} domain
 * @param {Array<{label: string, domains: string[]}>} categories
 */
export function categorizeDomain(domain, categories = [], { ownDomains = OWN_DOMAINS } = {}) {
  const d = String(domain ?? '').toLowerCase().trim();
  if (ownDomains.some((own) => matchesDomain(d, own))) return '潤讀';
  if (!/^[a-z0-9.-]+\.[a-z]{2,}$/.test(d)) return '其他';
  for (const c of categories) {
    if ((c.domains ?? []).some((s) => {
      const suffix = String(s).toLowerCase().replace(/^\./, '');
      return d === suffix || d.endsWith(`.${suffix}`);
    })) return c.label;
  }
  return '其他';
}

/**
 * 各類來源出現在幾題的回答依據裡（同一題同一類只算一次），依題數排序。
 * @returns {Array<[string, number]>}
 */
export function sourceCategoryShare(perQuery, categories = [], opts = {}) {
  const counts = new Map();
  for (const q of perQuery ?? []) {
    if (!q.answered) continue;
    const labels = new Set((q.sourceDomains ?? []).map((d) => categorizeDomain(d, categories, opts)));
    for (const l of labels) counts.set(l, (counts.get(l) ?? 0) + 1);
  }
  // 同題數時用碼位排序，不用 localeCompare，避免不同機器的語系設定排出不同順序。
  return [...counts.entries()].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0));
}

function normalizeQuery(q) {
  return String(q ?? '').toLowerCase().replace(/[\s\p{P}\p{S}]+/gu, '');
}

/**
 * 未引用潤讀的題目裡，AI 拆出的子搜尋各自在 GSC 有沒有曝光（任一站）。
 * 比對方式：去空白標點後相等，或較短一方（至少 4 字）被另一方包含。這只是粗略
 * 對應，「無曝光」代表 GSC 沒有相近搜尋詞，不等於站上沒有相關頁面。
 * @param {Array<{answered: boolean, cited: boolean, fanoutQueries?: string[]}>} perQuery
 * @param {string[]} gscQueries 各站 GrowthSnapshot.rawRows.byQuery 的搜尋詞
 */
export function fanoutCoverage(perQuery, gscQueries = []) {
  const gsc = [...new Set(gscQueries.map(normalizeQuery).filter(Boolean))];
  const hasImpressions = (fq) => {
    const n = normalizeQuery(fq);
    if (!n) return false;
    return gsc.some((g) => g === n || (Math.min(g.length, n.length) >= 4 && (g.includes(n) || n.includes(g))));
  };
  return (perQuery ?? [])
    .filter((q) => q.answered && !q.cited && (q.fanoutQueries ?? []).length > 0)
    .map((q) => ({ ...q, fanout: q.fanoutQueries.map((fq) => ({ query: fq, hasImpressions: hasImpressions(fq) })) }));
}

/** 所有題目裡最常被 Gemini 拿來當依據的網域（不含自家），用來看誰佔住了答案。 */
export function topCompetitorDomains(perQuery, { ownDomains = OWN_DOMAINS, limit = 10 } = {}) {
  const counts = new Map();
  for (const q of perQuery ?? []) {
    for (const d of q.sourceDomains ?? []) {
      if (ownDomains.some((own) => matchesDomain(d, own))) continue;
      counts.set(d, (counts.get(d) ?? 0) + 1);
    }
  }
  return [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, limit);
}

// ── 沒被引用的原因判定（PDF 的 H1–H6 簡化成四類，套用到潤讀現有資料）──────────

/** 視為「官方／權威」的來源類型（對應 config.citationSourceCategories 的 label）。 */
export const AUTHORITY_CATEGORIES = ['政府與官方', '學術與研究', '百科'];

/** 判定「答案被官方來源佔據」的門檻：作答依據的網域裡，權威類至少佔這個比例。 */
export const AUTHORITY_HELD_SHARE = 0.5;

export const DIAGNOSIS = {
  'no-page': { label: '沒有對應頁', action: '評估要不要寫一頁直接回答這題（可參考 AI 拆出的子搜尋）' },
  'not-indexed': { label: '對應頁未收錄', action: '先處理收錄：GSC 要求建立索引、從已收錄頁面加內部連結' },
  'authority-held': { label: '答案被官方來源佔據', action: '不必硬拚取代官方；頁面引用官方原文並補上實務解讀' },
  'not-selected': { label: '有頁但沒被選用', action: '檢查頁面開頭是否直接回答這一題（結論句、定義句、資料來源）' },
};

/** 比對用的網址形式：小寫主機、去 www、去查詢字串與結尾斜線。 */
export function normalizePageUrl(url) {
  try {
    const u = new URL(url);
    const host = u.hostname.toLowerCase().replace(/^www\./, '');
    const path = decodeURI(u.pathname).replace(/\/+$/, '') || '/';
    return `${host}${path}`;
  } catch {
    return String(url ?? '').trim().toLowerCase();
  }
}

/**
 * 把各站最新 GrowthSnapshot 的收錄檢查與頁面曝光合成一張查表。
 * indexed：true／false＝URL Inspection 有查到；沒抽到的頁面不放（查表回傳 undefined）。
 * @param {Array<{coverage?: object, rawRows?: object}>} snapshots
 * @returns {Map<string, {indexed?: boolean, coverageState?: string, impressions?: number}>}
 */
export function buildPageIndex(snapshots = []) {
  const index = new Map();
  const entry = (url) => {
    const k = normalizePageUrl(url);
    if (!index.has(k)) index.set(k, {});
    return index.get(k);
  };
  for (const s of snapshots) {
    for (const r of s?.coverage?.results ?? []) {
      if (!r?.url || r.error) continue;
      const e = entry(r.url);
      e.indexed = r.verdict === 'PASS';
      e.coverageState = r.coverageState ?? null;
    }
    for (const r of s?.rawRows?.byPage ?? []) {
      if (!r?.page) continue;
      const e = entry(r.page);
      e.impressions = (e.impressions ?? 0) + (Number(r.impressions) || 0);
    }
  }
  return index;
}

function authorityShare(sourceDomains, categories, opts) {
  const domains = (sourceDomains ?? []).filter(Boolean);
  if (domains.length === 0) return null;
  const n = domains.filter((d) => AUTHORITY_CATEGORIES.includes(categorizeDomain(d, categories, opts))).length;
  return n / domains.length;
}

/**
 * 每一題沒被引用的原因。依序判定，第一個成立的勝出：
 *   沒有對應頁 → 對應頁都查得到且都未收錄 → 作答依據過半是權威來源 → 有頁但沒被選用。
 * 收錄狀態查不到（沒抽到、或頁面在沒做收錄檢查的站）時不判未收錄，detail 會註明。
 * @param {object[]} perQuery CitationBatchJob.resultsJson.perQuery
 * @param {Array<{id: string, intent?: string, targetPages?: string[]}>} queries config.citationQueries（取目前設定，不必 replay）
 * @param {{pageIndex?: Map, categories?: object[], ownDomains?: string[]}} [ctx]
 * @returns {Array<{id, query, cluster, intent, code, label, action, detail, pages, authorityShare}>} 只含已作答、未引用的題目
 */
export function diagnoseQueries(perQuery, queries = [], { pageIndex = new Map(), categories = [], ownDomains = OWN_DOMAINS } = {}) {
  const meta = new Map(queries.map((q) => [q.id, q]));
  const out = [];
  for (const q of perQuery ?? []) {
    if (!q.answered || q.cited) continue;
    const m = meta.get(q.id) ?? {};
    const pages = (m.targetPages ?? []).map((url) => ({ url, ...(pageIndex.get(normalizePageUrl(url)) ?? {}) }));
    const share = authorityShare(q.sourceDomains, categories, { ownDomains });
    const known = pages.filter((p) => typeof p.indexed === 'boolean');
    const impressions = pages.reduce((s, p) => s + (p.impressions ?? 0), 0);

    let code;
    let detail;
    if (pages.length === 0) {
      code = 'no-page';
      detail = share !== null && share >= AUTHORITY_HELD_SHARE ? '作答依據以官方來源為主' : '';
    } else if (known.length === pages.length && known.every((p) => !p.indexed)) {
      code = 'not-indexed';
      detail = [...new Set(known.map((p) => p.coverageState).filter(Boolean))].join('、');
    } else if (share !== null && share >= AUTHORITY_HELD_SHARE) {
      code = 'authority-held';
      detail = `權威來源佔作答依據 ${Math.round(share * 100)}%`;
    } else {
      code = 'not-selected';
      const parts = [`對應頁本期 GSC 曝光 ${impressions}`];
      if (known.length === 0) parts.push('收錄狀態未知（本期抽驗沒查到）');
      else if (known.length < pages.length) parts.push('部分頁面收錄狀態未知');
      else if (known.some((p) => !p.indexed)) parts.push('部分頁面未收錄');
      detail = parts.join('；');
    }
    out.push({
      id: q.id,
      query: q.query,
      cluster: q.cluster,
      intent: m.intent ?? null,
      code,
      ...DIAGNOSIS[code],
      detail,
      pages,
      authorityShare: share,
    });
  }
  return out;
}
