// lucide-react 1.x にブランドアイコンは無い(GithubIcon は存在しない)。
import { LogInIcon } from 'lucide-react'
import { createBrowserRouter, RouterProvider } from 'react-router'
import { AppShell } from '@/components/app-shell'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Toaster } from '@/components/ui/sonner'
import { signInWithGithub, useSession } from '@/hooks/use-session'
import { configError } from '@/lib/supabase'

function Shell() {
  const { session, access } = useSession()

  if (configError) return <Centered title="設定が足りない">{configError}</Centered>
  if (access === 'loading') return <Centered title="確認中" />

  if (access === 'signed-out') {
    return (
      <Centered title="hir4ta knowledge">
        <p className="text-muted-foreground mb-6 text-sm leading-relaxed">
          Claude Code 設定の知見と、週次監査の記録。所有者のみが読める。
        </p>
        <Button variant="outline" onClick={() => void signInWithGithub()}>
          <LogInIcon />
          GitHub でサインイン
        </Button>
      </Centered>
    )
  }

  if (access === 'not-allowed') {
    return (
      <Centered title="このアカウントは許可されていない">
        <Alert className="text-left">
          <AlertTitle>読み取りが許可されていない</AlertTitle>
          <AlertDescription className="leading-relaxed">
            サインインはできているが、この配備の所有者として登録されていない。 所有者は DB の
            app_owner に登録された 1 名だけ。
          </AlertDescription>
        </Alert>
      </Centered>
    )
  }

  const email = session?.user.email ?? 'signed in'
  const avatar = session?.user.user_metadata?.avatar_url
  return <AppShell email={email} avatar={typeof avatar === 'string' ? avatar : undefined} />
}

function Centered({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="flex min-h-dvh items-center justify-center px-6">
      <div className="max-w-md text-center">
        <h1 className="mb-3 text-2xl font-semibold">{title}</h1>
        {children}
      </div>
    </div>
  )
}

// 画面ごとに分ける。recharts はダッシュボードだけで使うので、まとめて 1 本にすると
// 検索を開くだけで 1.18 MB(gzip 343 kB)を取ることになる。スマホから引く前提なので分ける。
// 待ち時間の見せ方は AppShell の Suspense が 1 箇所で持つ。
const router = createBrowserRouter([
  {
    path: '/',
    element: <Shell />,
    children: [
      {
        index: true,
        lazy: () => import('@/routes/dashboard').then((m) => ({ Component: m.Dashboard })),
      },
      {
        path: 'knowledge',
        lazy: () => import('@/routes/knowledge').then((m) => ({ Component: m.Knowledge })),
      },
      {
        path: 'search',
        lazy: () => import('@/routes/search-view').then((m) => ({ Component: m.SearchView })),
      },
      { path: 'docs', lazy: () => import('@/routes/docs').then((m) => ({ Component: m.Docs })) },
    ],
  },
])

export default function App() {
  return (
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>
  )
}
