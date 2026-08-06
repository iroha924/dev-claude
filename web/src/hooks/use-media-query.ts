import { useEffect, useState } from 'react'

/**
 * 画面幅で**構造そのものを変える**ときだけ使う。見た目の差は Tailwind の
 * ブレークポイントで済むので、そちらでは使わない。
 *
 * docs はこれが要る: react-resizable-panels の Panel は `display: flex` を
 * インライン style で書き、`hidden` (display:none) を打ち消す。CSS では消せないので
 * ツリーのパネルを JS 側で描かない判断をする(実測: 390px でも 86px 占有していた)。
 */
export function useMediaQuery(query: string) {
  const [matches, setMatches] = useState(() => window.matchMedia(query).matches)

  useEffect(() => {
    const mql = window.matchMedia(query)
    setMatches(mql.matches)
    const onChange = (e: MediaQueryListEvent) => setMatches(e.matches)
    mql.addEventListener('change', onChange)
    return () => mql.removeEventListener('change', onChange)
  }, [query])

  return matches
}
