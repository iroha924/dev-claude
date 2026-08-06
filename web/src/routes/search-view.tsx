import { CornerDownLeftIcon, SearchIcon } from 'lucide-react'
import { useState } from 'react'
import { Page } from '@/components/page'
import { Tag, type Tone } from '@/components/status-mark'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { Separator } from '@/components/ui/separator'
import { Skeleton } from '@/components/ui/skeleton'
import { supabase } from '@/lib/supabase'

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
              <ul>
                {state.result.results.map((r, i) => (
                  <li key={r.unit} className="py-4">
                    <div className="flex items-baseline gap-2 sm:gap-3">
                      <span className="tnum text-decor w-6 shrink-0 text-base font-semibold sm:w-8 sm:text-lg">
                        {String(i + 1).padStart(2, '0')}
                      </span>
                      <div className="min-w-0 flex-1 space-y-1.5">
                        <div className="flex flex-wrap items-baseline gap-x-3">
                          <span className="text-base font-semibold">{r.label}</span>
                          <Tag tone={KIND_TONE[r.source] ?? 'neutral'}>{r.source}</Tag>
                          <span className="tnum text-muted-foreground text-xs">
                            {r.score.toFixed(3)}
                          </span>
                        </div>
                        {r.file_path && (
                          <p className="text-muted-foreground font-mono text-xs">{r.file_path}</p>
                        )}
                        <p className="text-sm leading-relaxed">{r.content}</p>
                        {r.status && r.status !== '反映済み' && r.status_detail && (
                          <p className="border-l-warn bg-warn-soft/40 rounded-r border-l-2 py-1.5 pr-2 pl-3 text-xs leading-relaxed">
                            <span className="font-semibold">{r.status}</span> {r.status_detail}
                          </p>
                        )}
                        {r.origins.length > 0 && (
                          <Popover>
                            <PopoverTrigger asChild>
                              <button
                                type="button"
                                className="text-muted-foreground hover:text-foreground decoration-decor text-xs underline underline-offset-2"
                              >
                                このファイルに反映された知見 {r.origins.length} 件
                              </button>
                            </PopoverTrigger>
                            <PopoverContent className="w-72 space-y-2 text-xs sm:w-96">
                              <p className="text-muted-foreground">
                                {r.file_path} に反映されたと記録されている知見。節への帰属ではない。
                              </p>
                              {r.origins.map((o) => (
                                <p key={`${o.topic}-${o.title}`} className="leading-snug">
                                  <span className="font-mono">{o.topic}</span>「{o.title}」
                                </p>
                              ))}
                            </PopoverContent>
                          </Popover>
                        )}
                        {r.source_url && (
                          <a
                            href={r.source_url}
                            target="_blank"
                            rel="noreferrer"
                            className="text-muted-foreground decoration-decor block truncate text-xs underline underline-offset-2"
                          >
                            {r.source_url}
                          </a>
                        )}
                      </div>
                    </div>
                    <Separator className="mt-4" />
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>
      )}
    </Page>
  )
}
