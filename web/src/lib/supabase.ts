import { createClient } from '@supabase/supabase-js'
import { z } from 'zod'
import type { Database } from './database.types'

// ブラウザに載るのは publishable key だけ。これ単体では何も読めない —
// RLS が app_owner に登録された利用者のみを通す(supabase/migrations/0008)。
const Env = z.object({
  VITE_SUPABASE_URL: z.url(),
  VITE_SUPABASE_PUBLISHABLE_KEY: z.string().min(20),
})

const parsed = Env.safeParse(import.meta.env)

// 設定漏れで真っ白になるのを避ける。App がこの文言を出す。
export const configError = parsed.success
  ? null
  : `web/.env に ${parsed.error.issues.map((i) => i.path.join('.')).join(' と ')} が要る`

export const supabase = parsed.success
  ? createClient<Database>(parsed.data.VITE_SUPABASE_URL, parsed.data.VITE_SUPABASE_PUBLISHABLE_KEY)
  : null
