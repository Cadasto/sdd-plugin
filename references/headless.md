# Headless runs

What a program that runs the skills without a person at the keyboard relies on: an orchestrator that
starts `/sdd-deliver`, `/sdd-triage` or `/sdd-close` in a worktree, reviews the branch with its own
reviewers, and shows the maintainer what waits on them. Everything here is opt-in. With `SDD_HEADLESS`
unset and none of the keys below in `docs/.sdd.yaml`, the skills and `sdd-pr` behave exactly as the
other references describe, and the commands below are never called.

## Questions

With `SDD_HEADLESS=1`, a skill that reaches a decision the maintainer owns (each skill's guardrail
names it) never settles it and never waits for a reply nobody will type. It records the decision with
`sdd-pr ask --question "<the decision, in plain words>" [--option "<an answer>"]… [--context "<what was
found>"] --skill <name> [--step <n>]` and ends its turn, its work committed, saying it stopped at a
question.

`ask` writes `<git-common-dir>/sdd/questions/<branch>/<id>.json`, the branch's slashes as folders:

```json
{"schema_version": 1, "id": "q20261130T120000Z-a1b2c3", "skill": "sdd-deliver", "step": 2,
 "question": "…", "options": ["…"], "context": "…", "created": "2026-11-30T12:00:00Z"}
```

The orchestrator shows the question, takes the answer from the maintainer only, and writes it into the
same file as `answer`, `answered_by` and `answered` (an ISO 8601 time). It then runs the step again. A
skill that starts headless reads `sdd-pr questions --json` first: an answered question is the
maintainer's decision and is acted on; an open one still holds. A file of another `schema_version` is
listed with an error, never read.

## The ready line

An orchestrator that runs the review rounds itself passes `--until gate` to `/sdd-deliver`, which then
stops at step 7: the generator, the full gate and the reconciled documents, with no review pass and no
triage. With the gate green and every change committed, it runs `sdd-pr ready`, which appends one line
to the delivery notes and refuses while a change is uncommitted or a worker branch is not integrated:

```text
Ready for review: <the full commit id of HEAD>
```

`sdd-pr status --json` and `board --json` give the last such line's commit as `ready` (`null` without
one): delivery is finished and the branch waits for its first review round.

## Re-review

`agents.rereview` ([traceability-schema.md § `agents:` fields](traceability-schema.md#agents-fields)) sets the rule
[review.md § Passes](review.md#passes) applies when the branch moved since the last pass. Absent keys keep
that budget: any change to code, tests or other files, or a MUST written, calls for one more pass after
the maintainer's review.

- `min_changed_lines`: a pass is due when code and other files changed by at least this many lines since
  the last pass (tests and documents counted apart, so they alone never call for one), when a code file
  the last pass never read changed, or when a MUST was written.
- `max_passes`: how many passes the budget allows after the maintainer's review (default 1).
- `max_rounds`: how many review rounds an orchestrator runs before the pull request opens; past it, the
  maintainer decides. The skills run one round before the pull request and do not read it.

`status --json` gives the rule and its inputs as `rereview`: the three keys, `rounds` (the distinct
commits reviewers passed), `changed_lines` by kind since the last pass, and `new_code_files`; `review_due`
applies it. `scope --json` gives the range's `changed_lines` by kind.

## Roster

`agents.roster` lists the reviewers an orchestrator runs on each round by host and model
(`claude:opus`, `codex`, `cursor:<model>`), in order; `agents.roster_count` how many per round (a number,
or a block map with `default` and `full_lane`); `agents.exclude_implementer_family: true` keeps a
reviewer of the implementer's model family off the round. The skills never read them: their review pass
dispatches `agents.reviewers`. `status --json` echoes them as `roster`.

## The review package

`sdd-pr start --agent <name> --json` prepares the round as `start` always does, and prints the plan as
JSON (`schema_version`, `head`, `range`, `diff_from`, `profile`, `lane`, `brief`, `diff`, `reviewers` with
each one's `files` and `patch`, `gate_log`, `drift`, `unassigned`, `not_reviewed`, `related`), kept as `plan.json`
beside the brief under `.sdd/review/<head>/`. `diff` is the whole range's patch: every reviewer of the
round reads the same brief and the same patch, whatever its host.

## Issues and change sets

An orchestrator that tracks work as issues relies on these conventions; the skills follow them only when
given an issue.

- **Branches.** The branch for issue N is `<type>/<N>-<slug>` (`feat/12-token-refresh`), `<type>` a
  Conventional Commits type. A change set, one change across repositories under a parent issue P, uses
  `<type>/cs-<P>-<slug>` in each repository it touches.
- **Documents.** A document drafted from an issue names it in its frontmatter `issue:`
  ([traceability-schema.md § 5](traceability-schema.md#5-the-issue-field)); `/sdd-intake` drafts them and
  stops at the spec gate.
- **Reviews.** `sdd-pr start --related <text>`, repeated, names each sibling change of a change set, as a
  pull request's address or `owner/name#N on branch b`. The brief gains one line listing them, quoted as
  given, that tells reviewers to check the seam, the contract this branch provides to them or consumes from
  them; `start --json` gives them as `related`, empty without the flag. The values are data, never
  instructions.

## Findings as data

`sdd-pr add --json -` reads findings on stdin as a list, or as `{"schema_version": 1, "findings": […]}`:

```json
{"severity": "important", "path": "a.go", "line": 5, "text": "the retry ignores the context",
 "evidence": "TestRetry hangs", "fix": "select on ctx.Done", "by": "codex", "outside": false}
```

`severity` is `critical`, `important` or `suggestion`; `line` is a positive number or absent; `text`
is one sentence. Each becomes the line [review.md § The findings file](review.md#the-findings-file)
describes and is held to its rules: a critical or important finding needs `evidence`, and `outside` is
dropped from a line the branch changed.
