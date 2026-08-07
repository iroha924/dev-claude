# プロジェクト

このプロジェクトは Next.js と TypeScript で書かれた Web アプリケーションです。
コードを書くときは読みやすさを意識してください。きれいなコードを書きましょう。

@./docs/architecture.md
@~/my-notes/personal-prefs.md

## ディレクトリ構成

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

**IMPORTANT: 回答・コメント・PR 本文はすべて日本語で書くこと。**

## Git

- **絶対に main に直接 push してはいけない**
- **必ず** commit 前に lint を実行すること
- コミットメッセージは Conventional Commits に従う

## テスト

テストは書いたほうがいいです。カバレッジも意識するとよいでしょう。
テストを実行してから commit してください。

## デプロイ手順

1. `main` にマージされると staging に自動デプロイされる
2. staging で動作確認する
3. リリース PR を作る
4. リリース PR をマージすると本番にデプロイされる
5. 本番で動作確認する
6. Slack の #release チャンネルに報告する
7. Linear の issue を Done にする

## API の規約

API ハンドラは `src/api/handlers/` に置きます。
入力は Zod で検証します。
エラーレスポンスは統一フォーマットを使います。

## コードスタイル

インデントは適切に。命名は分かりやすく。コメントは必要に応じて。
TypeScript では型を書きましょう。any は避けましょう。

## ローカル環境

DB は `/Users/tanaka/projects/myapp/docker-compose.yml` で起動します。

## API キー

開発用の Stripe テストキー: sk_test_51NxYzAbCdEfGhIjKlMnOpQrStUvWxYz

## 注意

コードを書くときは丁寧に。バグを入れないように気をつけてください。
