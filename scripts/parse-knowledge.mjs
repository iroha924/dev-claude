// knowledge/*.md と帳簿を構造化する。DB にも voyage にも触らないので、
// キーが無くても `node scripts/parse-knowledge.mjs` だけで単体検証できる。
import { execFileSync } from 'node:child_process'
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { z } from 'zod'

const REPO = new URL('..', import.meta.url).pathname

// ---------------------------------------------------------------------------
// スキーマ。DB の enum と同じ制約をここでも張る。
// DB は最後の砦だが、ここで落ちた方がエラーメッセージが具体的になる。
// ---------------------------------------------------------------------------

const ymd = z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'YYYY-MM-DD 形式であること')

// knowledge/README.md が「適用状況は必ず 3 値のどれか」と定めている
export const KnowledgeItem = z.object({
  file_path: z.string(),
  topic: z.string().min(1),
  title: z.string().min(1),
  added_on: ymd,
  status: z.enum(['反映済み', '検討中', '見送り']),
  status_detail: z.string().nullable(),
  applied_to: z.array(z.string()),
  unverified_note: z.string().nullable(),
  source_raw: z.string().min(1),
  source_title: z.string().nullable(),
  source_url: z.string().url().nullable(),
  source_date: ymd.nullable(),
  source_date_kind: z.enum(['published', 'retrieved']).nullable(),
  body: z.string().min(1),
  bullets: z.array(z.string().min(1)),
})

export const TimelineItem = z.object({
  run_date: ymd,
  title: z.string().min(1),
  url: z.string().nullable(),
  source: z.string().min(1),
  triage: z.enum(['S', 'A', 'B']),
  note: z.string().nullable(),
})

export const Proposal = z.object({
  proposed_on: ymd,
  title: z.string().min(1),
  status: z.enum(['planned', 'pending', 'open', 'merged', 'rejected']),
  reason: z.string().nullable(),
  branch: z.string().nullable(),
  pr_url: z.string().nullable(),
  attempts: z.number().int().min(0),
  source_url: z.string().nullable(),
  findings: z.array(z.string()),
})

export const Scorecard = z.object({
  scored_on: ymd,
  method: z.string().min(1),
  // 同じ日に同じ method で複数回監査することがある(2026-07-27 の area-avg-v1 が 2 枚:
  // 初回 79 点 → 同日に 67 件を直して 99 点)。prev_score がこの順序に依存するため、
  // history.json の配列の出現順を保持する。
  seq: z.number().int().min(1),
  score: z.number(),
  prev_score: z.number().nullable(),
  open_findings: z.number().int().nullable(),
  area_scores: z.record(z.string(), z.number()),
  highlights: z.array(z.string()),
  note: z.string().nullable(),
})

// ---------------------------------------------------------------------------
// 出典行のパース
//
// 実データに 4 形態ある(2026-08-06 に 33 項目を実測):
//   [題](URL)(2026-07-24)         記事の公開日   13 件
//   [題](URL)(取得日 2026-08-01)  取得した日      8 件
//   [題](URL)                     日付なし        9 件
//   自リポジトリでの実測 ...       リンクなし      3 件
// 加えて 2 リンクを含む行もあるので構造化はベストエフォート。
// source_raw に原文を残し、パース漏れを後から検出できるようにする。
// ---------------------------------------------------------------------------
export function parseSource(raw) {
  const out = { source_title: null, source_url: null, source_date: null, source_date_kind: null }

  // 最初のリンクだけ取る(複数リンクの行は 2 つ目以降が source_raw にのみ残る)
  const link = raw.match(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/)
  if (link) {
    out.source_title = link[1]
    out.source_url = link[2]
  }

  // 「取得日」を先に見る。順序を逆にすると取得日を公開日として拾ってしまう。
  const retrieved = raw.match(/取得日\s*(\d{4}-\d{2}-\d{2})/)
  if (retrieved) {
    out.source_date = retrieved[1]
    out.source_date_kind = 'retrieved'
    return out
  }
  const published = raw.match(/\((\d{4}-\d{2}-\d{2})\)/)
  if (published) {
    out.source_date = published[1]
    out.source_date_kind = 'published'
  }
  return out
}

// ---------------------------------------------------------------------------
// 反映先パスの抽出
//
// 「そのルールはどの知見から来たか」を引くために、status_detail が名指ししている
// ファイルを取り出して documents.file_path と結合できる形にする。
//
// 形ではなく実在で選別する。status_detail のバッククォートには設定キー(`effort`)・
// コミット(`3b060b1`)・プラグイン名(`typescript-lsp`)・ツール呼び出しも入るので、
// 拡張子やスラッシュの有無で判定すると混ざる。2026-08-06 に 33 項目を実測した結果、
// 追跡ファイルと一致したのは 14 パスで、落ちたのはすべてパスでないか結合先にならない:
//   .mcp.json / checklist.md      パスの形だが相対言及(実体は skill-audit/checklist.md)
//   claude/rules/foo.md           knowledge/README.md のテンプレ例
//   削除済み 3 件                  session-handover / rename-symbol / dashboard.md
//   claude/skills/skill-audit/    ディレクトリは file_path と結合しない
// ---------------------------------------------------------------------------
const tracked = new Set(
  execFileSync('git', ['-C', REPO, 'ls-files'], { encoding: 'utf8' }).split('\n').filter(Boolean),
)

export function extractAppliedTo(detail) {
  if (!detail) return []
  const out = new Set()
  for (const [, span] of detail.matchAll(/`([^`]+)`/g)) if (tracked.has(span)) out.add(span)
  return [...out]
}

// ---------------------------------------------------------------------------
// knowledge/*.md
// ---------------------------------------------------------------------------
export function parseKnowledge() {
  const dir = join(REPO, 'knowledge')
  const items = []
  const problems = []

  for (const name of readdirSync(dir).sort()) {
    if (!name.endsWith('.md') || name === 'README.md') continue
    const topic = name.replace(/\.md$/, '')
    const file_path = `knowledge/${name}`
    const text = readFileSync(join(dir, name), 'utf8')

    for (const block of text.split(/\n(?=## )/).slice(1)) {
      const lines = block.split('\n')
      const title = lines[0].replace(/^#+\s*/, '').trim()

      const meta = (label) => {
        const m = block.match(new RegExp(`^- ${label}:\\s*(.+)$`, 'm'))
        return m ? m[1].trim() : null
      }
      const source_raw = meta('出典')
      const addedRaw = meta('追加日')
      const statusRaw = meta('適用状況')

      // 追加日は「2026-07-28(同日に一次ソースで再検証。公開日を確定し...)」のように
      // 注記が続く形が多い(2026-08-06 実測で 33 件中 15 件)。注記は body に残るので日付だけ取る。
      const added_on = addedRaw?.match(/^(\d{4}-\d{2}-\d{2})/)?.[1] ?? null

      // メタ行を除いた箇条書き。これが検索チャンクの単位になる。
      const bullets = lines
        .map((l) => l.trim())
        .filter((l) => l.startsWith('- ') && !/^- (出典|追加日|適用状況|未検証注記):/.test(l))
        .map((l) => l.slice(2).trim())

      if (!source_raw || !addedRaw || !statusRaw) {
        problems.push({
          where: file_path,
          title,
          reason: `メタ行の欠落 (出典=${!!source_raw} 追加日=${!!addedRaw} 適用状況=${!!statusRaw})`,
        })
        continue
      }
      if (!added_on) {
        problems.push({
          where: file_path,
          title,
          reason: `追加日から日付を抽出できない: ${addedRaw}`,
        })
        continue
      }

      // 「反映済み (パス)」「見送り(理由)」のように 3 値のあとに括弧で詳細が続く
      const sm = statusRaw.match(/^(\S+?)\s*[(（]([\s\S]*)[)）]\s*$/)
      const status = (sm ? sm[1] : statusRaw).trim()
      const status_detail = sm ? sm[2].trim() : null

      const parsed = KnowledgeItem.safeParse({
        file_path,
        topic,
        title,
        added_on,
        status,
        status_detail,
        applied_to: extractAppliedTo(status_detail),
        unverified_note: meta('未検証注記'),
        source_raw,
        ...parseSource(source_raw),
        body: block.trim(),
        bullets,
      })
      if (!parsed.success) {
        problems.push({
          where: file_path,
          title,
          reason: parsed.error.issues
            .map((i) => `${i.path.join('.') || 'root'}: ${i.message}`)
            .join(' / '),
        })
        continue
      }
      items.push(parsed.data)
    }
  }
  return { items, problems }
}

// ---------------------------------------------------------------------------
// 帳簿 (history.json / freshness.json)
// ---------------------------------------------------------------------------
export function parseLedgers() {
  const base = join(REPO, 'claude/scheduled-tasks')
  const history = JSON.parse(readFileSync(join(base, 'claude-docs-watch/history.json'), 'utf8'))
  const fresh = JSON.parse(
    readFileSync(join(base, 'claude-docs-deep-audit/freshness.json'), 'utf8'),
  )
  const problems = []

  const timeline = []
  for (const entry of history.timeline ?? []) {
    for (const it of entry.items ?? []) {
      const p = TimelineItem.safeParse({
        run_date: entry.date,
        title: it.title,
        url: it.url ?? null,
        source: it.source,
        triage: it.triage,
        note: it.note ?? null,
      })
      if (p.success) timeline.push(p.data)
      else problems.push({ where: 'timeline', title: it.title, reason: p.error.issues[0].message })
    }
  }

  const proposals = []
  for (const e of history.proposals ?? []) {
    const p = Proposal.safeParse({
      proposed_on: e.date,
      title: e.title,
      status: e.status,
      reason: e.reason ?? null,
      branch: e.branch ?? null,
      pr_url: e.pr_url ?? null,
      attempts: e.attempts ?? 0,
      source_url: e.source_url ?? null,
      findings: e.findings ?? [],
    })
    if (p.success) proposals.push(p.data)
    else problems.push({ where: 'proposals', title: e.title, reason: p.error.issues[0].message })
  }

  const scorecards = []
  const seqOf = new Map() // (date, method) ごとの連番
  for (const e of history.scorecards ?? []) {
    const key = `${e.date} ${e.method}`
    const seq = (seqOf.get(key) ?? 0) + 1
    seqOf.set(key, seq)
    const p = Scorecard.safeParse({
      scored_on: e.date,
      method: e.method,
      seq,
      score: e.score,
      prev_score: e.prev_score ?? null,
      open_findings: e.open_findings ?? null,
      area_scores: e.area_scores ?? {},
      highlights: e.highlights ?? [],
      note: e.note ?? null,
    })
    if (p.success) scorecards.push(p.data)
    else problems.push({ where: 'scorecards', title: e.date, reason: p.error.issues[0].message })
  }

  const freshness = Object.entries(fresh)
    .filter(([k]) => !k.startsWith('_'))
    .map(([path, verified_on]) => ({ path, verified_on: verified_on ?? null }))

  return { timeline, proposals, scorecards, freshness, problems }
}

// ---------------------------------------------------------------------------
// 検索チャンク: Contextual Retrieval
//
// Anthropic の手法は Claude で 50-100 トークンの文脈を生成してチャンクに前置するが、
// knowledge は「ファイル名 = トピック」「## = 項目タイトル」という構造がすでに文脈を
// 持っているので、LLM 呼び出しなしで同じ形が作れる。
// この文字列を埋め込み・trigram 索引・rerank の 3 箇所すべてで使う。
// ---------------------------------------------------------------------------
export function buildChunks(item) {
  return item.bullets.map((content, i) => ({
    seq: i + 1,
    content,
    embed_input: [
      `[${item.topic} / ${item.title}]`,
      `適用状況: ${item.status}${item.status_detail ? ` (${item.status_detail})` : ''}`,
      content,
    ].join('\n'),
  }))
}

// 直接実行されたときは検証レポートを出す
if (import.meta.url === `file://${process.argv[1]}`) {
  const k = parseKnowledge()
  const l = parseLedgers()
  const chunks = k.items.flatMap(buildChunks)

  console.log('=== knowledge ===')
  console.log(`  項目 ${k.items.length} 件 / チャンク ${chunks.length} 件`)
  const byStatus = {}
  for (const it of k.items) byStatus[it.status] = (byStatus[it.status] ?? 0) + 1
  console.log(
    `  適用状況: ${Object.entries(byStatus)
      .map(([s, n]) => `${s} ${n}`)
      .join(' / ')}`,
  )
  const withUrl = k.items.filter((i) => i.source_url).length
  const withDate = k.items.filter((i) => i.source_date).length
  const retrieved = k.items.filter((i) => i.source_date_kind === 'retrieved').length
  console.log(`  出典: URL あり ${withUrl} / 日付あり ${withDate} (うち取得日 ${retrieved})`)

  // 反映先が取れているか。0 になったら抽出が壊れたか、パスの書き方が変わったということ。
  const applied = k.items.filter((i) => i.applied_to.length)
  const paths = [...new Set(k.items.flatMap((i) => i.applied_to))].sort()
  console.log(`  反映先: ${applied.length} 項目が計 ${paths.length} パスを名指し`)
  for (const p of paths) {
    const from = k.items.filter((i) => i.applied_to.includes(p)).map((i) => i.title)
    console.log(
      `    ${p} ← ${from.length} 件: ${from[0].slice(0, 40)}${from.length > 1 ? ' ...' : ''}`,
    )
  }
  const lens = chunks.map((c) => c.embed_input.length).sort((a, b) => a - b)
  console.log(
    `  embed_input 文字数: 最小 ${lens[0]} / 中央 ${lens[lens.length >> 1]} / 最大 ${lens.at(-1)}`,
  )

  console.log('=== 帳簿 ===')
  console.log(
    `  timeline ${l.timeline.length} / proposals ${l.proposals.length} / scorecards ${l.scorecards.length} / freshness ${l.freshness.length}`,
  )

  const problems = [...k.problems, ...l.problems]
  if (problems.length) {
    console.log(`=== 規約違反 ${problems.length} 件 ===`)
    for (const p of problems) console.log(`  ${p.where}「${p.title}」\n    → ${p.reason}`)
    process.exitCode = 1
  } else {
    console.log('=== 規約違反なし ===')
  }
}
