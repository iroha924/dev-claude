---
name: atlas
description: >
  システム構成やスキルの手順を、excalidraw 風の手書きタッチで描かれた単一 HTML の図に起こす。
  AWS / Azure / Google Cloud の公式アイコンと主要 OSS のロゴを同梱していて、
  EC2・RDS・S3・Cloud Run・AKS のような実サービスをアイコン付きで置ける。
  自然言語の説明・貼られた Mermaid・コードベースの調査結果から IR（typed JSON）を書き、
  レンダラーが座標つきの診断を返して直しながら仕上げる。生成物は外部参照ゼロで自己完結し、
  pan / zoom・ダークモード・描かれていくアニメーション・読み筋の切り替えが付く。
  構成図・スイムレーンの業務フロー・シーケンス図・データパイプライン・状態遷移図・
  スキルの手順の 6 種類を描き分ける。
  「アーキテクチャ図を描いて」「構成図にして」「この手順を図にして」「シーケンス図にして」
  「状態遷移を図にして」「Mermaid を綺麗にして」と言われたとき、
  インフラ・クラウド構成・処理フロー・データの流れ・状態を可視化したいときに使う。
  図そのものが要らない設計の相談には使わない（blueprint）。スキルの作成にも監査にも使わない
  （docs-author / skill-audit）。UI や画面の見た目づくり、グラフやチャートの作図にも使わない。
argument-hint: "[描きたいもの]"
allowed-tools: Read, Glob, Grep, Write, AskUserQuestion, Bash(node ${CLAUDE_SKILL_DIR}/bin/atlas.mjs *)
---

# atlas — 図に起こす

対象: **$ARGUMENTS**（空なら Step 0 で聞く）

## 手順

```
0. 型を決める        → verify: 型が 1 つに確定する
1. アイコンを引く    → verify: 使う id が全部 `atlas icons` の出力に存在する
2. IR を書く         → verify: スクラッチパッドに <名前>.<型>.json がある
3. 検証する          → verify: atlas validate が exit 0
4. 描く              → verify: atlas render が exit 0
5. 目で見る          → verify: ラベルが読め、線がノードを貫通していない
```

## Step 0 — 型を決める

`AskUserQuestion` で聞く。**推測で決めない** — 型が変われば書く JSON も図の意味も変わる。
引数や会話で型が既に明らかなら聞かずに進む。

**1 問あたりの選択肢は 4 つまで**なので 2 段階で聞く。1 問目は「何を読ませたいか」。

| 1 問目の選択肢 | 決まる型 |
|---|---|
| システムの構成と依存 | `architecture` |
| 手順の流れ | `workflow` か `skill`（2 問目へ） |
| やりとりの順序 | `sequence` |
| データの経路か、状態の遷移 | `dataflow` か `lifecycle`（2 問目へ） |

2 問目はペアを選んだときだけ聞く。

| ペア | 分かれ目 |
|---|---|
| `workflow` / `skill` | **担い手で横帯に分けるか。** 分けるなら workflow、手順の骨格だけなら skill |
| `dataflow` / `lifecycle` | **動くのがデータか、状態か。** データが段を通って形を変えるなら dataflow、ものが状態を移るなら lifecycle |

| 型 | 何を描くか |
|---|---|
| `architecture` | コンポーネント、クラウド構成、境界。**空間と依存が主軸** |
| `workflow` | 担い手ごとの横帯 × 工程。**受け渡しが主軸** |
| `sequence` | 参加者の縦線に沿ったやりとり。**順序と往復が主軸** |
| `dataflow` | 取り込み → 変換 → 蓄積 → 利用。**段が主軸** |
| `lifecycle` | 状態と、状態を移す出来事。**どこで止まりうるかが主軸** |
| `skill` | スキルや手順の実行フロー。**時間と順序が主軸** |

## Step 1 — アイコンを引く（`architecture` / `sequence` / `dataflow`）

**id を記憶で書かない。** 必ず CLI で引く。索引は大きいので読み込まず、CLI 越しに引く。

```bash
node ${CLAUDE_SKILL_DIR}/bin/atlas.mjs icons ec2
node ${CLAUDE_SKILL_DIR}/bin/atlas.mjs icons kubernetes --provider gcp --json
```

短縮名で引ける（`s3` `alb` `vpc` `iam` `cdn` `aks` `gke` `msk` `eks` `ecs`）。
`aws:` / `azure:` / `gcp:` / `logo:` の 4 系統がある。OSS プロダクトは `logo:` にある
（`logo:postgresql` `logo:redis` `logo:kafka` `logo:nginx`）。

アイコンは**識別のためのもので、意味を運ぶのは `kind` の色**。「データベース」のような
役割からアイコンを推測しない。実際にその製品を使っているときだけ付ける。

## Step 2 — IR を書く

スクラッチパッドへ書く。**成果物のディレクトリを最初から汚さない。**

型ごとの書き方は必要になったときだけ読む。

| 型 | 書き方 | 通っている例 |
|---|---|---|
| `architecture` | [references/architecture.md](references/architecture.md) | [examples/web-app.architecture.json](examples/web-app.architecture.json) |
| `workflow` | [references/workflow.md](references/workflow.md) | [examples/release.workflow.json](examples/release.workflow.json) |
| `sequence` | [references/sequence.md](references/sequence.md) | [examples/cache-miss.sequence.json](examples/cache-miss.sequence.json) |
| `dataflow` | [references/dataflow.md](references/dataflow.md) | [examples/analytics.dataflow.json](examples/analytics.dataflow.json) |
| `lifecycle` | [references/lifecycle.md](references/lifecycle.md) | [examples/order.lifecycle.json](examples/order.lifecycle.json) |
| `skill` | [references/skill.md](references/skill.md) | [examples/atlas.skill.json](examples/atlas.skill.json) |

**例をそのまま真似ない。** 例は形の参考であって、事実の写し元ではない。

### 上限

**書き始める前に見る。** 超えたものは検証で拒否されるので、後から削るより先に絞る方が速い。

| 型 | 主なもの | 構造 | ラベル |
|---|---|---|---|
| `architecture` | ノード 12 | グループ 4 | 関係のラベル 28 字 |
| `workflow` | ノード 18 | レーン 5 / 列 7 | note 24 字 |
| `sequence` | やりとり 14 | 参加者 8 | ラベル 40 字 |
| `dataflow` | ノード 16 | 段 5 / 行 5 | note 26 字 |
| `lifecycle` | 状態 14 | 列 6 / 行 4 | note 24 字 |
| `skill` | ノード 20 | 列 12 / 段 5 | note 24 字 |

**上限に近いなら、それは 1 枚に詰めすぎている合図。** 図は骨格を運ぶもので、
情報の写しではない。半分あたりが読みやすい。

**この表は数の目安で、読めるかどうかの判定ではない。** 幅はラベルの長さでも変わるので、
上限に収まっていても `layout/unreadable-at-fit` で落ちることがある。逆は無い
（表を超えたものが読める図になることはない）。

### 両方に効く原則

- **主経路を 1 本にする。** 枝は主経路の一番近いノードから出す
- **上限を超えたら粒度が粗すぎるのではなく細かすぎる。** 分割するか、まとめる。
  原則・背景・理由をノードにしない — 行為と判断と状態だけを取る
- **ラベルは行為を書く。** 見出しの写しではなく、何が起きるかを書く
- **関係のラベルは分岐の条件と、プロトコル・方向・同期性だけ。** 両端から自明なものは書かない
- 貼られた Mermaid は**意味だけ読んで atlas の IR に書き直す**。これは best-effort な再解釈で、
  subgraph・note・activation・入れ子 state・クラス定義は落ちる。**損失なしの変換ではない**

## Step 3 — 検証する

```bash
node ${CLAUDE_SKILL_DIR}/bin/atlas.mjs validate <型> <入力.json> --json
```

診断は `code` / `message` / `subject` / `supportedFixes` で返る。**`supportedFixes` から選んで直す。**
自分で考えた別の直し方を先に試さない。

```
[fit/height] "alb" の高さが足りない。必要 87px に対し 76px。
  対象: {"id":"alb","needed":87,"available":76}
  直し方: size を [190, 87] へ広げる
  直し方: sublabel を外す
```

**1 回の修正で 1 つの診断だけ直す。** まとめて直すと、どれが効いたか分からなくなる。

**問題の総数が 2 ラウンド続けて減らなければ止める。** 残った診断をそのまま報告する。
そこで無理に通すと、通ったが読めない図になる。

## Step 4 — 描く

```bash
node ${CLAUDE_SKILL_DIR}/bin/atlas.mjs render <型> <入力.json> <出力.html>
```

検証を通ったものだけが描かれる。非ゼロで終わったものを成功と書かない。

**大きさも検証に含まれる。** 全体表示で一番小さい文字が 9px を割る図は `layout/unreadable-at-fit`
で弾かれる（1440 x 900 の窓を前提にした実測値）。数ではなく出た図を測るので、
ノードが上限に収まっていてもラベルが長ければ落ちる。直すのは IR 側で、横長を正方形へ寄せるのが一番効く。

出力先は**ユーザーが指定した場所**。指定が無ければスクラッチパッドへ置き、パスを返す。

HTML の書き出しボタンから **SVG**（単体で開ける）と **PNG**（2 倍）が落とせる。
色は解決済みの値が焼き込まれ、題・副題・凡例も付いてくるので、そのまま人へ渡せる。

## Step 5 — 目で見る

機械検査は「壊れていないこと」しか見ない。**読めるかどうかは見ないと分からない。**

Chrome があるなら開かずに確認できる（**以下は macOS の場合**。他の OS なら Chrome の実行ファイルを
その環境のパスに読み替える）。窓は 1440x900 — **Step 4 の可読性検査と同じ前提**にしておく。
大きい窓で撮ると、検査が保証したより大きく写って判断がずれる。

```bash
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu \
  --hide-scrollbars --window-size=1440,900 --virtual-time-budget=8000 \
  --screenshot=<出力先>.png "file://<出力先>.html"
```

撮った画像を読んで 3 つを確かめる。直すのは IR 側。

- ラベルが図形や他のラベルに埋もれていないか
- 線が無関係なノードを貫通していないか
- ラベルが線の向きと食い違っていないか（分岐した 2 本の見出しが入れ替わると、読むと逆の意味になる）

**headless の描画は当てにならないことがある。** macOS の headless は `requestAnimationFrame` を
発火しない。**撮れたものが最終形だと言い切る前に、疑わしければページ内へ値を書き出して撮る。**
目視の推定より確実だった（実測: 計算済みスタイルは正しいのに図がずれていた原因が、
ブラウザ自身の viewBox フィットとの二重掛けだった）。

Chrome が無ければブラウザで開くよう案内し（macOS は `open <出力先>`）、
**目視は未実施だと明記して返す。**

## 生成物について

- 外部参照ゼロの単一 HTML。オフラインで開き、そのまま人へ渡せる
- 文字はシステムフォント。**Latin 専用の書体をスタックに入れない** — 日本語だけ別書体へ落ちて
  字種が混ざる（手書き体は Latin しか持たないものが多い）。手書きの質感は図形側が持つ
- 幾何はすべて Node 側で確定してから HTML へ入る。ブラウザは色・テーマ・pan/zoom・
  注目・読み筋しか動かさない
- ノードは Tab で辿れる。焦点を当てるとホバーと同じものが残り、Enter でそこに留まる。
  何が残ったかは読み上げへも流れる（読み筋の切り替えも同じ）
- 凡例は図の中に描かれる。書き出しても印刷しても付いてくる
- **ホバーの挙動は型ごとに違う。**「読者がその図に何を問うているか」で決めてある

  | 型 | 読者の問い | ホバー |
  |---|---|---|
  | `sequence` | 順に何が起きるか | **何もしない。**順序そのものが中身なので、周りを沈めると読めなくなる |
  | `architecture` | これは何と繋がっているか | 関わるものだけ残す。時間軸が無いので動かさない |
  | `workflow` / `lifecycle` / `skill` / `dataflow` | 次はどこへ行くか | 関わるものだけ残し、線が流れる |

  沈めるのは**偶発的な**操作なので、読み筋（明示的な操作）が出ているあいだはホバーもクリックも効かない
- 読み筋の `focus` は**何を並べたかで粒度が変わる**。ノードを並べればその間の関係、
  関係を 1 本でも名指しすればその関係だけ。`sequence` で「一度目」「二度目」を切り出すには後者を使う
- アイコンは公式のものを**視覚的に同一のまま**使う（DOM は正規化してある）。
  ライセンスと取得元は `icons/index.json` の `providers` にある

## 同梱物が欠けているとき

Step 3 や Step 4 が原因の分かりにくい失敗を出したら、まず疎通を見る。

```bash
node ${CLAUDE_SKILL_DIR}/bin/atlas.mjs doctor
```

アイコン索引・テンプレート・rough.js・各コンパイラの存在を 1 コマンドで検査する。
欠けているものがあれば非ゼロで終わる。

## 検査

| 何を測るか | どう回すか |
|---|---|
| 出た図（線の重なり、枠からのはみ出し、全体表示での可読性、アイコン取り込みの安全性） | `node ${CLAUDE_SKILL_DIR}/test/run.mjs` |
| その手前（説明から正しい型を選び、通る IR を書けるか） | `evals/cases.json` の依頼文を渡して IR を書かせ、`node ${CLAUDE_SKILL_DIR}/evals/run.mjs <IR を置いたディレクトリ>` |
| さらに手前（そもそもこのスキルが選ばれるか） | `evals/firing.json` の発話で description だけを読ませて選ばせ、`node ${CLAUDE_SKILL_DIR}/evals/firing.mjs <答えを置いたディレクトリ>` |

前回の結果は各 `evals/*.json` の `baseline` にあり、そのときの IR は `evals/runs/` に残してある。
**同梱の 6 例だけでは足りない** — 例が踏まない経路の欠陥は、書かせた IR を測って初めて出る
（実測: 18 件で貫通と重なりが 5 件見つかった）。`evals/runs/` は `test/run.mjs` が自動で通すので、
レンダラーを触ったらそれだけで回帰は分かる。**評価そのものを回し直すのは、SKILL.md か
references を変えたとき。**

**評価は 1 回では判定しない。**同じ入力を複数回走らせて pass rate で見る。探索的な作業はばらつきが
大きく、1 回の比較では effort やモデルの差すら出ない。

## 使わない場面

| やりたいこと | 使うもの |
|---|---|
| 実装前に設計を固める | `blueprint` |
| skill / agent / rule を作る | `docs-author` |
| スキルを監査する | `skill-audit` |
| 画面・UI の見た目を作る | atlas ではない。図ではなく画面を作る作業 |
| グラフ・チャートで数を見せる | atlas ではない。運ぶのは構造であって量ではない |

## アイコンを更新する

**このリポジトリを public にするなら、先に `icons/` を外す。** AWS は改変と再配布を許しておらず、
Azure は切り抜き・回転・変形を禁じている（`icons/index.json` の `providers`）。private のあいだは当たらない。

四半期ごとに公式配布物が更新される。取得元と手順は
[scripts/build-icons.mjs](scripts/build-icons.mjs) の冒頭にある。**このスクリプトは
能動コンテンツや外部参照を 1 件でも見つけると `icons/` に触らずに失敗する。**
失敗したら入力を確かめる。回避しない。
