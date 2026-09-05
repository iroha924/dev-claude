// ナレッジの検索。**測って決めた形をここに固定する。**
//
// 実測（記録 1 本 / node 127 件 / 質問 20 件）:
//   ベクトルのみ                  top1 75% / recall@5 100% / MRR 0.846 / 18ms
//   語彙のみ (pgroonga)           top1 55% / recall@5  75% / MRR 0.622 / 18ms
//   ハイブリッド (RRF)            top1 80% / recall@5  95% / MRR 0.854 / 35ms
//   ベクトル + rerank + 極性      top1 95% / recall@5 100% / MRR 0.967 / 240ms  ← これを採る
//
// ハイブリッドは上乗せが無かったので入れない。効果を測れていないものを足さない。
// pgroonga の索引は残してあるので、データが増えたら測り直せる。

import { embed, vec } from './db.mjs';

// 再ランクへ渡す本文に前置きする札。
// 実測: 素の本文だけを渡すと「自動発火する？」に対して棄却された案『自動発火もさせる』が
// 1 位に来た。文字面は近いが意味は真逆で、再ランクにはそれを見分ける手がかりが無い。
// 前置きを入れたら recall@5 が 95% → 100%、MRR が 0.917 → 0.967 になった。
const LABEL = {
  'option/rejected': '【棄却した案】',
  'option/chosen': '【採用した案】',
  'event/dead_end': '【試して駄目だった】',
  'event/debt': '【意図して残した負債。直しにいかない】',
  'boundary/non-goal': '【やらないと決めたこと】',
  'boundary/constraint': '【変えてはいけない制約】',
  'decision/null': '【採用した決定】',
  'verification/null': '【検証】',
  'question/null': '【未解決の問い】',
};
export const labelOf = (r) => LABEL[`${r.kind}/${r.subkind}`] ?? LABEL[`${r.kind}/null`] ?? '';

/** そのスコープが属する束の全スコープ。束ねられていなければ自分だけ。 */
export async function scopeFamily(client, scopeId) {
  const r = await client.query(
    `select distinct m2.scope_id from group_member m1
     join group_member m2 on m2.group_id = m1.group_id
     where m1.scope_id = $1`, [scopeId]);
  const ids = r.rows.map((x) => x.scope_id);
  return ids.length ? ids : [scopeId];
}

/**
 * @param {object} o
 * @param {string} o.question            自然文
 * @param {number[]} [o.scopeIds]        絞る範囲。省略で全部
 * @param {'do'|'dont'} [o.polarity]     「触ってはいけない」だけを引くときに使う
 * @param {string[]} [o.kinds]           decision / event / option / boundary / verification / question
 * @param {number} [o.limit]             返す件数
 */
export async function search(client, env, o) {
  const { question, scopeIds, polarity, kinds, limit = 5, pool = 30, rerankModel = 'rerank-3' } = o;

  // 絞り込みが効くと HNSW の結果が LIMIT を下回る。既定 off のままだと「無い」という顔で返る。
  await client.query('set local hnsw.iterative_scan = relaxed_order');

  const where = ['n.deleted_at is null'];
  const params = [];
  const [qv] = await embed(env, [question], 'query');
  params.push(vec(qv));
  if (scopeIds?.length) { params.push(scopeIds); where.push(`n.scope_id = any($${params.length})`); }
  if (polarity) { params.push(polarity); where.push(`n.polarity = $${params.length}`); }
  if (kinds?.length) { params.push(kinds); where.push(`n.kind = any($${params.length})`); }

  const r = await client.query(
    `select n.id, n.key, n.kind, n.subkind, n.polarity, n.status, n.at, n.text,
            coalesce(n.attrs->>'whyNot', n.attrs->>'context', '') as ex,
            n.attrs, r.id as record_id, r.title as record_title, s.label as scope_label
     from node n
     join record r on r.id = n.record_id
     join scope  s on s.id = n.scope_id
     where ${where.join(' and ')}
     order by n.embedding <#> $1::extensions.vector
     limit ${pool}`, params);
  if (r.rows.length === 0) return [];

  const docs = r.rows.map((x) => (labelOf(x) + x.text + (x.ex ? ' — ' + x.ex : '')).slice(0, 1500));
  const res = await fetch('https://api.voyageai.com/v1/rerank', {
    method: 'POST',
    headers: { 'content-type': 'application/json', authorization: `Bearer ${env.VOYAGE_API_KEY}` },
    body: JSON.stringify({ model: rerankModel, query: question, documents: docs, top_k: Math.min(limit, docs.length) }),
  });
  // 再ランクが落ちても検索は返す。ベクトルだけでも recall@5 は 100% だった。
  if (!res.ok) return r.rows.slice(0, limit).map((x) => ({ ...x, relevance: null }));
  const j = await res.json();
  return j.data.map((d) => ({ ...r.rows[d.index], relevance: d.relevance_score }));
}

/**
 * これから触るファイルについて「触らない」と決めた記録を引く。
 * **意味の推論をしない。パスの完全一致だけ。**
 * 判定対象が有限で、塞がずに情報を足すだけなので、フックに置ける形になっている。
 */
export async function whatAboutPath(client, filePath, scopeIds) {
  const r = await client.query(
    `select distinct n.key, n.kind, n.subkind, n.polarity, n.text,
            coalesce(n.attrs->>'whyNot', n.attrs->>'context','') as ex,
            rec.id as record_id, s.label as scope_label, n.at
     from ref
     join ref_link  l  on l.ref_id = ref.id
     join node      n  on n.id = l.node_id
     join record    rec on rec.id = n.record_id
     join scope     s  on s.id = n.scope_id
     where ref.kind = 'file'
       and (ref.key = $1 or ref.key like $1 || ':%')   -- path と path:line の両方
       and n.deleted_at is null
       and n.polarity = 'dont'
       ${scopeIds?.length ? 'and n.scope_id = any($2)' : ''}
     order by n.at desc nulls last
     limit 5`,
    scopeIds?.length ? [filePath, scopeIds] : [filePath]);
  return r.rows;
}
