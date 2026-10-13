// 2 つのことをプロンプトの上に出す。
// - 設定リポジトリの中のセッションで、規範（CLAUDE.md と rules）の編集がまだデプロイされていないこと
// - どのセッションでも、このリポジトリのもの以外に読み込まれる mod と、そのうち deny を上書きできるもの
// 読むだけで、何も書かない。ツール呼び出しにもプロンプトにも触らない。

const DRIFT_POLL_MS = 120_000
const INVENTORY_POLL_MS = 600_000
const PROCESS_TIMEOUT_MS = 10_000
// install.py がこのリポジトリの mod を張る先。ここにあるものは「他の mod」に数えない
const OWN_DIR = '/.claude/hir4ta-mods/'
// tool.check を扱う mod は、権限ルールの判定を置き換えられる。イベント名は文字列で書く決まりなので、文字列で探せる
const OVERRIDES = /['"`]tool\.check['"`]/

let isWatching = false
// このセッションが設定リポジトリの中なら、その install.py のパス。違えば null
let installer = null
// デプロイ先とずれている規範のファイル名
let drifted = []
// 他の mod の { name, overrides }
let others = []

async function run($, argv) {
  try {
    return await $.process.run(argv, { timeoutMs: PROCESS_TIMEOUT_MS })
  } catch {
    return { exitCode: -1, stdout: '', stderr: '' }
  }
}

async function toplevel($, argv) {
  const found = await run($, argv)
  return found.exitCode === 0 ? found.stdout.trim() : ''
}

// この mod の実体があるリポジトリと、セッションのリポジトリが同じかを見る
async function locate($) {
  const home = await toplevel($, ['git', '-C', $.plugin.root, 'rev-parse', '--show-toplevel'])
  const here = await toplevel($, ['git', 'rev-parse', '--show-toplevel'])
  installer = home !== '' && home === here ? `${home}/install.py` : null
}

async function refreshDrift($) {
  if (installer === null) return
  const checked = await run($, ['python3', installer, '--check'])
  // 0 はずれ無し、1 はずれあり（名前が 1 行ずつ出る）。それ以外は検査が走っていないので、前の結果を残す
  if (checked.exitCode === 0) drifted = []
  else if (checked.exitCode === 1) drifted = checked.stdout.split('\n').filter(Boolean)
}

async function readJson($, path) {
  try {
    return JSON.parse(await $.fs.read(path))
  } catch {
    return null
  }
}

// プラグインのディレクトリが mod を持つかと、その mod が deny を上書きできるかを見る
async function inspect($, name, dir) {
  const hooks = await readJson($, `${dir}/hooks/hooks.json`)
  const modules = hooks && Array.isArray(hooks.modules) ? hooks.modules : []
  if (modules.length === 0) return null
  let overrides = false
  for (const module of modules) {
    try {
      overrides = overrides || OVERRIDES.test(await $.fs.read(`${dir}/hooks/${module.replace(/^\.\//, '')}`))
    } catch {
      // 読めない mod は、上書きできるかを判定しない
    }
  }
  return { name, overrides }
}

async function refreshInventory($) {
  const home = (await $.env.get('HOME')) ?? ''
  const dirs = []
  const settings = await $.settings.read()
  const installed = await readJson($, `${home}/.claude/plugins/installed_plugins.json`)
  for (const [id, isEnabled] of Object.entries((settings && settings.enabledPlugins) ?? {})) {
    const path = isEnabled === true ? installed?.plugins?.[id]?.[0]?.installPath : undefined
    if (typeof path === 'string') dirs.push({ name: id.split('@')[0], path })
  }
  const listed = (await $.env.get('CLAUDE_CODE_PLUGIN_DIRS')) ?? ''
  for (const entry of listed.split(':').filter(Boolean)) {
    const path = entry.startsWith('~') ? home + entry.slice(1) : entry
    dirs.push({ name: path.split('/').filter(Boolean).pop() ?? path, path })
  }
  const found = []
  for (const dir of dirs) {
    if (dir.path.startsWith(home + OWN_DIR)) continue
    const mod = await inspect($, dir.name, dir.path)
    if (mod !== null) found.push(mod)
  }
  others = found
}

async function refresh($, withInventory) {
  const before = JSON.stringify([drifted, others])
  try {
    await refreshDrift($)
    if (withInventory) await refreshInventory($)
  } finally {
    if (JSON.stringify([drifted, others]) !== before) $.ui.invalidate('ui.render')
  }
}

export function register(on) {
  on('session.start', async ($, e, next) => {
    isWatching = e.isInteractive
    if (isWatching) {
      $.clock.after(0, async () => {
        await locate($)
        await refresh($, true)
      })
      $.clock.every(DRIFT_POLL_MS, () => refresh($, false))
      $.clock.every(INVENTORY_POLL_MS, () => refresh($, true))
    }
    return next(e)
  })

  // 規範の編集はターンの中で起きるので、ターンの終わりに見直す
  on('turn.complete', async ($, e, next) => {
    if (isWatching) $.clock.after(0, () => refresh($, false))
    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (drifted.length === 0 && others.length === 0) return next(e)
    const { Box, Text } = $.ui.resolve(e)
    const cells = []
    if (drifted.length > 0) {
      cells.push(Text({ color: 'yellow', children: [`規範: 未デプロイ（${drifted.join(', ')}）`] }))
    }
    if (others.length > 0) {
      const overriding = others.filter((mod) => mod.overrides).map((mod) => mod.name)
      const text = overriding.length > 0
        ? `他の mod ${others.length} 個（deny を上書きできる: ${overriding.join(', ')}）`
        : `他の mod ${others.length} 個`
      cells.push(Text(overriding.length > 0 ? { color: 'red', children: [text] } : { dimColor: true, children: [text] }))
    }
    const rest = await next(e)
    return Box({
      flexDirection: 'column',
      children: [Box({ flexDirection: 'row', columnGap: 2, children: cells }), rest],
    })
  })
}
