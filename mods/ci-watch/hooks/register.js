// push 済みの HEAD の CI と、そのブランチの PR を gh で引き、プロンプトの上に 1 行で出す。
// 情報を足すだけで、ツール呼び出しにもプロンプトにも触らない。
// git や gh が使えないときは何も出さない。

const POLL_MS = 60_000
const PROCESS_TIMEOUT_MS = 10_000
// push 済みなのに run が 1 件も無い状態がこの時間続いたら、CI の無いリポジトリとみなして引くのをやめる。
// 回数で数えると、push の直後に短いターンが続いただけで、GitHub が run を作る前に確定してしまう
const EMPTY_MS_BEFORE_REST = 180_000
// gh の失敗がこの回数続いたら、このセッションでは引くのをやめる（gh が無い、GitHub ではない、未ログイン）
const FAILURES_BEFORE_REST = 3
const PASSING = ['success', 'skipped', 'neutral']
// pass の表示の色（テラコッタ）。色の名前か 16 進で書く
const PASS_COLOR = '#D97757'
const REVIEWS = { APPROVED: '承認済み', CHANGES_REQUESTED: '変更依頼', REVIEW_REQUIRED: 'レビュー待ち' }
const MERGES = { MERGEABLE: 'merge 可', CONFLICTING: 'コンフリクト' }

// 対話のセッションでだけ動かす。claude -p では描画が出ないので、引いても見る人がいない
let isWatching = false
let isBusy = false
let failures = 0
// いま見ているコミット。isSettled なら、HEAD が変わるまで CI を引かない
let watched = { sha: '', emptySince: null, isSettled: false }
// 帯に出す CI の { text, color, url }。url は失敗した run のページ。出すものが無ければ null
let ci = null
// 帯に出す PR の { label, text, url, isOpen }。PR が無ければ null
let pr = null

export function summarize(sha, runs) {
  const short = sha.slice(0, 7)
  const pending = runs.filter((run) => run.status !== 'completed')
  if (pending.length > 0) {
    return { text: `CI 実行中 ${pending.length}/${runs.length} · ${short}`, color: 'yellow', url: null, isSettled: false }
  }
  const failed = runs.filter((run) => !PASSING.includes(run.conclusion))
  if (failed.length > 0) {
    const names = [...new Set(failed.map((run) => run.workflowName))].slice(0, 2).join(', ')
    // 失敗は再実行で変わるので、確定にしない
    return {
      text: `CI ✗ 失敗 ${failed.length}/${runs.length}: ${names} · ${short}`,
      color: 'red',
      url: failed[0].url ?? null,
      isSettled: false,
    }
  }
  return { text: `CI ✓ ${runs.length} 件 pass · ${short}`, color: PASS_COLOR, url: null, isSettled: true }
}

export function describePr(view) {
  const parts = []
  if (view.state === 'MERGED') parts.push('merge 済み')
  else if (view.state === 'CLOSED') parts.push('クローズ')
  else {
    if (view.isDraft) parts.push('ドラフト')
    if (REVIEWS[view.reviewDecision]) parts.push(REVIEWS[view.reviewDecision])
    if (MERGES[view.mergeable]) parts.push(MERGES[view.mergeable])
  }
  return { label: `PR #${view.number}`, text: parts.join(' · '), url: view.url, isOpen: view.state === 'OPEN' }
}

async function run($, argv) {
  try {
    return await $.process.run(argv, { timeoutMs: PROCESS_TIMEOUT_MS })
  } catch {
    return { exitCode: 1, stdout: '', stderr: '' }
  }
}

function parse(text) {
  try {
    return JSON.parse(text)
  } catch {
    return null
  }
}

async function refreshCi($, head) {
  if (watched.isSettled || failures >= FAILURES_BEFORE_REST) return
  const listed = await run($, [
    'gh', 'run', 'list', '--commit', head, '--limit', '50', '--json', 'status,conclusion,workflowName,url',
  ])
  const runs = listed.exitCode === 0 ? parse(listed.stdout) : null
  if (!Array.isArray(runs)) {
    failures += 1
    return
  }
  failures = 0
  if (runs.length === 0) {
    const now = await $.clock.now()
    if (watched.emptySince === null) watched.emptySince = now
    watched.isSettled = now - watched.emptySince >= EMPTY_MS_BEFORE_REST
    ci = null
    return
  }
  const summary = summarize(head, runs)
  watched.isSettled = summary.isSettled
  ci = { text: summary.text, color: summary.color, url: summary.url }
}

async function refreshPr($) {
  if (failures >= FAILURES_BEFORE_REST) return
  const viewed = await run($, ['gh', 'pr', 'view', '--json', 'number,state,isDraft,reviewDecision,mergeable,url'])
  // このブランチに PR が無いときも gh は失敗で終わるので、gh の失敗としては数えない
  const view = viewed.exitCode === 0 ? parse(viewed.stdout) : null
  pr = view && typeof view.number === 'number' ? describePr(view) : null
}

async function refresh($, isTimer) {
  if (!isWatching || isBusy) return
  isBusy = true
  const before = JSON.stringify([ci, pr])
  try {
    // 上流が無いと失敗する。HEAD と上流が違えば、まだ push していない
    const revs = await run($, ['git', 'rev-parse', 'HEAD', '@{u}'])
    const [head, upstream] = revs.stdout.trim().split('\n')
    if (revs.exitCode !== 0 || !head || head !== upstream) {
      ci = null
      pr = null
      return
    }
    if (watched.sha !== head) {
      watched = { sha: head, emptySince: null, isSettled: false }
      pr = null
    }
    await refreshCi($, head)
    // PR は HEAD と関係なく変わる（レビュー、merge）。開いている PR はタイマーでも引き直す。
    // PR が無いブランチ（main など）では、ターンの終わりにだけ探す
    if (!isTimer || (pr !== null && pr.isOpen)) await refreshPr($)
  } finally {
    isBusy = false
    if (JSON.stringify([ci, pr]) !== before) $.ui.invalidate('ui.render')
  }
}

export function register(on) {
  on('session.start', async ($, e, next) => {
    isWatching = e.isInteractive
    if (isWatching) {
      $.clock.every(POLL_MS, () => refresh($, true))
      // gh の応答を待つあいだ、セッションの開始を止めない
      $.clock.after(0, () => refresh($, false))
    }
    return next(e)
  })

  // ターンの終わりは「完了」の報告が出る位置なので、タイマーを待たずに引き直す
  on('turn.complete', async ($, e, next) => {
    if (isWatching) $.clock.after(0, () => refresh($, false))
    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (ci === null && pr === null) return next(e)
    const { Box, Text, Link } = $.ui.resolve(e)
    const cells = []
    if (ci !== null) {
      cells.push(Text({ color: ci.color, children: [ci.text] }))
      if (ci.url) cells.push(Link({ href: ci.url, label: 'ログ' }))
    }
    if (pr !== null) {
      if (ci !== null) cells.push(Text({ dimColor: true, children: ['│'] }))
      cells.push(Link({ href: pr.url, label: pr.label }))
      if (pr.text) cells.push(Text({ children: [pr.text] }))
    }
    const rest = await next(e)
    return Box({
      flexDirection: 'column',
      children: [Box({ flexDirection: 'row', columnGap: 1, children: cells }), rest],
    })
  })
}
