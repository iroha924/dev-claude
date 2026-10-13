// push 済みの HEAD の CI を gh で引き、プロンプトの上に 1 行で出す。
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

// 対話のセッションでだけ動かす。claude -p では描画が出ないので、引いても見る人がいない
let isWatching = false
let isBusy = false
let failures = 0
// いま見ているコミット。isSettled なら、HEAD が変わるまで gh を引かない
let watched = { sha: '', emptySince: null, isSettled: false }
// 帯に出す { text, color }。出すものが無ければ null
let line = null

export function summarize(sha, runs) {
  const short = sha.slice(0, 7)
  const pending = runs.filter((run) => run.status !== 'completed')
  if (pending.length > 0) {
    return { text: `CI 実行中 ${pending.length}/${runs.length} · ${short}`, color: 'yellow', isSettled: false }
  }
  const failed = runs.filter((run) => !PASSING.includes(run.conclusion))
  if (failed.length > 0) {
    const names = [...new Set(failed.map((run) => run.workflowName))].slice(0, 2).join(', ')
    // 失敗は再実行で変わるので、確定にしない
    return { text: `CI ✗ 失敗 ${failed.length}/${runs.length}: ${names} · ${short}`, color: 'red', isSettled: false }
  }
  return { text: `CI ✓ ${runs.length} 件 pass · ${short}`, color: PASS_COLOR, isSettled: true }
}

async function run($, argv) {
  try {
    return await $.process.run(argv, { timeoutMs: PROCESS_TIMEOUT_MS })
  } catch {
    return { exitCode: 1, stdout: '', stderr: '' }
  }
}

function show($, updated) {
  const changed = (line && line.text) !== (updated && updated.text)
  line = updated
  if (changed) $.ui.invalidate('ui.render')
}

async function refresh($) {
  if (!isWatching || isBusy) return
  isBusy = true
  try {
    // 上流が無いと失敗する。HEAD と上流が違えば、まだ push していない
    const revs = await run($, ['git', 'rev-parse', 'HEAD', '@{u}'])
    const [head, upstream] = revs.stdout.trim().split('\n')
    if (revs.exitCode !== 0 || !head || head !== upstream) {
      show($, null)
      return
    }
    if (watched.sha !== head) watched = { sha: head, emptySince: null, isSettled: false }
    if (watched.isSettled || failures >= FAILURES_BEFORE_REST) return

    const listed = await run($, [
      'gh', 'run', 'list', '--commit', head, '--limit', '50', '--json', 'status,conclusion,workflowName',
    ])
    let runs = null
    if (listed.exitCode === 0) {
      try {
        runs = JSON.parse(listed.stdout)
      } catch {
        runs = null
      }
    }
    if (!Array.isArray(runs)) {
      failures += 1
      return
    }
    failures = 0
    if (runs.length === 0) {
      const now = await $.clock.now()
      if (watched.emptySince === null) watched.emptySince = now
      watched.isSettled = now - watched.emptySince >= EMPTY_MS_BEFORE_REST
      show($, null)
      return
    }
    const summary = summarize(head, runs)
    watched.isSettled = summary.isSettled
    show($, { text: summary.text, color: summary.color })
  } finally {
    isBusy = false
  }
}

export function register(on) {
  on('session.start', async ($, e, next) => {
    isWatching = e.isInteractive
    if (isWatching) {
      $.clock.every(POLL_MS, () => refresh($))
      // gh の応答を待つあいだ、セッションの開始を止めない
      $.clock.after(0, () => refresh($))
    }
    return next(e)
  })

  // ターンの終わりは「完了」の報告が出る位置なので、タイマーを待たずに引き直す
  on('turn.complete', async ($, e, next) => {
    if (isWatching) $.clock.after(0, () => refresh($))
    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (line === null) return next(e)
    const { Box, Text } = $.ui.resolve(e)
    const rest = await next(e)
    return Box({
      flexDirection: 'column',
      children: [Text({ color: line.color, children: [line.text] }), rest],
    })
  })
}
