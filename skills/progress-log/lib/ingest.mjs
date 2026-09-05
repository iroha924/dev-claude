// IR を DB へ取り込む。
//
// 何を列にして何を JSONB に入れるかの規則:
//   列   = WHERE / ORDER BY / JOIN / 一意制約 に現れるもの
//   JSONB = 取り出して人か LLM が読むだけのもの
//
// polarity（極性）を列に出すのが要点。「触ると決めた」と「触らないと決めた」は
// 埋め込み空間でほぼ同じ位置に来るので、否定形の検索はベクトルでは当たらない。
// 取り込み時に機械が決めて列に入れる。

import crypto from 'node:crypto';
import { embed, vec } from './db.mjs';

const sha = (s) => crypto.createHash('sha256').update(String(s)).digest('hex');
const arr = (v) => (Array.isArray(v) ? v : []);

/** 極性は宣言させない。種別と場所から決まる。 */
function polarityOf(kind, subkind) {
  if (kind === 'boundary') return 'dont';                 // nonGoals / constraints
  if (kind === 'option') return subkind === 'chosen' ? 'do' : 'dont';
  if (kind === 'event' && subkind === 'dead_end') return 'dont';
  if (kind === 'event' && subkind === 'debt') return 'dont';   // 直しにいかない
  if (kind === 'decision') return 'do';
  return 'na';
}

/** 埋め込みに渡す本文。**周りの文脈を前置きする。**
 *  チャンクだけでは「どの作業のいつの話か」が失われる。
 *  この IR は repo / 種別 / 時刻を構造として持っているので、推測せずに付けられる。 */
function embedText(ir, n) {
  const head = [ir.meta.title, n.kindLabel].filter(Boolean).join(' / ');
  return `${head}\n${n.text}${n.extra ? `\n${n.extra}` : ''}`;
}

const KIND_LABEL = {
  decision: '意思決定', option: '検討した案', event: '経過',
  verification: '検証', question: '未解決の問い', boundary: '境界',
};

/** IR を node の平たい配列へ落とす。 */
export function flatten(ir) {
  const out = [];
  const push = (o) => out.push({ ...o, kindLabel: KIND_LABEL[o.kind] });

  for (const b of arr(ir.background?.nonGoals)) {
    push({ kind: 'boundary', subkind: 'non-goal', key: `non-goal:${sha(b).slice(0, 8)}`, text: b, at: ir.meta.created });
  }
  for (const b of arr(ir.background?.constraints)) {
    push({ kind: 'boundary', subkind: 'constraint', key: `constraint:${sha(b).slice(0, 8)}`, text: b, at: ir.meta.created });
  }
  for (const d of arr(ir.decisions)) {
    push({
      kind: 'decision', key: d.id, text: d.decision, at: d.at, status: d.status,
      extra: d.context,
      attrs: { context: d.context, confirmation: d.confirmation, consequences: d.consequences, supersededBy: d.supersededBy },
      evidence: d.evidence,
    });
    arr(d.options).forEach((o, i) => {
      push({
        kind: 'option', subkind: o.chosen ? 'chosen' : 'rejected',
        key: `${d.id}:${i}`, parentKey: d.id, ordinal: i,
        text: o.option, at: d.at,
        extra: o.whyNot,
        attrs: { whyNot: o.whyNot ?? null, chosen: Boolean(o.chosen) },
      });
    });
  }
  for (const e of arr(ir.events)) {
    push({
      kind: 'event', subkind: e.kind, key: e.id, text: e.text, at: e.at,
      confidence: e.confidence, attrs: {}, evidence: e.evidence,
    });
  }
  for (const v of arr(ir.verification)) {
    push({
      kind: 'verification', key: v.id, text: v.what, at: v.at, status: v.result,
      extra: [v.cmd, v.output, v.whyNotRun].filter(Boolean).join('\n'),
      attrs: { cmd: v.cmd ?? null, output: v.output ?? null, whyNotRun: v.whyNotRun ?? null, verifies: v.verifies ?? null },
      evidence: v.evidence,
    });
  }
  for (const q of arr(ir.openQuestions)) {
    push({
      kind: 'question', key: q.id, text: q.q, at: q.at,
      status: q.blocking ? 'blocking' : 'open',
      attrs: { who: q.who, when: q.when, blocking: Boolean(q.blocking) },
    });
  }
  for (const n of out) {
    n.polarity = polarityOf(n.kind, n.subkind);
    n.contentHash = sha(`${n.kind}|${n.text}|${n.extra ?? ''}`);
  }
  return out;
}

export async function ingest(client, env, ir, scopeId, { onProgress } = {}) {
  const nodes = flatten(ir);
  const say = (m) => onProgress?.(m);

  await client.query('begin');
  try {
    // 記録。raw を持つので、投影はいつでも作り直せる。
    const recEmbed = (await embed(env, [[ir.meta.title, ir.background?.problem, ir.background?.goal].filter(Boolean).join('\n')], 'document'))[0];
    await client.query(
      `insert into record (id, scope_id, schema_ver, title, status, branch, hosts, problem, goal,
                           current_at, current_text, phases, next, created_at, updated_at, raw, raw_hash, embedding)
       values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18)
       on conflict (id) do update set
         title=excluded.title, status=excluded.status, branch=excluded.branch, hosts=excluded.hosts,
         problem=excluded.problem, goal=excluded.goal, current_at=excluded.current_at,
         current_text=excluded.current_text, phases=excluded.phases, next=excluded.next,
         updated_at=excluded.updated_at, raw=excluded.raw, raw_hash=excluded.raw_hash,
         embedding=excluded.embedding, ingested_at=now()`,
      [ir.meta.id, scopeId, ir.schema, ir.meta.title, ir.meta.status, ir.meta.branch ?? null,
       arr(ir.meta.hosts), ir.background?.problem ?? '', ir.background?.goal ?? '',
       ir.current?.at ?? null, ir.current?.text ?? null,
       JSON.stringify(arr(ir.current?.phases)), JSON.stringify(arr(ir.next)),
       ir.meta.created, ir.meta.updated, JSON.stringify(ir), sha(JSON.stringify(ir)), vec(recEmbed)]);
    say(`record ${ir.meta.id}`);

    // 埋め込みは content_hash が変わったものだけ取り直す。
    const existing = new Map((await client.query(
      'select kind, key, content_hash, embedding is not null as has_emb from node where record_id=$1',
      [ir.meta.id])).rows.map((r) => [`${r.kind}|${r.key}`, r]));
    const need = nodes.filter((n) => {
      const e = existing.get(`${n.kind}|${n.key}`);
      return !e || e.content_hash !== n.contentHash || !e.has_emb;
    });
    say(`node ${nodes.length} 件 / 埋め込みを取り直す ${need.length} 件`);
    const vectors = need.length ? await embed(env, need.map((n) => embedText(ir, n)), 'document') : [];
    const byKey = new Map(need.map((n, i) => [`${n.kind}|${n.key}`, vectors[i]]));

    const idOf = new Map();
    for (const n of nodes) {
      const v = byKey.get(`${n.kind}|${n.key}`);
      const r = await client.query(
        `insert into node (record_id, scope_id, kind, key, ordinal, at, text, subkind, status,
                           polarity, confidence, attrs, content_hash, embed_text, embed_model, embedded_at, embedding)
         values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17)
         on conflict (record_id, kind, key) do update set
           ordinal=excluded.ordinal, at=excluded.at, text=excluded.text, subkind=excluded.subkind,
           status=excluded.status, polarity=excluded.polarity, confidence=excluded.confidence,
           attrs=excluded.attrs, content_hash=excluded.content_hash, deleted_at=null,
           embed_text=coalesce(excluded.embed_text, node.embed_text),
           embed_model=coalesce(excluded.embed_model, node.embed_model),
           embedded_at=coalesce(excluded.embedded_at, node.embedded_at),
           embedding=coalesce(excluded.embedding, node.embedding)
         returning id`,
        [ir.meta.id, scopeId, n.kind, n.key, n.ordinal ?? 0, n.at ?? null, n.text,
         n.subkind ?? null, n.status ?? null, n.polarity, n.confidence ?? null,
         JSON.stringify(n.attrs ?? {}), n.contentHash,
         v ? embedText(ir, n) : null, v ? 'voyage-4-large' : null, v ? new Date().toISOString() : null, vec(v)]);
      idOf.set(`${n.kind}|${n.key}`, r.rows[0].id);
    }

    // 親子（option → decision）
    for (const n of nodes.filter((x) => x.parentKey)) {
      await client.query('update node set parent_id=$1 where id=$2',
        [idOf.get(`decision|${n.parentKey}`), idOf.get(`${n.kind}|${n.key}`)]);
    }

    // 取り込みで消えた要素は墓標を立てる。id は再利用しない契約なので、消さずに残す。
    await client.query(
      `update node set deleted_at=now() where record_id=$1 and deleted_at is null
       and (kind, key) not in (select * from unnest($2::text[], $3::text[]))`,
      [ir.meta.id, nodes.map((n) => n.kind), nodes.map((n) => n.key)]);

    await client.query('commit');
    return { nodes: nodes.length, embedded: need.length };
  } catch (e) {
    await client.query('rollback');
    throw e;
  }
}
