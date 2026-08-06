import type { Session } from '@supabase/supabase-js'
import { useEffect, useState } from 'react'
import { supabase } from '@/lib/supabase'

export type Access = 'loading' | 'signed-out' | 'not-allowed' | 'allowed'

/**
 * サインイン状態と、この配備で読んでよいかを返す。
 *
 * 「サインイン済み」と「読んでよい」は別。GitHub アカウントを持つ人は誰でも
 * サインインできるので、許可は app_owner に自分の行があるかで決まる。
 * 行が無ければ RLS が全テーブル 0 行を返すため、それを「データが無い」と
 * 誤読しないよう、ここで明示的に区別しておく。
 */
export function useSession() {
  const [session, setSession] = useState<Session | null>(null)
  const [access, setAccess] = useState<Access>('loading')

  useEffect(() => {
    if (!supabase) return
    const client = supabase

    let alive = true
    const decide = async (s: Session | null) => {
      if (!alive) return
      setSession(s)
      if (!s) return setAccess('signed-out')
      const { data, error } = await client.from('app_owner').select('user_id').limit(1)
      if (!alive) return
      setAccess(!error && data?.length ? 'allowed' : 'not-allowed')
    }

    client.auth.getSession().then(({ data }) => decide(data.session))
    const { data: sub } = client.auth.onAuthStateChange((_event, s) => {
      void decide(s)
    })
    return () => {
      alive = false
      sub.subscription.unsubscribe()
    }
  }, [])

  return { session, access }
}

export async function signInWithGithub() {
  if (!supabase) return
  await supabase.auth.signInWithOAuth({
    provider: 'github',
    // サインイン後に戻る先。Vercel の本番とプレビューで違うので現在のオリジンを使う。
    options: { redirectTo: window.location.origin },
  })
}

export async function signOut() {
  await supabase?.auth.signOut()
}
