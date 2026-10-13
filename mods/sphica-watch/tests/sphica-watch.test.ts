import { expect, test } from 'claude-code/testing'

const BAND = {
  plugin: 'sphica-watch',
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

// sphica が渡す文面の形（deliver.js が組み立てるもの）。Claude Code が先頭に「<イベント> hook additional context: 」を付ける
const START = [
  'SessionStart hook additional context: - 2 sessions waiting to be traced: run /sphica:trace pending.',
  '- trace:02d1edcd-26b8-4e63-85a8-b10d404cd68d/reply-in-japanese (constraint): 日本語で返す',
].join('\n')
const BEFORE_EDIT = [
  'PreToolUse:Edit hook additional context: - trace:02d1edcd-26b8-4e63-85a8-b10d404cd68d/reply-in-japanese (constraint): 日本語で返す',
  '- trace:8f0eeeac-4006-40bc-b7d7-c39373a02d43/katex-override (decision rejected, decided by an AI): KaTeX を固定する',
].join('\n')

function stubs(on) {
  on('ui.invalidate', () => ({ value: undefined }))
  on('prompt.attachment', ($, e) => ({ text: e.text }))
  on('ui.render', () => ({ type: 'Text', props: {}, children: ['drawn by Claude Code'] }))
}

async function drawn($, text: RegExp) {
  const ui = await $.ui.mount(BAND)
  const found = await ui.find({ type: 'Text', text })
  await ui.unmount()
  return found
}

test('フックが渡した記録を重複なく数え、trace 待ちの数を出す', async ($, on) => {
  stubs(on)
  expect(await drawn($, /^sphica: /)).toBeUndefined()

  const start = await $.prompt.attachment({ type: 'hook_additional_context', text: START, origin: { kind: 'hook', event: 'SessionStart' } })
  expect(start.text).toBe(START)
  expect(await drawn($, /^sphica: trace 待ち 2 · 過去の決定 1 件を配信$/)).toBeDefined()

  await $.prompt.attachment({ type: 'hook_additional_context', text: BEFORE_EDIT, origin: { kind: 'hook', event: 'PreToolUse' } })
  expect(await drawn($, /^sphica: trace 待ち 2 · 過去の決定 2 件を配信$/)).toBeDefined()
  expect(await drawn($, /^drawn by Claude Code$/)).toBeDefined()
})

test('フック以外の文面と、sphica の形でない文面は数えない', async ($, on) => {
  stubs(on)
  await $.prompt.attachment({ type: 'reminder', text: BEFORE_EDIT, origin: { kind: 'engine' } })
  await $.prompt.attachment({ type: 'hook_additional_context', text: '- lint: 3 warnings (see log)', origin: { kind: 'hook', event: 'PostToolUse' } })
  expect(await drawn($, /^sphica: /)).toBeUndefined()
})
