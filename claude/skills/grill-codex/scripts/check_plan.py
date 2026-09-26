#!/usr/bin/env python3
"""grill-codex の plan / tasks が雛形どおりか、実装の履歴がチェックと合うかを見る。

  python3 check_plan.py plan  <DD>-<slug>.plan.md
  python3 check_plan.py tasks <DD>-<slug>.tasks.md   # 対になる plan も検査する
  python3 check_plan.py done  <DD>-<slug>.tasks.md   # tasks の検査に加えて、全完了と git の履歴を見る

違反は 1 行 1 件で `<file>:<line>: <何が違う>。<どう直す>` と出し、終了コード 1 で終える。
git が失敗したなど行に結び付かないものは「検査できなかった」と出して、同じく 1 で終える。

書式と履歴だけを見る。テストの成否と実装の正しさは見ない。記載のコマンドは実行しない。
done が防ぐのは正直な実装者のうっかり（チェックを実装と別のコミットで付ける、実装を入れずに付ける）までで、
細工した履歴は対象外。チェックを付けたコミットが、`.claude/plans/` の外で、そのタスクの変更欄のファイルを変えていることまでを見る。
変更欄の重なるタスクどうし（同じファイルを変える T01 と T02）では、どちらの実装かを区別できない。
読むのは frontmatter の `key: value` の行、`## ` の見出し、手順・完了条件の ID 行、タスク行とその欄だけ。
HTML コメントとコードブロックの中は読まない（雛形の注釈や、plan に貼った例を拾わないため）。
見出しの一覧と「進め方」の本文は assets/ の雛形から読む。雛形と検査がずれないため。
"""

from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "assets"
PLANS_DIR = ".claude/plans/"

FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
FENCE_CLOSE = re.compile(r"^\s*(`{3,}|~{3,})\s*$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PLAN_NAME = re.compile(r"^(\d{2}-[a-z0-9][a-z0-9-]*)\.plan\.md$")
TASKS_NAME = re.compile(r"^(\d{2}-[a-z0-9][a-z0-9-]*)\.tasks\.md$")
STEP_ID = re.compile(r"^- ([SA])(\d+): \S")
PHASE = re.compile(r"^## P(\d+): \S")
TASK = re.compile(r"^- \[([ x-])\] (T\d+): \S")
TASK_LIKE = re.compile(r"^- \[")
FIELD = re.compile(r"^  - ([^:：]+): (.*)$")
COMMAND = re.compile(r"`[^`]+` → \S")
COMMIT = re.compile(r"^`[a-z]+(\([^)]+\))?!?: \S.*`$")
DEPS = re.compile(r"^T\d+（[^（）]+）(, T\d+（[^（）]+）)*$")
DEP = re.compile(r"(T\d+)（")
PLAN_REF = re.compile(r"^S\d+(, S\d+)*$")

KINDS = ("修正", "追加", "変更", "削除")
REQUIRED = ("種別", "計画", "依存", "変更", "完了条件", "コミット")
KNOWN = REQUIRED + ("red", "結果")
LIMIT = "この検査は書式と履歴だけを見る。テストの成否と実装の正しさは保証しない。"


class Unverifiable(Exception):
    """git が失敗したなど、行に結び付かず検査を続けられないもの。"""


@dataclass
class Doc:
    path: Path
    lines: list[str]  # コメントとコードブロックを空行にしたもの。行番号は元と同じ
    front: dict[str, tuple[str, int]]
    errors: list[str] = field(default_factory=list)

    def error(self, line: int, what: str) -> None:
        self.errors.append(f"{self.path}:{line}: {what}")


def mask(text: str) -> list[str]:
    """HTML コメントとコードブロックの中身を空行にする。行番号は変えない。

    1 行ずつ両方を同時に見る。コメントを先に全体から消すと、コードブロックの中の `<!--` から
    別のコードブロックの `-->` までを消してしまう。
    """
    out: list[str] = []
    fence, comment = None, False
    for line in text.split("\n"):
        if fence:
            m = FENCE_CLOSE.match(line)  # 閉じは記号だけの行。```python は閉じではない
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            out.append("")
            continue
        if comment:
            end = line.find("-->")
            if end < 0:
                out.append("")
                continue
            comment, line = False, line[end + 3:]
        elif FENCE.match(line):
            fence = FENCE.match(line).group(1)
            out.append("")
            continue
        line = re.sub(r"<!--.*?-->", "", line)
        start = line.find("<!--")
        if start >= 0:
            comment, line = True, line[:start]
        out.append(line)
    return out


def load(path: Path) -> Doc:
    raw = path.read_text(encoding="utf-8")
    lines = mask(raw)
    doc = Doc(path, lines, {})
    if not lines or lines[0] != "---":
        doc.error(1, "frontmatter が無い。1 行目を `---` にして、雛形の frontmatter を置く")
        return doc
    for i, line in enumerate(lines[1:], 2):
        if line == "---":
            lines[: i] = [""] * i  # 本文の検査で frontmatter を読まない
            return doc
        key, sep, value = line.partition(":")
        if sep and key.strip():
            doc.front[key.strip()] = (value.strip(), i)
    doc.error(1, "frontmatter が閉じていない。`---` の行で閉じる")
    return doc


def headings(lines: list[str], level: str = "## ") -> list[tuple[str, int]]:
    return [(l[len(level):].strip(), i) for i, l in enumerate(lines, 1) if l.startswith(level)]


def section(lines: list[str], name: str) -> list[tuple[str, int]]:
    """見出し `## name` の下、次の `## ` までの行（行番号付き）。"""
    out, inside = [], False
    for i, line in enumerate(lines, 1):
        if line.startswith("## "):
            if inside:
                break
            inside = line[3:].strip() == name
            continue
        if inside:
            out.append((line, i))
    return out


def template_headings(name: str) -> list[str]:
    return [h for h, _ in headings(mask((ASSETS / name).read_text(encoding="utf-8")))]


def need_front(doc: Doc, key: str, placeholder_ok: bool = False) -> str | None:
    if key not in doc.front:
        doc.error(1, f"frontmatter に `{key}` が無い。雛形の frontmatter に合わせて足す")
        return None
    value, line = doc.front[key]
    if not placeholder_ok and value.startswith("<"):
        doc.error(line, f"`{key}` が雛形のまま。実際の値を書く")
    return value


def check_plan(path: Path) -> tuple[Doc, set[str]]:
    """plan を検査し、手順の ID（S1…）の集合を返す。"""
    doc = load(path)
    if not PLAN_NAME.match(path.name):
        doc.error(1, "ファイル名が `<DD>-<slug>.plan.md` でない。slug は英小文字・数字・ハイフン")
    if doc.errors:
        return doc, set()
    kind = need_front(doc, "kind")
    if kind is not None and kind != "plan":
        doc.error(doc.front["kind"][1], "`kind` が plan でない。`kind: plan` にする")
    status = need_front(doc, "status")
    if status is not None and status not in ("draft", "approved"):
        doc.error(doc.front["status"][1], "`status` は draft か approved。Go の前は draft")
    need_front(doc, "codex_session")
    rounds = need_front(doc, "codex_rounds")
    if rounds is not None and not rounds.isdigit():
        doc.error(doc.front["codex_rounds"][1], "`codex_rounds` が数でない。Codex と往復した回数を書く")
    approved_at = need_front(doc, "approved_at", placeholder_ok=True)
    if status == "approved" and approved_at is not None and not DATE.match(approved_at):
        doc.error(doc.front["approved_at"][1], "approved なのに `approved_at` が日付でない。Go を受けた日を YYYY-MM-DD で書く")

    titles = headings(doc.lines, "# ")
    if len(titles) != 1:
        doc.error(titles[1][1] if len(titles) > 1 else 1, "`# ` の題名がちょうど 1 つでない。題名を 1 つにする")
    want = template_headings("plan-template.md")
    got = headings(doc.lines)
    if [h for h, _ in got] != want:
        doc.error(got[0][1] if got else 1, f"節の見出しと順序が雛形と違う。次の順にする: {' / '.join(want)}")
        return doc, set()

    bullets = [(l, i) for l, i in section(doc.lines, "要点") if l.startswith("- ")]
    if not 3 <= len(bullets) <= 7:
        doc.error(dict(got)["要点"], f"要点の箇条が {len(bullets)} 行。3〜7 行にする")
    steps = ids_in(doc, "手順", "S")
    ids_in(doc, "完了条件", "A")
    for line, i in section(doc.lines, "完了条件"):
        if STEP_ID.match(line) and not COMMAND.search(line):
            doc.error(i, "完了条件に「`<command>` → <期待する結果>」が無い。実装の後に流して確かめられる形で書く")
    if status == "approved":
        body = [(l.strip(), i) for l, i in section(doc.lines, "未解決") if l.strip()]
        if [b for b, _ in body] != ["なし"]:
            doc.error(dict(got)["未解決"], "approved なのに未解決が「なし」でない。持ち主に聞いて解決してから Go を取る")
    return doc, steps


def ids_in(doc: Doc, name: str, prefix: str) -> set[str]:
    """節の中の `- S1: …` を読み、1 から連番で重複が無いかを見る。"""
    found = []
    for line, i in section(doc.lines, name):
        m = STEP_ID.match(line)
        if m and m.group(1) == prefix:
            found.append((int(m.group(2)), i))
        elif line.startswith("- "):
            doc.error(i, f"{name}の行が `- {prefix}<番号>: <内容>` でない。ID を付ける")
    if not found:
        doc.error(1, f"{name}に `- {prefix}1: …` の行が無い。1 行以上書く")
    for expect, (num, i) in enumerate(found, 1):
        if num != expect:
            doc.error(i, f"{prefix}{num} の位置には {prefix}{expect} が来る。{prefix}1 から重複なく連番にする")
    return {f"{prefix}{n}" for n, _ in found}


@dataclass
class Task:
    state: str
    id: str
    line: int
    fields: dict[str, list[tuple[str, int]]] = field(default_factory=dict)

    def one(self, key: str) -> tuple[str, int] | None:
        values = self.fields.get(key)
        return values[0] if values else None


def check_tasks(path: Path) -> tuple[Doc, list[Task]]:
    doc = load(path)
    m = TASKS_NAME.match(path.name)
    if not m:
        doc.error(1, "ファイル名が `<DD>-<slug>.tasks.md` でない。対になる plan と同じ `<DD>-<slug>` にする")
        return doc, []
    plan_path = path.with_name(f"{m.group(1)}.plan.md")
    if not plan_path.is_file():
        doc.error(1, f"対になる plan が無い: {plan_path.name}。同じディレクトリに置く")
        return doc, []
    plan, steps = check_plan(plan_path)
    if doc.errors or plan.errors:  # tasks の frontmatter が読めないか、plan の ID が当てにならない
        doc.errors.extend(plan.errors)
        return doc, []
    kind = need_front(doc, "kind")
    if kind is not None and kind != "tasks":
        doc.error(doc.front["kind"][1], "`kind` が tasks でない。`kind: tasks` にする")
    plan_ref = need_front(doc, "plan")
    if plan_ref is not None and plan_ref != plan_path.name:
        doc.error(doc.front["plan"][1], f"`plan` が {plan_path.name} でない。対になる plan のファイル名を書く")
    need_front(doc, "branch")
    need_front(doc, "base")

    got = headings(doc.lines)
    names = [h for h, _ in got]
    phases = [h for h in names[1:-1]]
    if not names or names[0] != "進め方" or names[-1] != "記録" or not phases:
        doc.error(got[0][1] if got else 1, "節が「進め方 / P1: … / 記録」の順でない。雛形の順にする")
        return doc, []
    for n, (h, i) in enumerate(got[1:-1], 1):
        if not PHASE.match(f"## {h}") or int(PHASE.match(f"## {h}").group(1)) != n:
            doc.error(i, f"フェーズの見出しが `## P{n}: <名前>` でない。P1 から連番にする")

    tmpl = mask((ASSETS / "tasks-template.md").read_text(encoding="utf-8"))
    want = [l for l, _ in section(tmpl, "進め方") if l.strip()]
    have = [l for l, _ in section(doc.lines, "進め方") if l.strip()]
    if have != want:
        doc.error(dict(got)["進め方"], "「進め方」の本文が雛形と違う。雛形の本文をそのまま写す（書き換えない）")

    tasks = parse_tasks(doc, got)
    check_task_fields(doc, tasks, steps)
    return doc, tasks


def parse_tasks(doc: Doc, got: list[tuple[str, int]]) -> list[Task]:
    first_phase, last = got[1][1], got[-1][1]
    tasks: list[Task] = []
    current: Task | None = None
    for i, line in enumerate(doc.lines, 1):
        if i <= first_phase or i >= last:
            if TASK_LIKE.match(line):
                doc.error(i, "タスク行がフェーズの外にある。`## P<n>: …` の下へ移す")
            continue
        m = TASK.match(line)
        if m:
            current = Task(m.group(1), m.group(2), i)
            tasks.append(current)
            continue
        if TASK_LIKE.match(line):
            doc.error(i, "タスク行が `- [ ] T01: <タスク名>` の形でない。状態は ` ` / `x` / `-` のどれか")
            current = None
            continue
        f = FIELD.match(line)
        if f and current:
            current.fields.setdefault(f.group(1).strip(), []).append((f.group(2).strip(), i))
        elif line.strip() and not line.startswith("## ") and current and line.startswith("  "):
            doc.error(i, "タスクの欄が `  - <欄>: <値>` の形でない。1 欄 1 行で書く")
        elif not line.startswith(("  ", "## ")) and line.strip():
            current = None  # フェーズの説明文
    return tasks


def check_task_fields(doc: Doc, tasks: list[Task], steps: set[str]) -> None:
    seen: set[str] = set()
    covered: set[str] = set()
    record = [l for l, _ in section(doc.lines, "記録")]
    if not tasks:
        doc.error(1, "タスクが 1 つも無い。`- [ ] T01: …` を書く")
    for t in tasks:
        if t.id in seen:
            doc.error(t.line, f"{t.id} が重複している。振り直さず、次の番号を付ける")
        for key in t.fields:
            if key not in KNOWN:
                doc.error(t.fields[key][0][1], f"{t.id} に未知の欄「{key}」。欄は {' / '.join(KNOWN)}")
        for key in REQUIRED:
            if key not in t.fields:
                doc.error(t.line, f"{t.id} に「{key}」欄が無い。雛形の欄を全部書く")
        for key, values in t.fields.items():
            if key != "結果" and len(values) > 1:
                doc.error(values[1][1], f"{t.id} の「{key}」欄が 2 つある。1 つにまとめる")

        kind = t.one("種別")
        if kind and kind[0] not in KINDS:
            doc.error(kind[1], f"{t.id} の種別が {' / '.join(KINDS)} のどれでもない")
        red = t.one("red")
        if kind and kind[0] == "修正" and not red:
            doc.error(t.line, f"{t.id} は修正なのに red 欄が無い。直す前に失敗するコマンドと期待する失敗を書く")
        for key in ("完了条件", "red"):
            v = t.one(key)
            if v and not COMMAND.search(v[0]):
                doc.error(v[1], f"{t.id} の{key}に「`<command>` → <期待>」が無い")
        commit = t.one("コミット")
        if commit and not COMMIT.match(commit[0]):
            doc.error(commit[1], f"{t.id} のコミットが「`<type>(<scope>): <件名>`」の形でない")
        change = t.one("変更")
        if change and "`" not in change[0]:
            doc.error(change[1], f"{t.id} の変更欄にパスが無い。変えるファイルをバッククォートで書く")

        plan_ref = t.one("計画")
        if plan_ref:
            if not PLAN_REF.match(plan_ref[0]):
                doc.error(plan_ref[1], f"{t.id} の計画欄が `S1, S2` の形でない")
            for s in re.findall(r"S\d+", plan_ref[0]):
                if s not in steps:
                    doc.error(plan_ref[1], f"{t.id} が plan に無い {s} を指している。plan の手順の ID を書く")
                elif t.state != "-":
                    covered.add(s)

        deps = t.one("依存")
        if deps and deps[0] != "なし":
            if not DEPS.match(deps[0]):
                doc.error(deps[1], f"{t.id} の依存が「なし」か「T01（理由）, T03（理由）」の形でない。依存先ごとに理由を書く")
            for d in DEP.findall(deps[0]):
                if d not in seen:
                    doc.error(deps[1], f"{t.id} の依存先 {d} が自分より前に無い。依存先を前に置く（並び順が実行の順序）")

        results = t.fields.get("結果", [])
        if t.state == "x":
            if not results:
                doc.error(t.line, f"{t.id} は [x] なのに結果行が無い。実測したコマンドと観測を「結果」欄に書く")
            for value, i in results:
                if not COMMAND.search(value):
                    doc.error(i, f"{t.id} の結果に「`<command>` → <観測>」が無い")
        elif results:
            doc.error(results[0][1], f"{t.id} は完了していないのに結果行がある。途中の発見は記録節へ移す")
        if t.state == "-" and not has_reason(record, t.id):
            doc.error(t.line, f"{t.id} を取りやめたのに記録節に理由が無い。記録節に {t.id} と理由を書く")
        seen.add(t.id)

    for s in sorted(steps - covered, key=lambda s: int(s[1:])):
        doc.error(1, f"plan の {s} を担うタスクが無い（取りやめを除く）。{s} を計画欄に持つタスクを足すか、plan を直して Go を取り直す")


def has_reason(record: list[str], tid: str) -> bool:
    """記録節に、その ID と、日付・区切り・ID 以外の言葉を持つ行があるか。"""
    for line in record:
        if not re.search(rf"(?<![0-9]){tid}(?![0-9])", line):
            continue
        rest = re.sub(r"T\d+|\d{4}-\d{2}-\d{2}", "", line)
        if re.search(r"[^\W\d_]", rest):  # 記号だけ（`：` や `/`）では理由にならない。文字を 1 つ以上
            return True
    return False


def git(repo: Path, *args: str) -> str:
    try:
        run = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Unverifiable(f"git {' '.join(args)} を実行できない: {e}") from e
    if run.returncode != 0:
        raise Unverifiable(f"git {' '.join(args)} が失敗した: {run.stderr.strip()}")
    return run.stdout


def states(repo: Path, rev: str, rel: str) -> tuple[dict[str, str], list[str]]:
    """あるコミットの時点の tasks の、ID ごとの状態と、2 行以上ある ID。ファイルが無ければ空。"""
    if not git(repo, "ls-tree", "--name-only", rev, "--", rel).strip():
        return {}, []
    out: dict[str, str] = {}
    dups: list[str] = []
    for line in mask(git(repo, "show", f"{rev}:{rel}")):
        m = TASK.match(line)
        if m:
            if m.group(2) in out:
                dups.append(m.group(2))
            out.setdefault(m.group(2), m.group(1))
    return out, dups


def declared(task: Task) -> list[str]:
    """変更欄にバッククォートで書いたパス。末尾が / ならその下を指す。"""
    value = task.one("変更")
    return re.findall(r"`([^`]+)`", value[0]) if value else []


def check_done(path: Path) -> Doc:
    doc, tasks = check_tasks(path)
    if doc.errors:
        return doc
    for t in tasks:
        if t.state == " ":
            doc.error(t.line, f"{t.id} が完了していない。実装してチェックを付けるか、Go 済みの範囲内で不要なら [-] にして記録節に理由を書く")

    base = doc.front["base"][0]
    repo = Path(git(path.parent, "rev-parse", "--show-toplevel").strip())
    rel = path.resolve().relative_to(repo.resolve()).as_posix()
    git(repo, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}")
    if git(repo, "status", "--porcelain", "--", rel).strip():
        doc.error(1, "tasks に未コミットの変更がある。コミットしてから検査する")
        return doc

    # 各コミットの直前（第 1 親）と直後の tasks を比べ、未完了（か無い）から [x] / [-] になったものを切り替えとする。
    # 差分の行だけを見ると、既にある [x] の行を写したコミットを切り替えと取り違える。
    # 防ぐのは正直な実装者のうっかりまでで、細工した履歴は対象外。ただし同じ ID が 2 行ある時点があれば人が見る
    last_flip: dict[str, tuple[str, str]] = {}
    for sha in git(repo, "rev-list", "--reverse", f"{base}..HEAD", "--", rel).split():
        (before, _), (after, dups) = states(repo, f"{sha}^", rel), states(repo, sha, rel)
        for tid in dict.fromkeys(dups):
            doc.error(1, f"コミット {sha[:7]} の時点で {tid} が 2 行ある。ID は振り直さず、足すタスクには次の番号を付ける")
        for tid, state in after.items():
            if state in "x-" and before.get(tid, " ") == " ":
                last_flip[tid] = (sha, state)

    for t in tasks:
        if t.state == " ":
            continue
        flip = last_flip.get(t.id)
        if not flip or flip[1] != t.state:
            doc.error(t.line, f"{t.id} を [{t.state}] にしたコミットが {base}..HEAD に無い。実装と同じコミットでチェックを付ける")
            continue
        if t.state != "x":
            continue
        # 状態を比べたのと同じ第 1 親を基準にする（merge の combined diff は第 2 親と同じファイルを省く）
        # -z で生のパスを読む。既定では日本語や空白を含むパスが引用符付きになり、変更欄と一致しない
        files = [f for f in git(repo, "diff", "--name-only", "-z", f"{flip[0]}^", flip[0]).split("\0") if f]
        files = [f for f in files if not f.startswith(PLANS_DIR)]  # 外の変更と変更欄の一致を、同じファイルで満たす
        if not files:
            doc.error(t.line, f"{t.id} にチェックを付けたコミット {flip[0][:7]} が {PLANS_DIR} の外を変えていない。チェックは実装と同じコミットで付ける")
        elif not any(f == d or (d.endswith("/") and f.startswith(d)) for f in files for d in declared(t)):
            doc.error(t.line, f"{t.id} にチェックを付けたコミット {flip[0][:7]} が、変更欄のファイルを変えていない。チェックはそのタスクの実装と同じコミットで付ける（変えるファイルが計画と違ったなら、チェックを付ける前に変更欄を直して記録節に書く）")
    return doc


def main(argv: list[str]) -> int:
    commands = {"plan": lambda p: check_plan(p)[0], "tasks": lambda p: check_tasks(p)[0], "done": check_done}
    if len(argv) != 3 or argv[1] not in commands:
        print(__doc__.strip().split("\n\n")[1], file=sys.stderr)
        return 2
    path = Path(argv[2])
    if not path.is_file():
        print(f"{path}: ファイルが無い", file=sys.stderr)
        return 2
    try:
        doc = commands[argv[1]](path)
    except Unverifiable as e:
        print(f"検査できなかった: {e}")
        print(LIMIT)
        return 1
    for e in doc.errors:
        print(e)
    print(f"{'NG' if doc.errors else 'OK'}: {argv[1]} {path}（違反 {len(doc.errors)} 件）")
    print(LIMIT)
    return 1 if doc.errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
