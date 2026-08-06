import { CornerDownLeftIcon, ExternalLinkIcon, SearchIcon } from 'lucide-react'
import { lazy, Suspense, useState } from 'react'
import { Page } from '@/components/page'
import { Tag, type Tone } from '@/components/status-mark'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Separator } from '@/components/ui/separator'
import { Skeleton } from '@/components/ui/skeleton'
import { supabase } from '@/lib/supabase'

// 検索を開くだけで Shiki(gzip 150 kB)を取らせない。詳細を開いた時に読む。
const MarkdownView = lazy(() =>
  import('@/components/markdown').then((m) => ({ default: m.MarkdownView })),
)

type Origin = { topic: string; title: string; status: string }

type Hit = {
  source: string
  // dedupe の単位。1 件につき 1 つなので一覧の key に使える
  unit: string
  label: string
  status: string | null
  status_detail: string | null
  source_url: string | null
  file_path: string | null
  content: string
  score: number
  origins: Origin[]
}

type Result = { results: Hit[]; topScore: number; dropped: number; tokens: number }

// 種別で色を分ける。意味の強さではなく「どの層のものか」を見分けるための色。
//   rule / claude-md = 効いている規範、routine = 運用手順、knowledge = 出典付きの観察
const KIND_TONE: Record<string, Tone> = {
  rule: 'ok',
  'claude-md': 'ok',
  routine: 'warn',
  knowledge: 'accent',
  readme: 'neutral',
}

/**
 * 一覧の抜粋。2 行に収める面なので、組版せず記法だけ落とした素の文にする。
 * 記号を残すと `**既定は単一エージェント。**` や ``` がそのまま雑音として出る
 * (実測: 366 チャンクのうち 306 件に記法がある)。全文はダイアログで組版する。
 */
function excerpt(md: string) {
  return md
    .replace(/```[^\n]*\n?/g, '')
    .replace(/^#{1,6}\s+/gm, '')
    .replace(/^\s*[-*+]\s+/gm, '')
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\s+/g, ' ')
    .trim()
}

const EXAMPLES = [
  'サブエージェントをいつ使うべきか',
  'レビューの指摘は全部直すべきか',
  'コミット前のフックを追加して --no-verify を弾きたい',
]

async function runSearch(q: string): Promise<Result> {
  if (!supabase) throw new Error('設定が無い')
  const { data } = await supabase.auth.getSession()
  const token = data.session?.access_token
  if (!token) throw new Error('サインインが切れている')

  const res = await fetch('/api/search', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: JSON.stringify({ q }),
  })

  // 本文を先にテキストで受ける。/api が居ないと空応答になり、いきなり res.json() すると
  // 「Unexpected end of JSON input」だけが出て原因が分からない。
  const text = await res.text()
  let body: (Result & { error?: string }) | null = null
  try {
    body = text ? JSON.parse(text) : null
  } catch {
    throw new Error(`応答が JSON ではなかった (${res.status}): ${text.slice(0, 120)}`)
  }
  if (body?.error) throw new Error(body.error)
  if (!res.ok || !body) {
    throw new Error(
      text
        ? `検索に失敗した (${res.status})`
        : `/api/search から応答が無い (${res.status})。開発中なら Vite を再起動する`,
    )
  }
  return body
}

export function SearchView() {
  const [q, setQ] = useState('')
  const [open, setOpen] = useState<Hit | null>(null)
  const [state, setState] = useState<{
    result: Result | null
    error: string | null
    loading: boolean
    asked: string
  }>({ result: null, error: null, loading: false, asked: '' })

  const submit = async (text: string) => {
    const asked = text.trim()
    if (!asked) return
    setQ(asked)
    setState({ result: null, error: null, loading: true, asked })
    try {
      setState({ result: await runSearch(asked), error: null, loading: false, asked })
    } catch (e) {
      setState({
        result: null,
        error: e instanceof Error ? e.message : String(e),
        loading: false,
        asked,
      })
    }
  }

  return (
    <Page className="space-y-8">
      <form
        onSubmit={(e) => {
          e.preventDefault()
          void submit(q)
        }}
        className="space-y-3"
      >
        <div className="flex gap-2">
          <div className="relative flex-1">
            <SearchIcon className="text-muted-foreground pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2" />
            <Input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="知りたいことを文で書く（例: サブエージェントはいつ使うべきか）"
              className="pl-9"
              autoFocus
            />
          </div>
          {/* 狭い画面では文字を落として ↵ だけにする。「検索」を出したままだと
              入力欄が 260px を切り、書いている文が見えなくなる。 */}
          <Button
            type="submit"
            variant="outline"
            disabled={state.loading}
            aria-label="検索"
            className="h-11 shrink-0 px-3 sm:h-9 sm:px-4"
          >
            <span className="hidden sm:inline">検索</span>
            <CornerDownLeftIcon className="size-3.5" />
          </Button>
        </div>
        {/* 例文は下線のリンクではなく錠形にする。3 文が隣り合うと、どこで 1 つが
            終わるのか読めなかった。 */}
        <div className="flex flex-wrap gap-2">
          {EXAMPLES.map((ex) => (
            <button
              key={ex}
              type="button"
              onClick={() => void submit(ex)}
              className="text-muted-foreground hover:border-accent-strong/40 hover:bg-accent-soft hover:text-accent-strong rounded-full border px-3 py-1.5 text-xs transition-colors"
            >
              {ex}
            </button>
          ))}
        </div>
      </form>

      {state.loading && (
        <div className="space-y-3">
          <Skeleton className="h-4 w-40" />
          <Skeleton className="h-20" />
          <Skeleton className="h-20" />
        </div>
      )}

      {state.error && (
        <Alert variant="destructive">
          <AlertTitle>検索できなかった</AlertTitle>
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      )}

      {state.result && (
        <section className="space-y-4">
          {state.result.results.length === 0 ? (
            // 0 件は失敗ではない。精度優先で切っているので、無関係な項目で埋めない
            <div className="border-decor rounded-md border border-dashed px-6 py-12 text-center">
              <p className="text-lg font-semibold">該当なし</p>
              <p className="text-muted-foreground mx-auto mt-2 max-w-md text-sm leading-relaxed">
                最高スコア {state.result.topScore.toFixed(3)} が閾値 0.6 を下回った。
                該当する判断が記録されていないということで、無関係な項目では埋めない。
              </p>
            </div>
          ) : (
            <>
              <p className="text-muted-foreground text-sm">
                {state.result.results.length} 件（最高 {state.result.topScore.toFixed(3)} /{' '}
                {state.result.dropped} 件を除外 / {state.result.tokens.toLocaleString()} tokens）
              </p>
              {/* 一覧は「どれを読むか決める」ための面にする。本文は 2 行で切り、
                  全文と出所は押して開く先に置く。全文を並べると 1 件で 1 画面を
                  使い切り、2 件目以降が存在しないように見えていた。 */}
              <ul>
                {state.result.results.map((r, i) => (
                  <li key={r.unit}>
                    <button
                      type="button"
                      onClick={() => setOpen(r)}
                      className="hover:bg-muted/50 focus-visible:ring-ring dark:hover:bg-muted/30 flex w-full items-baseline gap-2 rounded-sm py-4 text-left focus-visible:ring-2 focus-visible:outline-none sm:gap-3"
                    >
                      <span className="tnum text-decor w-6 shrink-0 text-base font-semibold sm:w-8 sm:text-lg">
                        {String(i + 1).padStart(2, '0')}
                      </span>
                      <div className="min-w-0 flex-1 space-y-1.5">
                        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1.5">
                          <span className="text-base font-semibold">{r.label}</span>
                          <Tag tone={KIND_TONE[r.source] ?? 'neutral'}>{r.source}</Tag>
                          <span className="tnum text-muted-foreground text-xs">
                            {r.score.toFixed(3)}
                          </span>
                          {r.status && r.status !== '反映済み' && <Tag tone="warn">{r.status}</Tag>}
                        </div>
                        {r.file_path && (
                          <p className="text-muted-foreground truncate font-mono text-xs">
                            {r.file_path}
                          </p>
                        )}
                        <p className="text-muted-foreground line-clamp-2 text-sm leading-relaxed">
                          {excerpt(r.content)}
                        </p>
                      </div>
                    </button>
                    <Separator />
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>
      )}

      <Dialog open={open !== null} onOpenChange={(o) => !o && setOpen(null)}>
        <DialogContent className="max-h-[85dvh] overflow-hidden sm:max-w-2xl">
          {open && (
            <>
              <DialogHeader className="text-left">
                <DialogTitle className="pr-8 leading-snug">{open.label}</DialogTitle>
                <DialogDescription className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
                  <Tag tone={KIND_TONE[open.source] ?? 'neutral'}>{open.source}</Tag>
                  <span className="tnum">関連度 {open.score.toFixed(3)}</span>
                  {open.file_path && (
                    <span className="min-w-0 font-mono break-words">{open.file_path}</span>
                  )}
                </DialogDescription>
              </DialogHeader>
              <ScrollArea className="max-h-[60dvh] pr-4">
                <Suspense fallback={<Skeleton className="h-64" />}>
                  <div className="space-y-5">
                    {open.status && open.status !== '反映済み' && open.status_detail && (
                      <div className="border-l-warn bg-warn-soft/40 rounded-r border-l-2 py-2 pr-2 pl-3">
                        <p className="text-xs font-semibold">{open.status}</p>
                        <MarkdownView source={open.status_detail} className="mt-1 text-sm" />
                      </div>
                    )}

                    <MarkdownView source={open.content} />

                    {open.origins.length > 0 && (
                      <section className="border-t pt-4">
                        <h3 className="mb-1 text-xs font-semibold">
                          このファイルに反映された知見 {open.origins.length} 件
                        </h3>
                        <p className="text-muted-foreground mb-2 text-xs leading-relaxed">
                          {open.file_path} に反映されたと記録されている知見。節への帰属ではない。
                        </p>
                        <ul className="space-y-1 text-xs">
                          {open.origins.map((o) => (
                            <li key={`${o.topic}-${o.title}`} className="leading-snug">
                              <span className="font-mono">{o.topic}</span>「{o.title}」
                            </li>
                          ))}
                        </ul>
                      </section>
                    )}

                    {open.source_url && (
                      <section className="border-t pt-4">
                        <h3 className="text-muted-foreground mb-1 text-xs">出典</h3>
                        <a
                          href={open.source_url}
                          target="_blank"
                          rel="noreferrer"
                          className="decoration-decor inline-flex items-baseline gap-1 text-sm break-all underline underline-offset-2"
                        >
                          {open.source_url}
                          <ExternalLinkIcon className="size-3.5 shrink-0" />
                        </a>
                      </section>
                    )}
                  </div>
                </Suspense>
              </ScrollArea>
            </>
          )}
        </DialogContent>
      </Dialog>
    </Page>
  )
}
