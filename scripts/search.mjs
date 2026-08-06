// 検索の CLI。ロジックは lib/search.ts にあり、Vercel Function と共有している。
//
//   bun run search "サブエージェントをいつ使うべきか"
//
// CLI は secret key で叩く。ブラウザ経路(api/search.ts)は呼び出し元の JWT を使うので、
// db を作る責任は呼び出し側に置いてある。
import { createClient } from '@supabase/supabase-js'
import { z } from 'zod'
import { MIN_SCORE, search } from '../lib/search.ts'

const Env = z.object({
  SUPABASE_URL: z.url(),
  SUPABASE_SECRET_KEY: z.string().min(20),
  VOYAGE_API_KEY: z.string().min(20),
})

const query = process.argv.slice(2).join(' ')
if (!query) {
  console.error('使い方: bun run search "検索語"')
  process.exit(1)
}

const env = Env.parse(process.env)
const db = createClient(env.SUPABASE_URL, env.SUPABASE_SECRET_KEY, {
  auth: { persistSession: false },
})

const { results, tokens, topScore, dropped } = await search(query, {
  db,
  voyageKey: env.VOYAGE_API_KEY,
})

if (!results.length) {
  console.log(`\n"${query}" → 該当なし`)
  console.log(`  最高スコア ${topScore.toFixed(3)} が閾値 ${MIN_SCORE} を下回った。`)
  console.log('  該当する判断が記録されていないということ。無関係な項目で埋めない。')
  process.exit(0)
}

console.log(
  `\n"${query}" → ${results.length} 件 (最高 ${topScore.toFixed(3)} / ${dropped} 件を除外 / ${tokens.toLocaleString()} tokens)\n`,
)
for (const [i, r] of results.entries()) {
  const where = r.file_path ? `${r.file_path} / ${r.label}` : r.label
  console.log(`${i + 1}. [${r.source}] ${r.score.toFixed(3)}  ${where}`)
  console.log(`   ${r.content.replace(/\s+/g, ' ').slice(0, 100)}`)
  // 却下・保留の理由は「再提案してよいか」の判断材料なので必ず出す
  if (r.status && r.status !== '反映済み' && r.status_detail) {
    console.log(`   [${r.status}] ${r.status_detail.replace(/\s+/g, ' ').slice(0, 84)}`)
  }
  if (r.source_url) console.log(`   ${r.source_url}`)
  for (const o of r.origins) {
    console.log(`   ${r.file_path} に反映された知見: ${o.topic}「${o.title.slice(0, 40)}」`)
  }
  console.log()
}
