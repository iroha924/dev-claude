import { expect, mock, test } from 'claude-code/testing'
import { summarize } from '../hooks/register.js'

const SHA = '0123456789abcdef0123456789abcdef01234567'
const OTHER = 'fedcba9876543210fedcba9876543210fedcba98'

const BAND = {
  plugin: 'ci-watch',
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

type Run = { status: string; conclusion: string | null; workflowName: string }

// git と gh の代わりに答える。返す内容はテストの途中で差し替えられる
function fakeProcesses(on, world: { head: string; upstream: string; runs: Run[] | null }) {
  const calls: string[] = []
  on('process.run', ($, e) => {
    calls.push(e.argv[0])
    if (e.argv[0] === 'git') {
      return { value: { exitCode: 0, stdout: `${world.head}\n${world.upstream}\n`, stderr: '' } }
    }
    if (world.runs === null) return { value: { exitCode: 1, stdout: '', stderr: 'gh: not logged in' } }
    return { value: { exitCode: 0, stdout: JSON.stringify(world.runs), stderr: '' } }
  })
  on('ui.invalidate', () => ({ value: undefined }))
  on('session.start', () => ({ cwd: '/work' }))
  on('turn.complete', () => ({ text: '' }))
  on('ui.render', () => ({ type: 'Text', props: {}, children: ['drawn by Claude Code'] }))
  return { ghCalls: () => calls.filter((name) => name === 'gh').length, calls }
}

async function drawn($, text: RegExp) {
  const ui = await $.ui.mount(BAND)
  const found = await ui.find({ type: 'Text', text })
  await ui.unmount()
  return found
}

test('summarize は 実行中・失敗・pass を分ける', async () => {
  const pass = { status: 'completed', conclusion: 'success', workflowName: 'test' }
  const fail = { status: 'completed', conclusion: 'failure', workflowName: 'lint' }
  const going = { status: 'in_progress', conclusion: null, workflowName: 'build' }

  expect(summarize(SHA, [pass, going])).toEqual({ text: 'CI 実行中 1/2 · 0123456', color: 'yellow', isSettled: false })
  expect(summarize(SHA, [pass, fail])).toEqual({ text: 'CI ✗ 失敗 1/2: lint · 0123456', color: 'red', isSettled: false })
  expect(summarize(SHA, [pass, pass])).toEqual({ text: 'CI ✓ 2 件 pass · 0123456', color: '#D97757', isSettled: true })
})

test('push 済みの HEAD の CI を帯に出し、pass で確定したら引くのをやめる', async ($, on) => {
  const clock = mock.clock(on)
  const world = {
    head: SHA,
    upstream: SHA,
    runs: [
      { status: 'completed', conclusion: 'success', workflowName: 'test' },
      { status: 'in_progress', conclusion: null, workflowName: 'build' },
    ] as Run[],
  }
  const fake = fakeProcesses(on, world)

  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  await clock.settle()
  expect(await drawn($, /^CI 実行中 1\/2 · 0123456$/)).toBeDefined()
  // 他の mod や Claude Code が帯に出すものは残す
  expect(await drawn($, /^drawn by Claude Code$/)).toBeDefined()

  world.runs = world.runs.map((run) => ({ ...run, status: 'completed', conclusion: 'success' }))
  await clock.advance(60_000)
  expect(await drawn($, /^CI ✓ 2 件 pass · 0123456$/)).toBeDefined()

  const before = fake.ghCalls()
  await clock.advance(180_000)
  expect(fake.ghCalls()).toBe(before)
})

test('失敗は確定にせず、引き続ける', async ($, on) => {
  const clock = mock.clock(on)
  const world = {
    head: SHA,
    upstream: SHA,
    runs: [{ status: 'completed', conclusion: 'failure', workflowName: 'test' }] as Run[],
  }
  const fake = fakeProcesses(on, world)

  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  await clock.settle()
  expect(await drawn($, /^CI ✗ 失敗 1\/1: test · 0123456$/)).toBeDefined()

  world.runs = [{ status: 'completed', conclusion: 'success', workflowName: 'test' }]
  await clock.advance(60_000)
  expect(fake.ghCalls()).toBe(2)
  expect(await drawn($, /^CI ✓ 1 件 pass · 0123456$/)).toBeDefined()
})

test('push していない HEAD では gh を引かず、何も出さない', async ($, on) => {
  const clock = mock.clock(on)
  const fake = fakeProcesses(on, { head: SHA, upstream: OTHER, runs: [] })

  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  await clock.settle()
  expect(fake.ghCalls()).toBe(0)
  expect(await drawn($, /^CI /)).toBeUndefined()
  expect(await drawn($, /^drawn by Claude Code$/)).toBeDefined()
})

test('ターンの終わりに、タイマーを待たずに引き直す', async ($, on) => {
  const clock = mock.clock(on)
  const world = { head: SHA, upstream: OTHER, runs: [] as Run[] }
  const fake = fakeProcesses(on, world)

  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  await clock.settle()
  expect(fake.ghCalls()).toBe(0)

  // このターンの中で push された
  world.upstream = SHA
  world.runs = [{ status: 'queued', conclusion: null, workflowName: 'test' }]
  await $.turn.complete({ turnId: 't', answer: 'done', durationMs: 1, isAborted: false, reason: 'answer' })
  await clock.settle()
  expect(await drawn($, /^CI 実行中 1\/1 · 0123456$/)).toBeDefined()
})

test('push の直後に短いターンが続いても、後から出てきた run を出す', async ($, on) => {
  const clock = mock.clock(on)
  const world = { head: SHA, upstream: SHA, runs: [] as Run[] }
  fakeProcesses(on, world)

  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  await clock.settle()
  // GitHub が run を作る前に、ターンが 3 回終わる
  for (let i = 0; i < 3; i += 1) {
    await $.turn.complete({ turnId: 't' + i, answer: 'done', durationMs: 1, isAborted: false, reason: 'answer' })
    await clock.settle()
  }

  world.runs = [{ status: 'queued', conclusion: null, workflowName: 'test' }]
  await clock.advance(60_000)
  expect(await drawn($, /^CI 実行中 1\/1 · 0123456$/)).toBeDefined()
})

test('CI の無いリポジトリでは、3 分空だったら引くのをやめる', async ($, on) => {
  const clock = mock.clock(on)
  const fake = fakeProcesses(on, { head: SHA, upstream: SHA, runs: [] })

  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  await clock.settle()
  await clock.advance(600_000)
  // 開始時と 60 秒・120 秒・180 秒の 4 回。180 秒の回で確定する
  expect(fake.ghCalls()).toBe(4)
  expect(await drawn($, /^CI /)).toBeUndefined()
})

test('gh が 3 回続けて失敗したら、このセッションでは引くのをやめる', async ($, on) => {
  const clock = mock.clock(on)
  const fake = fakeProcesses(on, { head: SHA, upstream: SHA, runs: null })

  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  await clock.settle()
  await clock.advance(600_000)
  expect(fake.ghCalls()).toBe(3)
})

test('対話でないセッションでは何も起動しない', async ($, on) => {
  const clock = mock.clock(on)
  const fake = fakeProcesses(on, { head: SHA, upstream: SHA, runs: [] })

  await $.session.start({ surface: null, isInteractive: false, cwd: '/work' })
  await clock.advance(600_000)
  await $.turn.complete({ turnId: 't', answer: 'done', durationMs: 1, isAborted: false, reason: 'answer' })
  await clock.settle()
  expect(fake.calls).toEqual([])
})
