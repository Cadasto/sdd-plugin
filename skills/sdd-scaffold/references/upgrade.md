# Scaffold upgrade: topping up an existing repository

`/sdd-scaffold --upgrade` brings a repository scaffolded by an earlier plugin version up to the current scaffold. It runs when `--upgrade` is given, and without the flag whenever `docs/.sdd.yaml` exists but has no `check:` block (scaffolded before the gate existed). It keeps the fresh path's non-destructive contract: never touch a descriptor key that already exists or a document body that already has content, only add what is missing, and report exactly what changed so a maintainer can predict the run before starting it. The steps are ordered by dependency: the descriptor gains its `check:` block before anything writes into it. `<plugin root>` and `<check.script>` mean what they mean in [SKILL.md](../SKILL.md); `sdd-check <cmd>` is shorthand as [sdd-check.md](../../../references/sdd-check.md) defines it.

## 1. Add missing descriptor keys

Compare `docs/.sdd.yaml` against the template's key set ([templates/sdd.yaml](../../../references/templates/sdd.yaml)) and add any key the repository is missing, with the template's default value: `excluded_areas`, `doc_kinds`, `default_mode`, the `check:` block (including `script`, default `scripts/sdd-check.py`, and `version`), the `hooks:` block, and the `agents:` block. Add missing keys inside an existing `check:` block too. Never edit a key that is already there, whatever its value.

## 2. Re-vendor and pin

Compare the plugin's tool version (`python3 <plugin root>/tools/sdd-check.py --version`, or the `__version__` line without Python 3.11 or newer) against `check.version`.

- Plugin's copy newer, or `check.script` missing: copy the plugin's copy over `check.script` (creating it and its parents if this repository never vendored one), `chmod +x`, and write the new version into `check.version`.
- The two agree: do nothing.
- Vendored copy newer than the plugin's: stop and say so rather than downgrading it.

When the copy replaces a gate at 0.18.0 or older, say in the report that the gate now needs Python 3.11 or newer, in CI and on every machine that runs it; the older gate ran on Python 3.9.

The pin itself is owned by [sdd-check.md](../../../references/sdd-check.md) § Vendoring and the version pin.

## 3. Add the starter changelog and the `/.sdd/` ignore line, if missing

When `check.changelog.path` (default `CHANGELOG.md`) does not exist, create it exactly as the fresh path's step 3c does. Never overwrite one that already has content. When `.gitignore` has neither `/.sdd/` nor `.sdd/`, append `/.sdd/`, as the fresh path's step 3d does: the anchored form leaves a tracked `docs/.sdd/` in the gate's view.

## 3b. From 0.7.x to 0.8.0: propose, then apply on the maintainer's yes

These changes edit what the repository already has, so each is proposed and applied only when the maintainer confirms it:

- delete `docs/.sdd/reviewers/` — declines now live in the findings file, and a decline that should hold becomes a specification sentence or an ADR;
- delete the `paths.plans` line (the gate reports it as a NOTE until then) and rename `profile: full` to `profile: formal`;
- an open pull request keeps its old review comment as history: add its open rows once to the branch's findings file with `sdd-pr add`, and never edit that comment again.

## 3c. On every upgrade: propose, then apply on the maintainer's yes

- **Process documents, section by section; never re-emitted.** `docs/ai-workflow.md`, `docs/development-process.md`, and the pull-request template wherever it already is (`.github/`, `docs/`, the root, `.azuredevops/` or `.vsts/`, any case; never a second one). The template is compared with its `<build_entrypoint>`, `<ci_target>` and `<spec_check_target>` filled from the descriptor. For each section where the repository's text differs from it (the opening paragraph, § Review, § Orchestration, § The PR body), show the two side by side and change only that section on the maintainer's yes; a section the repository lacks is added. Everything else stays the repository's own, its own checklist policy included.
- **Plans.** Offer `kind: plan` to a tracked plan under `docs/` that has no `kind:` (a `plans/` folder, or a file the maintainer names), which takes it out of the gate; nothing else in it changes. A plan where requirements, specifications or ADRs live is named, so the maintainer moves it.
- **Worker worktrees.** Where `worktree_per_worker: true` still carries the old template comment `# parallel, mutating tasks only`, propose the current template line (`false`: parallel workers share the branch); either answer takes the current comment, so it is asked once.
- **Backlog.** Offer to fold a hand-kept list of leftovers the maintainer names (a git-ignored `.sdd/open-backlog.md`, say) into `docs/backlog.md` in its format ([review.md](../../../references/review.md) § The backlog), each item checked against the default branch first and dropped when done.

## 4. Add missing `kind:` frontmatter

The scope is closed: exactly nine files. The six process documents the scaffold writes (`docs/development-process.md`, `docs/ai-workflow.md`, `docs/ci.md`, the three index READMEs) and the three `_template.md` stubs (`docs/requirements/_template.md`, `docs/specifications/_template.md`, `docs/adr/_template.md`). For any of those nine whose frontmatter has no `kind:` line, add the line the current template uses for that file (`kind: requirement`/`specification`/`adr` for the three stubs). When a file has no frontmatter block at all, add a `---` block on line 1 holding only that `kind:` line: a bare `kind:` line with no fences does not parse. Nothing wider: a hand-authored requirement, specification or ADR is the maintainer's own content, and `--upgrade` never edits it or its body.

## 5. Add missing generated markers

For each of the three index READMEs that carries a hand-written table but no marker pair, wrap the existing table in the matching markers (`requirements-index`, `specifications-index` or `adr-index`; the marker format is owned by [traceability-schema.md](../../../references/traceability-schema.md) §4). Wrapping only adds the marker comments; it does not rewrite the table. A README with no table is skipped; one with two tables, or an opening marker and no close, is left alone and named in the report rather than guessed at.

## 6. Wire the build target

If the `spec_check_target` does not already run the vendored gate, propose the fresh path's step-5 recipe, so `<build_entrypoint> <spec_check_target>` and CI run it. This includes an older `spec-check` stub that runs something else or nothing. Do not silently rewrite an existing build file; propose the diff, and say in the report that CI does not run the gate until the maintainer applies it.

## 7. Regenerate

Run `sdd-check generate --verify` (without Python 3.11 or newer, skip this step and say the regeneration could not run here). `--verify` writes nothing and exits 1 on any staleness, which is expected right after step 5 wrapped a table, so read the output, not the exit code ([sdd-check.md](../../../references/sdd-check.md) § `--verify`).

- A `map-schema` error is not a refusal: the real run leaves the requirements index and the detail-file status lines as they are, still regenerates the specifications and ADR indexes, and exits 1 ([sdd-check.md](../../../references/sdd-check.md) § What a writing run refuses). Report each map finding for the maintainer to fix, for instance a withdrawn requirement takes `implementation: retired` with `status: deprecated` ([traceability-schema.md](../../../references/traceability-schema.md) § Record fields), and rerun this step once it is fixed.
- Act on each `refused — …` line as [sdd-check.md](../../../references/sdd-check.md) § What a writing run refuses directs, then rerun this step.

When `--verify` prints no refusal, run the real `sdd-check generate`, then `sdd-check check`, and read its output.

## 8. Report

List:

- every descriptor key added, whether the starter changelog was created, whether the `.sdd/` ignore line was added, and each 0.8.0 change proposed and whether it was applied;
- the re-vendor outcome (old → new version, or "already current");
- every `kind:` line added;
- every README wrapped, and the build-target wiring proposed;
- every refusal `generate` printed (file, line or row id, and its cause, left in place), with its fix, noting that the block keeps failing the `generated` family until it is fixed and `--upgrade` runs again;
- the `generate`/`check` output for whatever ran.

Two `check` findings have a known cause worth naming:

- A `map-to-tree` or `links` error that a canonical anchor or fragment in an older specification resolves to nothing: that specification still carries the comment-only anchor used before 0.6.0, which `--upgrade` does not rewrite. The maintainer converts it by hand, as the plugin's `docs/upgrading.md` § From 0.5.x to 0.6.0, step 4 shows.
- Every specification listed as sectionless for the `rfc2119` section rule under the default `check.rfc2119.sections: section-sign`, in a repository that titles its specification sections by requirement id: suggest `requirement-id` (or `either`), and say that new warnings may follow from sections that carry no keyword.
