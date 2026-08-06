import type { Enums } from '@/lib/database.types'
import { cn } from '@/lib/utils'

type Status = Enums<'application_status'>

// この記録の性質は「観察のほとんどは採用されない」ことにある(実測: 反映済み 12 /
// 検討中 10 / 見送り 11)。だから適用状況は付随情報ではなく主役で、行の左に立つ罫線で表す。
//
// 塗らないのはブランドの制約から来ている。アースカラーをライトで文字や地に使うと
// コントラストが 3.4:1 前後まで落ちて AA に届かない。前景の「線」に使えば通る。
// 制約と主役が同じ答えに行き着いたので、そこに寄せた。
const RULE: Record<Status, string> = {
  反映済み: 'border-l-2 border-l-ok border-solid',
  検討中: 'border-l-2 border-l-foreground border-dotted',
  見送り: 'border-l border-l-decor border-solid',
}

const NOTE: Record<Status, string> = {
  反映済み: 'rules や設定に落ちている',
  検討中: '反映先を決めていない',
  見送り: 'この環境には当てないと決めた',
}

export function statusNote(status: Status) {
  return NOTE[status]
}

/** 行の左端に立てる罫線。適用状況を色ではなく線種で読ませる。 */
export function StatusRule({ status, className }: { status: Status; className?: string }) {
  return <div aria-hidden className={cn('self-stretch', RULE[status], className)} />
}

/** 一覧やヘッダーで status を言葉として出す。見送りは沈ませる。 */
export function StatusLabel({ status }: { status: Status }) {
  return (
    <span
      className={cn(
        'font-display text-sm',
        status === '見送り' ? 'text-muted-foreground' : 'text-foreground',
      )}
    >
      {status}
    </span>
  )
}

/**
 * 採用の内訳。件数を棒の「長さ」で見せる — 塗りではなく罫線の長さなので
 * ブランドの「塗りを使わない」に収まる。
 */
export function AdoptionLedger({ counts }: { counts: Record<Status, number> }) {
  const order: Status[] = ['反映済み', '検討中', '見送り']
  const total = order.reduce((n, s) => n + (counts[s] ?? 0), 0) || 1

  return (
    <dl className="space-y-3">
      {order.map((s) => {
        const n = counts[s] ?? 0
        return (
          <div key={s} className="flex items-baseline gap-4">
            <dt className="w-20 shrink-0">
              <StatusLabel status={s} />
            </dt>
            <dd className="flex flex-1 items-center gap-3">
              <span className="tnum font-display w-8 text-right text-2xl leading-none">{n}</span>
              <span
                aria-hidden
                className={cn(
                  'h-px',
                  s === '反映済み' ? 'bg-ok' : s === '検討中' ? 'bg-foreground' : 'bg-decor',
                )}
                style={{ width: `${(n / total) * 100}%` }}
              />
              <span className="text-muted-foreground text-xs">{NOTE[s]}</span>
            </dd>
          </div>
        )
      })}
    </dl>
  )
}
