import { ExternalLinkIcon } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Page } from '@/components/page'
import { StatusRule, StatusTag, statusNote, statusTone, Tag } from '@/components/status-mark'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ScrollArea } from '@/components/ui/scroll-area'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Separator } from '@/components/ui/separator'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { useAsync } from '@/hooks/use-async'
import { Constants, type Tables } from '@/lib/database.types'
import { supabase } from '@/lib/supabase'

type Item = Tables<'knowledge_items'>

async function load() {
  if (!supabase) throw new Error('設定が無い')
  const { data, error } = await supabase
    .from('knowledge_items')
    .select('*')
    .order('added_on', { ascending: false })
  if (error) throw new Error(error.message)
  return data
}

export function Knowledge() {
  const { data, error, loading } = useAsync(load, [])
  const [topic, setTopic] = useState('all')
  const [statuses, setStatuses] = useState<string[]>([])
  const [q, setQ] = useState('')
  const [sort, setSort] = useState<'added' | 'title'>('added')
  const [open, setOpen] = useState<Item | null>(null)

  const topics = useMemo(() => [...new Set((data ?? []).map((i) => i.topic))].sort(), [data])

  const shown = useMemo(() => {
    let rows = data ?? []
    if (topic !== 'all') rows = rows.filter((i) => i.topic === topic)
    if (statuses.length) rows = rows.filter((i) => statuses.includes(i.status))
    if (q.trim()) {
      const needle = q.trim().toLowerCase()
      rows = rows.filter((i) => `${i.title} ${i.body}`.toLowerCase().includes(needle))
    }
    return [...rows].sort((a, b) =>
      sort === 'added'
        ? b.added_on.localeCompare(a.added_on)
        : a.title.localeCompare(b.title, 'ja'),
    )
  }, [data, topic, statuses, q, sort])

  if (loading) return <Skeleton className="h-96" />
  if (error) {
    return (
      <Alert variant="destructive">
        <AlertTitle>読み込めなかった</AlertTitle>
        <AlertDescription>{error}</AlertDescription>
      </Alert>
    )
  }

  return (
    <Page className="space-y-6">
      <div className="space-y-4">
        <Tabs value={topic} onValueChange={setTopic}>
          <ScrollArea className="w-full">
            <TabsList>
              <TabsTrigger value="all">すべて</TabsTrigger>
              {topics.map((t) => (
                <TabsTrigger key={t} value={t}>
                  {t}
                </TabsTrigger>
              ))}
            </TabsList>
          </ScrollArea>
        </Tabs>

        <div className="flex flex-wrap items-end gap-4">
          <div className="space-y-1.5">
            <Label className="text-muted-foreground text-xs">適用状況</Label>
            <ToggleGroup
              type="multiple"
              variant="outline"
              value={statuses}
              onValueChange={setStatuses}
            >
              {Constants.public.Enums.application_status.map((s) => (
                <ToggleGroupItem key={s} value={s} className="px-3 text-xs">
                  {s}
                </ToggleGroupItem>
              ))}
            </ToggleGroup>
          </div>
          <div className="min-w-40 flex-1 space-y-1.5">
            <Label htmlFor="kw" className="text-muted-foreground text-xs">
              本文を含む語で絞る
            </Label>
            <Input
              id="kw"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="文字列一致。意味で引くなら検索へ"
            />
          </div>
          <div className="space-y-1.5">
            <Label className="text-muted-foreground text-xs">並び</Label>
            <Select value={sort} onValueChange={(v) => setSort(v as 'added' | 'title')}>
              <SelectTrigger className="w-44">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="added">追加日が新しい順</SelectItem>
                <SelectItem value="title">題名順</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </div>
      </div>

      <p className="text-muted-foreground text-sm">
        {shown.length} 件{shown.length !== (data?.length ?? 0) && ` / 全 ${data?.length ?? 0} 件`}
      </p>

      {shown.length === 0 ? (
        <div className="border-decor rounded-md border border-dashed px-6 py-12 text-center">
          <p className="text-lg font-semibold">該当なし</p>
          <p className="text-muted-foreground mt-1 text-sm">絞り込みを緩めるか、検索から引く。</p>
        </div>
      ) : (
        <ul className="space-y-0">
          {shown.map((i) => (
            <li key={i.id}>
              <button
                type="button"
                onClick={() => setOpen(i)}
                className="hover:bg-muted/50 focus-visible:ring-ring flex w-full items-stretch gap-3 rounded-sm py-3 text-left focus-visible:ring-2 focus-visible:outline-none dark:hover:bg-muted/30"
              >
                <StatusRule status={i.status} />
                <div className="min-w-0 flex-1 pl-1">
                  <p className="text-sm leading-snug">{i.title}</p>
                  <p className="text-muted-foreground mt-1 flex flex-wrap items-center gap-x-3 text-xs">
                    <span className="tnum">{i.added_on}</span>
                    <span>{i.topic}</span>
                    <StatusTag status={i.status} />
                    {i.applied_to.length > 0 && <span>反映先 {i.applied_to.length} 件</span>}
                    {i.unverified_note && <span className="text-warn">未検証注記あり</span>}
                  </p>
                </div>
              </button>
              <Separator />
            </li>
          ))}
        </ul>
      )}

      <Dialog open={open !== null} onOpenChange={(o) => !o && setOpen(null)}>
        <DialogContent className="max-h-[85vh] overflow-hidden sm:max-w-2xl">
          {open && (
            <>
              <DialogHeader>
                <DialogTitle className="leading-snug">{open.title}</DialogTitle>
                <DialogDescription className="flex flex-wrap items-center gap-x-3">
                  <span className="tnum">{open.added_on}</span>
                  <span>{open.topic}</span>
                  <Tag tone={statusTone(open.status)}>{open.status}</Tag>
                  <span>{statusNote(open.status)}</span>
                </DialogDescription>
              </DialogHeader>
              <ScrollArea className="max-h-[60vh] pr-4">
                <div className="space-y-5 text-sm leading-relaxed">
                  {open.status_detail && (
                    <section>
                      <h3 className="text-muted-foreground mb-1 text-xs">適用状況の詳細</h3>
                      <p>{open.status_detail}</p>
                    </section>
                  )}
                  {open.applied_to.length > 0 && (
                    <section>
                      <h3 className="text-muted-foreground mb-1 text-xs">反映先</h3>
                      <ul className="space-y-1">
                        {open.applied_to.map((p) => (
                          <li key={p} className="font-mono text-xs">
                            {p}
                          </li>
                        ))}
                      </ul>
                    </section>
                  )}
                  {open.added_note && (
                    <section>
                      <h3 className="text-muted-foreground mb-1 text-xs">追加後の経緯</h3>
                      <p>{open.added_note}</p>
                    </section>
                  )}
                  {open.unverified_note && (
                    <section>
                      <h3 className="text-muted-foreground mb-1 text-xs">未検証注記</h3>
                      <p className="border-l-warn bg-warn-soft/40 rounded-r border-l-2 py-2 pr-2 pl-3">
                        {open.unverified_note}
                      </p>
                    </section>
                  )}
                  <section>
                    <h3 className="text-muted-foreground mb-1 text-xs">出典</h3>
                    {open.source_url ? (
                      <a
                        href={open.source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="decoration-decor inline-flex items-center gap-1 underline underline-offset-2"
                      >
                        {open.source_title ?? open.source_url}
                        <ExternalLinkIcon className="size-3.5" />
                      </a>
                    ) : (
                      <p>{open.source_raw}</p>
                    )}
                    {open.source_date && (
                      <p className="text-muted-foreground tnum mt-1 text-xs">
                        {open.source_date_kind === 'retrieved' ? '取得日' : '公開日'}{' '}
                        {open.source_date}
                      </p>
                    )}
                  </section>
                  <section>
                    <h3 className="text-muted-foreground mb-1 text-xs">本文</h3>
                    <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed">
                      {open.body}
                    </pre>
                  </section>
                  <p className="text-muted-foreground font-mono text-xs">{open.file_path}</p>
                </div>
              </ScrollArea>
            </>
          )}
        </DialogContent>
      </Dialog>
    </Page>
  )
}
