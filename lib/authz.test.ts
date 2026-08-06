// 拒否経路を実際に踏む。`bun test` で走る。
import { expect, test } from 'bun:test'
import { decideOwner } from './authz'

const OWNER = '11111111-2222-3333-4444-555555555555'
const OTHER = '99999999-8888-7777-6666-555555555555'
const authed = (sub: string) => ({ sub, aud: 'authenticated', role: 'authenticated' })

test('所有者本人は通る', () => {
  expect(decideOwner(authed(OWNER), OWNER)).toEqual({ ok: true, userId: OWNER })
})

test('別アカウントのトークンは 403 で弾く', () => {
  // ここが本題。GitHub でサインインできる人は誰でも有効な JWT を得られるので、
  // 「署名が正しい」と「読んでよい」は別物である。
  const d = decideOwner(authed(OTHER), OWNER)
  expect(d.ok).toBe(false)
  expect(d).toMatchObject({ status: 403 })
})

test('所有者が未設定なら誰も通さない', () => {
  // 環境変数の設定漏れが「全員許可」に倒れないことの確認。
  for (const unset of [undefined, '', '   ']) {
    const d = decideOwner(authed(OWNER), unset)
    expect(d.ok).toBe(false)
    expect(d).toMatchObject({ status: 403 })
  }
})

test('トークンが無い / 検証できないなら 401', () => {
  for (const empty of [null, undefined]) {
    expect(decideOwner(empty, OWNER)).toMatchObject({ ok: false, status: 401 })
  }
})

test('aud が authenticated でなければ 401', () => {
  expect(decideOwner({ sub: OWNER, aud: 'anon' }, OWNER)).toMatchObject({ ok: false, status: 401 })
})

test('sub が無い / 文字列でなければ 401', () => {
  expect(decideOwner({ aud: 'authenticated' }, OWNER)).toMatchObject({ ok: false, status: 401 })
  expect(decideOwner({ sub: 42, aud: 'authenticated' }, OWNER)).toMatchObject({
    ok: false,
    status: 401,
  })
})

test('前後の空白は無視して比較する', () => {
  expect(decideOwner(authed(OWNER), ` ${OWNER} `)).toEqual({ ok: true, userId: OWNER })
})
