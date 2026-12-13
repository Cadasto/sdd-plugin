# Parallel waves — `/sdd-deliver` steps 4, 6 and 7

Read this only when two or more tasks could run at once. Otherwise tasks run in sequence, on the branch, in the orchestrator's worktree, and nothing here applies.

## When a wave may run (step 4)

A parallel wave, up to `agents.max_parallel_workers`, needs independent tasks:

- disjoint `Files`;
- no unit importing another's;
- none needing another's commit;
- each long enough to outlast a worker's start-up.

With commit hooks that stash the tree (pre-commit, lint-staged), a wave runs only under `agents.worktree_per_worker`.

## Where the workers run

- **`agents.worktree_per_worker: false` (the default).** The wave shares the orchestrator's worktree and the branch. Each worker commits only its own files and verifies only its own unit. No host worktree isolation.
- **`agents.worktree_per_worker: true`.** Each parallel worker gets `<branch>--<task>` in its own worktree (`git worktree add -b`), is briefed with `sdd-pr --root <that worktree> brief`, and is merged as § Integrate the worker branches says before the next wave.

While a wave runs, the spec and its workers' files hold still: an amendment waits for the wave's end.

## When a wave ends (step 6)

Before the next wave, check that:

- each commit since the wave began (`git log --name-only <wave base>..HEAD`) touches one task's `Files`;
- each worker's reported files sit in its own list;
- `git status` is clean.

Otherwise resolve it in-session first.

## Integrate the worker branches (step 7)

Merge each worker branch in dependency order, after a trial merge in a throwaway worktree. Then `git worktree remove`, `git worktree prune` and `git branch -d` each. `sdd-pr status` names any left.
