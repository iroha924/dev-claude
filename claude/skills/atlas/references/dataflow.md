# dataflow の書き方

## Contents

- 何を描く型か
- 形
- 段と行
- kind
- ラベルは形式と量
- 上限
- 診断への対処

## 何を描く型か

データがどこから来て、何に変えられ、どこへ溜まり、誰が使うか。**パイプラインの段**が主軸。

`workflow` のレーンは「誰が」だが、こちらの段は「パイプラインのどの段か」。
担い手で分けたいなら `workflow` を、構成を描くなら `architecture` を使う。

## 形

```json
{
  "type": "dataflow",
  "meta": { "title": "行動ログの流れ", "subtitle": "...", "views": [...] },
  "stages": [
    { "id": "in", "label": "取り込み" },
    { "id": "tr", "label": "変換" },
    { "id": "st", "label": "蓄積" },
    { "id": "use", "label": "利用" }
  ],
  "nodes": [
    { "id": "app", "kind": "source", "label": "モバイルアプリ", "note": "イベント SDK", "stage": "in", "row": 0 },
    { "id": "lake", "kind": "store", "label": "生データ置き場", "note": "S3 / 400 日保持",
      "icon": "aws:simple-storage-service", "stage": "st", "row": 1 }
  ],
  "edges": [
    { "from": "app", "to": "ingest", "label": "JSON 3.2M/日" },
    { "from": "ingest", "to": "lake", "label": "原本 Avro", "style": "dashed" }
  ]
}
```

座標は書かない。段が左から右へ並び、行が段をまたいで水平に揃う。

## 段と行

- **段は工程。** 取り込み → 変換 → 蓄積 → 利用。**左から右へ一方向**に流れる
- **行は系統。** 同じ行に並んだものは同じ系統のデータとして読まれる。
  主系統を行 0 に置き、原本や監査のような副系統を下の行へ置く
- 同じ段の同じ行に 2 つ置くと、どちらが先か読めないので弾かれる

**段を遡る関係は弾かれる。** 後段から前段へ戻したくなったら、それは再処理や監査であって
別の関心事なので、後段に `kind: governance` として置く。

## kind

| kind | 何に使うか |
|---|---|
| `source` | データが生まれる場所 |
| `transform` | 形を変える処理 |
| `store` | 溜まる場所 |
| `consumer` | 使う側 |
| `governance` | 監査・再処理・保持方針 |

`icon` は箱の右上に付く。`atlas icons` で引いた id を書く。

## ラベルは形式と量

関係のラベルには**形式・量・頻度**を書く（`JSON 3.2M/日` `Parquet 日次` `原本 Avro`）。
`note` には保持期間や製品名を書く（`S3 / 400 日保持`）。

「送る」「渡す」のように矢印から自明なことは書かない。

`style: "dashed"` は副次的な経路（原本の退避、再処理）に使う。

## 上限

| | |
|---|---|
| ノード | 16 |
| 段 | 5 |
| 行 | 5 |
| note | 26 文字 |

## 診断への対処

| code | 何が起きているか |
|---|---|
| `layout/backwards` | 関係が段を遡っている |
| `layout/cell-collision` | 同じ段の同じ行に 2 つある |
| `input/unknown-ref` | `stage` が `stages` の id と合っていない |
| `limit/stages` `limit/rows` `limit/nodes` | 上限超過 |
