import { cn } from '@/lib/utils'

/**
 * 通常の画面の器。ここがスクロールする面になる。
 *
 * シェルは `h-dvh` の縦 flex で、`main` は `overflow-hidden`。つまり
 * **ページ全体はスクロールしない**ので、スクロールする面を各画面が自分で決める。
 * ヘッダーの高さを引き算して `100dvh-7.5rem` のように書くやり方は、余白を
 * 変えるたびに崩れるので取らない。
 */
export function Page({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <div className="h-full overflow-y-auto">
      <div className={cn('mx-auto w-full max-w-container px-4 py-6 sm:px-6 sm:py-8', className)}>
        {children}
      </div>
    </div>
  )
}
