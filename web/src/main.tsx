import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import './index.css'

// テーマは OS 設定に従う。元のダッシュボード仕様が prefers-color-scheme 前提だったので
// 既定はそれに合わせ、明示的な切り替えだけ localStorage に残す。
const stored = localStorage.getItem('theme')
const dark = stored ? stored === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches
document.documentElement.classList.toggle('dark', dark)

const root = document.getElementById('root')
if (!root) throw new Error('#root が無い')

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
