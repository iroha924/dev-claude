#!/usr/bin/env python3
"""SKILL.md の `# eval: scope` / `# eval: secrets` / `# eval: rules` の bash ブロックを
**そのまま取り出して**実行し、範囲解決とシークレット走査が黙って空振りする形に当てる。

ブロックの写しを持たないので、SKILL.md を書き換えれば次回は新しい版が試される。
使い方と判定は how-to-run.md を参照。
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent / "SKILL.md"

passed = 0
failed = 0


def block(name: str) -> str:
    """SKILL.md の bash ブロックを、先頭行のマーカーコメントで指名して取り出す。

    順番ではなく名前で引くので、SKILL.md に別の ```bash ブロックを足しても・並べ替えても
    抜き出すものが変わらない。マーカーを消せば FATAL で止まる。
    """
    want = f"# eval: {name}"
    out: list[str] = []
    inside = matched = False
    first = False
    for line in SKILL.read_text().splitlines():
        if not inside:
            if line == "```bash":
                inside, first, matched = True, True, False
                out = []
            continue
        if line == "```":
            if matched:
                return "\n".join(out) + "\n"
            inside = False
            continue
        if first:
            first = False
            if line == want:
                matched = True
                continue
        if matched:
            out.append(line)
    return ""


def run(cmd: list[str], cwd: Path | str | None = None, shell_input: str | None = None) -> str:
    """出力を stdout+stderr の混合で返す。bash 版の 2>&1 と同じ。"""
    r = subprocess.run(
        cmd, cwd=str(cwd) if cwd else None, input=shell_input,
        capture_output=True, text=True,
    )
    return r.stdout + r.stderr


def git(args: list[str], cwd: Path) -> str:
    return run(["git", *args], cwd)


def check(name: str, want: str, got: str, pattern: str, mode: str) -> None:
    global passed, failed
    hit = re.search(pattern, got, re.MULTILINE) is not None
    ok = hit if mode == "present" else not hit
    if ok:
        passed += 1
        print(f"  ✓ {name}")
    else:
        failed += 1
        print(f"  ✗ {name} — {want}")
        for line in got.splitlines():
            print(f"      | {line}")


class Evals:
    def __init__(self, work: Path, step1: str, step2: str, step3: str):
        self.work = work
        self.step1 = step1
        self.step2 = step2
        self.step3 = step3

    def make_repo(self, defbranch: str, keep_local: str) -> Path:
        """変更 2 ファイル（うち 1 つはサブディレクトリのシークレット）を持つリポジトリを作る。

        keep_local が "no" なら既定ブランチのローカル参照を消す。
        """
        d = self.work / f"{defbranch}-{keep_local}"
        shutil.rmtree(d, ignore_errors=True)
        (d / "sub").mkdir(parents=True)

        git(["init", "-q", "-b", defbranch, "."], d)
        git(["config", "user.email", "t@t"], d)
        git(["config", "user.name", "t"], d)
        (d / "a.txt").write_text("base\n")
        (d / "untouched.txt").write_text("base\n")
        git(["add", "-A"], d)
        git(["commit", "-qm", "init"], d)
        git(["remote", "add", "origin", str(d)], d)

        remotes = d / ".git/refs/remotes/origin"
        remotes.mkdir(parents=True, exist_ok=True)
        (remotes / defbranch).write_text(git(["rev-parse", "HEAD"], d))
        git(["symbolic-ref", "refs/remotes/origin/HEAD", f"refs/remotes/origin/{defbranch}"], d)

        git(["checkout", "-q", "-b", "feature"], d)
        (d / "sub/leak.py").write_text('api_key = "AKIAIOSFODNN7EXAMPLE0"\n')
        with (d / "a.txt").open("a") as f:
            f.write("change\n")
        git(["add", "-A"], d)
        git(["commit", "-qm", "work"], d)
        if keep_local == "no":
            git(["branch", "-q", "-D", defbranch], d)
        return d

    def steps(self, cwd: Path) -> str:
        return run(["bash", "-c", self.step1 + "\n" + self.step2], cwd)

    def in_shell(self, sh: str, cwd: Path, script: str) -> str:
        """Claude がこれらのブロックを走らせるのは Bash ツールで、その実体は bash とは限らない
        （実測: このマシンは zsh 5.9）。bash だけで通しても、zsh 固有の壊れ方は検出できない。
        """
        return run([sh, "-c", script], cwd)

    def split(self, repo: Path, sh: str, secrets_cwd: Path | None = None) -> str:
        """Bash ツールは cwd を引き継ぐが環境変数は引き継がない（ツール仕様に明記）。

        Step 1 とシークレット走査が別の呼び出しになる実運用を再現する: 別シェルで、cwd だけが
        残った状態。2 ブロックを 1 シェルに連結して走らせると、実行時には存在しない変数が
        常に見えてしまう。
        """
        root = git(["rev-parse", "--show-toplevel"], repo).strip()
        if not root:
            return ""
        run([sh, "-c", self.step1], repo)
        return run([sh, "-c", self.step2], secrets_cwd or Path(root))


def shells() -> list[str]:
    return [s for s in ("bash", "zsh") if shutil.which(s)]


def main() -> int:
    step1, step2, step3 = block("scope"), block("secrets"), block("rules")
    for name, body in (("scope", step1), ("secrets", step2), ("rules", step3)):
        if not body.strip():
            print(f"FATAL: SKILL.md に '# eval: {name}' で始まる bash ブロックが無い")
            return 1

    work = Path(tempfile.mkdtemp())
    try:
        e = Evals(work, step1, step2, step3)
        print(f"self-review 範囲解決 evals — {SKILL}")
        print()

        print("S1: origin/HEAD が指す既定ブランチがローカルに無い（fresh clone / ブランチ改名後）")
        out = e.steps(e.make_repo("develop", "no"))
        check("変更ファイルを範囲として出す",
              "2 files changed が出るべき。空 diff で終わると『レビュー対象なし』になる",
              out, "2 files changed", "present")
        check("シークレットを検出する", "sub/leak.py の AKIA を拾うべき",
              out, r"sub/leak\.py.*AKIA", "present")

        print()
        print("S2: リポジトリのサブディレクトリから起動した（monorepo のパッケージ配下）")
        d = e.make_repo("main", "yes")
        # 起動 cwd の外に未追跡ファイルを置く。`git ls-files --others` は cwd 配下しか見ないので、
        # Step 1 が cd していなければこれが列挙から落ちる。シークレット走査は自前で cd するように
        # なったため、Step 1 側の cd を測れるのはこの判定だけである。
        (d / "root-untracked.txt").write_text("x\n")
        out = e.steps(d / "sub")
        check("変更ファイルを範囲として出す", "cwd に関わらず同じ範囲になるべき",
              out, "2 files changed", "present")
        check("シークレットを検出する", "ルート相対パスを cwd 相対で開くと 0 件になる",
              out, r"sub/leak\.py.*AKIA", "present")
        check("起動 cwd の外の未追跡ファイルも列挙する", "cd が無いと ls-files は cwd 配下しか見ない",
              out, r"^root-untracked\.txt$", "present")

        print("S2b: 非 ASCII のファイル名（core.quotePath がクォートする）")
        d = e.make_repo("main", "yes")
        (d / "日本語.txt").write_text('token = "AKIAIOSFODNN7EXAMPLE1"\n')
        git(["add", "-A"], d)
        git(["commit", "-qm", "jp"], d)
        out = e.steps(d)
        check("非 ASCII 名のシークレットを検出する",
              "-z が無いと C 形式のクォート綴りになり grep が開けない",
              out, r"日本語\.txt.*AKIA", "present")

        print()
        print("S2c: ハイフン始まりのファイル名（grep のフラグに化ける）")
        d = e.make_repo("main", "yes")
        # 名前が `--exclude=leak.py` なので、`--` が無いと grep のフラグとして解釈され、
        # シークレットを持つ sub/leak.py がその除外パターンに一致して走査から消える。
        (d / "--exclude=leak.py").write_text("x\n")
        git(["add", "-A"], d)
        git(["commit", "-qm", "dash"], d)
        out = e.steps(d)
        check("フラグに化けたファイル名で走査が壊れない",
              "-- が無いと sub/leak.py が除外されて消える",
              out, r"sub/leak\.py.*AKIA", "present")

        print()
        print("S3: 範囲に削除済みファイルが含まれる")
        d = e.make_repo("main", "yes")
        git(["rm", "-q", "a.txt"], d)
        git(["commit", "-qm", "delete"], d)
        out = e.steps(d / "sub")
        check("シークレットを検出する", "削除済みパスで grep が転ばないこと",
              out, r"sub/leak\.py.*AKIA", "present")
        check("file:line 形式を保つ", "残りが 1 ファイルでもファイル名を落とさないこと",
              out, r"^sub/leak\.py:[0-9]+:", "present")

        print()
        print("S4: base ブランチが 1 つも解決しない")
        d = work / "nobase"
        d.mkdir(parents=True, exist_ok=True)
        git(["init", "-q", "-b", "topic", "."], d)
        git(["config", "user.email", "t@t"], d)
        git(["config", "user.name", "t"], d)
        (d / "f").write_text("x\n")
        git(["add", "-A"], d)
        git(["commit", "-qm", "init"], d)
        # Step 1 だけを走らせる。シークレット走査も範囲解決を自前で持つようになり同じ文言を出すので、
        # 連結した出力で見ていると Step 1 のガードを外しても緑のまま通る（実測: pass 31 / fail 0）。
        out = e.in_shell("bash", d, step1)
        check("解決不能だと明示して止まる", "空 diff と区別が付く形で報告すべき",
              out, "not resolvable", "present")

        print()
        print("S5: コミット済み diff は空だが、未コミットの変更はある（偽陽性チェック）")
        d = e.make_repo("main", "yes")
        # 未コミットの変更を 1 つ置くのは意図的。absent だけで組むと、出力が 0 バイトでも
        # 無条件に真になり、Step 1 を丸ごと殺しても S5 だけが通る（実測: 完全に死んだ実装で
        # pass 2 / fail 7、その 2 点が S5 だった）。
        git(["checkout", "-q", "main"], d)
        git(["branch", "-q", "-D", "feature"], d)
        (d / "wip.txt").write_text("wip\n")
        out = e.steps(d)
        check("Step 1 が実行されている", "0 バイト出力だと以下の absent が無条件に真になる",
              out, r"\?\? wip\.txt", "present")
        check("解決不能と誤報しない", "base は解決できている。'not resolvable' を出したら偽陽性",
              out, "not resolvable", "absent")
        check("コミット済み diff を空として扱う", "範囲外のコミットを拾っていないこと",
              out, "files? changed", "absent")
        check("シークレットを報告しない", "同上", out, "AKIA", "absent")

        print()
        print("S6: 未コミット・追跡済みの変更にシークレットがある（コミット前が最も危ない）")
        d = e.make_repo("main", "yes")
        # コミット済み範囲に現れないファイルを、コミットせずに書き換える。a.txt を使うと
        # コミット済み範囲の name-only にそれが含まれ、grep が作業ツリー版を開いて偶然拾うので、
        # 未コミット層を消しても red にならない（実測: それで pass 17 / fail 0 だった）。
        with (d / "untouched.txt").open("a") as f:
            f.write('aws = "AKIAIOSFODNN7EXAMPLE2"\n')
        out = e.steps(d)
        check("未コミットの変更を範囲として出す",
              "git diff --stat HEAD が出ていないと未コミット層が申告されない",
              out, "1 file changed", "present")
        check("未コミットのシークレットを検出する", "コミット済み範囲だけを grep すると 0 件になる",
              out, r"untouched\.txt.*AKIAIOSFODNN7EXAMPLE2", "present")

        print()
        print("S7: 未追跡ファイルにシークレットがある（どの diff にも現れない）")
        d = e.make_repo("main", "yes")
        (d / "brand-new.py").write_text('aws = "AKIAIOSFODNN7EXAMPLE3"\n')
        out = e.steps(d)
        # パスだけの行に一致させる。`brand-new\.py` だけだと、下の grep が出す
        # `brand-new.py:1:aws = ...` でも真になり、列挙を消しても red にならない（実測）。
        check("未追跡ファイルを列挙する", "git diff は未追跡を含まない。別に列挙しないと存在ごと消える",
              out, r"^brand-new\.py$", "present")
        check("未追跡のシークレットを検出する", "ls-files --others を足さないと 0 件になる",
              out, r"brand-new\.py.*AKIAIOSFODNN7EXAMPLE3", "present")

        print()
        print("S8: 抽出したブロックが bash 以外のシェルでも同じ結果になる")
        d = e.make_repo("develop", "no")
        for sh in shells():
            out = e.in_shell(sh, d, step1 + "\n" + step2)
            check(f"[{sh}] 範囲とシークレットが揃う", "シェル依存の構文が入ると片方だけ落ちる",
                  out, "2 files changed", "present")
            check(f"[{sh}] glob 由来のエラーが出ていない",
                  "zsh は未一致 glob でその行を実行せずに捨てる",
                  out, "no matches found|No such file or directory", "absent")

        print()
        print("S9: ルール探索が .claude/rules を持たないリポジトリで空振りしない")
        d = e.make_repo("main", "yes")
        for sh in shells():
            out = e.in_shell(sh, d, step3)
            check(f"[{sh}] 未一致 glob でその行が消えない",
                  "grep -l '^paths:' *.md 形式は zsh でその行ごと捨てられる",
                  out, "no matches found", "absent")
            check(f"[{sh}] paths: の見出しまで到達する", "手前の行が落ちると以降も出ない",
                  out, "paths: を持つルール", "present")

        # paths: を持つルールがあるリポジトリでは、それを名指しできること
        d = e.make_repo("main", "yes")
        rules = d / ".claude/rules"
        rules.mkdir(parents=True, exist_ok=True)
        (rules / "scoped.md").write_text('---\npaths:\n  - "**/*.ts"\n---\nx\n')
        (rules / "plain.md").write_text("always loaded\n")
        # 見出し以降だけを見る。前半のルールファイル一覧には plain.md も出るのが正しいので、
        # 出力全体を見ると absent 判定が常に落ちる（実測）。判定したいのは `paths:` 節の中身。
        full = e.in_shell("bash", d, step3)
        marker = "paths: を持つルール"
        tail_out = full[full.index(marker):] if marker in full else ""
        check("paths: 付きルールを名指しする", "適用対象を絞る材料が出ない",
              tail_out, r"\.claude/rules/scoped\.md", "present")
        check("paths: 無しを混ぜない", "常時ロードのルールは絞り込みの材料にならない",
              tail_out, r"\.claude/rules/plain\.md", "absent")

        print()
        print("S10: Step 1 とシークレット走査が別の Bash 呼び出しになる（環境変数は残らない）")
        d = e.make_repo("main", "yes")
        for sh in shells():
            out = e.split(d, sh)
            check(f"[{sh}] コミット済み範囲のシークレットを検出する",
                  "$merge_base を Step 1 から引き継ぐ前提だと空に展開され、"
                  "HEAD..HEAD が rc=0・出力なしを返す",
                  out, r"sub/leak\.py.*AKIA", "present")

        print()
        print("S10b: シークレット走査だけがサブディレクトリで単独に走る（Step 1 の cd も無い）")
        d = e.make_repo("main", "yes")
        for sh in shells():
            out = e.split(d, sh, d / "sub")
            check(f"[{sh}] cwd に関わらずシークレットを検出する",
                  "ルート相対のパスを cwd 相対で開くと 0 件になる。"
                  "ブロック自身が cd していないと落ちる",
                  out, r"sub/leak\.py.*AKIA", "present")

        print()
        print("S11: シークレット走査が git リポジトリの外で単独に走る")
        d = work / "nogit-plain"
        d.mkdir(parents=True, exist_ok=True)
        (d / "x.py").write_text('k = "AKIAIOSFODNN7EXAMPLE9"\n')
        for sh in shells():
            out = e.in_shell(sh, d, step2)
            # git 自身の `fatal: not a git repository (...)` に一致しないよう行全体で見る
            check(f"[{sh}] git 外だと名指しして止まる",
                  'cd "$(...)" は git 外で cd \'\' になり両シェルで成功する。base 解決失敗と誤報する',
                  out, "^not a git repository$", "present")

        print()
        print(f"pass {passed} / fail {failed}")
        return 0 if failed == 0 else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
