import { BookOpenIcon, GaugeIcon, LogOutIcon, MoonIcon, SearchIcon, SunIcon } from 'lucide-react'
import { Suspense } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router'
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
import { Separator } from '@/components/ui/separator'
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarRail,
  SidebarTrigger,
} from '@/components/ui/sidebar'
import { Skeleton } from '@/components/ui/skeleton'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { signOut } from '@/hooks/use-session'
import { useTheme } from '@/hooks/use-theme'

const NAV = [
  { to: '/', label: '監査と巡回', icon: GaugeIcon, hint: '帳簿。今週の新着・提案・スコア' },
  { to: '/knowledge', label: '知見', icon: BookOpenIcon, hint: '出典と適用状況の一覧' },
  { to: '/search', label: '検索', icon: SearchIcon, hint: '判断を引く。関連が薄ければ 0 件' },
]

const TITLE: Record<string, string> = {
  '/': '監査と巡回',
  '/knowledge': '知見',
  '/search': '検索',
}

export function AppShell({ email, avatar }: { email: string; avatar?: string }) {
  const { theme, setTheme } = useTheme()
  const { pathname } = useLocation()

  return (
    <SidebarProvider>
      <Sidebar collapsible="icon">
        <SidebarHeader>
          <div className="px-2 py-1.5">
            <p className="font-display text-base leading-tight">hir4ta developer</p>
            <p className="text-muted-foreground text-xs">Claude Code 設定の記録</p>
          </div>
        </SidebarHeader>
        <SidebarContent>
          <SidebarGroup>
            <SidebarGroupLabel>引く</SidebarGroupLabel>
            <SidebarGroupContent>
              <SidebarMenu>
                {NAV.map((n) => (
                  <SidebarMenuItem key={n.to}>
                    <Tooltip>
                      <TooltipTrigger asChild>
                        <SidebarMenuButton asChild isActive={pathname === n.to} tooltip={n.label}>
                          <NavLink to={n.to}>
                            <n.icon />
                            <span>{n.label}</span>
                          </NavLink>
                        </SidebarMenuButton>
                      </TooltipTrigger>
                      <TooltipContent side="right">{n.hint}</TooltipContent>
                    </Tooltip>
                  </SidebarMenuItem>
                ))}
              </SidebarMenu>
            </SidebarGroupContent>
          </SidebarGroup>
        </SidebarContent>
        <SidebarFooter>
          <SidebarMenu>
            <SidebarMenuItem>
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <SidebarMenuButton size="lg">
                    <Avatar className="size-6 rounded-sm">
                      {avatar ? <AvatarImage src={avatar} alt="" /> : null}
                      <AvatarFallback className="rounded-sm text-xs">
                        {email.slice(0, 2)}
                      </AvatarFallback>
                    </Avatar>
                    <span className="truncate text-xs">{email}</span>
                  </SidebarMenuButton>
                </DropdownMenuTrigger>
                <DropdownMenuContent side="top" align="start" className="w-56">
                  <DropdownMenuLabel className="text-xs font-normal">{email}</DropdownMenuLabel>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem
                    onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
                    className="gap-2"
                  >
                    {theme === 'dark' ? <SunIcon /> : <MoonIcon />}
                    {theme === 'dark' ? 'ライトにする' : 'ダークにする'}
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => void signOut()} className="gap-2">
                    <LogOutIcon />
                    サインアウト
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarFooter>
        <SidebarRail />
      </Sidebar>

      <SidebarInset>
        {/* 上の帯だけクリーム。元仕様の「ヘッダーに帯」をそのまま持ってきている */}
        <header className="bg-muted/60 sticky top-0 z-10 flex h-14 shrink-0 items-center gap-3 border-b px-4 backdrop-blur dark:bg-transparent">
          <SidebarTrigger className="-ml-1" />
          <Separator orientation="vertical" className="h-4" />
          <h1 className="font-display text-lg">{TITLE[pathname] ?? ''}</h1>
          <div className="ml-auto">
            <Button
              variant="ghost"
              size="icon"
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
              aria-label={theme === 'dark' ? 'ライトにする' : 'ダークにする'}
            >
              {theme === 'dark' ? <SunIcon /> : <MoonIcon />}
            </Button>
          </div>
        </header>
        <main className="mx-auto w-full max-w-reading px-4 py-8 sm:px-6">
          {/* 画面は遅延読み込み。待ちの見せ方はここ 1 箇所で持つ */}
          <Suspense fallback={<Skeleton className="h-96" />}>
            <Outlet />
          </Suspense>
        </main>
      </SidebarInset>
    </SidebarProvider>
  )
}
