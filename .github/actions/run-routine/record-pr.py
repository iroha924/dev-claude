#!/usr/bin/env python3
"""作成した提案 PR の branch と URL を帳簿へ書き戻す。

`action.yml` の「変更を振り分ける」ステップから `gh pr create` の直後に呼ばれる。

**なぜワークフロー側でやるのか。** 手順書は PR を作る前に提案を `status: "planned"` として
予約するが、ブランチと PR を作るのは Claude が終了した後のこのステップなので、
**Claude はこの 2 つの値を知り得ない**。書き戻さないと `planned` は `open` へ昇格できず、
翌週の手順 2 が拾い直すたびに `attempts` を 1 増やし、3 回で「再試行 3 回失敗」として
決着する。**PR が実在するのに rejected になり、リジェクト記憶に入って二度と再提出されない。**
（実測: 2026-08-06 の 2 件が branch も pr_url も空のまま滞留していた）

資格情報を持つのはワークフロー層だけ、という区分は保つ（`claude/rules/ai-agent-security.md`
「推論する層と資格情報を持つ層を分離する」）。ここは gh も git も使わず、JSON を書くだけ。

使い方: `record-pr.py <history.json> <branch> <pr_url>` → 更新件数を stdout に出す。
0 なら呼び出し側は commit しない。
"""
import collections
import json
import sys


def main() -> int:
    if len(sys.argv) != 4:
        print("usage: record-pr.py <history.json> <branch> <pr_url>", file=sys.stderr)
        return 2
    path, branch, pr_url = sys.argv[1], sys.argv[2], sys.argv[3]
    if not branch or not pr_url:
        print("branch と pr_url は空にできない", file=sys.stderr)
        return 2

    with open(path) as f:
        history = json.load(f, object_pairs_hook=collections.OrderedDict)

    updated = 0
    for proposal in history.get("proposals", []):
        # この PR に載っているのは planned だけ。手順 6 で棄却されたものは
        # 既に rejected になっており、ここには来ない。
        if proposal.get("status") == "planned":
            proposal["status"] = "open"
            proposal["branch"] = branch
            proposal["pr_url"] = pr_url
            updated += 1

    if updated:
        with open(path, "w") as f:
            json.dump(history, f, ensure_ascii=False, indent=2)
            f.write("\n")
    print(updated)
    return 0


if __name__ == "__main__":
    sys.exit(main())
