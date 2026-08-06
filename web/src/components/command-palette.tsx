import { BookOpenIcon, FileTextIcon, GaugeIcon, SearchIcon } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'
import {
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from '@/components/ui/command'
import { supabase } from '@/lib/supabase'

type Entry = { label: string; hint?: string; to: string }

/** ヘッダーのボタンから開くための合図。キーイベントを偽造するより読みやすい。 */
export const OPEN_PALETTE = 'open-command-palette'
export const openPalette = () => document.dispatchEvent(new Event(OPEN_PALETTE))

const PAGES: Entry[] = [
  { label: '監査と巡回', hint: '帳簿', to: '/' },
  { label: '知見', hint: '出典と適用状況', to: '/knowledge' },
  { label: '検索', hint: '意味で引く', to: '/search' },
  { label: '開発ドキュメント', hint: 'claude/ の原文', to: '/docs' },
]

/**
 * ⌘K で全部に飛べるようにする。ファイル 43 件と知見 33 件の見出しは
 * 一覧を開かずに名前で当てられた方が速い。
 *
 * 中身は初回に開いたときだけ取る。毎ページで先読みするほどのものではない。
 */
export function CommandPalette() {
  const [open, setOpen] = useState(false)
  const [files, setFiles] = useState<Entry[]>([])
  const [items, setItems] = useState<Entry[]>([])
  const navigate = useNavigate()

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'k' && (e.metaKey || e.ctrlKey)) {
        e.preventDefault()
        setOpen((v) => !v)
      }
    }
    const onAsk = () => setOpen(true)
    document.addEventListener('keydown', onKey)
    document.addEventListener(OPEN_PALETTE, onAsk)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener(OPEN_PALETTE, onAsk)
    }
  }, [])

  useEffect(() => {
    if (!open || !supabase || files.length || items.length) return
    const client = supabase
    void (async () => {
      const [f, k] = await Promise.all([
        client.from('repo_files').select('path').order('path'),
        client
          .from('knowledge_items')
          .select('topic,title')
          .order('added_on', { ascending: false }),
      ])
      setFiles((f.data ?? []).map((r) => ({ label: r.path, to: `/docs?path=${r.path}` })))
      setItems((k.data ?? []).map((r) => ({ label: r.title, hint: r.topic, to: '/knowledge' })))
    })()
  }, [open, files.length, items.length])

  const go = (to: string) => {
    setOpen(false)
    navigate(to)
  }

  return (
    <CommandDialog open={open} onOpenChange={setOpen} title="移動" description="⌘K で開く">
      <CommandInput placeholder="ページ・ファイル・知見の名前で探す" />
      <CommandList>
        <CommandEmpty>見つからない。</CommandEmpty>
        <CommandGroup heading="ページ">
          {PAGES.map((p) => (
            <CommandItem key={p.to} value={`${p.label} ${p.hint ?? ''}`} onSelect={() => go(p.to)}>
              {p.to === '/' ? (
                <GaugeIcon />
              ) : p.to === '/knowledge' ? (
                <BookOpenIcon />
              ) : p.to === '/search' ? (
                <SearchIcon />
              ) : (
                <FileTextIcon />
              )}
              {p.label}
              {p.hint && <span className="text-muted-foreground ml-auto text-xs">{p.hint}</span>}
            </CommandItem>
          ))}
        </CommandGroup>
        {files.length > 0 && (
          <CommandGroup heading="ファイル">
            {files.map((f) => (
              <CommandItem key={f.to} value={f.label} onSelect={() => go(f.to)}>
                <FileTextIcon />
                <span className="font-mono text-xs">{f.label}</span>
              </CommandItem>
            ))}
          </CommandGroup>
        )}
        {items.length > 0 && (
          <CommandGroup heading="知見">
            {items.map((i) => (
              <CommandItem
                key={`${i.hint}-${i.label}`}
                value={`${i.label} ${i.hint ?? ''}`}
                onSelect={() => go(i.to)}
              >
                <BookOpenIcon />
                <span className="truncate">{i.label}</span>
                <span className="text-muted-foreground ml-auto shrink-0 text-xs">{i.hint}</span>
              </CommandItem>
            ))}
          </CommandGroup>
        )}
      </CommandList>
    </CommandDialog>
  )
}
