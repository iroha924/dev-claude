#!/usr/bin/env node
// 検索の精度を測る。目視ではなく、正解が分かる質問で数える。
//
// 測るのは recall@k（正解が上位 k に入った割合）と MRR（正解の順位の逆数の平均）。
// 方式を変えて同じ質問に当て、どれが効いてどれが効かないかを出す。

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadEnv, connect, embed, vec } from '../lib/db.mjs';
// **出荷している labelOf をそのまま使う。**eval 側で別の札を定義すると、
// 測っているのは出荷していない経路になる。
import { labelOf, search } from '../lib/search.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const { cases } = JSON.parse(fs.readFileSync(path.join(HERE, 'retrieval.json'), 'utf8'));
const env = loadEnv(process.cwd());
// iterative_scan は connect() がセッションへ入れる。ここで足すと、
// 本番と違う設定で測ることになる（実際に食い違っていた）。
const c = await connect(env);

const K = 5, POOL = 30;

async function vectorSearch(qv, limit, filter = '') {
  const r = await c.query(
    `select key, kind, subkind, polarity, text, coalesce(attrs->>'whyNot', attrs->>'context','') ex,
            (embedding <#> $1::extensions.vector) * -1 as score
     from node where deleted_at is null ${filter}
     order by embedding <#> $1::extensions.vector limit ${limit}`, [vec(qv)]);
  return r.rows;
}

// 日本語の語彙検索。ベクトルが苦手な「固有の語の完全一致」を埋める。
//
// **質問文をそのまま渡してはいけない。**`&@~` は文全体を 1 つのクエリ式として扱うので、
// 「ドキュメントに使ってはいけない記号は？」を投げると 0 件になる（実測）。
// 語に割ってから OR で繋ぐ。
function terms(q) {
  return (q.match(/[A-Za-z][A-Za-z0-9_.-]{2,}|[ぁ-んァ-ヴー]{2,}|[一-龠]{2,}|[ァ-ヴー]{2,}/g) || [])
    // 助詞や汎用語だけになった語は落とす。全体に当たって順位を壊す。
    .filter((t) => !['ため','こと','もの','とき','など','これ','それ','どこ','どれ','なに','いけない','ある','する','どう','やる','決めた','使って'].includes(t))
    .slice(0, 8);
}

async function lexicalSearch(q, limit, filter = '') {
  const ts = terms(q);
  if (ts.length === 0) return [];
  const expr = ts.map((t) => JSON.stringify(t)).join(' OR ');
  const r = await c.query(
    `select key, kind, subkind, polarity, text, coalesce(attrs->>'whyNot', attrs->>'context','') ex,
            pgroonga_score(tableoid, ctid) as score
     from node where deleted_at is null and text &@~ $1 ${filter}
     order by score desc limit ${limit}`, [expr]);
  return r.rows;
}

// Reciprocal Rank Fusion。スコアの尺度が違う 2 つを混ぜる標準的な方法。
function rrf(lists, k = 60) {
  const acc = new Map();
  for (const list of lists) {
    list.forEach((row, i) => {
      const cur = acc.get(row.key) || { row, s: 0 };
      cur.s += 1 / (k + i + 1);
      acc.set(row.key, cur);
    });
  }
  return [...acc.values()].sort((a, b) => b.s - a.s).map((x) => x.row);
}

// 再ランクへ渡す本文に**極性を前置きする**。
// 実測: 素の本文だけを渡すと、「自動発火する？」に対して棄却された案『自動発火もさせる』が
// 1 位に来た。文字面は近いが意味は真逆で、再ランクにはそれを見分ける手がかりが無い。
const POLARITY_PREFIX = {
  do: '【採用した決定】', dont: '【採用しなかった／やらないと決めた】', na: '',
};
const KIND_PREFIX = {
  'option/rejected': '【棄却した案】', 'option/chosen': '【採用した案】',
  'event/dead_end': '【試して駄目だった】', 'event/debt': '【意図して残した負債】',
  'boundary/non-goal': '【やらないこと】', 'boundary/constraint': '【変えてはいけない制約】',
};
const label = (x) => KIND_PREFIX[`${x.kind}/${x.subkind}`] || POLARITY_PREFIX[x.polarity] || '';

async function rerank(q, rows, topK, model = 'rerank-3') {
  if (rows.length === 0) return rows;
  const docs = rows.map((x) => (label(x) + x.text + (x.ex ? ' — ' + x.ex : '')).slice(0, 1500));
  const res = await fetch('https://api.voyageai.com/v1/rerank', {
    method: 'POST',
    headers: { 'content-type': 'application/json', authorization: `Bearer ${env.VOYAGE_API_KEY}` },
    body: JSON.stringify({ model, query: q, documents: docs, top_k: Math.min(topK, rows.length) }),
  });
  if (!res.ok) throw new Error(`rerank ${res.status}: ${(await res.text()).slice(0, 200)}`);
  const j = await res.json();
  return j.data.map((d) => rows[d.index]);
}

const strategies = {
  'ベクトルのみ':            async (q, qv) => (await vectorSearch(qv, K)),
  '語彙のみ(pgroonga)':      async (q) => (await lexicalSearch(q, K)),
  'ハイブリッド(RRF)':       async (q, qv) => rrf([await vectorSearch(qv, POOL), await lexicalSearch(q, POOL)]).slice(0, K),
  'ベクトル+rerank-3':       async (q, qv) => rerank(q, await vectorSearch(qv, POOL), K),
  'ハイブリッド+rerank-3':   async (q, qv) => rerank(q, rrf([await vectorSearch(qv, POOL), await lexicalSearch(q, POOL)]).slice(0, POOL), K),
  'ハイブリッド+rerank-2.5': async (q, qv) => rerank(q, rrf([await vectorSearch(qv, POOL), await lexicalSearch(q, POOL)]).slice(0, POOL), K, 'rerank-2.5'),
  // **出荷している関数そのものを測る。**上の系列は eval が組み立てた経路であって、
  // MCP が実際に呼ぶものではない。順位の比較には使えるが、水準はこちらでしか分からない。
  '出荷: search()': async (q, _qv) => (await search(c, env, { question: q, limit: K })).rows,
  // 出荷時に掛かるフィルタ付き。否定形の 6 問はこの経路で引かれる。
  '出荷: dont 絞り込み': async (q, _qv, cs) =>
    (await search(c, env, cs.kind === '否定形'
      ? { question: q, limit: K, polarity: 'dont' }
      : { question: q, limit: K })).rows,
};

const results = {};
const perCase = {};
for (const [name, fn] of Object.entries(strategies)) {
  let hit1 = 0, hitK = 0, mrrSum = 0, ms = 0;
  for (const cs of cases) {
    const [qv] = await embed(env, [cs.q], 'query');
    const t0 = Date.now();
    const rows = await fn(cs.q, qv, cs);
    ms += Date.now() - t0;
    const idx = rows.findIndex((r) => cs.expect.includes(r.key));
    if (idx === 0) hit1++;
    if (idx >= 0 && idx < K) { hitK++; mrrSum += 1 / (idx + 1); }
    (perCase[cs.q] ||= {})[name] = idx < 0 ? '—' : idx + 1;
  }
  const n = cases.length;
  results[name] = {
    'top1': (hit1 / n * 100).toFixed(0) + '%',
    [`recall@${K}`]: (hitK / n * 100).toFixed(0) + '%',
    MRR: (mrrSum / n).toFixed(3),
    '平均ms': Math.round(ms / n),
  };
}

console.log(`質問 ${cases.length} 件 / node ${(await c.query('select count(*)::int n from node where deleted_at is null')).rows[0].n} 件\n`);
console.table(results);

console.log('\n=== 種別ごとの recall@5 ===');
const byKind = {};
for (const cs of cases) {
  for (const name of Object.keys(strategies)) {
    const r = perCase[cs.q][name];
    ((byKind[cs.kind] ||= {})[name] ||= { hit: 0, n: 0 });
    byKind[cs.kind][name].n++;
    if (r !== '—') byKind[cs.kind][name].hit++;
  }
}
const kindTable = {};
for (const [k, v] of Object.entries(byKind)) {
  kindTable[k] = Object.fromEntries(Object.entries(v).map(([n, x]) => [n, `${x.hit}/${x.n}`]));
}
console.table(kindTable);

console.log('\n=== 外した質問（最良の方式でも上位 5 に入らなかったもの）===');
const best = 'ハイブリッド+rerank-3';
let missed = 0;
for (const cs of cases) {
  if (perCase[cs.q][best] === '—') { console.log(`  [${cs.kind}] ${cs.q}\n      期待: ${cs.expect.join(', ')}`); missed++; }
}
if (missed === 0) console.log('  無し');

await c.end();
