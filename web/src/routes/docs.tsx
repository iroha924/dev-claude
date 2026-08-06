import {
  FileCode,
  FileJs,
  FileMd,
  FileText,
  Folder,
  FolderOpen,
  type Icon,
  TerminalWindow,
} from '@phosphor-icons/react'
import { ChevronRightIcon, PanelLeftIcon } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router'
import { MarkdownView } from '@/components/markdown'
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

// 拡張子ごとに形と色を変える。ツリーで「何のファイルか」を読まずに見分けるため。
// duotone にしているのは、選択中の項目(accent-soft の地)に埋もれず、かつ
// 罫線より前に出すぎないため。
const ICON: Record<string, { icon: Icon; tone: string }> = {
  md: { icon: FileMd, tone: 'text-accent-strong' },
  json: { icon: FileCode, tone: 'text-warn' },
  sh: { icon: TerminalWindow, tone: 'text-ok' },
  mjs: { icon: FileJs, tone: 'text-ok' },
}

function FileIcon({ ext }: { ext: string }) {
  const { icon: I, tone } = ICON[ext] ?? { icon: FileText, tone: 'text-decor' }
  return <I className={cn('size-4 shrink-0', tone)} weight="duotone" />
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
                  'text-decor size-3 shrink-0 transition-transform',
                  open.has(n.path) && 'rotate-90',
                )}
              />
              {open.has(n.path) ? (
                <FolderOpen className="text-accent-strong size-4 shrink-0" weight="duotone" />
              ) : (
                <Folder className="text-muted-foreground size-4 shrink-0" weight="duotone" />
              )}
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
    // 高さは flex で決める。ヘッダーの高さを引き算する書き方(100dvh-7.5rem)は
    // 余白を変えるたびに崩れるので使わない。
    <div className="mx-auto flex h-full w-full max-w-container flex-col gap-3 px-4 py-6 sm:px-6">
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

      {/* VSCode と同じ感覚で境界をつまんで動かせるようにする。
          残りの高さを全部使い、ツリーと本文がそれぞれ自分の中でスクロールする。 */}
      {/* v4 は orientation。v3 の direction / autoSaveId は無い */}
      <ResizablePanelGroup orientation="horizontal" className="min-h-0 flex-1">
        {/* v4 は数値をピクセルとして解釈する("Numeric values are assumed to be pixels")。
            割合で指定するには文字列で渡す。数値で書くと maxSize={40} が 40px になり、
            ツリーが 40px 幅に固定されて何も読めなくなる。 */}
        <ResizablePanel defaultSize="24%" minSize="16%" maxSize="45%" className="hidden lg:block">
          <ScrollArea className="h-full pr-2">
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
          {/* 本文だけがスクロールする。min-w-0 が無いと長いコード行がパネルを押し広げ、
              pre の overflow-x-auto より先にレイアウトが横へ伸びる。
              overflow-x-hidden も要る: 何かが溢れたときにページ全体を横スクロール
              させず、この面で止める。横に流れるのはコードブロックの中だけにする。 */}
          <div className="h-full min-w-0 overflow-x-hidden overflow-y-auto pr-1">
            {current ? (
              <article className="min-w-0">
                <header className="mb-6 hidden items-baseline gap-3 border-b pb-3 lg:flex">
                  <h1 className="min-w-0 truncate font-mono text-sm">{current.path}</h1>
                  <Tag tone="neutral" className="ml-auto shrink-0">
                    {(current.bytes / 1024).toFixed(1)} KB
                  </Tag>
                </header>

                {current.ext === 'md' ? (
                  <MarkdownView source={current.content} />
                ) : (
                  // md 以外はそのまま。設定ファイルは整形せず原文で見たい
                  <MarkdownView
                    source={`\`\`\`${current.ext === 'sh' ? 'bash' : current.ext}\n${current.content}\n\`\`\``}
                  />
                )}
              </article>
            ) : (
              <p className="text-muted-foreground text-sm">左からファイルを選ぶ。</p>
            )}
          </div>
        </ResizablePanel>
      </ResizablePanelGroup>
    </div>
  )
}
