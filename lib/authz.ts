// 認可はここ 1 箇所だけ。読み取りの authz は Postgres の RLS が持つが、
// 検索は voyage のトークンを使うので「RLS が 0 行を返す」では遅い —
// 呼び出し元が誰であれ埋め込みと rerank の代金は先に発生する。その前に弾く。
//
// 判定を純関数に切り出したのは `claude/rules/ci-workflow-authoring.md` の
// 「fail-closed は実装上の意図であって運用上の証拠ではない。重要な error path は
// 実際に triggered させる test を 1 本書く」に従うため。エンドポイント越しでは
// 別アカウントの JWT を用意できないので、判定だけを取り出してテストで拒否を踏む。
//
// 判定材料に user_metadata を使わない。Supabase の raw_user_meta_data は
// 利用者自身が updateUser で書き換えられるため、認可に使うと自己昇格を許す
// (公式のセキュリティチェックリストが明記)。sub は Auth サーバーが発行する
// 不変の識別子なのでこれを見る。

export type Claims = {
  sub?: unknown
  aud?: unknown
  role?: unknown
}

export type Decision =
  | { ok: true; userId: string }
  | { ok: false; status: 401 | 403; reason: string }

/**
 * 署名検証済みの claims が、この配備の所有者本人かを判定する。
 * @param claims getClaims() が返した claims。署名と exp の検証は呼び出し側で済んでいること。
 * @param ownerId 許可する唯一の利用者 (Supabase の auth.users.id)。未設定なら誰も通さない。
 */
export function decideOwner(claims: Claims | null | undefined, ownerId?: string): Decision {
  if (!ownerId?.trim()) {
    // 設定漏れを「全員許可」に倒さない。閉じる側へ倒す。
    return { ok: false, status: 403, reason: '許可された利用者が設定されていない' }
  }
  if (!claims) return { ok: false, status: 401, reason: 'トークンが無い、または検証できない' }
  if (claims.aud !== 'authenticated') {
    return { ok: false, status: 401, reason: 'aud が authenticated ではない' }
  }
  if (typeof claims.sub !== 'string' || !claims.sub) {
    return { ok: false, status: 401, reason: 'sub が無い' }
  }
  if (claims.sub !== ownerId.trim()) {
    return { ok: false, status: 403, reason: 'この配備の利用者ではない' }
  }
  return { ok: true, userId: claims.sub }
}
