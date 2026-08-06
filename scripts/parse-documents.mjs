// rules / README / SKILL.md / CLAUDE.md を見出し単位で構造化する。
// knowledge と違って出典・適用状況を持たないので、別テーブル(documents)に入れる。
//
// なぜ必要か: 2026-08-06 の実測で「--no-verify を弾くフックを追加したい」に対し
// knowledge だけでは最高 0.395 の無関係な項目しか返らなかった。答えは
// README「フックを置かない方針」(27 行 → 669 行のシェルパーサに膨れて廃止した経緯)にあり、
// knowledge には入っていない。判断が書かれている場所を検索対象に入れる。

import { execFileSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { z } from 'zod'

const REPO = new URL('..', import.meta.url).pathname

export const Document = z.object({
  file_path: z.string().min(1),
  kind: z.enum(['readme', 'rule', 'skill', 'claude-md', 'routine']),
  title: z.string().min(1),
  heading_level: z.number().int().min(1).max(6),
  anchor: z.string().nullable(),
  body: z.string().min(1),
})

// 「判断が書かれている場所」だけを対象にする。精度優先なので手順書は入れない。
//
// 2026-08-06 の実測でチャンク数の内訳はこうなった:
//   skill 178 (60%) / rule 62 / routine 34 / readme 13 / claude-md 11
// skill の 6 割は docs-review/evaluation-criteria.md(46 節)のようなルーブリックで、
// 「フックを追加してよいか」のような判断を問うクエリに対してはノイズになる。
// 一方 rules / README / CLAUDE.md / ルーティンの禁止事項には判断そのものが書かれている。
//
// skills を入れたくなったら、evaluation-criteria のような採点表だけを除くのではなく
// 「この検索は判断を引くためのもの」という前提から再検討する。
function targetFiles() {
  const out = execFileSync('git', ['-C', REPO, 'ls-files', 'claude/**', 'README.md'], {
    encoding: 'utf8',
  })
  return out
    .split('\n')
    .filter(Boolean)
    .filter((p) => p.endsWith('.md'))
    .filter(
      (p) =>
        p === 'README.md' ||
        p === 'claude/CLAUDE.md' ||
        p.startsWith('claude/rules/') ||
        p.startsWith('claude/scheduled-tasks/'),
    )
}

function kindOf(path) {
  if (path === 'README.md') return 'readme'
  if (path === 'claude/CLAUDE.md') return 'claude-md'
  if (path.startsWith('claude/rules/')) return 'rule'
  if (path.startsWith('claude/scheduled-tasks/')) return 'routine'
  if (path.startsWith('claude/skills/') || path.startsWith('claude/agents/')) return 'skill'
  return 'skill'
}

// GitHub の見出しアンカー: 小文字化し、記号を落とし、空白をハイフンに
function toAnchor(title) {
  const a = title
    .toLowerCase()
    .replace(/[`*_~]/g, '')
    .replace(/[^\p{L}\p{N}\s-]/gu, '')
    .trim()
    .replace(/\s+/g, '-')
  return a || null
}

export function parseDocuments() {
  const docs = []
  const problems = []

  for (const path of targetFiles()) {
    let text = readFileSync(join(REPO, path), 'utf8')

    // YAML フロントマターは本文ではないので落とす(rules の paths、SKILL.md の name 等)
    text = text.replace(/^---\n[\s\S]*?\n---\n/, '')

    // ``` で囲まれたコードブロック内の # は見出しではない。除外して分割するため、
    // フェンスの中身を一時的にプレースホルダへ退避する。
    const fences = []
    text = text.replace(/```[\s\S]*?```/g, (m) => {
      fences.push(m)
      return `<<<FENCE${fences.length - 1}>>>`
    })
    const restore = (s) => s.replace(/<<<FENCE(\d+)>>>/g, (_, i) => fences[Number(i)])

    // 見出しで分割。h1 はファイルタイトルなので本文の器としては使うが、
    // 配下に h2 がある場合は h2 側を採る(粒度を揃える)。
    const sections = []
    const lines = text.split('\n')
    let cur = null
    for (const line of lines) {
      const m = line.match(/^(#{1,4})\s+(.+)$/)
      if (m) {
        if (cur) sections.push(cur)
        cur = { level: m[1].length, title: m[2].trim(), lines: [] }
      } else if (cur) {
        cur.lines.push(line)
      }
    }
    if (cur) sections.push(cur)

    if (!sections.length) {
      problems.push({ where: path, title: '(見出しなし)', reason: '見出しが 1 つも無い' })
      continue
    }

    for (const s of sections) {
      const body = restore(s.lines.join('\n')).trim()
      if (!body) continue // 見出しだけで本文が無い節は捨てる(親見出しなど)

      const parsed = Document.safeParse({
        file_path: path,
        kind: kindOf(path),
        title: s.title,
        heading_level: s.level,
        anchor: toAnchor(s.title),
        body,
      })
      if (!parsed.success) {
        problems.push({
          where: path,
          title: s.title,
          reason: parsed.error.issues.map((i) => `${i.path.join('.')}: ${i.message}`).join(' / '),
        })
        continue
      }
      docs.push(parsed.data)
    }
  }
  return { docs, problems }
}

// documents のチャンク化。
// knowledge は箇条書き 1 つ = 1 チャンクだが、rules の本文は段落と箇条書きが混在し、
// 1 行だけ切り出すと文脈が切れる(「そして実際に危険だったバグは全部、その複雑さ自体が
// 原因だった」だけでは何の話か分からない)。空行区切りのブロック単位で切る。
export function buildDocChunks(doc, maxChars = 900) {
  const blocks = doc.body
    .split(/\n\s*\n/)
    .map((b) => b.trim())
    .filter(Boolean)

  // 短いブロックは前にくっつける(1 行の箇条書きが単独チャンクになるのを避ける)
  const merged = []
  for (const b of blocks) {
    const last = merged.at(-1)
    if (last && last.length + b.length + 2 <= maxChars)
      merged[merged.length - 1] = `${last}\n\n${b}`
    else merged.push(b)
  }

  return merged.map((content, i) => ({
    seq: i + 1,
    content,
    // Contextual Retrieval: ファイルと見出しが文脈になる。LLM 生成は不要。
    embed_input: [`[${doc.file_path} / ${doc.title}]`, content].join('\n'),
  }))
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const { docs, problems } = parseDocuments()
  // flatMap のコールバックには (要素, index, 配列) が渡る。buildDocChunks に直接渡すと
  // index が maxChars になってしまい、レポートのチャンク数が実際の同期と食い違う
  // (2026-08-06 実測: 277 と表示されたが DB へ入るのは 124)。引数を 1 つに絞る。
  const chunks = docs.flatMap((d) => buildDocChunks(d))

  const byKind = {}
  for (const d of docs) byKind[d.kind] = (byKind[d.kind] ?? 0) + 1
  console.log('=== documents ===')
  console.log(`  節 ${docs.length} 件 / チャンク ${chunks.length} 件`)
  console.log(
    `  種別: ${Object.entries(byKind)
      .map(([k, n]) => `${k} ${n}`)
      .join(' / ')}`,
  )
  const lens = chunks.map((c) => c.embed_input.length).sort((a, b) => a - b)
  console.log(
    `  embed_input 文字数: 最小 ${lens[0]} / 中央 ${lens[lens.length >> 1]} / 最大 ${lens.at(-1)}`,
  )

  // 今日の失敗を防げるかの確認: README のフック節が取れているか
  const hook = docs.find((d) => d.file_path === 'README.md' && d.title.includes('フック'))
  console.log('=== 今日の失敗に効く節が取れているか ===')
  console.log(
    hook ? `  取れている: README.md「${hook.title}」(${hook.body.length}字)` : '  取れていない',
  )

  if (problems.length) {
    console.log(`=== 問題 ${problems.length} 件 ===`)
    for (const p of problems.slice(0, 10)) console.log(`  ${p.where}「${p.title}」: ${p.reason}`)
    process.exitCode = 1
  }
}
