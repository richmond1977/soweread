// 查網址是否轉址（只看第一跳）。用途：
//   1. 主站從 WordPress 搬到 Astro 後，舊的中文 slug 網址 301 到新英文 slug。搬站期間
//      GSC 會同時回報新舊兩個網址，「自家頁面互搶」把它們當成兩頁互搶是誤判。
//   2. Gemini grounding 的來源連結是 vertexaisearch 轉址連結，要追一跳才知道實際引用哪一頁。
// 查不到（逾時、網路錯誤）就回傳 null，呼叫端照原本的判斷處理，不因此中斷週報。

const REDIRECT_STATUS = new Set([301, 302, 303, 307, 308]);

async function firstHop(url, { fetchFn, timeoutMs }) {
  for (const method of ['HEAD', 'GET']) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const res = await fetchFn(url, { method, redirect: 'manual', signal: controller.signal, headers: { 'user-agent': 'soweread-growth-report' } });
      if (REDIRECT_STATUS.has(res.status)) {
        const loc = res.headers.get('location');
        return loc ? new URL(loc, url).href : null;
      }
      // 有些伺服器不接受 HEAD，改用 GET 再試一次。
      if (method === 'HEAD' && (res.status === 405 || res.status === 403)) continue;
      return null;
    } catch {
      if (method === 'HEAD') continue;
      return null;
    } finally {
      clearTimeout(timer);
    }
  }
  return null;
}

/**
 * @param {string[]} urls
 * @param {{fetchFn?: typeof fetch, timeoutMs?: number, concurrency?: number}} [opts]
 * @returns {Promise<Map<string, string|null>>} 網址 → 轉址目的地（沒有轉址或查不到為 null）
 */
export async function resolveRedirects(urls, { fetchFn = fetch, timeoutMs = 8000, concurrency = 4 } = {}) {
  const unique = [...new Set(urls.filter(Boolean))];
  const out = new Map();
  let i = 0;
  const worker = async () => {
    while (i < unique.length) {
      const url = unique[i++];
      out.set(url, await firstHop(url, { fetchFn, timeoutMs }));
    }
  };
  await Promise.all(Array.from({ length: Math.min(concurrency, unique.length) }, worker));
  return out;
}

function samePage(a, b) {
  const norm = (u) => {
    try {
      const x = new URL(u);
      return `${x.hostname.replace(/^www\./, '')}${decodeURI(x.pathname).replace(/\/+$/, '')}`;
    } catch {
      return u;
    }
  };
  return norm(a) === norm(b);
}

/**
 * 把「其實是舊網址轉到新網址」的互搶候選拆出來。轉址後只剩一個頁面的組合就不算互搶。
 * @param {Array<{query: string, pages: Array<{page: string}>}>} cannibals findCannibalization 的輸出
 * @param {Map<string, string|null>} redirects resolveRedirects 的輸出
 * @returns {{cannibals: object[], migrations: Array<{query: string, to: string}>}}
 */
export function splitRedirectCannibals(cannibals, redirects) {
  const kept = [];
  const migrations = [];
  for (const c of cannibals) {
    const targets = [];
    for (const p of c.pages) {
      const t = redirects.get(p.page) ?? p.page;
      if (!targets.some((x) => samePage(x, t))) targets.push(t);
    }
    if (targets.length < 2) migrations.push({ query: c.query, to: targets[0] });
    else kept.push(c);
  }
  return { cannibals: kept, migrations };
}
