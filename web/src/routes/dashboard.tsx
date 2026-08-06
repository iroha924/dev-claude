import { ExternalLinkIcon, TriangleAlertIcon } from 'lucide-react'
import { CartesianGrid, Line, LineChart, XAxis, YAxis } from 'recharts'
import { AdoptionLedger } from '@/components/status-mark'
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from '@/components/ui/accordion'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ChartContainer, ChartTooltip, ChartTooltipContent } from '@/components/ui/chart'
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

const PROPOSAL_LABEL: Record<Enums<'proposal_status'>, string> = {
  planned: 'PR 未作成',
  pending: 'ブランチのみ',
  open: 'レビュー待ち',
  merged: '取り込み済み',
  rejected: '却下',
}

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
  const openProposals = data.proposals.filter(
    (p) => p.status === 'planned' || p.status === 'pending' || p.status === 'open',
  )

  // 月ごとに畳む。元仕様の「当月だけ開く」を踏襲する。
  const byMonth = new Map<string, Tables<'timeline_items'>[]>()
  for (const t of data.timeline) {
    const m = t.run_date.slice(0, 7)
    byMonth.set(m, [...(byMonth.get(m) ?? []), t])
  }
  const months = [...byMonth.keys()]

  return (
    <div className="space-y-10">
      {/* 注意色は 1 ページに 1 箇所だけ。ここ(鮮度)に使うので他では使わない */}
      {stale.length > 0 && (
        <Alert className="border-l-warn border-l-2">
          <TriangleAlertIcon className="text-warn" />
          <AlertTitle className="font-display">
            {stale.length} 件が {STALE_DAYS} 日以上照合されていない
          </AlertTitle>
          <AlertDescription>
            週次監査が拾えていない対象がある。下の「監査の鮮度」で対象を確認する。
          </AlertDescription>
        </Alert>
      )}

      <section className="grid gap-6 sm:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="font-display">採用の内訳</CardTitle>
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
            <CardTitle className="font-display">直近のスコア</CardTitle>
            <CardDescription>
              {latest ? `${latest.scored_on} / ${latest.method}` : '記録なし'}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex items-end gap-3">
              <span className="tnum font-display text-5xl leading-none">
                {latest?.score ?? '—'}
              </span>
              <span className="text-muted-foreground pb-1 text-sm">/ 100</span>
              {latest?.prev_score != null && (
                <span className="text-muted-foreground pb-1 text-xs">前回 {latest.prev_score}</span>
              )}
            </div>
            <Progress value={latest?.score ?? 0} />
            {latest?.open_findings != null && (
              <p className="text-muted-foreground text-xs">
                未解決の指摘 {latest.open_findings} 件
              </p>
            )}
          </CardContent>
        </Card>
      </section>

      {data.scorecards.length > 1 && (
        <section className="space-y-3">
          <h2 className="text-xl">スコアの推移</h2>
          <ChartContainer
            config={{ score: { label: 'スコア', color: 'var(--chart-2)' } }}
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
                dot={{ r: 2 }}
              />
            </LineChart>
          </ChartContainer>
        </section>
      )}

      <section className="space-y-3">
        <h2 className="text-xl">提案の行き先</h2>
        {openProposals.length === 0 && (
          <p className="text-muted-foreground text-sm">未解決の提案はない。</p>
        )}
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
                        className="text-muted-foreground decoration-decor mt-0.5 text-xs underline underline-offset-2"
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
              <Badge variant="outline" className="shrink-0 font-normal">
                {PROPOSAL_LABEL[p.status]}
              </Badge>
              {p.pr_url && (
                <a
                  href={p.pr_url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-muted-foreground hover:text-foreground shrink-0"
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
        <h2 className="text-xl">巡回の履歴</h2>
        <Accordion type="multiple" defaultValue={months.slice(0, 1)}>
          {months.map((m) => {
            const rows = byMonth.get(m) ?? []
            return (
              <AccordionItem key={m} value={m}>
                <AccordionTrigger className="font-display">
                  <span className="tnum">{m}</span>
                  <span className="text-muted-foreground ml-auto mr-2 text-xs font-normal">
                    {rows.length} 件
                  </span>
                </AccordionTrigger>
                <AccordionContent>
                  <ul className="divide-y">
                    {rows.map((t) => (
                      <li key={t.id} className="flex items-baseline gap-3 py-2">
                        <span
                          className="tnum text-decor w-5 shrink-0 text-xs"
                          title={`トリアージ ${t.triage}`}
                        >
                          {t.triage}
                        </span>
                        <div className="min-w-0 flex-1">
                          {t.url ? (
                            <a
                              href={t.url}
                              target="_blank"
                              rel="noreferrer"
                              className="decoration-decor text-sm underline underline-offset-2"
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
                        <span className="text-muted-foreground shrink-0 text-xs">{t.source}</span>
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
        <h2 className="text-xl">監査の鮮度</h2>
        <p className="text-muted-foreground text-sm">
          週次監査が各ファイルを最後に照合した日。{STALE_DAYS} 日を超えたものに線を引いている。
        </p>
        <ScrollArea className="h-72 rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>対象</TableHead>
                <TableHead className="w-28">最終照合</TableHead>
                <TableHead className="w-16 text-right">経過</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.freshness.map((f) => {
                const d = daysSince(f.verified_on)
                const old = d === null || d > STALE_DAYS
                return (
                  <TableRow key={f.path} className={old ? 'border-l-warn border-l-2' : undefined}>
                    <TableCell className="font-mono text-xs">{f.path}</TableCell>
                    <TableCell className="tnum text-xs">{f.verified_on ?? '未照合'}</TableCell>
                    <TableCell className="tnum text-right text-xs">
                      {d === null ? '—' : `${d}日`}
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
      <div className="grid gap-6 sm:grid-cols-2">
        <Skeleton className="h-48" />
        <Skeleton className="h-48" />
      </div>
      <Skeleton className="h-56" />
      <Skeleton className="h-40" />
    </div>
  )
}
