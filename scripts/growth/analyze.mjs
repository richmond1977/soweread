#!/usr/bin/env node
// 機會分析引擎（純規則，不用 AI；Phase 1，僅涵蓋 GSC）：讀 growth／primary 兩站
// 最新的 GrowthSnapshot，各自做三層分類，合併渲染成一份週報，寫入 GrowthReport
// （Neon，不進 git）。
// 執行：node --env-file=.env.local scripts/growth/analyze.mjs
//
// 機會分類（演算法移植自來源端，門檻與 CTR 基準改讀 config/growth.json）：
//   striking  既有頁面候選：排名約 4–20、有曝光，需驗證改善方向
//   ctrGap    點擊落差：排名已在前 5 但 CTR 偏低 → 改 title/description
//   content   搜尋需求候選：有曝光但排名 20+，需 SERP 查證
//   （品牌詞、雜訊詞會被濾除）
//
// 三層分析之前先放一節「收錄進度」（ingest 從 URL Inspection API 取數，渲染在
// lib/coverage.mjs）：三層分析的輸入是曝光，站台還沒被收錄時三區必然全空，
// 那是資料不足而非沒有機會，兩者在報告上要看得出差別。
//
// Phase 4：若有已完成的 GEO citation batch job，會在報告末尾接上「AI 知識能見度」
// 章節（見 lib/render-geo.mjs）；沒有已完成的 job 就整段省略，不放空章節佔位符。

import './lib/env.mjs';
import { PrismaClient } from '@prisma/client';
import { pathToFileURL } from 'node:url';
import { loadGrowthConfig, loadGrowthSites } from './lib/load-config.mjs';
import { classify } from './lib/opportunity-classify.mjs';
import { CONTENT_TYPE_LABEL } from './lib/serp-intent.mjs';
import { renderGeoSection } from './lib/render-geo.mjs';
import { buildPageIndex, diagnoseQueries } from './lib/geo-citations.mjs';
import { buildDecisions, renderDecisionSummary } from './lib/decision-summary.mjs';
import { renderCoverageSection } from './lib/coverage.mjs';
import { isObservationOnly, renderAbsorbCandidates } from './lib/render-observation.mjs';
import { findDeclines, findCannibalization, CANNIBAL_MIN_IMPRESSIONS_PER_PAGE } from './lib/gsc-signals.mjs';
import { verifiedPropertyTotals, renderOverview, renderLandingPages, readablePath } from './lib/report-metrics.mjs';
import { resolveRedirects, splitRedirectCannibals } from './lib/redirects.mjs';
import { isDue, canCompare, compareExperiment } from './lib/experiments.mjs';
import { freshestEndDate, staleNotice } from './lib/staleness.mjs';

function fmtPct(x) {
  return (x * 100).toFixed(1) + '%';
}

function fmtDelta(n, isCtr) {
  if (n === null || n === undefined) return '—';
  const sign = n > 0 ? '+' : '';
  return isCtr ? `${sign}${(n * 100).toFixed(1)}pp` : `${sign}${Number.isInteger(n) ? n : n.toFixed(1)}`;
}

// 純規則訊號（下滑警示／自家頁面互搶）：不呼叫 AI，只是既有 GrowthSnapshot 的規則比對，
// 產出的是「待檢查候選」而非改寫建議——是否要動頁面仍需人工判斷。
function renderDeclineSection(declines, hasPrevSnapshot) {
  const lines = [];
  lines.push('### 📉 下滑警示');
  lines.push('');
  lines.push('_純規則訊號，為待檢查候選，非改寫建議。_');
  lines.push('');
  if (!hasPrevSnapshot) {
    lines.push('_無前期資料，不做升降判斷。_');
    lines.push('');
    return lines;
  }
  lines.push('與前一份快照相比，排名／點擊／曝光明顯變差的搜尋詞。');
  lines.push('');
  if (declines.length === 0) {
    lines.push('_（本區間無符合的下滑警示）_');
  } else {
    lines.push('| 搜尋詞 | 前期排名 | 目前排名 | 前期點擊 | 目前點擊 | 前期曝光 | 目前曝光 |');
    lines.push('|---|--:|--:|--:|--:|--:|--:|');
    for (const r of declines) {
      const curPos = r.position === null ? '（消失）' : r.position.toFixed(1);
      lines.push(
        `| ${r.query} | ${r.prevPosition.toFixed(1)} | ${curPos} | ${r.prevClicks} | ${r.clicks} | ${r.prevImpressions} | ${r.impressions} |`
      );
    }
  }
  lines.push('');
  return lines;
}

function renderCannibalizationSection(cannibals, migrations = []) {
  const lines = [];
  lines.push('### 🔀 自家頁面互搶');
  lines.push('');
  lines.push('_純規則訊號，為待檢查候選，非改寫建議。_');
  lines.push('');
  lines.push(`同一搜尋詞至少兩個頁面各達 ${CANNIBAL_MIN_IMPRESSIONS_PER_PAGE} 次曝光才列為待檢查候選；同詞多頁不等於有害競爭。`);
  lines.push('');
  if (cannibals.length === 0) {
    lines.push('_（未發現達門檻候選；不能據此排除頁面間的競爭。）_');
  } else {
    lines.push('| 搜尋詞 | 對應頁面（曝光／排名） |');
    lines.push('|---|---|');
    for (const r of cannibals) {
      const pagesLabel = r.pages
        .map((p) => `${readablePath(p.page)}（${p.impressions}／${p.position.toFixed(1)}）`)
        .join('<br>');
      lines.push(`| ${r.query} | ${pagesLabel} |`);
    }
  }
  lines.push('');
  if (migrations.length > 0) {
    const to = [...new Set(migrations.map((m) => readablePath(m.to)))];
    lines.push(
      `_另有 ${migrations.length} 個詞（${migrations.map((m) => m.query).join('、')}）的多個頁面，其實是舊網址轉址到新網址` +
        `（${to.join('、')}）。這是搬站後 Google 還在合併新舊網址，通常幾週內會自己收斂，不列為互搶。_`
    );
    lines.push('');
  }
  return lines;
}

// 改版成效追蹤：純規則量測與前後比對，不做「算不算成功」的判斷——結果由人決定。
function renderExperimentsSection(experiments, latestSnapshot, site) {
  const lines = [];
  lines.push('### 🧪 改版成效追蹤');
  lines.push('');

  if (!experiments || experiments.length === 0) {
    lines.push('_目前沒有任何改版成效追蹤紀錄。用法範例：_');
    lines.push('');
    lines.push('```');
    lines.push(`npm run growth:exp -- add --site ${site} --page /topics/xxx --change "改標題" --hypothesis "提升 CTR"`);
    lines.push('```');
    lines.push('');
    lines.push('_前後差異可能受季節、演算法更新影響，決定由人做。_');
    lines.push('');
    return lines;
  }

  const today = new Date().toISOString().slice(0, 10);
  const running = [];
  const dueList = [];
  const decidedRecent = [];

  for (const e of experiments) {
    if (e.status === 'running') {
      if (isDue(e, today)) dueList.push(e);
      else running.push(e);
    } else if (e.decidedAt) {
      const daysSinceDecided = Math.round((new Date(today) - new Date(e.decidedAt)) / 86400000);
      if (daysSinceDecided <= 56) decidedRecent.push(e);
    }
  }

  lines.push('**進行中**：');
  lines.push('');
  if (running.length === 0) {
    lines.push('_（無）_');
  } else {
    lines.push('| page | 改了什麼 | 還剩幾天到期 |');
    lines.push('|---|---|--:|');
    for (const e of running) {
      const remain = e.reviewAfterDays - Math.round((new Date(today) - new Date(e.changedAt)) / 86400000);
      lines.push(`| ${e.page} | ${e.change} | ${remain} |`);
    }
  }
  lines.push('');

  lines.push('**已到期，待決定**：');
  lines.push('');
  if (dueList.length === 0) {
    lines.push('_（無）_');
  } else {
    for (const e of dueList) {
      const baseline = e.baselineJson;
      const experiment = { changedAt: e.changedAt, page: e.page, queries: e.queriesJson, baseline };
      const cmp = compareExperiment(experiment, latestSnapshot);
      lines.push(`- **${e.id}**　${e.page}　${e.change}（假設：${e.hypothesis}）`);
      lines.push('');
      lines.push(`  _基準：${baseline?.startDate ?? 'UNKNOWN'}～${baseline?.endDate ?? 'UNKNOWN'}；比較快照：${latestSnapshot.startDate}～${latestSnapshot.endDate}。GSC 日曆日；比較排除改版日。_`);
      lines.push('');
      const check = canCompare(experiment, latestSnapshot);
      if (!check.ok) {
        lines.push(`  _${check.reason}，暫不比較。_`);
        lines.push('');
        continue;
      }
      lines.push('  | 對象 | 指標 | 改版前 | 改版後 | 差值 |');
      lines.push('  |---|---|--:|--:|--:|');
      if (cmp.page.comparable) {
        const { before, after, delta } = cmp.page;
        lines.push(`  | page | clicks | ${before.clicks} | ${after.clicks} | ${fmtDelta(delta.clicks)} |`);
        lines.push(`  | page | impressions | ${before.impressions} | ${after.impressions} | ${fmtDelta(delta.impressions)} |`);
        lines.push(`  | page | ctr | ${fmtPct(before.ctr)} | ${fmtPct(after.ctr)} | ${fmtDelta(delta.ctr, true)} |`);
        lines.push(`  | page | position | ${before.position.toFixed(1)} | ${after.position.toFixed(1)} | ${fmtDelta(delta.position)} |`);
      } else {
        lines.push(`  | page | — | — | — | ${cmp.page.reason} |`);
      }
      for (const q of cmp.queries) {
        if (!q.comparable) {
          lines.push(`  | ${q.query} | — | — | — | ${q.reason} |`);
          continue;
        }
        lines.push(`  | ${q.query} | clicks | ${q.before.clicks} | ${q.after.clicks} | ${fmtDelta(q.delta.clicks)} |`);
        lines.push(`  | ${q.query} | impressions | ${q.before.impressions} | ${q.after.impressions} | ${fmtDelta(q.delta.impressions)} |`);
        lines.push(`  | ${q.query} | ctr | ${fmtPct(q.before.ctr)} | ${fmtPct(q.after.ctr)} | ${fmtDelta(q.delta.ctr, true)} |`);
        lines.push(`  | ${q.query} | position | ${q.before.position.toFixed(1)} | ${q.after.position.toFixed(1)} | ${fmtDelta(q.delta.position)} |`);
      }
      lines.push('');
      lines.push(`  _決定：\`npm run growth:exp -- decide --id ${e.id} --result keep|revert|iterate\`_`);
      lines.push('');
    }
  }

  lines.push('**近 8 週已決定**：');
  lines.push('');
  if (decidedRecent.length === 0) {
    lines.push('_（無）_');
  } else {
    lines.push('| page | 改了什麼 | 結果 | 備註 |');
    lines.push('|---|---|---|---|');
    for (const e of decidedRecent) {
      lines.push(`| ${e.page} | ${e.change} | ${e.status} | ${e.decision ?? '—'} |`);
    }
  }
  lines.push('');

  lines.push('_前後差異可能受季節、演算法更新影響，決定由人做。_');
  lines.push('');
  return lines;
}

function renderSiteSection(site, snapshot, result, config, serpSnapshot, signals, freshest) {
  const { startDate, endDate } = snapshot;
  const { striking, ctrGap, content } = result;
  const ti = verifiedPropertyTotals(snapshot)?.impressions ?? null;

  const lines = [];
  lines.push(`## ${site.label}　${site.domain}`);
  lines.push('');
  const notice = staleNotice(endDate, freshest);
  if (notice) {
    lines.push(notice);
    lines.push('');
  }
  lines.push(`區間：${startDate} ~ ${endDate}・資料源：Google Search Console`);
  lines.push('');
  lines.push(...renderOverview(snapshot));

  lines.push(
    ...renderCoverageSection(snapshot.coverage, {
      impressions: ti,
      minImpressions: config.minImpressions,
      opportunityCount: striking.length + ctrGap.length + content.length,
    })
  );

  lines.push('### 🎯 既有頁面改善候選');
  lines.push('');
  lines.push('平均排名約 4–20 名、已有曝光的搜尋詞。搜尋詞數字與各頁數字分開列示；頁面按同詞曝光排序。分數僅供規則排序，不是預測收益或排名保證。');
  lines.push('');
  if (striking.length === 0) {
    lines.push('_（本區間無符合的機會）_');
  } else {
    lines.push('| 搜尋詞 | 搜尋詞曝光 | 搜尋詞點擊 | 搜尋詞平均排名 | 排序分數 | 各承接頁（同詞的頁面級資料） |');
    lines.push('|---|--:|--:|--:|--:|---|');
    for (const r of striking.slice(0, 15)) {
      lines.push(`| ${r.query} | ${r.impressions} | ${r.clicks} | ${r.position.toFixed(1)} | ${r.opportunity} | ${renderLandingPages(r)} |`);
    }
  }
  lines.push('');

  lines.push('### 📝 點擊落差（排名不錯但沒人點，改標題/描述）');
  lines.push('');
  lines.push('平均排名約在前 5 名、CTR 低於設定基準的待查候選；可能同時列於既有頁面改善候選。須核對查詢意圖、搜尋結果版面、標題與摘要；基準落差不能直接歸因於文案，也不代表能回收的點擊。');
  lines.push('');
  const ctrGapSmall = result.ctrGapSmall ?? [];
  if (ctrGap.length === 0) {
    lines.push(ctrGapSmall.length ? `_（沒有基準差額達 ${config.ctrGapMinMissedClicks} 的詞）_` : '_（本區間無符合的機會）_');
  } else {
    lines.push('| 搜尋詞 | 搜尋詞曝光 | 搜尋詞平均排名 | 搜尋詞CTR | 設定基準CTR | 基準差額（非損失估計） | 各承接頁（同詞的頁面級資料） |');
    lines.push('|---|--:|--:|--:|--:|--:|---|');
    for (const r of ctrGap.slice(0, 10)) {
      lines.push(`| ${r.query} | ${r.impressions} | ${r.position.toFixed(1)} | ${fmtPct(r.ctr)} | ${fmtPct(r.expectedCtr)} | ${r.missedClicks} | ${renderLandingPages(r)} |`);
    }
  }
  lines.push('');
  if (ctrGapSmall.length > 0) {
    lines.push(
      `_另有 ${ctrGapSmall.length} 個詞（${ctrGapSmall.slice(0, 5).map((r) => r.query).join('、')}${ctrGapSmall.length > 5 ? ' 等' : ''}）` +
        `CTR 也低於基準，但基準差額不到 ${config.ctrGapMinMissedClicks}：曝光太少，0 點擊本來就常見，暫不列為待查。_`
    );
    lines.push('');
  }

  lines.push('### 🔎 搜尋需求候選（SERP 待驗證）');
  lines.push('');
  lines.push(
    '有曝光但排名 20 名外。這只證明「Google 認為這個詞跟本站有點關係」，不能直接證明' +
      '「內容深度不夠」——排名落後也可能是頁型不符、意圖不符、或 Google 偏好其他來源。' +
      '下表用 Serper 查證 Top 10 之後才給「知識物件」建議；沒查證的維持純 GSC 曝光數字，' +
      '不代表已確認需要新內容。'
  );
  lines.push('');
  if (content.length === 0) {
    lines.push('_（本區間無符合的機會）_');
  } else {
    const serpByQuery = new Map((serpSnapshot?.resultsJson?.results ?? []).map((r) => [r.query, r]));
    const hasSerp = serpByQuery.size > 0;
    if (hasSerp) {
      lines.push(
        `_已用 Serper 查證前 ${serpSnapshot.resultsJson.results.length} 個查詢的 Google Top 10` +
          '（其餘因免費額度有限尚未查證，「SERP 型態／建議」欄顯示「—」代表沒查，不代表沒有需求）。_'
      );
      lines.push('');
      lines.push('| 搜尋詞 | 曝光 | 目前排名 | SERP 型態 | 建議動作（需人工判斷） |');
      lines.push('|---|--:|--:|---|---|');
      for (const r of content.slice(0, 15)) {
        const s = serpByQuery.get(r.query);
        const type = s ? CONTENT_TYPE_LABEL[s.contentType] ?? s.contentType : '—';
        const action = s ? s.action : '—（尚未查證）';
        lines.push(`| ${r.query} | ${r.impressions} | ${r.position.toFixed(1)} | ${type} | ${action} |`);
      }
    } else {
      lines.push('_尚未執行 SERP 查證（`npm run growth:serp`）：以下僅為 GSC 曝光缺口。_');
      lines.push('');
      lines.push('| 搜尋詞 | 曝光 | 目前排名 |');
      lines.push('|---|--:|--:|');
      for (const r of content.slice(0, 15)) {
        lines.push(`| ${r.query} | ${r.impressions} | ${r.position.toFixed(1)} |`);
      }
    }
  }
  lines.push('');
  lines.push(...renderDeclineSection(signals.declines, signals.hasPrevSnapshot));
  lines.push(...renderCannibalizationSection(signals.cannibals, signals.migrations));
  lines.push(...renderExperimentsSection(signals.experiments, snapshot, site.site));

  return lines;
}

// 僅觀察的站（見 lib/render-observation.mjs）：保留曝光與收錄數字，不列待辦。
function renderObservationSiteSection(site, snapshot, result, config, freshest) {
  const { startDate, endDate } = snapshot;
  const ti = verifiedPropertyTotals(snapshot)?.impressions ?? null;

  const lines = [];
  lines.push(`## ${site.label}　${site.domain}（僅觀察）`);
  lines.push('');
  lines.push('> 本站目前無法修改，以下只列觀察數據，不列待辦。有搜尋需求的詞改由成長站評估承接。');
  lines.push('');
  const notice = staleNotice(endDate, freshest);
  if (notice) {
    lines.push(notice);
    lines.push('');
  }
  lines.push(`區間：${startDate} ~ ${endDate}・資料源：Google Search Console`);
  lines.push('');
  lines.push(...renderOverview(snapshot));
  lines.push(
    ...renderCoverageSection(snapshot.coverage, {
      impressions: ti,
      minImpressions: config.minImpressions,
      opportunityCount: result.striking.length + result.content.length,
      listNotIndexed: false,
    })
  );
  lines.push(...renderAbsorbCandidates(result));
  return lines;
}

// geoHistory：近期已完成的 CitationBatchJob（由新到舊），供 GEO 趨勢與前後期比較。
export function renderReport(bySite, skippedSites, config, latestGeoJob, geoHistory = []) {
  const lines = [];
  lines.push('# 潤讀成長機會週報');
  lines.push('');
  lines.push(
    `_產生於 ${new Date().toISOString().slice(0, 10)}・資料源：Google Search Console（${bySite.map((s) => s.site.label).join('、')}）_`
  );
  lines.push('');
  lines.push(
    `門檻：最低曝光 ${config.minImpressions} 次。以下建議皆為規則式分析結果，需人工判斷後執行。` +
      '每站先列收錄進度（Google 收了幾頁），再列 SEO 三層機會分析。' +
      (latestGeoJob
        ? '文末另有 GEO（AI 引用能見度）章節。'
        : 'GEO AI 知識能見度：UNKNOWN／本期無已完成批次；未測不代表未被引用。')
  );
  lines.push('');

  // GEO 沒被引用的原因（決策摘要與 GEO 章節共用）：收錄狀態與頁面曝光取自各站本期快照。
  const geoResults = latestGeoJob?.resultsJson;
  const citationQueries = config.citationQueries ?? [];
  const pageIndex = buildPageIndex(bySite.map((s) => s.snapshot));
  const diagnoses =
    geoResults?.method === 'grounded'
      ? diagnoseQueries(geoResults.perQuery, citationQueries, { pageIndex, categories: config.citationSourceCategories ?? [] })
      : [];
  lines.push(...renderDecisionSummary(buildDecisions(bySite, config, { diagnoses })));

  const freshest = freshestEndDate(bySite.map((s) => s.snapshot.endDate));
  for (const { site, snapshot, result, serpSnapshot, signals } of bySite) {
    if (isObservationOnly(site.site, config)) {
      lines.push(...renderObservationSiteSection(site, snapshot, result, config, freshest));
    } else {
      lines.push(...renderSiteSection(site, snapshot, result, config, serpSnapshot, signals, freshest));
    }
    lines.push('---');
    lines.push('');
  }

  if (skippedSites.length > 0) {
    lines.push(
      `_本期未涵蓋：${skippedSites.map((s) => s.label).join('、')}（尚未取得 GSC 存取權限或無快照，權限到位後執行 npm run growth:refresh 即可補上）_`
    );
    lines.push('');
  }

  if (latestGeoJob) {
    // fan-out 子搜尋比對用：任一站在 GSC 有曝光的搜尋詞都算潤讀有承接。
    const gscQueries = bySite.flatMap((s) => (s.snapshot.rawRows?.byQuery ?? []).map((r) => r.query));
    lines.push(
      ...renderGeoSection(latestGeoJob, {
        history: geoHistory,
        categories: config.citationSourceCategories ?? [],
        gscQueries,
        queries: citationQueries,
        pageIndex,
      })
    );
  }

  return lines.join('\n');
}

async function main() {
  const config = loadGrowthConfig();
  const sites = loadGrowthSites();
  const prisma = new PrismaClient();

  try {
    const bySite = [];
    const skippedSites = [];
    for (const site of sites) {
      const snapshot = await prisma.growthSnapshot.findFirst({
        where: { site: site.site },
        orderBy: { endDate: 'desc' },
      });
      if (!snapshot) {
        // 寬容處理：缺哪站列哪站，不因單站尚未取得 GSC 權限而擋住整份週報
        // （2026-09-04 決定，見 docs/growth-weekly-report-migration.md）。
        console.warn(`⚠️  找不到 ${site.label}（${site.site}）的 GrowthSnapshot，本期週報將略過此站。`);
        skippedSites.push(site);
        continue;
      }
      const result = classify(snapshot.rawRows, config);
      // 選配：同一站、同一區間若已跑過 SERP 查證（npm run growth:serp）就撈來合併；
      // 沒有就是 undefined，renderSiteSection 會落回純 GSC 版本，不擋整份週報。
      const serpSnapshot = await prisma.serpSnapshot.findUnique({
        where: { site_endDate: { site: site.site, endDate: snapshot.endDate } },
      });

      // 前一份快照：同站依 endDate 排序，取本期之前最近的一份（供下滑警示比較用）。
      const prevSnapshot = await prisma.growthSnapshot.findFirst({
        where: { site: site.site, endDate: { lt: snapshot.endDate } },
        orderBy: { endDate: 'desc' },
      });
      const experiments = await prisma.experiment.findMany({
        where: { site: site.site },
        orderBy: { createdAt: 'asc' },
      });
      // 互搶候選的頁面先查一跳轉址：搬站後新舊網址並存不算互搶。查不到就照原判斷。
      const rawCannibals = findCannibalization(snapshot.rawRows, config);
      const redirects = await resolveRedirects(rawCannibals.flatMap((c) => c.pages.map((p) => p.page)));
      const { cannibals, migrations } = splitRedirectCannibals(rawCannibals, redirects);
      const signals = {
        declines: findDeclines(snapshot.rawRows, prevSnapshot ? prevSnapshot.rawRows : null, config),
        cannibals,
        migrations,
        hasPrevSnapshot: Boolean(prevSnapshot),
        experiments,
      };

      bySite.push({ site, snapshot, result, serpSnapshot, signals });
      console.log(
        `${site.label}：臨門一腳 ${result.striking.length}　點擊落差 ${result.ctrGap.length}　內容缺口 ${result.content.length}`
      );
    }

    if (bySite.length === 0) {
      throw new Error('所有站都沒有 GrowthSnapshot，請先執行 npm run growth:ingest');
    }

    // Phase 4：撿最新一筆已完成的 GEO citation batch job（若有）。查無資料是
    // 正常情況（Phase 4 尚未跑過、或本週還在等 batch job 完成），不當成錯誤。
    // 多撈幾期供 GEO 章節畫趨勢、比較前後期引用變化。
    const geoHistory = await prisma.citationBatchJob.findMany({
      where: { status: 'completed' },
      orderBy: { completedAt: 'desc' },
      take: 8,
    });
    const latestGeoJob = geoHistory[0] ?? null;

    const report = renderReport(bySite, skippedSites, config, latestGeoJob, geoHistory);
    const endDate = bySite.reduce((max, s) => (s.snapshot.endDate > max ? s.snapshot.endDate : max), bySite[0].snapshot.endDate);
    const startDate = bySite.reduce((min, s) => (s.snapshot.startDate < min ? s.snapshot.startDate : min), bySite[0].snapshot.startDate);

    if (process.argv.includes('--dry-run')) {
      console.log(report);
      return;
    }
    await prisma.growthReport.upsert({
      where: { endDate },
      create: { id: `report-${endDate}`, startDate, endDate, markdown: report },
      update: { startDate, markdown: report },
    });

    console.log(`\n✅ 週報已寫入 GrowthReport（endDate=${endDate}）`);
  } finally {
    await prisma.$disconnect();
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) main().catch((e) => {
  console.error('\n❌ analyze 失敗：', e.message);
  process.exit(1);
});
