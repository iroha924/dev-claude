import { useEffect, useState } from 'react'

type State<T> = { data: T | null; error: string | null; loading: boolean }

/**
 * 読み取り 1 本ぶんの状態。4 画面で同じ loading / error / data を書くのを避ける。
 * @param run 取得の本体。deps が変わったときだけ再実行する。
 */
export function useAsync<T>(run: () => Promise<T>, deps: unknown[]): State<T> {
  const [state, setState] = useState<State<T>>({ data: null, error: null, loading: true })

  useEffect(() => {
    let alive = true
    setState((s) => ({ ...s, loading: true }))
    run().then(
      (data) => alive && setState({ data, error: null, loading: false }),
      (e: unknown) =>
        alive &&
        setState({ data: null, error: e instanceof Error ? e.message : String(e), loading: false }),
    )
    return () => {
      alive = false
    }
    // run は毎レンダー新しい関数になるので deps に入れない。呼び出し側が deps を決める。
    // biome-ignore lint/correctness/useExhaustiveDependencies: 上記のとおり意図的
  }, deps)

  return state
}
