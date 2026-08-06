import { ClockCounterClockwise, GitPullRequest, ShieldCheck, Warning } from '@phosphor-icons/react'
import { ChevronDownIcon, ExternalLinkIcon } from 'lucide-react'
import { CartesianGrid, Line, LineChart, XAxis, YAxis } from 'recharts'
import { Page } from '@/components/page'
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
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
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
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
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

  return (
    <Page className="space-y-8">
      {stale.length > 0 && (
        <Alert className="border-warn/40 bg-warn-soft">
          <Warning className="text-warn size-5" weight="duotone" />
          <AlertTitle>
            {stale.length} 件が {STALE_DAYS} 日以上照合されていない
          </AlertTitle>
          <AlertDescription>
            週次監査が拾えていない対象がある。「監査の鮮度」タブで対象を確認する。
          </AlertDescription>
        </Alert>
      )}

      <section className="grid items-start gap-6 lg:grid-cols-2">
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

        <ScoreCard latest={latest} />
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
              {/* 年は 1 本の折れ線の中で変わらないので落とす。狭い画面で目盛りが
                  間引かれて日付が読めなくなるのを避ける */}
              <XAxis
                dataKey="scored_on"
                tickFormatter={(v: string) => v.slice(5)}
                tickLine={false}
                axisLine={false}
                fontSize={11}
              />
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

      {/* 3 つの帳簿はタブで切り替える。縦に積むと 1 画面に入らず、
          「今どれを見ているか」が分からなくなる。件数はタブに出して、
          開かなくても「見るべきものがあるか」が分かるようにする。 */}
      <Tabs defaultValue="proposals">
        {/* 狭い画面では 3 等分の帯にする。inline-flex のまま置くと 650px 必要で
            右 2 つが画面外に出る(390px で実測)。ラベルは縮めるのではなく、
            タブとして読める最短形を別に持つ。 */}
        <TabsList className="grid w-full grid-cols-3 sm:inline-flex sm:w-fit">
          <TabsTrigger value="proposals" className="gap-1.5">
            <GitPullRequest className="size-4" weight="duotone" />
            <span className="sm:hidden">提案</span>
            <span className="hidden sm:inline">提案の行き先</span>
            <Tag tone={openProposals.length ? 'warn' : 'neutral'}>{openProposals.length}</Tag>
          </TabsTrigger>
          <TabsTrigger value="timeline" className="gap-1.5">
            <ClockCounterClockwise className="size-4" weight="duotone" />
            <span className="sm:hidden">履歴</span>
            <span className="hidden sm:inline">巡回の履歴</span>
            <Tag tone="neutral">{data.timeline.length}</Tag>
          </TabsTrigger>
          <TabsTrigger value="freshness" className="gap-1.5">
            <ShieldCheck className="size-4" weight="duotone" />
            <span className="sm:hidden">鮮度</span>
            <span className="hidden sm:inline">監査の鮮度</span>
            <Tag tone={stale.length ? 'warn' : 'ok'}>{stale.length || data.freshness.length}</Tag>
          </TabsTrigger>
        </TabsList>

        <TabsContent value="proposals" className="pt-4">
          <Card>
            <CardHeader>
              <CardTitle>提案の行き先</CardTitle>
              <CardDescription>
                PR として起票した提案。未解決 {openProposals.length} / 全 {data.proposals.length} 件
              </CardDescription>
            </CardHeader>
            <CardContent>
              {/* sm 以上は table-fixed。列幅が中身に引っ張られず、タイトルは残り幅で省略する。
                  狭い画面では起票日と状態の列を落とし、タイトルの下へ畳む —
                  390px だと固定幅 264px を引いてタイトルに 94px しか残らない(実測)。
                  そこで table-fixed を外すのが要点: 固定レイアウトは**先頭行のセル**から
                  列幅を取るので、見出し行を display:none にすると基準が消えて
                  残り 2 列が均等に割れる(実測: タイトルが幅の半分になり右半分が空いた)。 */}
              <Table className="sm:table-fixed">
                {/* 狭い画面では列が「タイトル」1 本になるので、見出し行は要らない */}
                <TableHeader className="hidden sm:table-header-group">
                  <TableRow>
                    <TableHead className="hidden w-24 sm:table-cell">起票日</TableHead>
                    <TableHead>タイトル</TableHead>
                    <TableHead className="hidden w-32 sm:table-cell">状態</TableHead>
                    <TableHead className="w-10" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {data.proposals.map((p) => (
                    <TableRow key={p.id}>
                      <TableCell className="tnum text-muted-foreground hidden align-top text-xs sm:table-cell">
                        {p.proposed_on}
                      </TableCell>
                      {/* TableCell の既定は whitespace-nowrap。狭い画面では折り返させないと
                          タイトルが隣の列へはみ出して切れる */}
                      <TableCell className="align-top whitespace-normal sm:whitespace-nowrap">
                        <p className="text-sm leading-snug sm:truncate" title={p.title}>
                          {p.title}
                        </p>
                        <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 sm:hidden">
                          <span className="tnum text-muted-foreground text-xs">
                            {p.proposed_on}
                          </span>
                          <Tag tone={PROPOSAL[p.status].tone}>{PROPOSAL[p.status].label}</Tag>
                        </div>
                        {p.reason && (
                          // hover ではなく click で開く。タッチ端末に hover は無く、
                          // HoverCard だと理由がスマホから読めなくなる。
                          <Popover>
                            <PopoverTrigger asChild>
                              <button
                                type="button"
                                className="text-accent-strong mt-1.5 text-xs underline underline-offset-2"
                              >
                                理由を見る
                              </button>
                            </PopoverTrigger>
                            <PopoverContent className="w-72 text-xs leading-relaxed sm:w-80">
                              {p.reason}
                            </PopoverContent>
                          </Popover>
                        )}
                      </TableCell>
                      <TableCell className="hidden align-top sm:table-cell">
                        <Tag tone={PROPOSAL[p.status].tone}>{PROPOSAL[p.status].label}</Tag>
                      </TableCell>
                      <TableCell className="align-top">
                        {p.pr_url && (
                          <a
                            href={p.pr_url}
                            target="_blank"
                            rel="noreferrer"
                            className="text-muted-foreground hover:text-accent-strong inline-flex size-8 items-center justify-center"
                            aria-label="PR を開く"
                          >
                            <ExternalLinkIcon className="size-3.5" />
                          </a>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="timeline" className="pt-4">
          <Card>
            <CardHeader>
              <CardTitle>巡回の履歴</CardTitle>
              <CardDescription>
                公式ドキュメント・ブログの新着とトリアージ。当月だけ開いている
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Timeline rows={data.timeline} />
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="freshness" className="pt-4">
          <Card>
            <CardHeader>
              <CardTitle>監査の鮮度</CardTitle>
              <CardDescription>
                週次監査が各ファイルを最後に照合した日。{STALE_DAYS} 日を超えたものに色を付けている
              </CardDescription>
            </CardHeader>
            <CardContent>
              <ScrollArea className="h-80 sm:h-96">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>対象</TableHead>
                      <TableHead className="hidden w-28 sm:table-cell">最終照合</TableHead>
                      <TableHead className="w-20 text-right">経過</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {data.freshness.map((f) => {
                      const d = daysSince(f.verified_on)
                      const old = d === null || d > STALE_DAYS
                      return (
                        <TableRow key={f.path}>
                          {/* whitespace-normal を当てないと折り返しが起きず(既定は nowrap)、
                              表が画面より広くなって右の「経過」列が見えなくなる。
                              break-all ではなく break-words にするのは、`-` の後で
                              割れてほしいから(break-all は語の途中で切る)。
                              狭い画面では最終照合日を出さない — 「経過」が同じことを
                              言っていて、1 行増やすと見える件数が半分になる。 */}
                          <TableCell className="align-top font-mono text-xs break-words whitespace-normal">
                            {f.path}
                          </TableCell>
                          <TableCell className="tnum hidden align-top text-xs sm:table-cell">
                            {f.verified_on ?? '未照合'}
                          </TableCell>
                          <TableCell className="align-top text-right">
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
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </Page>
  )
}

function ScoreCard({ latest }: { latest: Tables<'scorecards'> | undefined }) {
  // note は 1 段落に全部詰まっていて読めない(実測 1,000 字超)。句点で切って並べる。
  const sentences = (latest?.note ?? '')
    .split('。')
    .map((s) => s.trim())
    .filter(Boolean)

  return (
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
          <div className="space-y-2">
            <p className="text-sm">
              <span className="tnum text-warn font-semibold">{latest.open_findings} 件</span>
              <span className="text-muted-foreground">
                {' '}
                が {latest.scored_on} の監査時点で未解決
              </span>
            </p>
            {/* 「提案の行き先」の 0 件と矛盾して見えるので、別物だと明示する */}
            <p className="text-muted-foreground text-xs leading-relaxed">
              これは監査が挙げた指摘の数で、「提案」とは別。正しさ・セキュリティ・明示要件に効かない
              指摘は意図的に提案にしない（
              <code className="font-mono">rules/code-review-triage.md</code>
              ）。
            </p>
            {sentences.length > 0 && (
              <Collapsible>
                <CollapsibleTrigger className="text-accent-strong flex items-center gap-1 text-xs underline underline-offset-2">
                  監査メモを読む
                  <ChevronDownIcon className="size-3 transition-transform data-[state=open]:rotate-180" />
                </CollapsibleTrigger>
                <CollapsibleContent className="pt-3">
                  {/* 引用ではなく監査自身のメモなので、罫線で引用のように囲まない。
                      「ラベル: 値」の形をとる文が多いので、ラベルだけ強調して拾えるようにする。 */}
                  <dl className="space-y-2.5 text-xs leading-relaxed">
                    {sentences.map((s) => {
                      const at = s.search(/[:：]/)
                      const label = at > 0 && at <= 14 ? s.slice(0, at) : null
                      return (
                        <div key={s}>
                          {label && <dt className="text-foreground font-semibold">{label}</dt>}
                          <dd className="text-muted-foreground">
                            {label ? s.slice(at + 1).trim() : s}。
                          </dd>
                        </div>
                      )
                    })}
                  </dl>
                </CollapsibleContent>
              </Collapsible>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function Timeline({ rows }: { rows: Tables<'timeline_items'>[] }) {
  // 月ごとに畳む。元仕様の「当月だけ開く」を踏襲する。
  const byMonth = new Map<string, Tables<'timeline_items'>[]>()
  for (const t of rows) {
    const m = t.run_date.slice(0, 7)
    byMonth.set(m, [...(byMonth.get(m) ?? []), t])
  }
  const months = [...byMonth.keys()]

  return (
    <Accordion type="multiple" defaultValue={months.slice(0, 1)}>
      {months.map((m) => {
        const items = byMonth.get(m) ?? []
        return (
          <AccordionItem key={m} value={m}>
            <AccordionTrigger>
              <span className="tnum font-semibold">{m}</span>
              <span className="text-muted-foreground mr-2 ml-auto text-xs font-normal">
                {items.length} 件
              </span>
            </AccordionTrigger>
            <AccordionContent>
              <ul className="divide-y">
                {items.map((t) => (
                  <li
                    key={t.id}
                    className="grid grid-cols-[2.25rem_1fr] items-start gap-3 py-2 sm:grid-cols-[2.25rem_1fr_5.5rem]"
                  >
                    <Tag tone={TRIAGE[t.triage]} className="justify-center">
                      {t.triage}
                    </Tag>
                    <div className="min-w-0">
                      {t.url ? (
                        <a
                          href={t.url}
                          target="_blank"
                          rel="noreferrer"
                          className="hover:text-accent-strong decoration-decor text-sm underline underline-offset-2"
                        >
                          {t.title}
                        </a>
                      ) : (
                        <span className="text-sm">{t.title}</span>
                      )}
                      {/* 全角 50 文字あたりで折り返す。1 文字 = 1em なので 50em */}
                      {t.note && (
                        <p className="text-muted-foreground mt-0.5 max-w-[50em] text-xs leading-relaxed">
                          {t.note}
                        </p>
                      )}
                    </div>
                    <span className="text-muted-foreground hidden pt-0.5 text-xs sm:block">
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
