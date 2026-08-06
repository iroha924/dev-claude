import { useEffect, useState } from 'react'

export type Theme = 'light' | 'dark'

// 既定は OS 設定。明示的に切り替えたときだけ localStorage に残す
// (元のダッシュボード仕様が prefers-color-scheme 前提だった)。
export function initialTheme(): Theme {
  const stored = localStorage.getItem('theme')
  if (stored === 'light' || stored === 'dark') return stored
  return matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export function useTheme() {
  const [theme, set] = useState<Theme>(initialTheme)

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark')
  }, [theme])

  return {
    theme,
    setTheme: (t: Theme) => {
      localStorage.setItem('theme', t)
      set(t)
    },
  }
}
