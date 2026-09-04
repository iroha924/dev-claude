# sequence の書き方

## Contents

- 何を描く型か
- 形
- 位置は書かない
- kind
- ラベルは意味を運ぶ
- 上限
- 診断への対処

## 何を描く型か

参加者の縦線に沿って、やりとりを上から下へ並べる。**順序と往復**が主軸。

構成を描くなら `architecture`、手順なら `skill` か `workflow` を使う。

## 形

```json
{
  "type": "sequence",
  "meta": { "title": "キャッシュミスの往復", "subtitle": "...", "views": [...] },
  "participants": [
    { "id": "client", "kind": "external", "label": "クライアント" },
    { "id": "api", "kind": "backend", "label": "API サーバ", "icon": "aws:elastic-container-service" }
  ],
  "messages": [
    { "from": "client", "to": "api", "label": "GET /users/42" },
    { "from": "api", "to": "client", "kind": "return", "label": "200 application/json" }
  ]
}
```

## 位置は書かない

**x は participants の並び順、y は messages の並び順で決まる。** 書くのは順序だけ。

参加者の並び順は**呼び出しの向きに合わせる**。左から右へ流れるように並べると、
戻りの線が右から左になって往復が読める。

`kind` は `architecture` と同じ語彙（`frontend` `backend` `database` `cloud` `security`
`queue` `external`）で、色が役割を運ぶ。`icon` も同じく `atlas icons` で引いた id を書く。

## kind（メッセージ）

| kind | 何に使うか | 見た目 |
|---|---|---|
| `call` | 呼び出し。省略時の既定 | 実線 |
| `return` | 戻り | 破線 |
| `async` | 投げっぱなし。応答を待たないもの | 破線 |
| `self` | 自分の中の処理。`from` と `to` が同じなら自動でこれになる | 実線のループ |

## ラベルは意味を運ぶ

メソッドとパス、ステータス、形式、件数を書く（`GET /users/42` `200 application/json` `1 row`）。
「呼ぶ」「返す」のように矢印の向きから自明なことは書かない。

**ラベルが参加者の間隔に収まらなければ、列が自動で広がる。** 収まらないからといって
短くしない — プロトコルや対象が落ちる。

## 上限

| | |
|---|---|
| 参加者 | 8 |
| やりとり | 22 |
| ラベル | 40 文字 |

## 診断への対処

| code | 何が起きているか |
|---|---|
| `input/unknown-ref` | `from` / `to` が participants の id と合っていない |
| `input/unknown-kind` | メッセージの `kind` が一覧にない |
| `limit/participants` `limit/messages` | 上限超過。関心の外にいる参加者を外すか、往復をまとめる |
