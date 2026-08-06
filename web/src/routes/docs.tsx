import {
  ChevronRightIcon,
  FileCodeIcon,
  FileJsonIcon,
  FileTextIcon,
  PanelLeftIcon,
  TerminalIcon,
} from 'lucide-react'
import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router'
import { extractHeadings, MarkdownView } from '@/components/markdown'
import { Tag } from '@/components/status-mark'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from '@/components/ui/resizable'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Skeleton } from '@/components/ui/skeleton'
import { useAsync } from '@/hooks/use-async'
import { supabase } from '@/lib/supabase'
import { cn } from '@/lib/utils'

type FileRow = { path: string; ext: string; bytes: number; content: string }

async function load() {
  if (!supabase) throw new Error('設定が無い')
  const { data, error } = await supabase
    .from('repo_files')
    .select('path,ext,bytes,content')
    .order('path')
  if (error) throw new Error(error.message)
  return data
}

// --- 木構造 -----------------------------------------------------------------
type Node =
  | { kind: 'dir'; name: string; path: string; children: Node[] }
  | { kind: 'file'; name: string; path: string; file: FileRow }

function buildTree(files: FileRow[]): Node[] {
  const root: Node[] = []
  for (const f of files) {
    const parts = f.path.split('/')
    let level = root
    let prefix = ''
    for (const [i, name] of parts.entries()) {
      prefix = prefix ? `${prefix}/${name}` : name
      if (i === parts.length - 1) {
        level.push({ kind: 'file', name, path: prefix, file: f })
        break
      }
      let dir = level.find((n) => n.kind === 'dir' && n.name === name)
      if (!dir) {
        dir = { kind: 'dir', name, path: prefix, children: [] }
        level.push(dir)
      }
      level = (dir as { children: Node[] }).children
    }
  }
  // ディレクトリを先に、そのあと名前順。VSCode と同じ並び
  const sort = (nodes: Node[]): Node[] =>
    nodes
      .map((n) => (n.kind === 'dir' ? { ...n, children: sort(n.children) } : n))
      .sort((a, b) =>
        a.kind === b.kind ? a.name.localeCompare(b.name) : a.kind === 'dir' ? -1 : 1,
      )
  return sort(root)
}

const ICON: Record<string, typeof FileTextIcon> = {
  md: FileTextIcon,
  json: FileJsonIcon,
  sh: TerminalIcon,
  mjs: FileCodeIcon,
}

function FileIcon({ ext }: { ext: string }) {
  const I = ICON[ext] ?? FileTextIcon
  const tone =
    ext === 'json' ? 'text-warn' : ext === 'sh' || ext === 'mjs' ? 'text-ok' : 'text-decor'
  return <I className={cn('size-3.5 shrink-0', tone)} />
}

function Tree({
  nodes,
  open,
  toggle,
  selected,
  onSelect,
  depth = 0,
}: {
  nodes: Node[]
  open: Set<string>
  toggle: (path: string) => void
  selected: string | null
  onSelect: (f: FileRow) => void
  depth?: number
}) {
  return (
    <ul className="select-none">
      {nodes.map((n) =>
        n.kind === 'dir' ? (
          <li key={n.path}>
            <button
              type="button"
              onClick={() => toggle(n.path)}
              className="hover:bg-muted flex w-full items-center gap-1 rounded-sm py-1 pr-2 text-left text-xs"
              style={{ paddingLeft: `${depth * 0.75 + 0.375}rem` }}
              aria-expanded={open.has(n.path)}
            >
              <ChevronRightIcon
                className={cn(
                  'size-3.5 shrink-0 transition-transform',
                  open.has(n.path) && 'rotate-90',
                )}
              />
              <span className="truncate font-medium">{n.name}</span>
            </button>
            {open.has(n.path) && (
              <Tree
                nodes={n.children}
                open={open}
                toggle={toggle}
                selected={selected}
                onSelect={onSelect}
                depth={depth + 1}
              />
            )}
          </li>
        ) : (
          <li key={n.path}>
            <button
              type="button"
              onClick={() => onSelect(n.file)}
              className={cn(
                'flex w-full items-center gap-1.5 rounded-sm py-1 pr-2 text-left text-xs',
                selected === n.path
                  ? 'bg-accent-soft text-accent-strong font-medium'
                  : 'hover:bg-muted',
              )}
              style={{ paddingLeft: `${depth * 0.75 + 0.875}rem` }}
            >
              <FileIcon ext={n.file.ext} />
              <span className="truncate">{n.name}</span>
            </button>
          </li>
        ),
      )}
    </ul>
  )
}

// --- 画面 -------------------------------------------------------------------
export function Docs() {
  const { data, error, loading } = useAsync(load, [])
  // 選択中のファイルは URL に持つ。⌘K から飛べて、戻るボタンも効く
  const [params, setParams] = useSearchParams()
  const [open, setOpen] = useState<Set<string>>(new Set(['claude', 'claude/rules']))
  const [treeShown, setTreeShown] = useState(false)

  const tree = useMemo(() => buildTree(data ?? []), [data])

  // 指定が無ければ CLAUDE.md を開く。この記録の入口だから
  const wanted = params.get('path')
  const current =
    (data ?? []).find((f) => f.path === wanted) ??
    (data ?? []).find((f) => f.path === 'claude/CLAUDE.md') ??
    null
  const headings = useMemo(
    () => (current?.ext === 'md' ? extractHeadings(current.content) : []),
    [current],
  )

  if (loading) return <Skeleton className="h-[70vh]" />
  if (error) {
    return (
      <Alert variant="destructive">
        <AlertTitle>読み込めなかった</AlertTitle>
        <AlertDescription>{error}</AlertDescription>
      </Alert>
    )
  }

  const toggle = (path: string) =>
    setOpen((s) => {
      const next = new Set(s)
      if (next.has(path)) next.delete(path)
      else next.add(path)
      return next
    })

  const pick = (f: FileRow) => {
    setParams({ path: f.path })
    setTreeShown(false)
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2 lg:hidden">
        <Button variant="outline" size="sm" onClick={() => setTreeShown((v) => !v)}>
          <PanelLeftIcon className="size-3.5" />
          ファイル
        </Button>
        {current && (
          <span className="text-muted-foreground truncate font-mono text-xs">{current.path}</span>
        )}
      </div>

      {treeShown && (
        <div className="rounded-md border p-2 lg:hidden">
          <Tree
            nodes={tree}
            open={open}
            toggle={toggle}
            selected={current?.path ?? null}
            onSelect={pick}
          />
        </div>
      )}

      {/* VSCode と同じ感覚で境界をつまんで動かせるようにする */}
      {/* v4 は orientation。v3 の direction / autoSaveId は無い */}
      <ResizablePanelGroup orientation="horizontal" className="min-h-[70vh] !overflow-visible">
        {/* v4 は数値をピクセルとして解釈する("Numeric values are assumed to be pixels")。
            割合で指定するには文字列で渡す。数値で書くと maxSize={40} が 40px になり、
            ツリーが 40px 幅に固定されて何も読めなくなる。 */}
        <ResizablePanel defaultSize="24%" minSize="16%" maxSize="45%" className="hidden lg:block">
          <ScrollArea className="h-[calc(100dvh-12rem)] pr-2">
            <Tree
              nodes={tree}
              open={open}
              toggle={toggle}
              selected={current?.path ?? null}
              onSelect={pick}
            />
          </ScrollArea>
        </ResizablePanel>
        <ResizableHandle withHandle className="mx-3 hidden lg:flex" />

        <ResizablePanel defaultSize="76%">
          {current ? (
            <article className="min-w-0">
              <header className="mb-6 hidden items-baseline gap-3 border-b pb-3 lg:flex">
                <h1 className="min-w-0 truncate font-mono text-sm">{current.path}</h1>
                <Tag tone="neutral" className="ml-auto shrink-0">
                  {(current.bytes / 1024).toFixed(1)} KB
                </Tag>
              </header>

              <div className="flex gap-8">
                <div className="min-w-0 flex-1">
                  {current.ext === 'md' ? (
                    <MarkdownView source={current.content} />
                  ) : (
                    // md 以外はそのまま。設定ファイルは整形せず原文で見たい
                    <MarkdownView
                      source={`\`\`\`${current.ext === 'sh' ? 'bash' : current.ext}\n${current.content}\n\`\`\``}
                    />
                  )}
                </div>

                {headings.length > 2 && (
                  <nav className="sticky top-20 hidden h-fit w-52 shrink-0 xl:block">
                    <p className="text-muted-foreground mb-2 text-[11px] font-semibold tracking-wide uppercase">
                      この文書の見出し
                    </p>
                    <ul className="space-y-1.5 border-l">
                      {headings
                        .filter((h) => h.depth <= 3)
                        .map((h) => (
                          <li key={`${h.depth}-${h.id}`}>
                            <a
                              href={`#${h.id}`}
                              className="hover:text-accent-strong text-muted-foreground -ml-px block truncate border-l-2 border-transparent pl-3 text-xs hover:border-l-accent-strong"
                              style={{ paddingLeft: `${(h.depth - 1) * 0.625 + 0.75}rem` }}
                            >
                              {h.text}
                            </a>
                          </li>
                        ))}
                    </ul>
                  </nav>
                )}
              </div>
            </article>
          ) : (
            <p className="text-muted-foreground text-sm">左からファイルを選ぶ。</p>
          )}
        </ResizablePanel>
      </ResizablePanelGroup>
    </div>
  )
}
