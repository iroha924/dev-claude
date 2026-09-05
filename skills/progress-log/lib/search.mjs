// ナレッジの検索。
//
// 再ランクを掛ける理由は「測って良かったから」ではない。**質問 20 件では方式の差が
// 偶然と区別できない**（top1 15/20 対 19/20、McNemar の完全検定で p = 0.125）。
// 採る根拠は、機構として説明でき、害が無いこと — 素の本文だけを渡すと
// 「自動発火する？」に対して棄却された案『自動発火もさせる』が 1 位に来た。
// 文字面は近いが意味は真逆で、再ランクにはそれを見分ける手がかりが無い。だから札を前置きする。
//
// ハイブリッド（pgroonga との融合）を入れないのも同じ理由で、効果を測れていないものを足さない。
// 索引は残してあるので、データが増えたら測り直せる。
//
// recall@5 が 20/20 なのはベクトルのみでも同じで、方式に依存しない。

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
    `select distinct m2.scope_id::int as scope_id from group_member m1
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
  const { question, scopeIds, polarity, kinds, limit = 5, pool = 30, rerankModel = 'rerank-3', queryVector } = o;

  const where = ['n.deleted_at is null'];
  const params = [];
  const qv = queryVector ?? (await embed(env, [question], 'query'))[0];
  params.push(vec(qv));
  // 空配列は「全部見る」ではなく「どれも見ない」。未登録のディレクトリで
  // 無関係なプロジェクトの決定が出るのを防ぐ。null / undefined のときだけ絞らない。
  if (Array.isArray(scopeIds)) { params.push(scopeIds); where.push(`n.scope_id = any($${params.length})`); }
  if (polarity) { params.push(polarity); where.push(`n.polarity = $${params.length}`); }
  if (kinds?.length) { params.push(kinds); where.push(`n.kind = any($${params.length})`); }

  const r = await client.query(
    // bigint は node-postgres が文字列で返す。呼び出し側は数値の配列と突き合わせるので、
    // ここで数値へ寄せないと includes が常に外れる。
    `select n.id, n.key, n.kind, n.subkind, n.polarity, n.status, n.at, n.text,
            n.scope_id::int as scope_id,
            (n.embedding <#> $1::extensions.vector) * -1 as score,
            coalesce(n.attrs->>'whyNot', n.attrs->>'context', '') as ex,
            n.attrs, r.id as record_id, r.title as record_title, s.label as scope_label
     from node n
     join record r on r.id = n.record_id
     join scope  s on s.id = n.scope_id
     where ${where.join(' and ')}
     order by n.embedding <#> $1::extensions.vector
     limit ${pool}`, params);
  if (r.rows.length === 0) return { rows: [], queryVector: qv, topScore: null };
  // 距離の昇順で並べているので先頭が最も近い。再ランク後の順序ではなく、素の近さを取る。
  const topScore = r.rows[0].score;

  const docs = r.rows.map((x) => (labelOf(x) + x.text + (x.ex ? ' — ' + x.ex : '')).slice(0, 1500));
  const res = await fetch('https://api.voyageai.com/v1/rerank', {
    method: 'POST',
    headers: { 'content-type': 'application/json', authorization: `Bearer ${env.VOYAGE_API_KEY}` },
    body: JSON.stringify({ model: rerankModel, query: question, documents: docs, top_k: Math.min(limit, docs.length) }),
  });
  // 再ランクが落ちても検索は返す。ベクトルだけでも recall@5 は 20/20 だった。
  if (!res.ok) return { rows: r.rows.slice(0, limit).map((x) => ({ ...x, relevance: null })), queryVector: qv, topScore };
  const j = await res.json();
  return { rows: j.data.map((d) => ({ ...r.rows[d.index], relevance: d.relevance_score })), queryVector: qv, topScore };
}

/**
 * 指定した範囲の**外**に、見るべき記録があるかを調べる。
 * 返すのは**どの作業場所にあるか**だけで、中身は返さない（ノイズを持ち込まないため）。
 * 束ね忘れに気付くのに要るのは件数ではなく、どこと束ねるべきかの名前である。
 *
 * floor には範囲内の最上位スコアを渡す。**絶対値の閾値を持たない。**
 * このコーパスでは当たりのスコアの下限（0.307）と外れの中央（0.311）が重なっており、
 * 定数で線を引くと当たりを落とすか外れを全部数えるかのどちらかになる（実測）。
 * 範囲内が空で比べる相手が無いときだけ、最も近い数件の場所をそのまま示す。
 */
export async function outsideScopes(client, queryVector, scopeIds, { polarity, kinds, floor = null } = {}) {
  if (!Array.isArray(scopeIds) || scopeIds.length === 0) return [];
  const params = [vec(queryVector), scopeIds];
  const where = ['n.deleted_at is null', 'not (n.scope_id = any($2))'];
  if (polarity) { params.push(polarity); where.push(`n.polarity = $${params.length}`); }
  if (kinds?.length) { params.push(kinds); where.push(`n.kind = any($${params.length})`); }
  const r = await client.query(
    `select s.label, (n.embedding <#> $1::extensions.vector) * -1 as score
     from node n join scope s on s.id = n.scope_id
     where ${where.join(' and ')}
     order by n.embedding <#> $1::extensions.vector
     limit 30`, params);
  const hits = floor === null ? r.rows.slice(0, 5) : r.rows.filter((x) => x.score > floor);
  return [...new Set(hits.map((x) => x.label))].slice(0, 3);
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
       -- LIKE を使わない。アンダースコアは LIKE では任意の 1 文字なので、
       -- a_c.js が abc.js:1 に当たる（実測で確認）。このリポジトリはアンダースコアを
       -- 含むファイル名だらけなので実害が出る。行番号は取り込み時に落としているので、
       -- そもそも完全一致で足りる。
       and ref.key = $1
       and n.deleted_at is null
       and n.polarity = 'dont'
       ${Array.isArray(scopeIds) ? 'and n.scope_id = any($2)' : ''}
     order by n.at desc nulls last
     limit 5`,
    Array.isArray(scopeIds) ? [filePath, scopeIds] : [filePath]);
  return r.rows;
}
