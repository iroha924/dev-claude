// knowledge/ と帳簿を Supabase へ同期する。git が SSOT で、DB はその投影。
//
//   bun scripts/sync-to-db.mjs [--dry-run]   (パーサが Bun.YAML を使うので node では動かない)
//
// 差分だけ埋め込む: DB にある embed_input と比べて変わったチャンクだけ voyage に投げる。
// 初回は全件、以降は週次で数件になる。
import { execFileSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { createClient } from '@supabase/supabase-js'
import { z } from 'zod'
import { buildDocChunks, parseDocuments } from './parse-documents.mjs'
import { buildChunks, parseKnowledge, parseLedgers } from './parse-knowledge.mjs'

const DRY = process.argv.includes('--dry-run')
const REPO = new URL('..', import.meta.url).pathname

// --- 環境変数は起動時に検証する。実行途中で気付くより早い ---------------------
const Env = z.object({
  SUPABASE_URL: z.url(),
  SUPABASE_SECRET_KEY: z.string().min(20),
  VOYAGE_API_KEY: z.string().min(20),
})
// --dry-run では要求しない。DB と voyage に触らないのに資格情報を必須にすると、
// secrets を渡さない検証ステップが起動直後に落ち、パースにも zod 検証にも到達しないまま
// continue-on-error で緑になる(実測: sync.yml の「パースと検証」が毎回これで空振りしていた)。
const envParsed = Env.safeParse(process.env)
if (!DRY && !envParsed.success) {
  console.error('環境変数が足りません:')
  for (const i of envParsed.error.issues) console.error(`  ${i.path.join('.')}: ${i.message}`)
  console.error('\n.env.example を参照して .env を作るか、CI では secrets を設定すること。')
  process.exit(1)
}
const env = envParsed.data

// --dry-run は下の DRY ブロックで終了するので、db と voyage の呼び出しには到達しない。
const db = DRY
  ? null
  : createClient(env.SUPABASE_URL, env.SUPABASE_SECRET_KEY, {
      auth: { persistSession: false },
    })

// --- voyage -----------------------------------------------------------------
const EMBED_MODEL = 'voyage-4-large'
const EMBED_DIM = 1024 // DB の vector(1024) と一致していること

// voyage のレスポンスも境界なので検証する(外部 API は信頼しない)
const EmbedResponse = z.object({
  data: z.array(z.object({ index: z.number().int(), embedding: z.array(z.number()) })),
  usage: z.object({ total_tokens: z.number() }),
})

let tokensUsed = 0

async function embedBatch(texts) {
  const res = await fetch('https://api.voyageai.com/v1/embeddings', {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${env.VOYAGE_API_KEY}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      input: texts,
      model: EMBED_MODEL,
      // voyage が「Do not omit input_type」と明記している。保存側は document。
      // 同じ文でも query 指定と cosine 0.76 しか一致しない(2026-08-06 実測)。
      input_type: 'document',
    }),
  })
  if (!res.ok) {
    throw new Error(`voyage ${res.status}: ${(await res.text()).slice(0, 300)}`)
  }
  const parsed = EmbedResponse.safeParse(await res.json())
  if (!parsed.success) {
    throw new Error(`voyage のレスポンスが想定と違う: ${parsed.error.issues[0].message}`)
  }
  tokensUsed += parsed.data.usage.total_tokens

  // index 順に並べ直す(voyage は順序を保つと明記していないため)
  const sorted = [...parsed.data.data].sort((a, b) => a.index - b.index)
  for (const d of sorted) {
    if (d.embedding.length !== EMBED_DIM) {
      throw new Error(`次元が ${d.embedding.length} で ${EMBED_DIM} と違う`)
    }
  }
  return sorted.map((d) => d.embedding)
}

// --- 小道具 -----------------------------------------------------------------
const chunk = (arr, n) =>
  Array.from({ length: Math.ceil(arr.length / n) }, (_, i) => arr.slice(i * n, i * n + n))

function die(step, error) {
  console.error(`\n[${step}] 失敗: ${error.message ?? error}`)
  process.exit(1)
}

// 親テーブルの id を引くキー。生成箇所が 2 つに分かれると、見た目が同じで違う文字
// (2026-08-06 に NULL 文字が混入して item_id が全件 null になった)でも気付けない。
// 必ずこの関数を通す。
const itemKey = (o) => `${o.topic}\u001f${o.title}`
const docKey = (o) => `${o.file_path}\u001f${o.title}`

async function run(step, fn) {
  const { data, error } = await fn()
  if (error) die(step, error)
  return data
}

/**
 * チャンクを差分だけ埋め込んで upsert する。knowledge と documents で同じ手順なので共通化。
 * @param {{table: string, parentKey: string, wanted: object[], label: string}} spec
 */
async function syncChunks({ table, parentKey, wanted, label }) {
  const existing = await run(`${table} 既存の取得`, () =>
    db.from(table).select(`${parentKey},seq,embed_input`),
  )
  const seen = new Map(existing.map((c) => [`${c[parentKey]} ${c.seq}`, c.embed_input]))
  const changed = wanted.filter((c) => seen.get(`${c[parentKey]} ${c.seq}`) !== c.embed_input)
  console.log(`${label}: ${wanted.length} 件中 ${changed.length} 件が新規または変更`)

  for (const batch of chunk(changed, 100)) {
    const vectors = await embedBatch(batch.map((c) => c.embed_input)).catch((e) => die('voyage', e))
    const rows = batch.map((c, i) => ({ ...c, embedding: JSON.stringify(vectors[i]) }))
    await run(`${table} upsert`, () =>
      db.from(table).upsert(rows, { onConflict: `${parentKey},seq` }),
    )
    console.log(`  ${rows.length} 件を埋め込み・保存`)
  }

  // 親の中で減った seq を消す(箇条書きや段落が減ったとき)
  const wantedKeys = new Set(wanted.map((c) => `${c[parentKey]} ${c.seq}`))
  const orphans = existing.filter((c) => !wantedKeys.has(`${c[parentKey]} ${c.seq}`))
  for (const o of orphans) {
    await run(`${table} 余分なチャンクの削除`, () =>
      db.from(table).delete().eq(parentKey, o[parentKey]).eq('seq', o.seq),
    )
  }
  if (orphans.length) console.log(`  減った ${orphans.length} 件を削除`)
}

/** 親テーブルから git に無い行を消す。in 句は配列で渡してエスケープをライブラリに任せる。 */
async function deleteStale(table, column, keepValues) {
  const keep = new Set(keepValues)
  const all = await run(`${table} 既存キーの取得`, () => db.from(table).select(column))
  const stale = all.map((r) => r[column]).filter((v) => !keep.has(v))
  if (stale.length) {
    await run(`${table} 差分削除`, () => db.from(table).delete().in(column, stale))
    console.log(`  ${table}: git に無い ${stale.length} 件を削除`)
  }
}

// --- 本体 -------------------------------------------------------------------
const k = parseKnowledge()
const l = parseLedgers()
const d = parseDocuments()
const problems = [...k.problems, ...l.problems, ...d.problems]

console.log(
  `knowledge ${k.items.length} 項目 / documents ${d.docs.length} 節 / timeline ${l.timeline.length} / proposals ${l.proposals.length} / scorecards ${l.scorecards.length} / freshness ${l.freshness.length}`,
)

// 規約違反があっても他は同期する。ただし終了コードは非ゼロにして CI を赤くする。
if (problems.length) {
  console.warn(`\n規約違反 ${problems.length} 件 (該当項目はスキップする):`)
  for (const p of problems) console.warn(`  ${p.where}「${p.title}」\n    → ${p.reason}`)
}

if (DRY) {
  const chunks = k.items.flatMap(buildChunks)
  console.log(
    `\n--dry-run: チャンク ${chunks.length} 件を生成した。DB と voyage には触っていない。`,
  )
  process.exit(problems.length ? 1 : 0)
}

// 1. knowledge_items を upsert し、id を得る
const itemRows = k.items.map(({ bullets, ...row }) => row)
const items = await run('knowledge_items upsert', () =>
  db
    .from('knowledge_items')
    .upsert(itemRows, { onConflict: 'topic,title' })
    .select('id,topic,title'),
)
const idOf = new Map(items.map((r) => [itemKey(r), r.id]))
console.log(`\nknowledge_items: ${items.length} 件を upsert`)

// 2. git から消えた項目を DB から削除する(投影なので git に無いものは残さない)
//
// in 句を文字列で手組みしない。`.not('id','in',"(1,2,3)")` は空配列で `in ()` になって
// 構文エラーになり、値に区切り文字が入るとエスケープも自前になる。
// 既存 id を取ってから差分を配列で渡し、エスケープはライブラリに任せる。
const keepIds = new Set(idOf.values())
const allIds = await run('既存項目の id 取得', () => db.from('knowledge_items').select('id'))
const staleIds = allIds.map((r) => r.id).filter((id) => !keepIds.has(id))
if (staleIds.length) {
  await run('古い項目の削除', () => db.from('knowledge_items').delete().in('id', staleIds))
  console.log(`  git から消えた ${staleIds.length} 件を削除 (chunks は cascade)`)
}

// 3. knowledge のチャンクを差分だけ埋め込む
const wantedK = []
for (const item of k.items) {
  const item_id = idOf.get(itemKey(item))
  for (const c of buildChunks(item)) wantedK.push({ item_id, ...c })
}
await syncChunks({
  table: 'knowledge_chunks',
  parentKey: 'item_id',
  wanted: wantedK,
  label: 'knowledge_chunks',
})

// 4. documents (rules / README / CLAUDE.md / ルーティン) を同期する。
// knowledge に無い判断がここにある — README「フックを置かない方針」など。
const docs = await run('documents upsert', () =>
  db
    .from('documents')
    .upsert(d.docs, { onConflict: 'file_path,title' })
    .select('id,file_path,title'),
)
const docIdOf = new Map(docs.map((r) => [docKey(r), r.id]))
console.log(`documents: ${docs.length} 節を upsert`)
await deleteStale('documents', 'id', [...docIdOf.values()])

const wantedD = []
for (const doc of d.docs) {
  const document_id = docIdOf.get(docKey(doc))
  for (const c of buildDocChunks(doc)) wantedD.push({ document_id, ...c })
}
await syncChunks({
  table: 'document_chunks',
  parentKey: 'document_id',
  wanted: wantedD,
  label: 'document_chunks',
})

// 6. 帳簿。全置換ではなく upsert + 差分削除(履歴なので減ることは基本ない)
await run('timeline_items', () =>
  db.from('timeline_items').upsert(l.timeline, { onConflict: 'run_date,title' }),
)
await run('proposals', () =>
  db.from('proposals').upsert(l.proposals, { onConflict: 'proposed_on,title' }),
)
await run('scorecards', () =>
  db.from('scorecards').upsert(l.scorecards, { onConflict: 'scored_on,method,seq' }),
)
await run('freshness', () => db.from('freshness').upsert(l.freshness, { onConflict: 'path' }))

// freshness は監査対象の一覧そのものなので、対象から外れたパスは消す。
// ここも in 句を組まない: パスに `/` と `.` が入るため、文字列で組むと 36 件全消しになりうる。
const wantedPaths = new Set(l.freshness.map((f) => f.path))
const allPaths = await run('既存 freshness の取得', () => db.from('freshness').select('path'))
const stalePaths = allPaths.map((r) => r.path).filter((p) => !wantedPaths.has(p))
if (stalePaths.length) {
  await run('freshness の差分削除', () => db.from('freshness').delete().in('path', stalePaths))
  console.log(`  freshness から ${stalePaths.length} 件を削除`)
}
console.log('帳簿: timeline / proposals / scorecards / freshness を upsert')

// 7. claude/ 配下の原文。アプリで木構造をたどって読むためのもので、検索には使わない
// (検索の対象は documents 側の節)。git が追跡しているものだけを対象にするので、
// ファイルを追加すれば次の push で自動的に増える。
const files = execFileSync('git', ['-C', REPO, 'ls-files', 'claude/'], { encoding: 'utf8' })
  .split('\n')
  .filter(Boolean)
  .map((path) => {
    const content = readFileSync(join(REPO, path), 'utf8')
    return {
      path,
      ext: path.includes('.') ? path.split('.').pop() : '',
      // 文字数ではなくバイト数。表示で「重いファイル」を見分けるための値
      bytes: Buffer.byteLength(content, 'utf8'),
      content,
    }
  })
await run('repo_files upsert', () => db.from('repo_files').upsert(files, { onConflict: 'path' }))
await deleteStale(
  'repo_files',
  'path',
  files.map((f) => f.path),
)
console.log(
  `repo_files: ${files.length} ファイル (${Math.round(files.reduce((n, f) => n + f.bytes, 0) / 1024)} KB) を upsert`,
)

const cost = (tokensUsed / 1_000_000) * 0.12 // voyage-4-large は $0.12 / 1M tokens
console.log(`\nvoyage 消費トークン: ${tokensUsed.toLocaleString()} (約 $${cost.toFixed(4)})`)
console.log(problems.length ? `\n規約違反 ${problems.length} 件が残っている` : '\n完了')
process.exitCode = problems.length ? 1 : 0
