---
name: sdd-deliver
description: This skill should be used when the user asks to "deliver REQ-…", "run the delivery pipeline", "take this REQ to a pull request", "build this requirement end to end", or "resume the delivery of PR N". Drives one change from the dispatch gate through workers, gates and the first review pass to a draft pull request. Not for authoring documents (sdd-specify), a standalone review (sdd-review), working findings (sdd-triage), or the close-out (sdd-close).
argument-hint: "<REQ-id, task in words, plan path, or PR number to resume> [--lane full|maintenance] [--until gate]"
allowed-tools: Agent, Task, Bash, Read, Write, Edit, Grep, Glob
---

# Deliver — one change, from the dispatch gate to a draft pull request

> The plugin root is the folder that holds this skill's `skills/` folder (`${CLAUDE_PLUGIN_ROOT}` on Claude Code): take it from this file's own path, `\` turned into `/`, and never search the disk for it. `sdd-pr` below is `python3 <plugin root>/tools/sdd-pr.py`.

Run as the orchestrator, on the strongest model available, from the descriptor and this file, never from session memory. **One change per session:** when this session already carries another pull request's work, say so first and recommend a fresh session; the findings file and the delivery notes hold the state.

## Steps

0. **Read `docs/.sdd.yaml`:** `profile`, `paths.*`, `forge`, the build targets, the whole `agents:` block. No descriptor, or no `agents:` block: route to `/sdd-scaffold` and stop.
1. **Decide the lane — formal profile only.** The maintainer's lane (`--lane`, or named in words) is final: never raise it; a concern is one line in the notes. Otherwise apply methodology §12: full when the change adds an obligation or widens a contract, else maintenance; a sentence corrected to the behaviour the change fixes is maintenance. Record the lane and step 2's result in the delivery notes, `<git-common-dir>/sdd/deliver/<branch-slug>.md`, which every worktree sees; they drive the later steps and the PR body's `Lane:` line.
2. **The dispatch gate.** Formal: methodology §9's five preconditions on the full lane; on maintenance, step 1's "no" and known verification commands. Informative: §9's two, with the constitution sentences the task touches quoted into the briefs. An unmet check stops the dispatch, named; a missing `REQ`/`SPEC §`/`ADR` for a **new capability** goes to `/sdd-specify`. A maintainer's instruction that contradicts a sentence is no unmet check: it becomes the brief's `Decided` line, and the sentence is amended in place in this branch (methodology §3, §7). Nothing else blocks the start.
3. **Branch; plan if the host plans.** Create or check out the feature branch. A plan (a planning skill's, a file under `.sdd/`, or a committed one marked `kind: plan`) is the orchestrator's own; given one, quote each task verbatim into its brief, never retyped or narrowed. On the maintenance lane and the informative profile a task list in the session is enough. Read `docs/backlog.md` when it exists: an item whose path a task's `Files` touch goes into that task's `Finding`, a lead to verify first ([review.md § The backlog](../../references/review.md#the-backlog)).
4. **Dispatch** one `sdd-implementer` per task, **in sequence**, on the branch, in this worktree; a parallel wave only as [references/parallel-waves.md](references/parallel-waves.md) allows. Group small tasks into one.
   - **Brief:** begin it with `sdd-pr brief --task "<task>"` and fill every field it leaves open as [templates/brief.md](../../references/templates/brief.md)'s placeholders say, about 4k characters, the plan's narrative left out.
   - **Model:** `agents.worker_model` (none for `inherit`), or `agents.mechanical_worker_model`, when it names one, for a mechanical task with nothing to decide (a version bump, a wording fix, a test pin); never cheaper otherwise.
   - **Documents:** the sentences a task changes in `docs/`, the README and comments go in that task's `Files`, to the worker, in `/sdd-specify`'s form; a map row or a test row may be edited in-session.
   - **Notes:** each task's `Files`, the split and why, each gate verdict.

   While a worker runs, the spec and its files hold still; a growing scope is a question to the maintainer.
5. **Gate each task** only when `agents.task_review` turns it on, as [references/task-gate.md](references/task-gate.md) says. By default (`off`) the first review pass is the gate.
6. **Account for completion.** A worker that died is re-dispatched with its partial edits named in the brief, or the gap is named; a parallel wave ends with [its end check](references/parallel-waves.md#when-a-wave-ends-step-6). Triage each worker's en-route findings:
   - a sentence and the code that disagree is a defect in whichever side is wrong: the maintainer's instruction decides, else a sentence this branch wrote is corrected here and a merged one is fixed in the code, said once in the notes (methodology §6, §7);
   - a defect in a file a task changed is fixed here, as a task, and so is an out-of-scope defect with a small fix;
   - a larger out-of-scope defect is settled as [review.md § Severity](../../references/review.md#severity) says, then `sdd-pr add <severity> … --outside` with that evidence;
   - a lead that meets § Severity's bar: `sdd-pr add suggestion <path[:line]> "<sentence>" --by <worker>`; the rest is dropped.

   A task is done when its verification ran and its output was read.
7. **Gate, then the first review pass.**
   - [Integrate worker branches](references/parallel-waves.md#integrate-the-worker-branches-step-7), if any.
   - Run the generator once and commit what it wrote.
   - Run the full gate on the integrated branch, `<build_entrypoint> <ci_target>` (output to `.sdd/gate-<short head>.log`) and `<build_entrypoint> <spec_check_target>`, and read the output.
   - Before the review pass, **reconcile the documents**: every sentence in `docs/`, the README and the code's comments that describes what the change altered is brought up to date in place in this branch; a binding sentence or the constitution in `/sdd-specify`'s form, no keyword added for internals (methodology §4).
   - Run `/sdd-review --lane <lane>` (no `--lane` on the informative profile; [review.md § Passes](../../references/review.md#passes)), and work its open lines and its document fixes with `/sdd-triage`.

   `--until gate` stops before the review pass, with `sdd-pr ready` ([headless.md](../../references/headless.md#the-ready-line)).
8. **Push, and open the pull request** with the repository's forge CLI as a draft (ready for review only when the maintainer asks for one); the body follows `docs/development-process.md` § The PR body (one sentence of Summary until close-out), or, when that section is missing, the repository's PR template, which the hand-back names. Then `sdd-pr post` mirrors anything still open.
9. **The maintainer's review.** Stop and wait; never merge, or mark a draft ready, on the orchestrator's own judgement. A conversation comment is an instruction; work the review with `/sdd-triage`.
10. **Close out** with `/sdd-close` once the maintainer's review is worked; after the merge, it runs again to clean up.

**Resuming.** With the PR number (passed as `--pr N` to every `sdd-pr` call), or on the branch before a pull request exists. The state is the delivery notes, `sdd-pr status` (which lists worker branches not yet integrated), the findings file and the PR body. Re-enter at the first step not yet done, re-checking step 2 before dispatching again. Two sessions on one branch take turns on one checkout.

## Guardrails

- **The orchestrator writes no product code, except a task that cannot be made self-contained, named in the PR body.**
- **Workers never spawn workers.**
- **Ask the maintainer in plain words: the decision, the options, a recommendation;** with `SDD_HEADLESS=1`, through `sdd-pr ask` ([headless.md](../../references/headless.md#questions)).
- **Fan-out through the host's Workflow tool (Claude Code only) is explicit opt-in: ask first.**
- **Never hand-edit a generated block.**

## Reference

- [sdd-methodology.md](../../references/sdd-methodology.md) — §1a profiles, §9 dispatch preconditions, §12 lanes, §13 merge gate.
- [review.md](../../references/review.md) — the findings file, the mirror, `sdd-pr` (§ The tool).
- [sdd-check.md](../../references/sdd-check.md) — what `spec_check_target` runs and `generate` writes.
- [traceability-schema.md](../../references/traceability-schema.md) §1 — the `agents:` block.
- Only when they apply: [references/parallel-waves.md](references/parallel-waves.md) (tasks that could run at once), [references/task-gate.md](references/task-gate.md) (`agents.task_review` on).
- The repository's own `docs/ai-workflow.md` (§ Orchestration, § Review) and `docs/development-process.md` (§ The PR body), which it may have tuned: follow them, never a copy retyped here.
