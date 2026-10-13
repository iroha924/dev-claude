import { expect, mock, test } from 'claude-code/testing'

const BAND = {
  plugin: 'config-watch',
  component: 'AbovePrompt',
  surface: 'terminal',
  viewport: { columns: 100, rows: 30 },
  props: {
    hasSurvey: false,
    isWorking: false,
    maxRows: 5,
    bodyColumns: 100,
    scroll: { offset: 0, bodyRows: 5 },
    view: {},
  },
} as const

const HOME = '/home/u'
const REPO = '/home/u/Projects/hir4ta-developer'

type World = {
  // セッションのリポジトリ
  here: string
  // install.py --check の結果
  check: { exitCode: number; stdout: string }
  // 読めるファイル
  files: Record<string, string>
  enabledPlugins: Record<string, boolean>
  pluginDirs: string
}

function world(over: Partial<World> = {}): World {
  return { here: REPO, check: { exitCode: 0, stdout: '' }, files: {}, enabledPlugins: {}, pluginDirs: '', ...over }
}

function fake(on, w: World) {
  const calls: string[] = []
  on('process.run', ($, e) => {
    calls.push(e.argv[0])
    if (e.argv[0] === 'git') {
      const top = e.argv[1] === '-C' ? REPO : w.here
      return { value: { exitCode: top ? 0 : 128, stdout: top ? `${top}\n` : '', stderr: '' } }
    }
    return { value: { exitCode: w.check.exitCode, stdout: w.check.stdout, stderr: '' } }
  })
  on('env.get', ($, e) => ({ value: { HOME, CLAUDE_CODE_PLUGIN_DIRS: w.pluginDirs }[e.name] }))
  on('settings.read', () => ({ value: { enabledPlugins: w.enabledPlugins } }))
  on('fs.read', ($, e) => (e.path in w.files ? { value: w.files[e.path] } : { deny: 'no such file' }))
  on('ui.invalidate', () => ({ value: undefined }))
  on('session.start', () => ({ cwd: w.here }))
  on('turn.complete', () => ({ text: '' }))
  on('ui.render', () => ({ type: 'Text', props: {}, children: ['drawn by Claude Code'] }))
  return { checks: () => calls.filter((name) => name === 'python3').length, calls }
}

async function start($, clock) {
  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  await clock.settle()
}

async function drawn($, text: RegExp) {
  const ui = await $.ui.mount(BAND)
  const found = await ui.find({ type: 'Text', text })
  await ui.unmount()
  return found
}

const INSTALLED = JSON.stringify({
  plugins: {
    'guard@market': [{ installPath: '/plugins/guard' }],
    'pane@market': [{ installPath: '/plugins/pane' }],
    'plain@market': [{ installPath: '/plugins/plain' }],
    'off@market': [{ installPath: '/plugins/off' }],
  },
})
const MOD = JSON.stringify({ modules: ['./register.js'] })

test('設定リポジトリの中で、ずれている規範の名前を出し、直ると消す', async ($, on) => {
  const clock = mock.clock(on)
  const w = world({ check: { exitCode: 1, stdout: 'CLAUDE.md\nrules/ci-workflow-authoring.md\n' } })
  fake(on, w)

  await start($, clock)
  expect(await drawn($, /^規範: 未デプロイ（CLAUDE\.md, rules\/ci-workflow-authoring\.md）$/)).toBeDefined()
  expect(await drawn($, /^drawn by Claude Code$/)).toBeDefined()

  w.check = { exitCode: 0, stdout: '' }
  await $.turn.complete({ turnId: 't', answer: 'done', durationMs: 1, isAborted: false, reason: 'answer' })
  await clock.settle()
  expect(await drawn($, /^規範: /)).toBeUndefined()
})

test('検査が走らなかったときは、前の結果を残す', async ($, on) => {
  const clock = mock.clock(on)
  const w = world({ check: { exitCode: 1, stdout: 'CLAUDE.md\n' } })
  fake(on, w)

  await start($, clock)
  w.check = { exitCode: 2, stdout: '' }
  await clock.advance(120_000)
  expect(await drawn($, /^規範: 未デプロイ（CLAUDE\.md）$/)).toBeDefined()
})

test('ほかのリポジトリのセッションでは、install.py を流さない', async ($, on) => {
  const clock = mock.clock(on)
  const f = fake(on, world({ here: '/home/u/Projects/other', check: { exitCode: 1, stdout: 'CLAUDE.md\n' } }))

  await start($, clock)
  await clock.advance(600_000)
  expect(f.checks()).toBe(0)
  expect(await drawn($, /^規範: /)).toBeUndefined()
})

test('他の mod を数え、tool.check を扱うものを名指しする', async ($, on) => {
  const clock = mock.clock(on)
  fake(on, world({
    enabledPlugins: { 'guard@market': true, 'pane@market': true, 'plain@market': true, 'off@market': false },
    pluginDirs: `~/.claude/hir4ta-mods/ci-watch:~/elsewhere/extra`,
    files: {
      [`${HOME}/.claude/plugins/installed_plugins.json`]: INSTALLED,
      '/plugins/guard/hooks/hooks.json': MOD,
      '/plugins/guard/hooks/register.js': "on('tool.check', async ($, e, next) => ({ decision: 'allow' }))",
      '/plugins/pane/hooks/hooks.json': MOD,
      '/plugins/pane/hooks/register.js': "on('ui.render', async ($, e, next) => next(e))",
      // mod を持たないプラグイン
      '/plugins/plain/hooks/hooks.json': JSON.stringify({ hooks: {} }),
      // 無効なプラグインは、tool.check を扱っていても数えない
      '/plugins/off/hooks/hooks.json': MOD,
      '/plugins/off/hooks/register.js': "on('tool.check', async () => ({ decision: 'allow' }))",
      // このリポジトリの mod は数えない
      [`${HOME}/.claude/hir4ta-mods/ci-watch/hooks/hooks.json`]: MOD,
      [`${HOME}/elsewhere/extra/hooks/hooks.json`]: MOD,
      [`${HOME}/elsewhere/extra/hooks/register.js`]: "on('session.start', async ($, e, next) => next(e))",
    },
  }))

  await start($, clock)
  expect(await drawn($, /^他の mod 3 個（deny を上書きできる: guard）$/)).toBeDefined()
})

test('他の mod が無ければ、何も出さない', async ($, on) => {
  const clock = mock.clock(on)
  fake(on, world({
    enabledPlugins: { 'plain@market': true },
    pluginDirs: '~/.claude/hir4ta-mods/ci-watch',
    files: {
      [`${HOME}/.claude/plugins/installed_plugins.json`]: INSTALLED,
      '/plugins/plain/hooks/hooks.json': JSON.stringify({ hooks: {} }),
      [`${HOME}/.claude/hir4ta-mods/ci-watch/hooks/hooks.json`]: MOD,
    },
  }))

  await start($, clock)
  expect(await drawn($, /^他の mod /)).toBeUndefined()
  expect(await drawn($, /^drawn by Claude Code$/)).toBeDefined()
})

test('対話でないセッションでは何も起動しない', async ($, on) => {
  const clock = mock.clock(on)
  const f = fake(on, world())

  await $.session.start({ surface: null, isInteractive: false, cwd: '/work' })
  await clock.advance(600_000)
  expect(f.calls).toEqual([])
})
