import { BookOpen, ChartLine, MagnifyingGlass, TreeStructure } from '@phosphor-icons/react'
import { LogOutIcon, MoonIcon, SearchIcon, SunIcon } from 'lucide-react'
import { Suspense } from 'react'
import { NavLink, Outlet } from 'react-router'
import { CommandPalette, openPalette } from '@/components/command-palette'
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Skeleton } from '@/components/ui/skeleton'
import { signOut } from '@/hooks/use-session'
import { useTheme } from '@/hooks/use-theme'
import { cn } from '@/lib/utils'

// アイコンは意味を運ぶものだけ置く。現在地は fill、それ以外は duotone で、
// 「淡い地 + 濃い文字」と同じ強弱の付け方に揃えている(装飾のために足さない)。
const NAV = [
  { to: '/', label: '監査と巡回', icon: ChartLine },
  { to: '/knowledge', label: '知見', icon: BookOpen },
  { to: '/search', label: '検索', icon: MagnifyingGlass },
  { to: '/docs', label: '開発ドキュメント', icon: TreeStructure },
]

export function AppShell({ email, avatar }: { email: string; avatar?: string }) {
  const { theme, setTheme } = useTheme()

  return (
    // 画面の高さに固定した縦 flex。ページ全体はスクロールせず、
    // スクロールする面は各画面が自分で持つ(Page / docs)。
    <div className="flex h-dvh flex-col">
      {/* サイドバーは置かない。4 画面しかないのでヘッダーに収まる。
          現在地は色と下線で示す(参考 HTML の tabbar と同じ扱い)。 */}
      <header className="bg-background/95 z-20 shrink-0 border-b backdrop-blur">
        {/* 3 列にして真ん中の列にナビを置く。flex + ml-auto ではブランド名と
            右のボタン群の幅にナビの位置が引っ張られ、画面の中央に来ない。 */}
        <div className="mx-auto grid h-14 max-w-container grid-cols-[1fr_auto_1fr] items-center gap-3 px-4 sm:px-6">
          <NavLink to="/" className="flex min-w-0 items-center gap-2.5 leading-tight">
            {/* ブランドマーク。ライトは塗り、ダークはクリームの輪郭(public/brand/) */}
            <img src="/brand/svg/iroha-mark.svg" alt="" className="size-7 shrink-0 dark:hidden" />
            <img
              src="/brand/svg/iroha-mark-cream.svg"
              alt=""
              className="hidden size-7 shrink-0 dark:block"
            />
            <span className="min-w-0">
              <span className="block truncate text-sm font-semibold tracking-tight">
                hir4ta knowledge
              </span>
              <span className="text-muted-foreground hidden truncate text-[11px] sm:block">
                Claude Code 設定の記録
              </span>
            </span>
          </NavLink>

          <nav className="-mb-px flex h-full items-stretch justify-center gap-1 overflow-x-auto">
            {NAV.map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                end={n.to === '/'}
                className={({ isActive }) =>
                  cn(
                    'flex items-center gap-1.5 border-b-2 px-3 text-sm whitespace-nowrap transition-colors',
                    isActive
                      ? 'border-b-accent-strong text-accent-strong font-semibold'
                      : 'text-muted-foreground hover:text-foreground border-b-transparent',
                  )
                }
              >
                {({ isActive }) => (
                  <>
                    <n.icon className="size-4 shrink-0" weight={isActive ? 'fill' : 'duotone'} />
                    {n.label}
                  </>
                )}
              </NavLink>
            ))}
          </nav>

          <div className="flex shrink-0 items-center justify-end gap-1">
            {/* ⌘K の入口。押せることを見せるために形のあるボタンにする */}
            <Button
              variant="outline"
              size="sm"
              className="text-muted-foreground hidden gap-2 px-2 font-normal sm:flex"
              onClick={openPalette}
            >
              <SearchIcon className="size-3.5" />
              <kbd className="bg-muted rounded px-1.5 py-0.5 font-mono text-[10px]">⌘K</kbd>
            </Button>
            <Button
              variant="ghost"
              size="icon"
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
              aria-label={theme === 'dark' ? 'ライトにする' : 'ダークにする'}
            >
              {theme === 'dark' ? <SunIcon /> : <MoonIcon />}
            </Button>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="ghost" size="icon" aria-label="アカウント">
                  <Avatar className="size-6 rounded-sm">
                    {avatar ? <AvatarImage src={avatar} alt="" /> : null}
                    <AvatarFallback className="rounded-sm text-[10px]">
                      {email.slice(0, 2)}
                    </AvatarFallback>
                  </Avatar>
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-56">
                <DropdownMenuLabel className="text-xs font-normal">{email}</DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuItem onClick={() => void signOut()} className="gap-2">
                  <LogOutIcon />
                  サインアウト
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </div>
      </header>

      <main className="min-h-0 flex-1 overflow-hidden">
        {/* 画面は遅延読み込み。待ちの見せ方はここ 1 箇所で持つ */}
        <Suspense fallback={<Skeleton className="m-6 h-96" />}>
          <Outlet />
        </Suspense>
      </main>
      <CommandPalette />
    </div>
  )
}
