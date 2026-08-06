// 検索の endpoint。voyage のキーをブラウザに置けないので、検索だけサーバー側を通す。
// 素の読み取り(knowledge 一覧・帳簿)はブラウザから Supabase を直接叩き、認可は RLS が持つ。
//
// 形は公式の framework=other の推奨に合わせた `export default { fetch }`
// (2026-08-06 に /docs/functions/quickstart で確認)。Next 以外で
// `export default function handler(req, res)` は現行の推奨ではない。
import { createClient } from '@supabase/supabase-js'
import { z } from 'zod'
import { decideOwner } from '../lib/authz.ts'
import { search } from '../lib/search.ts'

const Env = z.object({
  SUPABASE_URL: z.url(),
  SUPABASE_PUBLISHABLE_KEY: z.string().min(20),
  VOYAGE_API_KEY: z.string().min(20),
  OWNER_USER_ID: z.uuid(),
})

// 上限を付ける。rerank は 1 リクエストで 600k トークンまで受けるので、
// 長い入力をそのまま流すと 1 回の呼び出しで無駄な代金が出る。
const Body = z.object({ q: z.string().min(1).max(500) })

const json = (body: unknown, status = 200) => Response.json(body, { status })

export default {
  async fetch(request: Request): Promise<Response> {
    if (request.method !== 'POST') return json({ error: 'POST で呼ぶ' }, 405)

    const env = Env.safeParse(process.env)
    if (!env.success) {
      // 何が足りないかはログにだけ残す。応答に環境の形を書かない。
      console.error('環境変数の不足:', env.error.issues.map((i) => i.path.join('.')).join(', '))
      return json({ error: '設定が不足している' }, 500)
    }

    const jwt =
      request.headers
        .get('authorization')
        ?.replace(/^Bearer\s+/i, '')
        ?.trim() ?? ''

    // 非対称鍵(ES256)の配備なので getClaims は JWKS でローカル検証する。
    // decode だけで済ませない — 署名を見ないと sub は自称に過ぎない。
    const verifier = createClient(env.data.SUPABASE_URL, env.data.SUPABASE_PUBLISHABLE_KEY, {
      auth: { persistSession: false },
    })
    const verified = jwt ? await verifier.auth.getClaims(jwt) : null
    const decision = decideOwner(verified?.data?.claims, env.data.OWNER_USER_ID)
    if (!decision.ok) return json({ error: decision.reason }, decision.status)

    const body = Body.safeParse(await request.json().catch(() => null))
    if (!body.success) return json({ error: '検索語が要る(1〜500 文字)' }, 400)

    // 呼び出し元の JWT で DB を叩く。secret key はこの経路に持ち込まない。
    // 認可を通ったあとも RLS がもう一段効く。
    const db = createClient(env.data.SUPABASE_URL, env.data.SUPABASE_PUBLISHABLE_KEY, {
      auth: { persistSession: false },
      global: { headers: { Authorization: `Bearer ${jwt}` } },
    })

    try {
      return json(await search(body.data.q, { db, voyageKey: env.data.VOYAGE_API_KEY }))
    } catch (e) {
      console.error('検索が失敗:', e)
      return json({ error: '検索が失敗した' }, 502)
    }
  },
}
