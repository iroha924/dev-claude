import {
  CaretUpDown,
  FileCode,
  FileJs,
  FileMd,
  FileText,
  Folder,
  FolderOpen,
  type Icon,
  TerminalWindow,
  TreeStructure,
} from '@phosphor-icons/react'
import { ChevronRightIcon } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router'
import { MarkdownView } from '@/components/markdown'
import { Tag } from '@/components/status-mark'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from '@/components/ui/resizable'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import { Skeleton } from '@/components/ui/skeleton'
import { useAsync } from '@/hooks/use-async'
import { useMediaQuery } from '@/hooks/use-media-query'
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
              // 指で押す面ではもっと高さが要る。lg では従来の詰まった行に戻す
              className="hover:bg-muted flex w-full items-center gap-1 rounded-sm py-2 pr-2 text-left text-xs lg:py-1"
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
                'flex w-full items-center gap-1.5 rounded-sm py-2 pr-2 text-left text-xs lg:py-1',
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

/** 本文。器の高さの決め方だけが広い画面と違うので、そこを className で受ける。 */
function Body({ file, className }: { file: FileRow | null; className?: string }) {
  if (!file) return <p className="text-muted-foreground text-sm">ファイルを選ぶ。</p>
  return (
    // min-w-0 が無いと長いコード行がパネルを押し広げ、pre の overflow-x-auto より
    // 先にレイアウトが横へ伸びる。overflow-x-hidden も要る: 何かが溢れたときに
    // ページ全体を横スクロールさせず、この面で止める。横に流れるのは
    // コードブロックと表の中だけにする。
    <div className={cn('min-w-0 overflow-x-hidden overflow-y-auto pr-1', className)}>
      <article className="min-w-0">
        <header className="mb-6 hidden items-baseline gap-3 border-b pb-3 lg:flex">
          <h1 className="min-w-0 truncate font-mono text-sm">{file.path}</h1>
          <Tag tone="neutral" className="ml-auto shrink-0">
            {(file.bytes / 1024).toFixed(1)} KB
          </Tag>
        </header>

        {file.ext === 'md' ? (
          <MarkdownView source={file.content} />
        ) : (
          // md 以外はそのまま。設定ファイルは整形せず原文で見たい
          <MarkdownView
            source={`\`\`\`${file.ext === 'sh' ? 'bash' : file.ext}\n${file.content}\n\`\`\``}
          />
        )}
      </article>
    </div>
  )
}

// --- 画面 -------------------------------------------------------------------
export function Docs() {
  const { data, error, loading } = useAsync(load, [])
  // 選択中のファイルは URL に持つ。⌘K から飛べて、戻るボタンも効く
  const [params, setParams] = useSearchParams()
  const [open, setOpen] = useState<Set<string>>(new Set(['claude', 'claude/rules']))
  const [treeShown, setTreeShown] = useState(false)
  // 広い画面はつまんで動かせる 2 面、狭い画面はドロワー。同じ木を出す先が違うだけ
  const wide = useMediaQuery('(min-width: 64rem)')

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

  const treeView = (
    <Tree
      nodes={tree}
      open={open}
      toggle={toggle}
      selected={current?.path ?? null}
      onSelect={pick}
    />
  )

  return (
    // 高さは flex で決める。ヘッダーの高さを引き算する書き方(100dvh-7.5rem)は
    // 余白を変えるたびに崩れるので使わない。
    <div className="mx-auto flex h-full w-full max-w-container flex-col gap-3 px-4 py-4 sm:px-6 lg:py-6">
      {!wide && (
        // 開いているファイルの名前をそのまま入口にする。ボタンと別に置くと
        // 「ファイル」ボタンとパスが分かれて、狭い幅で 2 行に割れていた。
        <Sheet open={treeShown} onOpenChange={setTreeShown}>
          <SheetTrigger asChild>
            <button
              type="button"
              className="hover:bg-muted/60 flex h-11 shrink-0 items-center gap-2 rounded-md border px-3 text-left"
            >
              <TreeStructure className="text-accent-strong size-4 shrink-0" weight="duotone" />
              <span className="min-w-0 flex-1 truncate font-mono text-xs">
                {current?.path ?? 'ファイルを選ぶ'}
              </span>
              <CaretUpDown className="text-muted-foreground size-3.5 shrink-0" />
            </button>
          </SheetTrigger>
          <SheetContent side="left" className="w-[20rem] gap-0 p-0 sm:max-w-none">
            <SheetHeader className="border-b p-3">
              <SheetTitle className="text-sm">claude/ の全ファイル</SheetTitle>
            </SheetHeader>
            <ScrollArea className="min-h-0 flex-1 px-2 pb-4">{treeView}</ScrollArea>
          </SheetContent>
        </Sheet>
      )}

      {wide ? (
        /* VSCode と同じ感覚で境界をつまんで動かせるようにする。
           残りの高さを全部使い、ツリーと本文がそれぞれ自分の中でスクロールする。
           v4 は orientation。v3 の direction / autoSaveId は無い */
        <ResizablePanelGroup orientation="horizontal" className="min-h-0 flex-1">
          {/* v4 は数値をピクセルとして解釈する("Numeric values are assumed to be pixels")。
              割合で指定するには文字列で渡す。数値で書くと maxSize={40} が 40px になり、
              ツリーが 40px 幅に固定されて何も読めなくなる。 */}
          <ResizablePanel defaultSize="24%" minSize="16%" maxSize="45%">
            <ScrollArea className="h-full pr-2">{treeView}</ScrollArea>
          </ResizablePanel>
          <ResizableHandle withHandle className="mx-3" />

          <ResizablePanel defaultSize="76%">
            <Body file={current} className="h-full" />
          </ResizablePanel>
        </ResizablePanelGroup>
      ) : (
        <Body file={current} className="min-h-0 flex-1" />
      )}
    </div>
  )
}
