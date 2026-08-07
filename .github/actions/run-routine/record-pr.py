#!/usr/bin/env python3
"""作成した提案 PR の branch と URL を帳簿へ書き戻す。

`action.yml` の「変更を振り分ける」ステップから `gh pr create` の直後に呼ばれる。

**なぜワークフロー側でやるのか。** 手順書は PR を作る前に提案を `status: "planned"` として
予約するが、ブランチと PR を作るのは Claude が終了した後のこのステップなので、
**Claude はこの 2 つの値を知り得ない**。書き戻さないと `planned` は `open` へ昇格できず、
翌週の手順 2 が拾い直すたびに `attempts` を 1 増やし、3 回で「再試行 3 回失敗」として
決着する。**PR が実在するのに rejected になり、リジェクト記憶に入って二度と再提出されない。**

**なぜ日付で絞るのか。** 帳簿は watch と deep-audit の共有で、`planned` は「予約したが
PR まで到達しなかった」回の分が残りうる。`status == "planned"` を全件塗ると、
**先に走る watch の PR が deep-audit の古い提案を奪う**。奪われた側はその PR が
マージされた時点で `merged` に落ち、中身は一度もマージされていないのに完了として
パイプラインから消える（防ごうとした結末に別経路で着地する）。手順書は予約時に
その日の JST 日付を入れるので、`date == today` が「この実行の提案」の唯一の目印になる。

資格情報を持つのはワークフロー層だけ、という区分は保つ（`claude/rules/ai-agent-security.md`
「推論する層と資格情報を持つ層を分離する」）。ここは gh も git も使わず、JSON を書くだけ。

使い方: `record-pr.py <history.json> <branch> <pr_url> <today> <routine>`
→ 更新件数を stdout に出す。0 なら呼び出し側は commit しない。
"""
import collections
import json
import re
import sys

USAGE = "usage: record-pr.py <history.json> <branch> <pr_url> <today> <routine>"


def main() -> int:
    if len(sys.argv) != 6:
        print(USAGE, file=sys.stderr)
        return 2
    path, branch, pr_url, today, routine = sys.argv[1:6]

    for name, value in (("branch", branch), ("today", today), ("routine", routine)):
        if not value.strip():
            print(f"{name} が空", file=sys.stderr)
            return 2
    # `gh pr create` が補助行を混ぜる版・環境がある。複数行のまま帳簿へ入れると
    # 手順 2 の PR 照会が解決せず、attempts が積み上がって 3 回で棄却される。
    if not re.fullmatch(r"https://\S+", pr_url):
        print(f"pr_url が単一行の https URL でない: {pr_url!r}", file=sys.stderr)
        return 2
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", today):
        print(f"today が YYYY-MM-DD でない: {today!r}", file=sys.stderr)
        return 2

    with open(path) as f:
        history = json.load(f, object_pairs_hook=collections.OrderedDict)

    # スキーマがずれたときに「正常に 0 件」と見分けが付かなくなるのを防ぐ。
    # history.json は毎週 LLM が書き換える追記専用ファイルで、キー名の取り違えは想定内。
    if "proposals" not in history:
        print("history.json に proposals キーが無い", file=sys.stderr)
        return 1
    if not isinstance(history["proposals"], list):
        print("proposals が配列でない", file=sys.stderr)
        return 1

    updated, stale = 0, 0
    for proposal in history["proposals"]:
        if proposal.get("status") != "planned":
            continue
        if proposal.get("date") != today:
            stale += 1
            continue
        proposal["status"] = "open"
        proposal["branch"] = branch
        proposal["pr_url"] = pr_url
        proposal["routine"] = routine
        updated += 1

    if stale:
        # 黙って飛ばさない。滞留は手順 2 が拾い直すべき状態で、ログに出ないと気付けない。
        print(f"別の日付の planned を {stale} 件そのまま残した（この PR の提案ではない）", file=sys.stderr)

    if updated:
        with open(path, "w") as f:
            json.dump(history, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print(updated)
        return 0

    # ここから下は updated == 0。**「予約が無かった」と「日付が噛み合わなかった」を
    # 区別する。** 後者を成功として返すと、PR は実在するのに帳簿が planned のまま残り、
    # 翌週の再試行が 3 回で棄却して提案を失う — この仕組みが消そうとしている失敗そのもの。
    if stale:
        print(
            f"{today} 付の planned が 1 件も無いのに、別日付の planned が {stale} 件ある。"
            "予約時の日付と食い違っている疑いがあるので書き戻しを中止した",
            file=sys.stderr,
        )
        return 3
    print(updated)
    return 0


if __name__ == "__main__":
    sys.exit(main())
