---
name: appstore-readiness
description: App Store 申請前の最終チェック
allowed-tools: Read, Glob, Grep, Bash(curl:*), Bash(fly:*), Bash(git:*), Bash(npm run build:extension), Bash(gzip:*), Bash(wc:*), Bash(du:*), Bash(ls:*), Bash(stat:*), Bash(file:*)
---

Mumei App Store 申請の完了条件チェック。以下をすべて検証して、pass/fail で出力

- [ ] shopify.app.toml の application_url が本番 URL (https://mumei.fly.dev)
- [ ] privacy-policy.md / terms-of-service.md の「ステータス: ドラフト」が外れてるか (grep で確認)
- [ ] mumei.ai/privacy / mumei.ai/terms が公開されているか (curl で 200 を確認)
- [ ] アプリアイコン 1200×1200 が assets/icon.png に存在
- [ ] Screenshots 5 枚以上が docs/store/screenshots/ に存在
- [ ] chat.js の gzipped size < 10KB (`npm run build:extension` で最新化してから確認)
- [ ] ENCRYPTION_KEY が production で設定済み (`fly secrets list -a mumei` で名前確認、値は出さない)
- [ ] 全 webhook が動作 (shopify.app.toml に登録、本番 URL に設定)
- [ ] dev store で consent grant → 会話 → revoke の 1 シナリオが通る (fly logs で確認)
- [ ] roadmap.md の Phase 6 残項目が埋まってるか

各項目 pass/fail で出力、fail があれば対応方針を 1 行で提案。
curl / fly が認証失敗等で実行できなかった項目は fail ではなく unknown として区別して出力。
勝手にファイル変更はしない、チェックと提案だけ。