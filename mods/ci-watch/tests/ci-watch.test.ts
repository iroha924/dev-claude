import { expect, mock, test } from 'claude-code/testing'
import { describePr, summarize } from '../hooks/register.js'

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

type Run = { status: string; conclusion: string | null; workflowName: string; url?: string }
type Pr = { number: number; state: string; isDraft: boolean; reviewDecision: string; mergeable: string; url: string }

// git と gh の代わりに答える。返す内容はテストの途中で差し替えられる
function fakeProcesses(on, world: { head: string; upstream: string; runs: Run[] | null; pr?: Pr | null }) {
  const calls: string[] = []
  on('process.run', ($, e) => {
    calls.push(e.argv[0] === 'gh' ? `gh ${e.argv[1]}` : e.argv[0])
    if (e.argv[0] === 'git') {
      return { value: { exitCode: 0, stdout: `${world.head}\n${world.upstream}\n`, stderr: '' } }
    }
    if (e.argv[1] === 'pr') {
      if (!world.pr) return { value: { exitCode: 1, stdout: '', stderr: 'no pull requests found' } }
      return { value: { exitCode: 0, stdout: JSON.stringify(world.pr), stderr: '' } }
    }
    if (world.runs === null) return { value: { exitCode: 1, stdout: '', stderr: 'gh: not logged in' } }
    return { value: { exitCode: 0, stdout: JSON.stringify(world.runs), stderr: '' } }
  })
  on('ui.invalidate', () => ({ value: undefined }))
  on('session.start', () => ({ cwd: '/work' }))
  on('turn.complete', () => ({ text: '' }))
  on('ui.render', () => ({ type: 'Text', props: {}, children: ['drawn by Claude Code'] }))
  return {
    ghCalls: () => calls.filter((name) => name === 'gh run').length,
    prCalls: () => calls.filter((name) => name === 'gh pr').length,
    calls,
  }
}

async function drawn($, text: RegExp) {
  const ui = await $.ui.mount(BAND)
  const found = await ui.find({ type: 'Text', text })
  await ui.unmount()
  return found
}

test('summarize は 実行中・失敗・pass を分ける', async () => {
  const pass = { status: 'completed', conclusion: 'success', workflowName: 'test' }
  const fail = { status: 'completed', conclusion: 'failure', workflowName: 'lint', url: 'https://github.com/o/r/actions/runs/1' }
  const going = { status: 'in_progress', conclusion: null, workflowName: 'build' }

  expect(summarize(SHA, [pass, going])).toEqual({ text: 'CI 実行中 1/2 · 0123456', color: 'yellow', url: null, isSettled: false })
  expect(summarize(SHA, [pass, fail])).toEqual({
    text: 'CI ✗ 失敗 1/2: lint · 0123456', color: 'red', url: 'https://github.com/o/r/actions/runs/1', isSettled: false,
  })
  expect(summarize(SHA, [pass, pass])).toEqual({ text: 'CI ✓ 2 件 pass · 0123456', color: '#D97757', url: null, isSettled: true })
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

const OPEN_PR: Pr = {
  number: 65, state: 'OPEN', isDraft: false, reviewDecision: 'REVIEW_REQUIRED', mergeable: 'MERGEABLE',
  url: 'https://github.com/o/r/pull/65',
}

test('describePr は 状態・レビュー・merge の可否を並べる', async () => {
  expect(describePr(OPEN_PR)).toEqual({ label: 'PR #65', text: 'レビュー待ち · merge 可', url: OPEN_PR.url, isOpen: true })
  expect(describePr({ ...OPEN_PR, isDraft: true, reviewDecision: '', mergeable: 'CONFLICTING' }).text).toBe('ドラフト · コンフリクト')
  expect(describePr({ ...OPEN_PR, state: 'MERGED' })).toEqual({ label: 'PR #65', text: 'merge 済み', url: OPEN_PR.url, isOpen: false })
  expect(describePr({ ...OPEN_PR, reviewDecision: '', mergeable: 'UNKNOWN' }).text).toBe('')
})

test('失敗した run のページへのリンクと、PR へのリンクを出す', async ($, on) => {
  const clock = mock.clock(on)
  fakeProcesses(on, {
    head: SHA,
    upstream: SHA,
    runs: [{ status: 'completed', conclusion: 'failure', workflowName: 'test', url: 'https://github.com/o/r/actions/runs/9' }],
    pr: OPEN_PR,
  })

  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  await clock.settle()
  const ui = await $.ui.mount(BAND)
  const log = await ui.find({ type: 'Link', text: 'ログ' })
  const link = await ui.find({ type: 'Link', text: 'PR #65' })
  const state = await ui.find({ type: 'Text', text: 'レビュー待ち · merge 可' })
  await ui.unmount()
  expect(log?.props.href).toBe('https://github.com/o/r/actions/runs/9')
  expect(link?.props.href).toBe('https://github.com/o/r/pull/65')
  expect(state).toBeDefined()
})

test('開いている PR はタイマーでも引き直し、merge されたらやめる', async ($, on) => {
  const clock = mock.clock(on)
  const world = { head: SHA, upstream: SHA, runs: [] as Run[], pr: OPEN_PR as Pr | null }
  const fake = fakeProcesses(on, world)

  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  await clock.settle()
  expect(fake.prCalls()).toBe(1)

  world.pr = { ...OPEN_PR, state: 'MERGED' }
  await clock.advance(60_000)
  expect(fake.prCalls()).toBe(2)
  expect(await drawn($, /^merge 済み$/)).toBeDefined()

  await clock.advance(300_000)
  expect(fake.prCalls()).toBe(2)
})

test('PR の無いブランチでは、タイマーでは PR を探さない', async ($, on) => {
  const clock = mock.clock(on)
  const fake = fakeProcesses(on, { head: SHA, upstream: SHA, runs: [], pr: null })

  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  await clock.settle()
  await clock.advance(300_000)
  expect(fake.prCalls()).toBe(1)

  await $.turn.complete({ turnId: 't', answer: 'done', durationMs: 1, isAborted: false, reason: 'answer' })
  await clock.settle()
  expect(fake.prCalls()).toBe(2)
})
