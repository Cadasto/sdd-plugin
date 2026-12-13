# Build wiring — `/sdd-scaffold` steps 4 and 5

Read this at step 4 for the reviewers it suggests, and at step 5 when the gate is not wired yet.

## Reviewers and the code index

Suggest `agents.reviewers`, `agents.worker_skills` and the code index from the build manifests:

- **`go.mod`:** the block map `"**/*.go"`, `"**/go.mod"` → `go-coding:go-reviewer`, `worker_skills: [go-coding:go-coding]`, and, in `docs/ai-workflow.md` § Orchestration, the code index `gosym -C <worktree> def|refs|impl|callers <Name>`. Write them once the maintainer confirms that plugin is installed.
- **Any other manifest:** ask for the repository's own reviewer and code-index command, or leave the list empty; the per-task gate then reports itself unconfigured.

## The gate, per build tool

`<spec_check_target>` runs `python3 <check.script> selftest && python3 <check.script> check`, and `<ci_target>` runs it:

| Build tool | `<spec_check_target>` | Wired into `<ci_target>` |
|---|---|---|
| make | a `spec-check` rule | among `ci`'s prerequisites |
| task | a task whose `cmds:` run both | in `ci`'s `deps:` |
| just | a recipe | the `ci` recipe depends on it |
| npm | a `"spec-check"` script | the `"ci"` script runs `npm run spec-check` |
