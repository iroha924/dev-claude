---
name: self-review
description: Reviews the current branch's own changes before they go out, in any language or stack. Runs the project's own checks, then launches fresh-context reviewers in parallel (security / conventions / correctness) and adjudicates what they find. Use it when asked to "self-review this", "review my changes", "check this before I push", or when about to open a PR. Works with no PR and no network. Reports findings; changes nothing unless already asked to fix.
---

# self-review — review your own branch before it goes out

A review of work you just did is worth little when the same context that produced it judges it: you already believe the code is right, so you read it looking for confirmation. This skill exists to buy the one thing that cannot be self-supplied — **reviewers that have never seen your reasoning**.

Three properties make it worth the tokens:

- **Fresh context.** Every reviewer is a new agent that gets the diff and nothing else. Not a fork, never the conversation's history, never "here's what I was trying to do".
- **Reproduction over argument.** A finding that ships with executed output is acted on; one that is only argued gets adjudicated by a fourth agent that tries to refute it.
- **Evidenced negatives.** "No findings" is only useful when it lists what was actually checked. An unevidenced clean bill is indistinguishable from a reviewer that did nothing.

It has zero side effects: no commits, no pushes, no state files. It does not decide whether the change may merge — it reports, and you decide.

## Step 1 — Scope the review

```bash
git rev-parse --git-dir >/dev/null 2>&1 || { echo "not a git repository"; exit 0; }
base="$(git symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>/dev/null | sed 's#^origin/##')"
base="${base:-main}"
git show-ref --verify --quiet "refs/heads/$base" || base=master
merge_base="$(git merge-base "$base" HEAD)"
git diff --stat "$merge_base"..HEAD
git status --porcelain
```

- Not a git repository, no resolvable base branch, or an empty diff → say so and stop.
- The default scope is **committed changes since the merge-base**. If there are uncommitted changes, ask with **AskUserQuestion** whether to include them, presenting the list. Do not decide this yourself: a half-finished edit reviewed as if final produces findings that waste the user's attention.
- **If they are to be included, commit them first.** Reviewers read a commit range, so uncommitted work is invisible to them.
- Report the changed files and the diff size, and state the scope explicitly before going further.

**The tree stays frozen from here until Step 3's results are collected.** Reviewers read the range, but one that also opens a file sees whatever is on disk now. If you must edit, commit and re-run against the new range.

## Step 2 — Run the project's own checks first

These are ground truth: a failing check is a confirmed finding with no LLM judgment involved, and it is far cheaper than any reviewer. **Discover the commands rather than assuming them** — read the manifest and the CI workflow, and prefer what CI actually runs:

| Look in | For |
|---|---|
| `package.json` `scripts` | `lint`, `typecheck`, `test`, `build`, and any project-specific gate |
| `Makefile`, `justfile`, `Taskfile.yml` | `make check`, `just test`, … |
| `Cargo.toml` | `cargo clippy -- -D warnings`, `cargo test` |
| `pyproject.toml` / `tox.ini` / `noxfile.py` | `ruff`, `mypy`, `pytest` |
| `go.mod` | `go vet ./...`, `go test ./...`, `golangci-lint run` |
| `Gemfile`, `mix.exs`, `pom.xml`, `build.gradle`, `composer.json` | that ecosystem's equivalents |
| `.github/workflows/`, `.gitlab-ci.yml` | **the authoritative list** — CI is what will actually block the change |

Run the narrowest set that covers the diff, then the full set if the diff is broad. Report each command and its result verbatim; **do not claim a command passed unless you ran it.** If a check cannot run here (missing tool, no network, needs a different OS), say which and why — that goes in the "not covered" list at the end.

Also grep the changed files for committed secrets, since not every project has a scanner:

```bash
git diff --name-only "$merge_base"..HEAD | tr '\n' '\0' | xargs -0 grep -nE \
  "AKIA[0-9A-Z]{16}|gh[ps]_[A-Za-z0-9]{36,}|xox[baprs]-[0-9A-Za-z-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|(api[_-]?key|secret|password|token)[\"']?[[:space:]]*[:=][[:space:]]*[\"'][A-Za-z0-9_+/-]{16,}[\"']" 2>/dev/null
```

A match may be a test fixture — present the matching lines and let the reader judge rather than declaring a leak.

## Step 3 — Launch reviewers with fresh context

Give each reviewer **the commit range and the changed-file list**, never the diff text (it does not fit for a real change) and never why the change was made. They have `Bash` and read the range themselves.

```text
Agent(review-security,    prompt: "git diff <merge_base>..HEAD ; <changed files>")
Agent(review-conventions, prompt: "git diff <merge_base>..HEAD ; <changed files>")
Agent(review-adversarial, prompt: "git diff <merge_base>..HEAD ; <changed files>")
```

The three perspectives are independent, so launch them in one message and let them run in parallel.

### Scale the pass to the diff

Three reviewers on a three-line change costs more than it can return. Judge by what the diff touches, not line count alone:

| Diff | Reviewers |
|---|---|
| Formatting, comments, a rename, a version bump, docs only | **none** — Step 2 is the whole review. Say so and stop. |
| One file, one behaviour, no new external boundary | `review-adversarial` only |
| New logic, a new API/CLI/schema surface, or several modules | all three |
| Auth, crypto, subprocess execution, path handling, deserialisation, or anything parsing untrusted input | all three, and tell `review-security` which surface to focus on |

Set `effort` per reviewer instead of letting all three inherit the session's. Precision holds at low effort, and depth pays unevenly: `review-adversarial` is where an exhaustive sweep earns its cost (`xhigh`), while `review-conventions` largely reads documents and compares them to code (`medium`).

If the project has its **own** review skill or reviewer agents, prefer those — they encode constraints these generic ones cannot know. Use this skill for what the project has not specialised.

## Step 4 — Collapse duplicates, and fold findings into each other

Reviewers run blind to each other, so expect overlap — in practice a few of a dozen findings arrive more than once. Before acting:

- **Same defect, several reporters** → one entry, noting the corroboration. Independent agreement *raises* confidence; it does not make two findings.
- **One fix resolves several findings** → say so before fixing anything. Fixes genuinely collapse (removing a redundant validation can settle a documented-order discrepancy at the same time), and missing that produces churn and an inflated diff.
- **A finding that contradicts another** → keep both and say they conflict. Do not silently pick one.

## Step 5 — Adjudicate what needs it

**Send to `review-validator` only a HIGH/CRITICAL finding that arrived without a reproduction.** A reviewer that ran the failure and pasted the output has already done this; re-deriving it is duplicated work.

```text
Agent(review-validator, prompt: "<one finding: file, line, failure scenario>")
```

- `valid` → confirmed; carry the reproduction forward
- `invalid` → drop it, and record a one-line reason under "excluded findings", so the same false positive does not return next round
- `unsure` → keep it, labelled as unverified, with what would settle it

A finding whose reporter already reproduced it is confirmed on that evidence — quote the reproduction instead of re-running it. MEDIUM/LOW are not adjudicated; report them with their reporter's confidence.

Then, for every finding you will act on, ask one more question: **is there an existing test aimed at this, and why did it pass?** A test whose fixture filters out before the assertion, or that compares two reads of unchanged data, is its own finding and usually the more durable one.

## Step 6 — Report

Lead with the outcome. Then:

1. **Scope** — committed only or including uncommitted, diff size, base branch, and how many reviewers ran and why.
2. **Step 2 results** — each command and what it returned. Name anything that could not run.
3. **Findings**, most severe first: file:line, the concrete failure scenario, whether it was reproduced, and confidence. If the host provides a findings-reporting tool, use it once rather than also printing the list as prose.
4. **Excluded findings** — what was dropped and why (one line each).
5. **What is not covered.** Be specific: "Windows-only behaviour was not verified on this machine", "no staging credentials, so the payment path is untested", "the linter this project uses is not installed here". Vague completeness claims are worse than a named gap.
6. **That this skill changed nothing** — no commit, no push.

**If the user already asked for the findings to be fixed** — "review and fix", or the review is part of work they told you to finish — report first exactly as above, then continue into the fixes without waiting for another instruction. The report-then-stop default exists so a review never becomes an unrequested rewrite; it is not a reason to ignore an instruction you already have.

When fixing: severity order, apply Step 4's folding, and **verify each fix goes red on the pre-fix code** before claiming it works. A fix whose test passes both before and after did not fix anything.

## Hard rules

- Never tell a reviewer to be conservative, to report only high-confidence findings, or to filter its own output. Suppression instructions are followed literally and cost real findings; filtering is Step 5's job.
- Never treat a HIGH finding as confirmed on reasoning alone — either its reporter reproduced it or `review-validator` did.
- Never invent a finding to look thorough. An empty findings list with an evidenced list of what was checked is a good outcome.
- Never claim a check passed without running it, and never let a subagent's assertion stand in for output you can see.
- Never commit, push, open a PR, or write state files as part of the review itself.

## Troubleshooting

- **"not a git repository"** — run it from inside the repository.
- **No base branch resolves** — create a local `main`, or set it with `git remote set-head origin -a`, then re-run.
- **Empty diff** — HEAD is at or behind the base. The changes are probably on another branch or still uncommitted.
- **A reviewer says the range does not resolve** — it was given a bad range; re-derive `merge_base` and relaunch. Do not let it fall back to reading the working tree.
- **`review-validator` keeps returning `unsure`** — the environment lacks what the claim needs (another OS, an external service, a forceable race). Report it as unverified and name what would settle it, rather than guessing.
- **A reviewer's report is enormous** — that is expected for a large diff; the value is in the findings and the evidenced negatives. Summarise for the user, do not paste it.
