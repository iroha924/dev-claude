// sphica のフックが Claude に渡した文面を横から数え、プロンプトの上に 1 行で出す。
// 読むだけで、文面は変えない。sphica を呼ぶことも、外へ出ることもしない。
// 数える目印は sphica の文面の形なので、形が変わると何も出なくなる（壊れはしない）。

// Claude Code は、フックの文面の先頭に「<イベント> hook additional context: 」を付ける。1 行目はその後ろから始まる
const LINE_START = '(?:^|hook additional context: )'
// 渡された記録の 1 行。`- trace:<セッション>/<名前> (decision): …` の形
const RECORD_LINE = new RegExp(LINE_START + '- ([a-z]+:[0-9a-f-]{8,}/[\\w-]+) \\(', 'gm')
// セッションの開始時に出る、trace 待ちの知らせ
const PENDING_LINE = new RegExp(LINE_START + '- (\\d+) sessions? waiting to be traced', 'm')

// このセッションで渡された記録のキー
const delivered = new Set()
// trace 待ちのセッションの数。知らせを見ていなければ null
let pending = null

export function observe(text) {
  let changed = false
  for (const match of text.matchAll(RECORD_LINE)) {
    if (!delivered.has(match[1])) {
      delivered.add(match[1])
      changed = true
    }
  }
  const waiting = text.match(PENDING_LINE)
  if (waiting && Number(waiting[1]) !== pending) {
    pending = Number(waiting[1])
    changed = true
  }
  return changed
}

export function line() {
  const parts = []
  if (pending) parts.push(`trace 待ち ${pending}`)
  if (delivered.size > 0) parts.push(`過去の決定 ${delivered.size} 件を配信`)
  return parts.length > 0 ? `sphica: ${parts.join(' · ')}` : null
}

export function register(on) {
  // 設定のフックが足した文面だけを見る。Claude Code 自身の文面や他の mod の文面は数えない
  on('prompt.attachment', async ($, e, next) => {
    if (e.origin && e.origin.kind === 'hook' && typeof e.text === 'string' && observe(e.text)) {
      $.ui.invalidate('ui.render')
    }
    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const text = line()
    if (text === null) return next(e)
    const { Box, Text } = $.ui.resolve(e)
    const rest = await next(e)
    return Box({ flexDirection: 'column', children: [Text({ dimColor: true, children: [text] }), rest] })
  })
}
