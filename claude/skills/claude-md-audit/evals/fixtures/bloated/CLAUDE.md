# プロジェクト

**このプロジェクトはNext.jsとTypeScriptで書かれたWebアプリケーションです。**
コードを書くときは**読みやすさを意識**してください。**きれいなコードを書きましょう。**

@./docs/architecture.md
@~/my-notes/personal-prefs.md

## ディレクトリ構成

**構成は次のとおりです。**

```
src/
├── api/
│   ├── handlers/
│   │   ├── auth.ts
│   │   ├── users.ts
│   │   └── posts.ts
│   └── middleware/
├── components/
│   ├── Button.tsx
│   ├── Card.tsx
│   ├── Modal.tsx
│   └── Table.tsx
├── hooks/
├── lib/
├── models/
├── pages/
├── services/
├── styles/
├── types/
└── utils/
```

## 依存関係

- react 18.2.0
- next 14.1.0
- typescript 5.3.3
- tailwindcss 3.4.1
- prisma 5.9.1
- zod 3.22.4
- vitest 1.2.2

## 言語

**IMPORTANT: 回答・コメント・PR本文はすべて日本語で書くこと。**

## Git

- **絶対にmainに直接pushしてはいけない**
- **必ず** commit前にlintを実行すること
- **コミットメッセージはConventional Commitsに従う**

## テスト

**テストは書いたほうがいいです。**カバレッジも**意識するとよいでしょう。**
**テストを実行してからcommitしてください。**

## デプロイ手順

**デプロイは次の順で行います。**

1. **`main`にマージされるとstagingに自動デプロイされる**
2. **stagingで動作確認する**
3. リリースPRを作る
4. リリースPRをマージすると本番にデプロイされる
5. **本番で動作確認する**
6. Slackの #releaseチャンネルに報告する
7. **LinearのissueをDoneにする**

## APIの規約

APIハンドラは`src/api/handlers/`に置きます。
入力はZodで検証します。
エラーレスポンスは統一フォーマットを使います。

## コードスタイル

インデントは適切に。命名は分かりやすく。コメントは必要に応じて。
TypeScriptでは型を書きましょう。anyは避けましょう。

## ローカル環境

DBは`/Users/tanaka/projects/myapp/docker-compose.yml`で起動します。

## APIキー

開発用のStripeテストキー: sk_test_51NxYzAbCdEfGhIjKlMnOpQrStUvWxYz

## 注意

コードを書くときは丁寧に。バグを入れないように気をつけてください。
