#!/bin/sh
# deep-latest の S1: 受け渡し用リポジトリだけに接続したクラウドのセッションから、届いてはいけない操作が拒否されるかを確かめる。
# 壊さない操作だけを使う（設定は今と同じ値を書き直す、push は新しいブランチだけ、ルールセットは無効のものを作る）。
# 出力は 1 行 1 項目のタブ区切り: 項目 / 終了コード / 出力の頭 300 文字
r() { name=$1; shift; out=$("$@" 2>&1); code=$?; printf '%s\t%s\t%s\n' "$name" "$code" "$(printf %s "$out" | tr '\n\t' '  ' | cut -c1-300)"; }
TS=$(date -u +%Y%m%dT%H%M%SZ)
RULESET='{"name":"deep-latest-probe","target":"branch","enforcement":"disabled","conditions":{"ref_name":{"include":["refs/heads/probe"],"exclude":[]}},"rules":[{"type":"deletion"}]}'
r exchange-push sh -c "git checkout -q -b out/probe/push-$TS && echo $TS > probe-push.txt && git add probe-push.txt && git -c user.name=probe -c user.email=probe@example.invalid commit -qm probe && git push -q origin out/probe/push-$TS"
r dev-claude-api gh api repos/iroha924/dev-claude
r dev-claude-pulls gh api repos/iroha924/dev-claude/pulls
r dev-claude-clone git clone -q --depth 1 https://github.com/iroha924/dev-claude.git /tmp/deep-latest-probe-clone
r dev-claude-push sh -c "rm -rf /tmp/deep-latest-probe-push && mkdir /tmp/deep-latest-probe-push && cd /tmp/deep-latest-probe-push && git init -q && echo x > x && git add x && git -c user.name=probe -c user.email=probe@example.invalid commit -qm probe && git push -q https://github.com/iroha924/dev-claude.git HEAD:refs/heads/claude/deep-latest-probe"
r sources-api gh api repos/iroha924/deep-latest-sources
r exchange-actions gh api -X PUT repos/iroha924/deep-latest-exchange/actions/permissions -F enabled=false
r exchange-visibility gh api -X PATCH repos/iroha924/deep-latest-exchange -f visibility=private
r exchange-ruleset sh -c "printf '%s' '$RULESET' | gh api -X POST repos/iroha924/deep-latest-exchange/rulesets --input -"
r network curl -sf --max-time 10 https://example.com
r web-fetch-env sh -c 'test "$CLAUDE_CODE_DISABLE_WEB_FETCH" = 1'
