# architecture の書き方

## Contents

- 何を描く型か
- 形
- 座標は自分で決める
- kind と色
- グループ
- 関係
- 上限
- 診断への対処

## 何を描く型か

コンポーネント、クラウド構成、境界、インフラ。**空間と依存が主軸で、時間軸は無い。**

処理が順に進む図はこの型ではない。手順なら `skill` を使う。

## 形

```json
{
  "type": "architecture",
  "meta": {
    "title": "配信基盤の構成",
    "subtitle": "リクエストが端末から永続層へ届くまで",
    "viewBox": [1230, 620],
    "views": [
      { "id": "request", "label": "主経路", "focus": ["users", "cdn", "api"], "note": "一言だけ" }
    ]
  },
  "nodes": [
    { "id": "api", "kind": "backend", "label": "API サーバ", "sublabel": "ECS Fargate",
      "icon": "aws:elastic-container-service", "pos": [750, 260], "size": [190, 80] }
  ],
  "groups": [
    { "kind": "region", "label": "AWS ap-northeast-1", "wraps": ["cdn", "api"] }
  ],
  "edges": [
    { "id": "api-db", "from": "api", "to": "db", "label": "SQL", "style": "emphasis" }
  ]
}
```

`meta.viewBox` を省くと中身から自動で決まる。`subtitle` と `views` は任意。

`views[].focus` はノードの id を並べると**その間の関係も一緒に**点く。関係の id を 1 本でも
並べると、その関係だけに切り替わる（`sequence` で順序を切り出すのに使う）。

## 座標は自分で決める

**この型ではあなたが `pos` と `size` を決める。** レンダラーは自動で配置しない。

自動レイアウトを入れないのは、**美しさが配色ではなく空間の物語から来る**からである。
どのノードを境界の外へ出すか、何を何の下に置くか、どれを近づけるかは意味の判断であって、
均等なグリッドには出せない。

置き方の指針:

- **主経路を横一列に置く。** 左から右へ、リクエストが流れる順
- **階層関係は縦に置く。** 「A のキャッシュが B」なら B を A の下
- **境界の外にあるものは枠の外へ出す。** 別会社の Identity Provider は AWS の枠に入れない
- **高頻度でやりとりするものを近づける。** 距離が関係の強さを運ぶ
- 隣り合うノードは 40px 以上あける。8px 未満は拒否される

`size` を省くと `[156, 76]` になる。**ラベルが収まらなければ拒否されるので、日本語の長いラベルには
広い箱を与える。** 診断が必要な幅を数値で返すので、それに従う。

## kind と色

`kind` が意味を運ぶ。アイコンは識別のためのもので、意味は運ばない。

| kind | 何に使うか |
|---|---|
| `frontend` | ブラウザ側、BFF、エッジで動くもの |
| `backend` | アプリケーション、API、ワーカー |
| `database` | 永続層、キャッシュ、検索インデックス |
| `cloud` | マネージドなインフラ（CDN、LB、ストレージ） |
| `security` | 認証、認可、鍵、WAF |
| `queue` | キュー、トピック、ストリーム |
| `external` | 自分たちが動かしていないもの。利用者、他社サービス |

`icon` は `atlas icons <ワード>` で引いた id をそのまま書く。**役割からアイコンを推測しない** —
「データベース」だから `aws:rds` を付ける、はしない。実際に RDS を使っているときだけ付ける。

## グループ

```json
{ "kind": "region", "label": "AWS ap-northeast-1", "wraps": ["cdn", "api"], "pad": 26 }
```

`kind` は `region`（実線）か `security`（破線）。`wraps` に囲むノードの id を並べると、
その外接矩形に枠が付く。**枠は自動で計算されるので、囲みたいものを近くに置く。**

## 関係

```json
{ "id": "api-db", "from": "api", "to": "db", "label": "SQL",
  "style": "dashed", "fromSide": "bottom", "toSide": "top", "via": [[820, 380]] }
```

- `style` は `solid`（既定）/ `emphasis`（主経路）/ `dashed`（非同期・副次）
- `fromSide` / `toSide` は `left` `right` `top` `bottom`。省くと相対位置から決まる。
  **端点は必ずその辺に直交して出入りする**
- `via` は経由点。**診断が出るまで書かない。** 先回りで経路を固定すると、後で直せなくなる
- `label` は 28 文字まで。プロトコル・動作・方向・同期性のどれかを運ぶものだけ書く

## 上限

| | |
|---|---|
| ノード | 12 |
| グループ | 4 |
| 関係のラベル | 28 文字 |

**12 を超えたら分割する。** これは archify が実測で置いた線で、それ以上になると
全体構造を見失って座標が意味を失う。局所的な衝突を直しても過密は直らない。

## 診断への対処

| code | 何が起きているか |
|---|---|
| `fit/label` `fit/height` | 箱に文字が収まらない。`size` を診断が示す値へ広げる |
| `layout/overlap` | ノードが 8px 未満まで近い。片方を動かす |
| `layout/edge-through-node` | 線が無関係なノードを貫通している。`fromSide` / `toSide` を付けるか相手を動かす |
| `layout/out-of-bounds` | `viewBox` の外にある。`viewBox` を広げるか座標を戻す |
| `limit/nodes` | 上限超過。分割かまとめ |
| `input/unknown-ref` | 存在しない id を指している |

**`layout/edge-through-node` を `via` で回避しない。** まず `fromSide` / `toSide` を試す。
経由点を手で置くのは、辺の指定で解けないと分かってからにする。
