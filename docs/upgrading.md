# Upgrading

This page is for maintainers of a repository scaffolded by an earlier version of the plugin. It lists, per release, what changed for an existing repository and the steps to bring it up to date, by `/sdd-scaffold --upgrade` or by hand. A repository that has never been scaffolded starts from the [quick start](quick-start.md) instead.

## From 0.25.0 to 0.26.0

Run `/sdd-scaffold --upgrade` to re-vendor the gate. `sdd-check context <SPEC> §<N> [<part>]` prints one cited
section or one named part of it. `sdd-check context <REQ>` now prints a canonical section over 16,000
characters as its lead text and an outline: a script that reads the whole section from the bundle adds `--full`.

## From 0.24.0 to 0.25.0

Run `/sdd-scaffold --upgrade` to re-vendor the gate. A line of a released changelog section that cites an archived
identifier stops warning, and `sdd-check next-id <series>` gives the next free identifier, archived ones counted.
Nothing else has to change.

## From 0.23.x to 0.24.0

1. **Re-vendor the gate.** Run `/sdd-scaffold --upgrade`: it copies the new gate over `check.script` and
   adds `paths.archive`, `check.families.citations` and `check.families.archive` to the descriptor.
2. **New warnings.** The `citations` family warns on an identifier cited twice in one paragraph and on a
   chain of three or more in one parenthesis; a repository with many sees its warning count rise. Work
   them with `/sdd-scaffold --tidy`, or set `citations: off` until then. The `archive` family is skipped
   until an archive page exists.
3. **Retired documents.** A retired requirement and a superseded or deprecated ADR stay where they are
   until you run `/sdd-scaffold --tidy`, which moves them to `docs/archive.md`.
4. **A moved reference.** `references/scaffold-upgrade.md` is now `skills/sdd-scaffold/references/upgrade.md`;
   update a link that pointed at the old path.

## From 0.23.0 to 0.23.1

Nothing to do. `sdd-pr start` leaves a `none` code-index line out of the review brief, and a
code-index command may start with `<worktree>`. The vendored gate keeps passing; run
`/sdd-scaffold --upgrade` to clear the session banner's version mismatch note.

## From 0.22.x to 0.23.0

Nothing has to change. To have workers and reviewers ask your code index directly, write the
`Code index` line of `docs/ai-workflow.md` § Orchestration as the command that answers symbol
questions, with `<worktree>` for the checkout: with the go-coding plugin, `gosym -C <worktree>
def|refs|impl|callers <Name>`. `/sdd-scaffold --upgrade` offers the new § Orchestration wording
beside yours. The vendored gate keeps passing; run `/sdd-scaffold --upgrade` to clear the session
banner's version mismatch note.

## From 0.22.0 to 0.22.1

Nothing to do. `sdd-pr board` now also lists a branch that has delivery notes and no findings file
yet. The vendored gate keeps passing; run `/sdd-scaffold --upgrade` to clear the session banner's
version mismatch note.

## From 0.21.x to 0.22.0

Nothing to do. `/sdd-intake` runs only when asked, and `backlog: issues` and the `issue:` field are
opt-in. One change shows without opting in: `sdd-pr status` reads `Mergeable: no` while the branch
adds a dependency on a path outside the repository or on a branch, naming the file and line; point it
at a released version or tag before the close-out. The vendored gate keeps passing; run
`/sdd-scaffold --upgrade` to have it check `issue:` values and to clear the session banner's version
mismatch note.

## From 0.20.x to 0.21.0

Nothing to do. The headless additions ([headless.md](../references/headless.md)) are opt-in, and
`sdd-pr` runs from the plugin root and is never vendored. `sdd-check` changed only its version line,
so the vendored gate keeps passing; run `/sdd-scaffold --upgrade` when you want the session banner's
version mismatch note gone. To tune when a re-review is due, set the optional `agents.rereview` keys
shown in the `sdd.yaml` template.

## From 0.19.x to 0.20.0

Nothing to do. `sdd-pr` gains `status --json` and `board`, which run from the plugin root and are never
vendored. `sdd-check` changed only its version line, so the vendored gate keeps passing; run
`/sdd-scaffold --upgrade` when you want the session banner's version mismatch note gone.

## From 0.18.x to 0.19.0

`sdd-check` and `sdd-pr` need Python 3.11 or newer: give CI and each machine one, then re-vendor
the gate. `/sdd-deliver` opens every pull request as a draft again, and `/sdd-close` marks it ready
when it pushes the close-out. Agents amend a requirement, a specification or an ADR in place.

1. **Python 3.11 or newer.** On an older Python, the new gate and `sdd-pr` print one line naming it and
   exit 2. Once the plugin is updated, the session banner reads
   `› drift gate: no verdict (python3 at <path> is Python <version>, …)` until the host app finds a
   newer one, whichever gate is vendored. Run the `spec-check` target in CI on Python 3.11 or newer,
   and put one first on the `PATH` of each machine's host app;
   [install.md](install.md#python-311-or-newer) covers macOS.
2. **Re-vendor the gate.** Run `/sdd-scaffold --upgrade`: it copies the new gate over `check.script`,
   sets `check.version`, and names the Python floor in its report.
3. **Draft pull requests.** `/sdd-deliver` opens the pull request as a draft; ask if you want it ready
   for review at once. `/sdd-close` marks it ready when it pushes the close-out. A CI workflow that
   skips drafts then runs its gate once per pull request, on the commit about to merge, and once for
   each push after it. Pushes during review and triage rely on the local gate,
   `<build_entrypoint> <ci_target>`. On a draft with nothing else open, `sdd-pr status` reads
   `Next: /sdd-close, which marks it ready`.
4. **Process documents.** `/sdd-scaffold --upgrade` proposes the changed line in `docs/ai-workflow.md`
   § Orchestration. It does not merge `AGENTS.md`: change its "Agents open PRs, a draft only when
   asked" line by hand to the template's new wording, "Agents open every PR as a draft, and
   `/sdd-close` marks it ready when it pushes the close-out. A CI that skips drafts then runs once, on
   the commit about to merge; a person merges." Where you already changed either line, keep your
   wording or take the template's.
5. **Amend in place.** Agents now change a document by editing the sentence that holds its topic, with
   no paragraph, note or new ADR beside it, and open a new ADR only for a decision no ADR or
   specification section covers. A stale part of an accepted ADR is rewritten to the current state, with
   one `**Amended:** <date>: <what changed>` line
   ([methodology §3](../references/sdd-methodology.md#3-the-document-kinds-and-their-zones)). The
   document reviewer grades a note or new ADR that changes the sentence it sits beside as important,
   and returns one that only restates it, or an accepted ADR without its `**Amended:**` line, as a fix.
   `/sdd-scaffold --upgrade` proposes the changed lines in
   `docs/development-process.md` § Document kinds and `docs/ai-workflow.md` § The loop. By hand: add the
   template's "Amend in place" line to `AGENTS.md` § Load-bearing rules, the lifecycle sentences to
   `docs/adr/README.md` § Status, and the `**Amended:**` line to `docs/adr/_template.md`. Where your
   process documents say an accepted ADR is never rewritten, or that a later ADR amends it with a note,
   change that sentence too.

## From 0.17.x to 0.18.0

`sdd-check` changed, so re-vendor it. Reviews read the whole branch by default, and the rest are template fixes.

1. **Re-vendor the gate.** Run `/sdd-scaffold --upgrade`: it copies the new gate over `check.script` and
   sets `check.version`. The new gate accepts up to two sub-areas in an area-prefixed id
   (`REQ-NFR-SCAL-001`).
2. **Informative profile.** The scaffold linked `docs/requirements/README.md` from `AGENTS.md` and
   `traceability.yaml` from `docs/specifications/README.md`; neither exists on that profile, so the
   gate's `links` family failed. Where `check` reports them, write each name as code instead of a link,
   as the templates now do.
3. **Process documents.** `/sdd-scaffold --upgrade` proposes `docs/ai-workflow.md` § Review, which now
   says the close-out carries an unfixed `outside` defect and a slip in the branch's own document is a
   fix, and the PR template with its gate command filled. By hand: retitle `docs/development-process.md`
   "Development process" (it is not the constitution), and fill `<build_entrypoint>`, `<ci_target>` and
   `<spec_check_target>` where `docs/ci.md`, `docs/development-process.md` § The gate or
   `docs/ai-workflow.md` § Tooling still shows them.
4. **`/sdd-deliver --close-out`** no longer points to `/sdd-close`; run `/sdd-close` itself.
5. **Reviews read the whole branch.** `/sdd-review`, triage's re-review included, reads the whole
   branch on every pass; ask for `--since-last` to read only the commits since the last pass.
6. **A cheaper model for mechanical tasks (optional).** `agents.mechanical_worker_model` names the model
   `/sdd-deliver` passes for a task with nothing to decide. `--upgrade` does not add keys inside an
   existing `agents:` block, and without the key such a task uses `agents.worker_model`; add it by hand
   to use a cheaper model.

## From 0.16.x to 0.17.0

Retiring a requirement. A retired requirement keeps its section in place and the gate stops warning on
it. `sdd-check` changed, so re-vendor it.

1. **Re-vendor the gate.** Run `/sdd-scaffold --upgrade`: it copies the 0.17.0 gate over `check.script`
   and sets `check.version`. Until then the session banner says the vendored gate is older than the
   plugin, and the old gate keeps warning on retired sections.
2. **Retired sections stop warning.** A section whose heading and `**Implements:**` lines name only
   requirements with `implementation: retired` no longer draws the `rfc2119` warning "carries no
   RFC-2119 keyword", whichever `check.rfc2119.sections` convention you use. A
   `<!-- sdd-check: allow rfc2119 -->` waiver added only for retired headings can go, which brings back
   the keyword checks for the rest of that file. Retired entries already moved to a `reference` page may
   stay there.
3. **Where a retired requirement lives.** Methodology §6 makes the section in place the default: keep the
   heading and its `**Implements:**` line, and replace the prose with one line, without a keyword, saying
   what replaced the requirement or why it was withdrawn. `/sdd-specify` does this when asked to retire a
   requirement. `--upgrade` does not rewrite `docs/specifications/_template.md`; copy the new last
   sentence of the template's banner by hand if you keep the stub in step.

## From 0.15.x to 0.16.0

Code may lead. The maintainer's instruction outranks a specification sentence, the lane the maintainer
names is final, keywords go only to what a caller relies on, defects are fixed where they are found, and
review runs where it pays. `sdd-check` changed only its version number, so re-vendoring it with
`/sdd-scaffold --upgrade` is optional.

1. **Your word beats the sentence.** When you say a behaviour is wrong, the agent names the sentence
   once, does the work and corrects the sentence in the same branch; it no longer returns a task or
   raises the lane for it. A correction that adds no obligation rides the maintenance lane. Nothing to
   configure; expect fewer questions and no argument from a sentence written the day before.
   `/sdd-scaffold --upgrade` proposes the new opening paragraph of `docs/development-process.md` and
   `docs/ai-workflow.md`; rewrite `AGENTS.md` § Source of truth yourself from the template, or the
   agents that read it first will still hear that the spec wins.
2. **Fewer MUSTs.** Methodology §4 now says when a sentence takes a keyword: what a caller observes and a
   test can pin. A guard proof is owed only for a MUST a change adds; a reworded one owes none. Existing
   specifications keep their keywords; demote internal-mechanics MUSTs to prose file by file, in their
   own pull requests, starting with the sections amended most often.
3. **`task_review` defaults to `off`.** New scaffolds get it; an existing descriptor keeps its value, so
   set `task_review: off` yourself unless the per-task gate earns its cost in your repository.
4. **The document reviewer runs less, and fixes instead of filing.** On the formal profile it reads a
   range only when a normative line, a requirement or an ADR changed, on a cheaper model where the host offers one, and slips in the
   branch's own documents come back as a fix list `/sdd-triage` applies. Expect fewer document threads
   on your pull requests.
5. **Shorter suggestions, shorter backlog.** Wrong behaviour is never a suggestion; a reviewer files at
   most five; a defect in a file the branch changed is fixed there. The close-out carries defects by
   default and a lead only by name; the consolidation keeps `docs/backlog.md` at about 40 lines. A long
   backlog shrinks at the next `/sdd-triage --backlog`; the dropped lines are listed in its commit message.
6. **The PR body.** About 450 words: Summary with the `Lane:` line, Changes, Verification, Notes for
   review, no checklist. `--upgrade` proposes the changed `docs/development-process.md` § The PR body
   and `docs/ai-workflow.md`; update the `Write short` line of `AGENTS.md` yourself, and copy the new
   block to `.github/PULL_REQUEST_TEMPLATE.md` if the scaffold wrote one.
7. **One change per session.** `/sdd-close` ends by asking for a fresh session; the findings file and the
   delivery notes hold the state, so nothing is lost.

## From 0.14.x to 0.15.0

A review pass reads less and blocks on less, and the review panel is gone. `sdd-check` changed only its
version number, so re-vendoring it with `/sdd-scaffold --upgrade` is optional.

1. **Review panel.** `/sdd-review --panel`, and the panel lines at the end of `/sdd-deliver`, are removed.
   Run `/sdd-review --pr N` in whichever host you choose; a second pass lands in the same findings file.
   Delete `review_panel:` from `docs/.sdd.yaml`; nothing reads it now. A reviewer that does not load the
   plugin gets the review request in `docs/ai-workflow.md` § Review, filled with the range
   `sdd-pr scope` prints.
2. **Go reviewer on Go only.** A list such as `reviewers: [go-coding:go-reviewer]` sends that reviewer
   every changed file that is not a document, fixtures and data included. Change it to a block map:
   ```yaml
   reviewers:
     "**/*.go": go-coding:go-reviewer
     "**/go.mod": go-coding:go-reviewer
   ```
   The go-reviewer in go-coding 0.7.0 also reads only Go hunks itself.
3. **`agents.skip`.** An optional list of path patterns no reviewer reads, such as a vendored test corpus
   or fixture data (`skip: ["testdata/**"]`). `--upgrade` does not add it; without it, nothing is skipped.
4. **Fewer guard runs and passes.** The conformance reviewer guards the MUSTs the range wrote or reworded,
   which the brief lists, and at most three older ones. After your review, a fix that only rewords text
   gets no re-review, and triage proves each MUST it writes with one `sdd-pr guard` run.
5. **Shorter text.** A finding is about 30 words and a PR body about 300 besides its checklist.
   `--upgrade` proposes the changed `docs/development-process.md` § The PR body, `docs/ai-workflow.md`
   § Review and `AGENTS.md`; copy the new PR-body block to `.github/PULL_REQUEST_TEMPLATE.md` if the
   scaffold wrote one.

## From 0.13.x to 0.14.0

The close-out is its own skill, `/sdd-close`, which also cleans up after the merge. `sdd-check` changed
only its version number, so re-vendoring it with `/sdd-scaffold --upgrade` is optional.

1. **Close-out.** `/sdd-close <N>` replaces `/sdd-deliver <N> --close-out`; for this release the old flag
   only points to the new skill. It does what the close-out did, and never merges or closes a pull
   request.
2. **Leftovers.** The close-out asks once whether to carry the suggestions and `outside` defects still open
   to `docs/backlog.md` in the pull request itself. A carried line shows as carried in its pass comment, so
   a later harvest leaves it out. `/sdd-triage --backlog` becomes an occasional run that picks up what was
   not carried and consolidates the backlog. Expect a conflict in `## Unsorted` when two open pull
   requests both carry lines: keep both sides.
3. **Clean-up.** After you merge, `/sdd-close <N>` again runs the new `sdd-pr clean`. It removes the
   branch's worktree, the local branch and its findings file and delivery notes, and refuses while a line
   would be lost or the branch holds a commit the pull request does not. A permission rule that allows
   `sdd-pr.py *` (see [install.md](install.md)) lets it run without a prompt; it deletes local branches and
   worktrees, never the pull request or the remote branch.
4. **Process documents.** `--upgrade` proposes the changed `docs/ai-workflow.md` (step 6 and the table),
   `docs/development-process.md` (the close-out's command), `AGENTS.md` (the workflow line) and `docs/ci.md`.
   Each names `/sdd-close` instead of `/sdd-deliver --close-out`.

## From 0.12.x to 0.13.0

A review pass starts with one call, `sdd-pr start`, and is one comment on the pull request. Passes by
different hosts run side by side, and the panel is a line per host instead of a block to paste.
`sdd-check` changed only its version number, so re-vendoring it with `/sdd-scaffold --upgrade` is
optional.

1. **Panel.** `/sdd-review --panel`, and the end of `/sdd-deliver`, print `<name>: /sdd-review --pr N` for
   each `review_panel` host, which loads the plugin. A reviewer that never loads it (a web reviewer, say)
   goes in the new `review_panel.external` list, which you add by hand; only it gets the request block.
   Without the list, every panel name is taken to load the plugin.
2. **Passes side by side.** `pass: running` no longer stops a pass: each names the others running beside
   it. A review worktree whose local branch has another name (`pr-28-review`) now works on the pull
   request's findings file when given `--pr`. Files that 0.12 wrote under such names
   (`<git-common-dir>/sdd/findings/pr-*-review*.md`) duplicate the pull request's: check that their
   open lines are settled there, then delete them.
3. **One comment per pass.** A pass posts one comment: who reviewed, the counts and its lines that do not
   block. A review is posted only for the inline threads. Comments posted by 0.12 still read, for
   `harvest` too, and are rewritten in the new layout when a line in them changes.
4. **The review never runs the gate.** `/sdd-deliver` and `/sdd-triage` write `.sdd/gate-<head>.log`, and
   the reviewers read it. A standalone review on a commit without one tells reviewers to run only the
   tests they need.
5. **Close-out.** It ticks each delivered acceptance criterion and writes the change's changelog line.
   Reviewers no longer file either before it.
6. **Process documents.** `--upgrade` proposes the changed `docs/ai-workflow.md` § Review (the panel
   paragraph) and the per-task review line in `docs/development-process.md` § The PR body.

## From 0.12.0 to 0.12.1

The ADR index now reads a whole `Resolves:` or `Amends:` bullet, its wrapped continuation lines
included, and a value that starts on the line after its label. Before, such a cell kept the first line
only and could end on a dangling comma or semicolon. Only the vendored gate changed.

1. **Re-vendor the gate.** Run `/sdd-scaffold --upgrade` so `check.script` carries 0.12.1 and
   `check.version` agrees with it.
2. **Regenerate the index.** Run `python3 <check.script> generate`. Cells cut short at a wrapped
   Traceability bullet now carry the whole list; commit that diff.

## From 0.11.x to 0.12.0

Findings are graded by harm wherever they are, so a defect in code the branch did not change keeps its
severity as `outside` and a document's form is a suggestion. `/sdd-deliver` opens a pull request ready
for review, and the backlog is consolidated into themes. `sdd-check` changed only its version number, so
re-vendoring it with `/sdd-scaffold --upgrade` is optional: until then the session-start line says the
vendored gate is older than the plugin.

1. **Permission rule.** The conformance reviewer proves each MUST with `sdd-pr guard`, which makes its
   own scratch worktree. Replace the `Bash(git worktree add *)` and `Bash(git worktree remove *)` rules
   with `Bash(python3 <plugin root>/tools/sdd-pr.py *)` ([install.md](install.md#fewer-permission-prompts)).
   The session-start line `› sdd plugin <version> at <path>` names the root, which changes with each
   marketplace version. `guard` runs the test in a worktree that holds only what HEAD tracks, so a test
   that needs installed dependencies or generated files fails there; the reviewer names each guard
   refused that way.
2. **Ready pull requests.** `/sdd-deliver` opens a pull request ready for review; ask for a draft if you
   want one. With nothing open, `sdd-pr status` then reads `Next: merge`; on a draft it points at
   `/sdd-deliver --close-out`, which marks it ready. The close-out may also run after the merge: it then
   commits on the default branch, or a branch from it, and updates the pull request body. A later
   release opens drafts again; its section is above.
3. **`outside` findings.** A critical or important defect in code the branch did not change used to be a
   suggestion at most. It now keeps its severity, is marked `outside`, blocks nothing, goes in the
   non-blocking comment above the suggestions, and is carried to the backlog with its severity.
   `/sdd-triage` fixes one only when you say so.
4. **The pass over the fixes waits for your review.** `sdd-pr pull` records your threads (those with no
   `By:` line; the review request asks other reviewers for one) as a `maintainer` line, and `status` suggests `/sdd-review --since-last` only after it. A
   branch whose threads were pulled before the upgrade has no such line: record it once with
   `sdd-pr record --agent maintainer --reviewers <your name> --reported 1/1`.
5. **One pass at a time.** `/sdd-review` stops on `pass: running` while another agent's pass on the
   branch is under an hour old. A pass that died ends with
   `sdd-pr record --agent <its name> --reported 0/1`, which refuses a line but clears the note.
6. **Grading.** A document's form is a suggestion: a missing RFC-2119 keyword, the shape of an
   acceptance criterion or an ADR, a plan citation. A claim that code behaves wrongly is settled by a run
   or a named input before it is graded. Expect fewer blocking document findings.
7. **Backlog.** New lines go under `## Unsorted`, and `/sdd-triage --backlog` sorts them into themes.
   0.11 filed lines under one heading per directory, which is not a theme: move those lines under
   `## Unsorted` so the first consolidation regroups them. The close-out no longer deletes the backlog
   lines a branch settled; the next `--backlog` run does, with `forge: none` too.
8. **Process documents.** `--upgrade` proposes the changed `docs/ai-workflow.md` § Review (the `outside`
   rule, code first, the review request) and § Orchestration. It does not merge `AGENTS.md`: 0.12
   changed its "Agents open draft PRs and mark them ready" line to "Agents open PRs, a draft only when
   asked", and a later release changed it again, so change it by hand once, to the wording in that
   release's section above. Re-paste the review request to reviewers outside the repository.

## From 0.11.0 to 0.11.1

The ADR index now reads a Traceability label written in Markdown emphasis (`- **Amends:** REQ-X`), so
its *Resolves / amends* column no longer shows `—` for those ADRs. Only the vendored gate changed, and
a repository whose ADRs use the plain `- Amends:` form sees no difference.

1. **Re-vendor the gate.** Run `/sdd-scaffold --upgrade` so `check.script` carries 0.11.1 and
   `check.version` agrees with it.
2. **Regenerate the index.** Run `python3 <check.script> generate`. Cells that were `—` for an ADR with an
   emphasised `Resolves` or `Amends` line now fill in; commit that diff.

## From 0.10.0 to 0.11.0

Suggestions now stay on the pull request, in a comment of their own per review pass, and a harvest after
merge carries them to `docs/backlog.md`. The close-out no longer asks to carry or drop them.

1. **Suggestion comments.** `sdd-pr post` puts each pass's new suggestions in one comment, never inline,
   and `post` and `resolve` edit it when a line is fixed, carried or dropped. A branch reviewed before the
   upgrade gets its comment at its next `post` or `resolve`.
2. **The first harvest.** After merges, run `/sdd-triage --backlog` on the default branch. The first run
   asks where to start (`sdd-pr harvest --since <date | #PR>`) and writes `harvested_through:` into the
   front matter of `docs/backlog.md`. Pull requests closed out before the upgrade already carried their
   suggestions, so start at the first one merged after it.
3. **Close-out.** With a pull request, `/sdd-deliver --close-out` brings the suggestion comments up to
   date and, on a pull request already merged, ends with `/sdd-triage --backlog`. With `forge: none` it
   still asks once to carry or drop them.
4. **Process documents.** `--upgrade` merges the changed `ai-workflow.md` § Review.

## From 0.9.0 to 0.10.0

The pull request's body describes the branch only, suggestions left at merge go to a committed
`docs/backlog.md` instead of being routed one at a time, and parallel workers share one branch.
`sdd-check` changed only its version number, so re-vendoring it with `/sdd-scaffold --upgrade` is
optional: until then the session-start line says the vendored gate is older than the plugin.

1. **Pull request bodies.** `sdd-pr` no longer writes the body, `status --write-body` is gone, and
   `status` no longer counts the block against `Mergeable`. A pull request open across the upgrade keeps
   its old block between `<!-- sdd:review-state -->` and `<!-- /sdd:review-state -->`: delete it, or let
   the close-out's rewrite of the body drop it.
2. **Leftovers.** `/sdd-deliver --close-out` asks once: carry the suggestions left to `docs/backlog.md`
   (`sdd-pr flip --suggestions --carry`) or drop them. The next delivery whose files an item touches
   picks it up. A hand-kept list, such as a git-ignored `.sdd/open-backlog.md`, moves into
   `docs/backlog.md` once: `/sdd-scaffold --upgrade` offers it.
3. **Workers.** `/sdd-deliver` runs tasks in sequence, and a wave in parallel only when its tasks are
   large and touch disjoint files. Parallel workers share the branch and the orchestrator's worktree,
   each committing only its own files, so there are no worker branches to merge or remove. The template
   default of `agents.worktree_per_worker` is now `false`; a descriptor an earlier scaffold wrote says
   `true`, which keeps worker branches. `--upgrade` proposes `false`. Keep `true` where commit hooks stash
   the working tree (pre-commit, lint-staged).
4. **Process documents.** `--upgrade` merges the changed `ai-workflow.md` § Review and § Orchestration,
   and `development-process.md` § The PR body.

## From 0.8.1 to 0.9.0

The findings file moves out of the checkout into the clone's git directory, `sdd-pr` makes every change
to it, and suggestions are routed before merge instead of dying with the file. A review reads the whole
branch, so a second agent gives a second opinion, and each pass leaves a short summary on the pull
request. A committed plan carries `kind: plan` and nothing reads or cites it. Work through the steps in
order: the gate changed, so re-vendoring is no longer optional.

1. **Update the plugin on every host first.** Claude Code and Cursor each load their own copy. A 0.8.x
   copy still writes `.sdd/findings/`, and the 0.9.0 tool then finds two files and leaves the second in
   place (step 4). From 0.9.0 the session-start line names the plugin version on both hosts and says
   when the vendored gate is older than the plugin, or the plugin older than the repository; `sdd-pr`
   refuses to write while the plugin is the older one.
2. **Re-vendor.** Run `/sdd-scaffold --upgrade`. It copies the 0.9.0 gate over `check.script` and sets
   `check.version`. Do it before step 8: the 0.8.x gate does not know `kind: plan` and reports
   `kind 'plan' is not declared in doc_kinds` (a warning by default, an error where `doc-kinds` was
   raised).
3. **What can turn red.** The 0.9.0 gate adds two errors. A requirement, specification, ADR or
   constitution that links to a `kind: plan` document fails `links`: point the link at the pull request
   or commit, or drop it. A `kind: plan` document where requirements, specifications or ADRs live fails
   `doc-kinds`: move it out.
4. **Nothing to move by hand.** The first `sdd-pr` command on a branch moves its
   `.sdd/findings/<branch>.md` into `<git-common-dir>/sdd/findings/`, where every worktree of the clone
   finds it, and says so; it looks in every worktree of the clone. When two checkouts hold a file for the
   same branch, the second is named and left in place: fold its open lines and suggestions in with
   `sdd-pr add -` (resolved lines need not come along), then delete it. The `.sdd/` ignore line may
   stay; `/.sdd/` is the anchored form a new scaffold writes.
5. **Stop editing the file.** `sdd-pr add`, `flip`, `record` and `rename` replace every hand edit; the
   skills already call them. A branch renamed under its findings uses `sdd-pr rename --from <old>`.
6. **Suggestions left on open branches.** Route each before merge, with `sdd-pr flip <path:line>
   --deferred "<where>"` or `--dropped`; `/sdd-deliver --close-out` asks for it.
7. **Before a pull request opens**, `sdd-pr status` now says `Mergeable: no — no pull request`.
8. **Committed plans.** A plan may be committed or not; mark a committed one `kind: plan` and the gate
   and the reviewers leave it alone. `/sdd-scaffold --upgrade` offers the line for plans under `docs/`.
9. **Review range.** `/sdd-review` and `sdd-pr scope` read the whole branch by default, so a second
   agent or model reviews all of it; `--since-last` reads only the commits since the last pass and
   replaces `--all`.
10. **Pull request summaries.** Each pass now posts one review with a short summary, even when it
    found nothing. An open pull request gets one on the next `post` after a pass at its head.
11. **Process documents.** `--upgrade` merges template changes section by section into tuned
    `ai-workflow.md`, `development-process.md` and pull-request templates, and writes `/.sdd/` rather
    than a bare `.sdd/`.

## From 0.8.0 to 0.8.1

Pull requests now carry a review-state block in their body, and a pass on which no reviewer reported no
longer counts. `sdd-check` changed only its version number, so re-vendoring it with
`/sdd-scaffold --upgrade` is optional.

1. **Open pull requests.** Run `python3 <plugin root>/tools/sdd-pr.py status --write-body --pr <N>` on
   each one from the checkout that holds its findings file; until then `status` reports the review state
   as missing. On Azure DevOps a description over 4000 characters cannot take the block: shorten it.
2. **Empty passes.** A range closed only by a `(0 of <m>)` line is open again: run `/sdd-review`, or
   record your own review as `Reviewed <sha> · <date> · maintainer: <name> (1 of 1)`.
3. **Deferrals.** A finding the maintainer deferred can be flipped to `- [~] … · deferred: <where>`, so
   the review state lists it.

## From 0.7.x to 0.8.0

0.8.0 replaces the review ledger with a git-ignored findings file per branch, which `sdd-pr` mirrors
to the pull request's inline threads. It folds `/sdd-archive` into `/sdd-deliver --close-out`, takes
plans out of the plugin, and adds a second profile, informative. `/sdd-scaffold --upgrade` proposes
steps 2 to 4 and applies each only when you say yes, because each one edits something the repository
already has.

1. **Re-vendor.** Run `/sdd-scaffold --upgrade`. It copies the 0.8.0 gate over `check.script` and sets
   `check.version`.
2. **Descriptor.** Rename `profile: full` to `profile: formal` (`full` is still read for one release;
   `lightweight` is read as `formal` and reported as a note). Delete the `paths.plans` line (a note
   names it until you do). `forge: auto` is the default and may be left out; set `github`,
   `azure-devops` or `none` to override the remote URL.
3. **Ignore and delete.** Add `.sdd/` to `.gitignore`. Delete `docs/.sdd/reviewers/`: a decline that
   should hold for future changes becomes a specification sentence or an ADR instead. The gate now
   reads nothing git ignores, committed plans under an ignored directory included, and a tracked
   document that links to a git-ignored file fails the `links` family. Point such a link at the pull
   request or commit instead.
4. **Process documents.** `/sdd-scaffold --upgrade` merges the template changes into
   `docs/ai-workflow.md`, `docs/development-process.md` and the pull-request template section by
   section, and keeps this repository's own text.
5. **Open pull requests.** An existing review ledger comment stays as history. Add its open rows once
   with `sdd-pr add`, in the grammar of the plugin's `references/review.md`, and never edit the comment
   again. A `Deferred` row you want to keep becomes `implementation: deferred`
   on its requirement or a *Known gaps* line in the specification. A pull request that merged before
   its last fixes were pushed can leave a ledger whose `Deferred` rows nothing carried forward: move
   each one you want to keep the same way, and drop the rest.
6. **Commands.** `/sdd-archive` is `/sdd-deliver <PR> --close-out`. `/sdd-review` takes `--pr N` instead
   of a positional PR number and has no `--post`; `/sdd-triage` has no `--from`. "What is open, is it
   mergeable, what next" is `python3 <plugin root>/tools/sdd-pr.py status`.
7. **The informative profile** is optional and chosen per repository; `--upgrade` never changes a
   profile on its own. A repository that switches writes `profile: informative` and adds
   `docs/architecture.md` from the plugin's `references/templates/constitution.md`. It may keep or drop
   its map. The gate then runs only `descriptor`, `doc-kinds`, `links`, `changelog` and `generated`.

## From 0.6.x to 0.7.0

0.7.0 fits the gate to repositories that keep a registry of requirement ids, and takes plans out of
the gate's scope: a build status for a withdrawn requirement, a `generate` that no longer lets one bad
map row stop every index, a section convention for specifications titled by requirement id, and a plan
that is a working file nothing reads. Work through the steps in order.

1. **Re-vendor.** Run `/sdd-scaffold --upgrade`. It copies the 0.7.0 gate over `check.script` and
   sets `check.version`; until both happen the `descriptor` family fails the version pin.
2. **Retired requirements.** A record whose requirement was withdrawn, and whose `implementation`
   holds a word outside the vocabulary (for example `deprecated`), takes `implementation: retired`
   and keeps `status: deprecated`. `retired` with any other stability is a `map-schema` error. A
   retired record owes no evidence. A `map-schema` error no longer stops `generate` from writing the
   specifications and ADR indexes; the requirements index and the detail-file status lines stay as
   they are until the map is clean; each index block held back, and the detail-file directory, is named by a `skipped` line, and the run exits 1 even when there is nothing to name.
3. **Section convention.** A repository that titles its specification sections by requirement id,
   such as `## REQ-060 — Title` or `## Topic (REQ-060)`, sets `check.rfc2119.sections:
   requirement-id` (or `either`, when some headings carry `§` instead). Expect new warnings from
   sections that carry no keyword; the `rfc2119` family stays at `warn` by default. Leaving the key
   out keeps 0.6.0's behaviour. The key's meaning is in
   [traceability-schema.md § The check block](../references/traceability-schema.md#the-check-block).
4. **Plans.** The gate reads nothing under `paths.plans`, and `/sdd-finalize` is gone. Delete `plans:`
   from `check.families` (a note names the line until you do) and `plan` from `doc_kinds` (leaving it is
   harmless). `/sdd-scaffold --upgrade` adds `<paths.plans>/` to `.gitignore`; committed plans stay
   tracked until you run `git rm -r --cached <paths.plans>`, and nothing reads them either way, a
   `docs/plans/archive/` directory included. From now on `/sdd-deliver` writes the plan without
   committing it and the pull request body carries the task list; work that is postponed is recorded as
   `implementation: deferred` on its requirement.

## From 0.5.x to 0.6.0

0.6.0 ships the gate the rules already implied: one vendored, versioned, self-testing script,
`sdd-check`, that checks the traceability chain in both directions and lints the prose rules a
machine can apply. Moving a repository already on 0.5.x means adopting the gate, not absorbing
another methodology change. Work through the steps in order: later steps depend on an earlier one
having actually run, not just been read.

1. **Adopt the `check:` block.** `--upgrade` fills in `script`, `version`, `links.exclude`,
   `changelog.path`/`max_words`, `code_roots`, `test_globs`, `probes_catalogue`, and
   `families` with defaults. Review `check.families` if a family should start at `warn` while the
   tree catches up, before you move it to `error`; every family the descriptor doesn't mention
   uses the gate's own default. The block's full shape and every key's meaning are in
   [traceability-schema.md § The check block](../references/traceability-schema.md#the-check-block).
   By hand, copy the `check:` and `hooks:` blocks from the plugin's own
   `references/templates/sdd.yaml` (in the plugin's install directory) into `docs/.sdd.yaml` under
   `sdd:`. Those are the defaults `--upgrade` would write.
2. **Vendor and pin the gate.** Run `/sdd-scaffold --upgrade`, or plain `/sdd-scaffold`, which takes
   the same path on its own when the descriptor has no `check:` block. By hand: copy `tools/sdd-check.py`
   from the plugin's install directory into the repository at the `check.script` path step 1 just added
   (`scripts/sdd-check.py` by default), and set `check.version`, which the new `check:` block now holds,
   to match the copy's own `__version__`. Until both are true, `spec-check` cannot pass: a missing script
   means the build target has nothing to run, and a version mismatch fails the `descriptor` family
   outright. If the repository has no `CHANGELOG.md`, create one with a `# Changelog` heading and a
   blank `## [Unreleased]` section; `check.changelog.path` names a hard error when the file is absent.
   Then wire the build: the 0.5.x scaffold wrote a `spec-check` stub that exits non-zero on purpose.
   Replace its body with `python3 scripts/sdd-check.py selftest && python3 scripts/sdd-check.py check`
   (substitute your `check.script`), in the syntax of your `build_entrypoint`, and keep `ci` depending
   on it. Until then `<build_entrypoint> spec-check` keeps failing whatever the gate says.
3. **Declare a `kind:` on every document.** `--upgrade` writes it into the nine scaffold-owned files it
   emits (the process docs, the three index READMEs, the three `_template.md` stubs); a hand-written
   document it doesn't touch needs one frontmatter line added by hand. If you add them yourself, give the
   process docs (`development-process.md`, `ai-workflow.md`, `ci.md`) and the three index READMEs
   `kind: guide`, and each `_template.md` stub the kind of its folder (`requirement`, `specification`,
   `adr`); a different informative kind such as `reference` would make the RFC-2119 lint
   error on their keywords. Give any other document its own kind:
   `kind: requirement` (or `specification`, `adr`, `guide`, `analysis`, `operations`,
   `reference`, `upstream`). `--upgrade` never writes `kind:` into a document it doesn't touch. The
   location fallback (a document under `paths.specifications` is read as a specification, and so on for
   the other kinds) keeps such a document in the generated indexes meanwhile, and `doc-kinds` keeps
   warning about the missing declaration until an author adds one.
4. **Convert each existing specification's inert anchor comment into a real anchor.** The
   specification template now opens every `§` section with a real `<a id="…"></a>` tag; before
   0.6.0 the same spot held only an HTML comment that named the id in prose without ever anchoring
   it. `--upgrade` does not rewrite a specification body it doesn't touch, so this is not automatic:
   every specification a 0.5.x repository already has keeps the old comment-only form after
   upgrading, until you convert it by hand. Left unconverted, the id a `canonical:` field or a
   cross-reference cites resolves to nothing, and the gate fails rather than leaving a silent gap:
   `map-to-tree` reports `canonical anchor '#<id>' resolves to no heading slug and no explicit
   anchor in <file>`, and `links` reports the same failure from the other direction, `the fragment
   '#<id>' matches no heading slug and no explicit anchor in <file>`, for anything that links to the
   same spot. Recognise the old form and convert it, one `§` at a time. For example:

   ```text
   Before (0.5.x):
   ## §1 — <section title>

   <!-- Stable section anchor: id="section-title-req-area-nnn". Never renumber a published §. -->

   After (0.6.0):
   ## §1 — <section title>

   <a id="section-title-req-area-nnn"></a>
   <!-- Stable section anchor. Replace the id with this section's own slug and REQ id — never
        renumber a published §; the id, once cited by a canonical: field, is permanent. -->
   ```

   Keep the id text itself exactly as it already is: only the comment above the prose becomes a
   real `<a id="…"></a>` tag, with the same explanatory comment kept beneath it. Do this for every
   `§` in every specification the repository already has. A specification `--upgrade` emits fresh,
   or one `/sdd-specify` writes from today's template, already uses the fixed form and needs nothing
   here.
5. **Delete the retired `plans:` key** from any traceability record that still carries it (removed
   from the record shape at 0.5.0, but nothing checked for it until now). The `map-schema` family
   now reports a lingering one as an "unknown key" warning instead of staying silent.
6. **Leave `ground_truth` and `upstream` alone if they're already scalars.** The descriptor family
   accepts the legacy single-string shape for both, alongside the newer ordered-list `ground_truth`
   and named-relations `upstream` map; neither is a forced rewrite.
7. **Wrap the three hand-written index tables in the generated-block markers:**
   `<!-- sdd:generated requirements-index -->` … `<!-- /sdd:generated -->` around the requirements
   table, `<!-- sdd:generated specifications-index -->` … `<!-- /sdd:generated -->` around the
   specifications table, and `<!-- sdd:generated adr-index -->` … `<!-- /sdd:generated -->` around
   the ADR table. Or let `--upgrade` wrap all three for you.
8. **Run `sdd-check generate --verify` before the real `generate`.** A table just wrapped in markers
   holds content that doesn't yet match what `generate` would write from the map, so `--verify` exits 1
   on that staleness. That is expected here; read the diff, not the exit code. `--verify` also prints
   every `refused — …` line the real run would. A row is matched by the identifier or spec name inside
   its first cell, so a bare, backticked, or differently linked cell for a record that exists is
   rewritten without a refusal. Act on each refusal by its message:
   - `row <id> has no record in the map`: capture the requirement with `/sdd-specify`, or delete the
     stale row by hand.
   - `row <id> has no matching document`: a specification or ADR file that is missing, not
     `kind: specification`, or (for an ADR) named outside `^(ADR-|\d{4}-)`.
   - A refusal naming a line inside the markers that is not a row (a note, blockquote, bullet, heading,
     or extra column): move that prose outside the markers.
   - A refusal naming a row whose id cell carries `<` or `>` markup other than a whole-cell
     placeholder: remove that markup from the id cell.

   Then re-run. Once nothing is refused, `generate` populates every marker block and each requirement's
   `status`/`implementation` frontmatter, and `check` has something real to verify.
9. **`generate` never discards what it cannot regenerate.** The tool refuses on its own: the real
   `generate` writes nothing while any refusal stands, and names each one. The tool enforces this;
   you do not have to remember it. Step 8 is the preview that tells you what to capture, remove, or
   move.
10. **An RFC-2119 keyword outside `docs/specifications/` is now linted.** `MUST`, `SHOULD`, `MAY`,
    and the rest are binding words with no traceability chain to enforce them anywhere but a spec.
    The gate errors on one in a `requirement`, `adr`, or `reference` document; in `guide`,
    `analysis`, `operations`, or `upstream` it follows the family's own severity (`warn` by default).
    Reword the sentence, move the normative statement into the spec it belongs in, or waive the file for
    this one family with `<!-- sdd-check: allow <family> -->` (here, `rfc2119`). See
    [sdd-check.md § Waivers](../references/sdd-check.md#waivers) for the syntax and why an example must
    never spell out a real family name.
11. **The Stop hook nudges once per session** when it ends with no commit and uncommitted changes
    still in the tree. Opt out per repository with `hooks.stop_nudge: false` in `docs/.sdd.yaml`.
12. **A private `spec-check` script wired before the gate existed doesn't need to go immediately.**
    Keep it running beside the vendored `sdd-check` until you've confirmed the gate's families cover
    what the private script checked, then retire the private script.

## From 0.4.x to 0.5.0

0.5.0 changes the plan lifecycle, the traceability record, the review output, and the descriptor. SemVer 0.x allows breaking changes in a minor release; these are the ones, what you see, and the mechanical fix. Work down the table in order.

| What changed | What you see | Fix |
|---|---|---|
| The descriptor needs an `agents:` block | `/sdd-deliver` or `/sdd-review` stops with "route to `/sdd-scaffold` to fill that block" | Run `/sdd-scaffold`; a top-up run adds the block and touches no other key. Confirm `agents.reviewers` and the code-index line in `docs/ai-workflow.md` § Orchestration. |
| The `plans:` axis is gone from traceability records | A `spec-check` that requires `plans:` fails or reports every record | Delete the `plans:` key from each record in `traceability.yaml`; drop that check from your `spec-check`. |
| `/sdd-archive` no longer moves the plan | Finished plans stay in `docs/plans/` with `status: done` | Nothing to do; from 0.7.0 the gate reads no plan and none is committed. |
| `docs/plans/archive/` and the plans index are retired | The legacy directory is still in the tree | Delete it (`git rm -r`) or leave it; from 0.7.0 the gate reads nothing under `paths.plans`. |
| `paths.plans_archive` is gone from the descriptor | An unread key in `docs/.sdd.yaml` | Delete the line by hand. |
| The process-doc templates were rewritten | Your `docs/ai-workflow.md`, `docs/development-process.md`, and `AGENTS.md` still route delivery to a general engineering plugin and describe archive-and-index; the scaffold never overwrites a populated file | Move each file aside, run `/sdd-scaffold`, and merge your local tuning back; or paste § Orchestration, § Review, the lanes, and the PR-body close-out block from the plugin's `references/templates/`. |
| The PR body carries a `Lane:` line | `/sdd-review` falls back to `--lane`, and a maintenance PR has none | Add `Lane: full` or `Lane: maintenance — no normative change` to the body, from the close-out block in `docs/development-process.md`. |
| Review output is one ledger comment | A reviewer given the old prompt posts one comment per finding | Paste the block `/sdd-review --panel` prints; do not retype it. |
| `sdd-with-superpowers.md` is removed | Links to it or to `docs/superpowers/` break | Link the router skill's paragraph on the optional general engineering plugin instead. |

Tool grants in `agents/*.md` are Claude Code fields; on Cursor they are contracts the agent bodies state; see the Cursor section of [install.md](install.md#cursor).
