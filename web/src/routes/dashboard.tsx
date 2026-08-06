import { ChevronDownIcon, ExternalLinkIcon, TriangleAlertIcon } from 'lucide-react'
import { CartesianGrid, Line, LineChart, XAxis, YAxis } from 'recharts'
import { AdoptionLedger, Tag, type Tone } from '@/components/status-mark'
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from '@/components/ui/accordion'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ChartContainer, ChartTooltip, ChartTooltipContent } from '@/components/ui/chart'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible'
import { HoverCard, HoverCardContent, HoverCardTrigger } from '@/components/ui/hover-card'
import { Progress } from '@/components/ui/progress'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useAsync } from '@/hooks/use-async'
import type { Enums, Tables } from '@/lib/database.types'
import { supabase } from '@/lib/supabase'

type Status = Enums<'application_status'>

// 未検証がこれを超えたら注意色を当てる。週次監査なので 2 週で 1 回落としたことになる。
const STALE_DAYS = 14

const PROPOSAL: Record<Enums<'proposal_status'>, { label: string; tone: Tone }> = {
  planned: { label: 'PR 未作成', tone: 'warn' },
  pending: { label: 'ブランチのみ', tone: 'warn' },
  open: { label: 'レビュー待ち', tone: 'warn' },
  merged: { label: '取り込み済み', tone: 'ok' },
  // 却下は失敗ではなく判断なので沈ませる
  rejected: { label: '却下', tone: 'neutral' },
}

const TRIAGE: Record<Enums<'triage_level'>, Tone> = { S: 'bad', A: 'warn', B: 'neutral' }

const daysSince = (ymd: string | null) =>
  ymd === null
    ? null
    : Math.floor((Date.now() - new Date(`${ymd}T00:00:00Z`).getTime()) / 86_400_000)

async function load() {
  if (!supabase) throw new Error('設定が無い')
  const [items, scorecards, timeline, proposals, freshness] = await Promise.all([
    supabase.from('knowledge_items').select('status'),
    supabase.from('scorecards').select('*').order('scored_on').order('seq'),
    supabase.from('timeline_items').select('*').order('run_date', { ascending: false }),
    supabase.from('proposals').select('*').order('proposed_on', { ascending: false }),
    supabase.from('freshness').select('*').order('path'),
  ])
  for (const r of [items, scorecards, timeline, proposals, freshness]) {
    if (r.error) throw new Error(r.error.message)
  }
  return {
    counts: (items.data ?? []).reduce<Record<string, number>>((acc, r) => {
      acc[r.status] = (acc[r.status] ?? 0) + 1
      return acc
    }, {}),
    scorecards: scorecards.data ?? [],
    timeline: timeline.data ?? [],
    proposals: proposals.data ?? [],
    freshness: freshness.data ?? [],
  }
}

export function Dashboard() {
  const { data, error, loading } = useAsync(load, [])

  if (loading) return <DashboardSkeleton />
  if (error) {
    return (
      <Alert variant="destructive">
        <AlertTitle>読み込めなかった</AlertTitle>
        <AlertDescription>{error}</AlertDescription>
      </Alert>
    )
  }
  if (!data) return null

  const latest = data.scorecards.at(-1)
  const stale = data.freshness.filter((f) => {
    const d = daysSince(f.verified_on)
    return d === null || d > STALE_DAYS
  })
  const openProposals = data.proposals.filter((p) => PROPOSAL[p.status].tone === 'warn')

  // 月ごとに畳む。元仕様の「当月だけ開く」を踏襲する。
  const byMonth = new Map<string, Tables<'timeline_items'>[]>()
  for (const t of data.timeline) {
    const m = t.run_date.slice(0, 7)
    byMonth.set(m, [...(byMonth.get(m) ?? []), t])
  }
  const months = [...byMonth.keys()]

  return (
    <div className="space-y-10">
      {stale.length > 0 && (
        <Alert className="border-warn/40 bg-warn-soft">
          <TriangleAlertIcon className="text-warn" />
          <AlertTitle>
            {stale.length} 件が {STALE_DAYS} 日以上照合されていない
          </AlertTitle>
          <AlertDescription>
            週次監査が拾えていない対象がある。下の「監査の鮮度」で対象を確認する。
          </AlertDescription>
        </Alert>
      )}

      <section className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>採用の内訳</CardTitle>
            <CardDescription>
              観察を集めることが目的ではない。当てるかどうかを決めた記録である
            </CardDescription>
          </CardHeader>
          <CardContent>
            <AdoptionLedger counts={data.counts as Record<Status, number>} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>直近のスコア</CardTitle>
            <CardDescription>
              {latest ? `${latest.scored_on} の監査 / ${latest.method}` : '記録なし'}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex items-end gap-3">
              <span className="text-accent-strong tnum text-5xl leading-none font-semibold">
                {latest?.score ?? '—'}
              </span>
              <span className="text-muted-foreground pb-1 text-sm">/ 100</span>
              {latest?.prev_score != null && (
                <Tag tone={latest.score >= latest.prev_score ? 'ok' : 'bad'} className="mb-1">
                  前回 {latest.prev_score}
                </Tag>
              )}
            </div>
            <Progress value={latest?.score ?? 0} />
            {latest?.open_findings != null && (
              <div className="space-y-1.5">
                <p className="text-sm">
                  <span className="tnum text-warn font-semibold">{latest.open_findings} 件</span>
                  <span className="text-muted-foreground">
                    {' '}
                    が {latest.scored_on} の監査時点で未解決
                  </span>
                </p>
                {/* 「提案の行き先」の 0 件と矛盾して見えるので、別物だと明示する */}
                <p className="text-muted-foreground text-xs leading-relaxed">
                  これは監査が挙げた指摘の数で、下の「提案」とは別。正しさ・セキュリティ・明示要件に
                  効かない指摘は意図的に提案にしない（`rules/code-review-triage.md`）。
                </p>
                {latest.note && (
                  <Collapsible>
                    <CollapsibleTrigger className="text-accent-strong flex items-center gap-1 text-xs underline underline-offset-2">
                      内訳を見る
                      <ChevronDownIcon className="size-3" />
                    </CollapsibleTrigger>
                    <CollapsibleContent className="text-muted-foreground pt-2 text-xs leading-relaxed">
                      {latest.note}
                    </CollapsibleContent>
                  </Collapsible>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </section>

      {data.scorecards.length > 1 && (
        <section className="space-y-3">
          <h2 className="text-lg font-semibold">スコアの推移</h2>
          <ChartContainer
            config={{ score: { label: 'スコア', color: 'var(--accent-strong)' } }}
            className="h-56 w-full"
          >
            <LineChart data={data.scorecards} margin={{ left: 4, right: 12, top: 8 }}>
              <CartesianGrid vertical={false} strokeDasharray="2 4" />
              <XAxis dataKey="scored_on" tickLine={false} axisLine={false} fontSize={11} />
              <YAxis domain={[0, 100]} tickLine={false} axisLine={false} width={28} fontSize={11} />
              <ChartTooltip content={<ChartTooltipContent />} />
              <Line
                dataKey="score"
                type="monotone"
                stroke="var(--color-score)"
                strokeWidth={2}
                dot={{ r: 3 }}
              />
            </LineChart>
          </ChartContainer>
        </section>
      )}

      <section className="space-y-3">
        <div className="flex flex-wrap items-baseline gap-3">
          <h2 className="text-lg font-semibold">提案の行き先</h2>
          <p className="text-muted-foreground text-xs">
            PR として起票した提案。未解決 {openProposals.length} / 全 {data.proposals.length} 件
          </p>
        </div>
        <ul className="divide-y">
          {data.proposals.map((p) => (
            <li key={p.id} className="flex items-baseline gap-3 py-2.5">
              <span className="tnum text-muted-foreground w-20 shrink-0 text-xs">
                {p.proposed_on}
              </span>
              <div className="min-w-0 flex-1">
                <p className="text-sm leading-snug">{p.title}</p>
                {p.reason && (
                  <HoverCard>
                    <HoverCardTrigger asChild>
                      <button
                        type="button"
                        className="text-accent-strong mt-0.5 text-xs underline underline-offset-2"
                      >
                        理由を見る
                      </button>
                    </HoverCardTrigger>
                    <HoverCardContent className="w-80 text-xs leading-relaxed">
                      {p.reason}
                    </HoverCardContent>
                  </HoverCard>
                )}
              </div>
              <Tag tone={PROPOSAL[p.status].tone} className="shrink-0">
                {PROPOSAL[p.status].label}
              </Tag>
              {p.pr_url && (
                <a
                  href={p.pr_url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-muted-foreground hover:text-accent-strong shrink-0"
                  aria-label="PR を開く"
                >
                  <ExternalLinkIcon className="size-3.5" />
                </a>
              )}
            </li>
          ))}
        </ul>
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">巡回の履歴</h2>
        <Accordion type="multiple" defaultValue={months.slice(0, 1)}>
          {months.map((m) => {
            const rows = byMonth.get(m) ?? []
            return (
              <AccordionItem key={m} value={m}>
                <AccordionTrigger>
                  <span className="tnum font-semibold">{m}</span>
                  <span className="text-muted-foreground mr-2 ml-auto text-xs font-normal">
                    {rows.length} 件
                  </span>
                </AccordionTrigger>
                <AccordionContent>
                  <ul className="divide-y">
                    {rows.map((t) => (
                      <li key={t.id} className="flex items-baseline gap-3 py-2">
                        <Tag tone={TRIAGE[t.triage]} className="w-7 shrink-0 justify-center">
                          {t.triage}
                        </Tag>
                        <div className="min-w-0 flex-1">
                          {t.url ? (
                            <a
                              href={t.url}
                              target="_blank"
                              rel="noreferrer"
                              className="hover:text-accent-strong text-sm underline decoration-decor underline-offset-2"
                            >
                              {t.title}
                            </a>
                          ) : (
                            <span className="text-sm">{t.title}</span>
                          )}
                          {t.note && (
                            <p className="text-muted-foreground text-xs leading-snug">{t.note}</p>
                          )}
                        </div>
                        <span className="text-muted-foreground hidden shrink-0 text-xs sm:inline">
                          {t.source}
                        </span>
                      </li>
                    ))}
                  </ul>
                </AccordionContent>
              </AccordionItem>
            )
          })}
        </Accordion>
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">監査の鮮度</h2>
        <p className="text-muted-foreground text-sm">
          週次監査が各ファイルを最後に照合した日。{STALE_DAYS} 日を超えたものに色を付けている。
        </p>
        <ScrollArea className="h-72 rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>対象</TableHead>
                <TableHead className="w-28">最終照合</TableHead>
                <TableHead className="w-20 text-right">経過</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.freshness.map((f) => {
                const d = daysSince(f.verified_on)
                const old = d === null || d > STALE_DAYS
                return (
                  <TableRow key={f.path}>
                    <TableCell className="font-mono text-xs">{f.path}</TableCell>
                    <TableCell className="tnum text-xs">{f.verified_on ?? '未照合'}</TableCell>
                    <TableCell className="text-right">
                      {old ? (
                        <Tag tone="warn">{d === null ? '未照合' : `${d}日`}</Tag>
                      ) : (
                        <span className="tnum text-muted-foreground text-xs">{d}日</span>
                      )}
                    </TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
        </ScrollArea>
      </section>
    </div>
  )
}

function DashboardSkeleton() {
  return (
    <div className="space-y-8">
      <div className="grid gap-6 lg:grid-cols-2">
        <Skeleton className="h-48" />
        <Skeleton className="h-48" />
      </div>
      <Skeleton className="h-56" />
      <Skeleton className="h-40" />
    </div>
  )
}
