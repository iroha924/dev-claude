import { Badge } from '@/components/ui/badge'
import type { Enums } from '@/lib/database.types'
import { cn } from '@/lib/utils'

type Status = Enums<'application_status'>

// 色は「淡い地 + 同色相の暗い文字」の組で使う。ブランドのテラコッタとセージは
// そのままでは文字に使えない明るさなので(ライトで 3.68:1 / 3.36:1)、
// index.css で暗くした対を定義してある。地に敷けば AA を満たしつつ色数を増やせる。
export type Tone = 'ok' | 'warn' | 'bad' | 'accent' | 'neutral'

const TONE: Record<Tone, string> = {
  ok: 'bg-ok-soft text-ok border-ok/30',
  warn: 'bg-warn-soft text-warn border-warn/30',
  bad: 'bg-bad-soft text-bad border-bad/30',
  accent: 'bg-accent-soft text-accent-strong border-accent-strong/30',
  neutral: 'bg-muted text-muted-foreground border-border',
}

export function Tag({
  tone = 'neutral',
  className,
  children,
}: {
  tone?: Tone
  className?: string
  children: React.ReactNode
}) {
  return (
    <Badge variant="outline" className={cn('font-normal', TONE[tone], className)}>
      {children}
    </Badge>
  )
}

// 見送りを bad(煉瓦)にしない。却下は失敗ではなく判断なので、色で咎めずに沈ませる。
const STATUS_TONE: Record<Status, Tone> = {
  反映済み: 'ok',
  検討中: 'warn',
  見送り: 'neutral',
}

const NOTE: Record<Status, string> = {
  反映済み: 'rules や設定に落ちている',
  検討中: '反映先を決めていない',
  見送り: 'この環境には当てないと決めた',
}

export function statusNote(status: Status) {
  return NOTE[status]
}

export function statusTone(status: Status) {
  return STATUS_TONE[status]
}

// この記録の性質は「観察のほとんどは採用されない」ことにある(実測: 反映済み 12 /
// 検討中 10 / 見送り 11)。だから適用状況は付随情報ではなく主役で、行の左に立つ罫線でも表す。
const RULE: Record<Status, string> = {
  反映済み: 'border-l-2 border-l-ok border-solid',
  検討中: 'border-l-2 border-l-warn border-solid',
  見送り: 'border-l border-l-decor border-solid',
}

/** 行の左端に立てる罫線。一覧を走り読みするときに色で状態が分かる。 */
export function StatusRule({ status, className }: { status: Status; className?: string }) {
  return <div aria-hidden className={cn('self-stretch', RULE[status], className)} />
}

export function StatusTag({ status }: { status: Status }) {
  return <Tag tone={STATUS_TONE[status]}>{status}</Tag>
}

function Fill({ status, ratio }: { status: Status; ratio: number }) {
  return (
    <span
      className={cn(
        'block h-full rounded-full',
        status === '反映済み' ? 'bg-ok' : status === '検討中' ? 'bg-warn' : 'bg-decor',
      )}
      style={{ width: `${ratio * 100}%` }}
    />
  )
}

/**
 * 採用の内訳。件数を棒の「長さ」で見せる。
 */
export function AdoptionLedger({ counts }: { counts: Record<Status, number> }) {
  const order: Status[] = ['反映済み', '検討中', '見送り']
  const total = order.reduce((n, s) => n + (counts[s] ?? 0), 0) || 1

  return (
    <dl className="space-y-3">
      {order.map((s) => {
        const n = counts[s] ?? 0
        return (
          // 列を固定する。棒を可変幅にすると、後ろの説明文が件数に応じて動く。
          // 棒は「枠のある溝」の中で伸ばし、溝そのものの幅は変えない。
          <div
            key={s}
            className="grid grid-cols-[5.5rem_2rem_1fr] items-center gap-x-3 gap-y-2 sm:grid-cols-[5.5rem_2rem_6rem_1fr]"
          >
            <dt>
              <StatusTag status={s} />
            </dt>
            <dd className="tnum text-right text-2xl leading-none font-semibold">{n}</dd>
            <dd aria-hidden className="bg-border hidden h-1 overflow-hidden rounded-full sm:block">
              <Fill status={s} ratio={n / total} />
            </dd>
            <dd className="text-muted-foreground text-xs">{NOTE[s]}</dd>
            {/* 狭い画面では溝を挟む列が取れないので、行の下に全幅で敷く。
                数字だけが縦に並ぶより、割合が一目で分かる。 */}
            <dd
              aria-hidden
              className="bg-border col-span-3 h-1 overflow-hidden rounded-full sm:hidden"
            >
              <Fill status={s} ratio={n / total} />
            </dd>
          </div>
        )
      })}
    </dl>
  )
}
