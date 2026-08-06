// 判断を引くための検索。CLI(scripts/search.mjs)と Vercel Function(api/search.ts)の
// 両方から呼ぶ。閾値・dedupe・打ち切りをここ 1 箇所に置いて、経路でずれないようにする。
//
// 経路: voyage embed(query) → Postgres で候補 2 系統
//         knowledge (出典と適用状況を持つ知見)
//         documents (rules / README / CLAUDE.md / ルーティン = 判断そのもの)
//       → 両方まとめて voyage rerank-2.5 → 単位ごとに dedupe → スコアで打ち切り
//       → 残った documents の節に、それを生んだ知見(knowledge_items.applied_to)を添える
//
// db は呼び出し側から渡す。CLI は secret key、Function は呼び出し元の JWT で作るので、
// ここで env を読むと経路ごとに違う権限を隠し持つことになる。
import type { SupabaseClient } from '@supabase/supabase-js'
import { z } from 'zod'

const EmbedResponse = z.object({
  data: z.array(z.object({ embedding: z.array(z.number()) })),
  usage: z.object({ total_tokens: z.number() }),
})

const RerankResponse = z.object({
  // 公式ドキュメントは `results` と書いているが、実際のキーは `data`(2026-08-06 実測)
  data: z.array(z.object({ index: z.number().int(), relevance_score: z.number() })),
  usage: z.object({ total_tokens: z.number() }),
})

// 精度優先のカット基準。knowledge + documents を揃えた状態で
// 「関連あり 5 / 関連なし 3」クエリの rerank-2.5 スコアを実測して決めた(2026-08-06):
//
//   関連あり 1 位: 0.754 / 0.836 / 0.863 / 0.941 / 0.953   最低 0.754
//   関連なし 1 位: 0.363 / 0.365 / 0.463                    最高 0.463
//
// 空白が 0.291 ある。knowledge だけの時は関連なしの上限が 0.332 だったが、
// documents を足して候補が増えたことで 0.463 まで上がった(「今日の東京の天気」)。
// 候補集合を広げると閾値も上げる必要がある — データを足したら必ず測り直すこと。
// 件数は埋めない。0 件が正しい答えのこともある。
export const MIN_SCORE = 0.6 // 関連あり最低 0.754 と関連なし最高 0.463 の間
export const REL_RATIO = 0.35 // 1 位の 35% を下回ったら打ち切る

export type Origin = {
  topic: string
  title: string
  status: string
  applied_to: string[]
}

export type Hit = {
  source: string
  unit: string
  label: string
  status: string | null
  status_detail: string | null
  source_url: string | null
  file_path: string | null
  content: string
  text: string
  score: number
  origins: Origin[]
}

export type SearchResult = {
  results: Hit[]
  topScore: number
  dropped: number
  tokens: number
}

export type SearchOptions = {
  db: SupabaseClient
  voyageKey: string
  limit?: number
  candidates?: number
  txtThreshold?: number
  minScore?: number
  relRatio?: number
  sources?: ('knowledge' | 'documents')[]
}

async function voyage<T>(
  path: string,
  body: unknown,
  key: string,
  schema: z.ZodType<T>,
): Promise<T> {
  const res = await fetch(`https://api.voyageai.com/v1/${path}`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${key}`, 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw new Error(`voyage/${path} ${res.status}: ${(await res.text()).slice(0, 200)}`)
  const parsed = schema.safeParse(await res.json())
  if (!parsed.success) {
    throw new Error(`voyage/${path} のレスポンスが想定と違う: ${parsed.error.issues[0].message}`)
  }
  return parsed.data
}

/**
 * @param query 検索語。rerank-2.5 は instruction-following を持つので、
 *   「却下済みの判断があれば優先して返せ」のような指示を前置してもよい。
 */
export async function search(query: string, opts: SearchOptions): Promise<SearchResult> {
  const {
    db,
    voyageKey,
    limit = 20,
    candidates = 100,
    txtThreshold = 0.2,
    minScore = MIN_SCORE,
    relRatio = REL_RATIO,
    sources = ['knowledge', 'documents'],
  } = opts

  // voyage が「Do not omit input_type」と明記。同じ文でも query / document 指定で
  // cosine 0.76 しか一致しないので、検索側は必ず query を使う。
  const emb = await voyage(
    'embeddings',
    { input: [query], model: 'voyage-4-large', input_type: 'query' },
    voyageKey,
    EmbedResponse,
  )
  const args = {
    query_embedding: JSON.stringify(emb.data[0].embedding),
    query_text: query,
    txt_threshold: txtThreshold,
    total_limit: candidates,
  }

  const [kRes, dRes] = await Promise.all([
    sources.includes('knowledge')
      ? db.rpc('search_candidates', args)
      : Promise.resolve({ data: [], error: null }),
    sources.includes('documents')
      ? db.rpc('search_documents', args)
      : Promise.resolve({ data: [], error: null }),
  ])
  if (kRes.error) throw new Error(`search_candidates: ${kRes.error.message}`)
  if (dRes.error) throw new Error(`search_documents: ${dRes.error.message}`)

  // 2 系統を 1 つの配列にして rerank に渡す。source が違っても同じ query への
  // 関連度で比べたいので、別々に rerank してから混ぜるのは避ける。
  type Row = Record<string, string>
  const pool: Omit<Hit, 'score' | 'origins'>[] = [
    ...((kRes.data ?? []) as Row[]).map((r) => ({
      source: 'knowledge',
      // dedupe の単位。knowledge は項目単位、documents は節単位で畳む。
      unit: `k:${r.item_id}`,
      label: r.title,
      status: r.status,
      status_detail: r.status_detail,
      source_url: r.source_url,
      file_path: null,
      content: r.content,
      text: r.embed_input,
    })),
    ...((dRes.data ?? []) as Row[]).map((r) => ({
      source: r.kind,
      unit: `d:${r.document_id}`,
      label: r.title,
      status: null,
      status_detail: null,
      source_url: null,
      file_path: r.file_path,
      content: r.content,
      text: r.embed_input,
    })),
  ]
  if (!pool.length) return { results: [], topScore: 0, dropped: 0, tokens: emb.usage.total_tokens }

  const rr = await voyage(
    'rerank',
    { query, documents: pool.map((p) => p.text), model: 'rerank-2.5', top_k: pool.length },
    voyageKey,
    RerankResponse,
  )
  const ranked = rr.data.map((x) => ({ ...pool[x.index], score: x.relevance_score }))

  // 単位ごとに畳む。rerank だけでは多様性が出ない: 同じ項目の別チャンクがどれも関連する
  // ため上位を占める(2026-08-06 実測: rerank 上位 10 件が 3 項目しか含まなかった)。
  // Anthropic の 67% 改善は「正解チャンクを取りこぼさない」指標で、多様性の指標ではない。
  const seen = new Set<string>()
  const folded: (typeof ranked)[number][] = []
  for (const r of ranked) {
    if (seen.has(r.unit)) continue
    seen.add(r.unit)
    folded.push(r)
  }

  // 精度優先で切る。件数を埋めない。
  const top = folded[0]?.score ?? 0
  const cut: (typeof ranked)[number][] = []
  for (const r of folded) {
    if (r.score < minScore) break
    if (r.score < top * relRatio) break
    cut.push(r)
    if (cut.length >= limit) break
  }

  // ルールがヒットしたとき、そのファイルに反映された知見を添える。ルールの本文は
  // 「何をするか」しか書かないので、出典と却下理由は knowledge 側にしか無い。
  //
  // 粒度はファイルまで。節までは絞れない: status_detail が節を 「」 で名指すのは
  // 一部だけで(`claude/CLAUDE.md`「知見をどこに書くか」は名指すが、
  // `claude/rules/lsp-over-grep.md` は名指さない)、名指しの有無で足切りすると
  // 正しい出所を落とし、名指しなしを通すと別の節の知見を出す。表示側で
  // 「ファイルに反映された」と書き、節への帰属は主張しない。
  //
  // 打ち切り後の件数分だけ引く。候補 100 件全部に対しては引かない。
  const paths = [...new Set(cut.map((r) => r.file_path).filter((p): p is string => !!p))]
  let origins: Origin[] = []
  if (paths.length) {
    const { data, error } = await db
      .from('knowledge_items')
      .select('topic,title,status,applied_to')
      .overlaps('applied_to', paths)
    if (error) throw new Error(`出所の逆引き: ${error.message}`)
    origins = (data ?? []) as Origin[]
  }

  const results: Hit[] = cut.map((r) => ({
    ...r,
    origins: origins.filter((o) => r.file_path !== null && o.applied_to.includes(r.file_path)),
  }))

  return {
    results,
    topScore: top,
    dropped: folded.length - results.length,
    tokens: emb.usage.total_tokens + rr.usage.total_tokens,
  }
}
