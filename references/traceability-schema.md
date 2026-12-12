# Traceability map & project descriptor — schema

The two machine-readable files that make SDD governable. `sdd-scaffold` creates both; the other skills read and update them. See [sdd-methodology.md §8](sdd-methodology.md) for how the traceability map fits the chain.

## 1. The project descriptor — `docs/.sdd.yaml`

A tiny per-repo config so the skills stay repo-agnostic. **Every skill reads it first** to learn this repo's conventions; none of them hard-code paths or identifier styles.

```yaml
sdd:
  profile: formal                   # formal | informative (methodology §1a)

  # Identifier style for requirements. Pick one and never switch (it would renumber IDs).
  req_style: area-prefixed          # area-prefixed | flat-numeric
  req_areas: [FOUND, AUTH, API, DATA]   # required iff req_style == area-prefixed
  req_gap: 10                       # decadal gap for flat-numeric (REQ-010, REQ-020, …)
  excluded_areas: []                # area-prefixed only; tokens that are deliberately not areas

  # The document-kind vocabulary every `kind:` frontmatter value is checked against.
  doc_kinds: [requirement, specification, adr, guide, analysis, operations, reference, upstream]

  default_mode: spec-first          # the mode a specification has when its frontmatter names none

  paths:
    requirements: docs/requirements
    specifications: docs/specifications
    adr: docs/adr
    archive: docs/archive.md             # retired REQs and withdrawn ADRs, one row each (methodology §6)
    constitution: docs/architecture.md   # informative profile only

  traceability: docs/specifications/traceability.yaml

  forge: auto                       # auto | github | azure-devops | none — how sdd-pr reaches the pull request
  backlog: file                     # file | issues — where sdd-pr carries leftovers: docs/backlog.md, or GitHub issues

  # The single build entry point. Every check is a target so CI and humans run the same thing.
  build_entrypoint: make            # make | task | just | npm
  ci_target: ci                     # the full PR gate: `make ci`, `task ci`, `npm run ci`
  spec_check_target: spec-check     # the traceability drift gate

  # Optional capabilities — omit if the repo doesn't use them.
  use_probes: true                  # PROBE-NNN conformance probes
  use_strands: true                 # STRAND-NN open research questions

  upstream: ""                      # or a map of named relations:
  # upstream:
  #   <name>:
  #     repo: <module path or URL>
  #     role: consumed | platform-context | ground-truth
  #     authority: upstream-leads | local-leads
  #     gap_drafts: docs/<name>-gap-drafts     # role: consumed only

  # The authoritative source for this repo's domain facts. Agents MUST look facts up here,
  # never guess. One source, or an ordered list consulted first to last.
  ground_truth: "<one source>"

  check:
    script: scripts/sdd-check.py   # where the vendored gate lives
    version: "0.7.0"               # must equal the vendored tool's own version
    links:
      exclude: []                  # globs; printed in every report when non-empty
    changelog:
      path: CHANGELOG.md
      max_words: 35
    code_roots: []                 # for tree-to-map; must exist; empty = the repository minus docs/, .git/,
                                   # vendor/, node_modules/, every paths.*, the traceability map, check.script
    test_globs: ["*_test.go", "test_*.py", "*_test.py", "*Test.php", "*.test.ts", "*.spec.ts", "*_test.rs"]
    probes_catalogue: ""           # a document whose headings carry PROBE ids; empty = a probe resolves through a cited test
    rfc2119:
      sections: section-sign       # what heading opens a normative section: section-sign (§) | requirement-id | either
    families:                      # error | warn | off
      descriptor: error
      map-schema: error
      map-to-tree: error
      index-sync: error
      tree-to-map: warn
      doc-kinds: warn
      rfc2119: warn                # the per-kind table in sdd-check.md still errors for requirement/adr/reference
      one-home: error
      citations: warn
      links: error
      archive: error
      changelog: warn
      generated: error
      draft-reason: off

  hooks:
    stop_nudge: true               # the session-stop hook's one-shot "record progress" nudge; false disables it in this repository

  # Delivery parameters. /sdd-deliver and /sdd-review read these instead of asking.
  # Every value here is an EXAMPLE — no model and no reviewer is required by the plugin.
  agents:
    worker_model: inherit           # per-dispatch model override; inherit = no override, or a host model id
    mechanical_worker_model: inherit  # a mechanical task's model (a version bump, a wording fix, a test pin); inherit = worker_model's
    max_parallel_workers: 3
    worktree_per_worker: false      # true: each parallel worker on its own branch and worktree, merged; false: one shared branch
    worker_skills: []               # skills named in the worker's brief, e.g. [go-coding:go-testing]
    reviewers: []                   # this repo's own language reviewers, by agent name; /sdd-scaffold suggests from the build manifests
    skip: []                        # path patterns no reviewer reads (a vendored corpus, fixture data), e.g. ["testdata/**"]
    task_review: off                # off | on | lane  (off: the first review pass is the gate; lane = on for full and informative, off for maintenance)
```

### Fields

| Field | Meaning |
|---|---|
| `profile` | `formal` (alias `full`, one release) or `informative` — see methodology §1a and **Profiles** below. `lightweight` is read as `formal` with a file-form requirements index and reported as a note. |
| `req_style` | `area-prefixed` (`REQ-AUTH-001`, or with up to two sub-areas after the area, `REQ-NFR-SCAL-001`) or `flat-numeric` (`REQ-050`). Drives how `/sdd-specify` assigns the next ID. |
| `req_areas` | The allowed area tokens (area-prefixed only), checked against an identifier's first segment; sub-areas are not declared. New areas are a deliberate, reviewed addition. |
| `req_gap` | Spacing for flat-numeric IDs so new requirements slot in without renumbering. |
| `excluded_areas` | Area tokens this repository has deliberately excluded (area-prefixed only). An identifier that uses one is rejected (methodology §5). |
| `doc_kinds` | The document-kind vocabulary a document's `kind:` frontmatter is checked against (methodology §3). |
| `default_mode` | The source-of-truth mode a specification has when its own frontmatter names none (methodology §7). |
| `paths.*` | Where each document kind lives. Skills resolve all locations from here. |
| `paths.constitution` | Informative profile: the one binding document (default `docs/architecture.md`). Ignored on formal. |
| `paths.archive` | The archive page (default `docs/archive.md`): a `kind: reference` page with one table row per archived requirement or ADR, the id in the first cell ([sdd-methodology.md](sdd-methodology.md) §6). Optional: no page, nothing archived. Must name a file. |
| `traceability` | Path to the traceability map. |
| `build_entrypoint` / `ci_target` / `spec_check_target` | The build tool and the target names `/sdd-trace` and the delivery gates invoke. |
| `use_probes` / `use_strands` | Toggle the optional `PROBE`/`STRAND` machinery. |
| `upstream` | The upstream relations this repository has: one scalar repo, or a map of named relations with `repo`, `role`, `authority` and `gap_drafts` (see [cross-repo-gap.md](cross-repo-gap.md)). |
| `ground_truth` | The named "look it up, don't guess" source for domain facts. One source, or an ordered list consulted first to last; a local checkout is a cache, not the basis of a claim. |
| `check.*` | The shared gate's configuration. See **The check block** below. |
| `forge` | `auto` (default: read from the remote URL), `github`, `azure-devops` or `none` — how `sdd-pr` reaches the pull request ([review.md](review.md) § The tool). |
| `backlog` | `file` (default): `sdd-pr` carries leftovers to `docs/backlog.md`; `issues`: to issues labelled `sdd:backlog`, GitHub forge only ([review.md](review.md) § The backlog). |
| `hooks.stop_nudge` | Whether the plugin's session-stop nudge is enabled in this repository. `true` by default. |

### Profiles

On the **formal** profile `paths.requirements` may name a directory or a **file** (a single registry
index, no detail files), and `paths.specifications` a directory or a **file** (one document that carries
the normative sections and, outside them, informative narrative). On the **informative** profile the
requirements, specifications, ADR paths and the traceability map are optional, and only
`paths.constitution` binds code.

> Legacy scalar `ground_truth` and scalar `upstream` remain valid.

### The check block

| Key | Meaning |
|---|---|
| `script` | Where the vendored gate lives in this repository. |
| `version` | The pinned gate version. It must equal the vendored tool's own version, or the `descriptor` family fails the run (an error by default; `generate` and `context` do not check the pin). |
| `links.exclude` | Globs the `links` family skips. Printed in every report when non-empty. |
| `changelog.path` / `changelog.max_words` | The changelog the `changelog` family lints (a missing file is an error unless the family is `off`), and the per-bullet word budget (an integer). |
| `code_roots` | Where `tree-to-map` looks for cited identifiers — a list of strings, each of which must exist (else a `descriptor` error). Empty means the repository minus `docs/`, `.git/`, `vendor/`, `node_modules/`, every `paths.*`, the `traceability` map and `check.script`. |
| `test_globs` | What counts as a test file — a list of strings. |
| `probes_catalogue` | A document whose headings carry `PROBE` ids. Empty means a probe resolves through a cited test. |
| `rfc2119.sections` | Which headings open a normative section for the `rfc2119` family: `section-sign` (default; the heading contains `§`), `requirement-id` (the heading names a token matching the repository's `REQ` pattern) or `either`. Any other value is a `descriptor` error. |
| `families` | Per-family severity — `error` · `warn` · `off`. The families and the rules each one applies are in [sdd-check.md](sdd-check.md). |

### `agents:` fields

| Field | Meaning |
|---|---|
| `worker_model` | The model `/sdd-deliver` passes as the **per-dispatch override** when it dispatches a worker; `inherit` passes none. A model id is host-specific, so the default is `inherit`. |
| `mechanical_worker_model` | The model `/sdd-deliver` passes instead for a **mechanical task**, one with nothing to decide: a version bump, a wording fix, a test pin. A cheaper model fits these; `inherit` (the default) uses `worker_model`'s choice. |
| `max_parallel_workers` | Ceiling on workers running at once, never a target: `/sdd-deliver` runs tasks in sequence unless a wave's tasks are independent and each outlasts a worker's overhead. |
| `worktree_per_worker` | `false` (default): a parallel wave shares the orchestrator's worktree and branch, its tasks split by disjoint `Files`, each worker committing only its own. `true`: each parallel worker gets a branch `<branch>--<task>` and worktree, merged after its wave; required where commit hooks stash the working tree. |
| `worker_skills` | Skills a worker should apply. **Named in the brief**, not preloaded in frontmatter. |
| `reviewers` | The repository's own language reviewers, by agent name. Used for the per-task gate and the review pass. A list gives every reviewer every changed path that is not a document, data and fixtures included; a block map of path patterns to a name or a list of names (`"**/*.go": go-coding:go-reviewer`) gives each reviewer only its paths (`*` matches across `/`), and `sdd-pr scope` names the paths no pattern, and no name in an empty list, covers. `/sdd-scaffold` suggests a value from the build manifests in the tree; the maintainer confirms it. |
| `skip` | Path patterns (`*` matches across `/`) whose changes no reviewer reads: a vendored test corpus, fixture data. `sdd-pr start` names them under `not reviewed:`. Default: none. |
| `task_review` | `off` (default: the first review pass is the gate) · `on` · `lane`, on for the full lane and the informative profile, off for the maintenance lane. |
| `rereview` | Optional, for an orchestrator that runs review rounds: `min_changed_lines`, `max_passes` (default 1), `max_rounds`, a block map. Absent keys keep [review.md § Passes](review.md#passes)' budget; what each sets: [headless.md § Re-review](headless.md#re-review). |
| `roster`, `roster_count`, `exclude_implementer_family` | Optional, read only by an orchestrator: its reviewers by `host:model`, how many per round (a number, or a block map with `default` and `full_lane`), and whether the implementer's model family is kept off the round ([headless.md § Roster](headless.md#roster)). The skills dispatch `reviewers`. |

> **`worker_model` is applied per dispatch, never written into an agent file.** Plugin agent definitions
> live in the host's read-only install cache, so no skill can rewrite their frontmatter. `sdd-implementer`
> ships `model: inherit` and the driver overrides it on each dispatch when `worker_model` names a model; a
> mechanical task takes `mechanical_worker_model` instead when that names one.

> **The descriptor learns no lane field.** The lane is a property of a change, declared in the PR body
> ([sdd-methodology.md §12](sdd-methodology.md)) — not a property of a repository.

## 2. The traceability map — `traceability.yaml`

One record per requirement, linking it to its canonical spec section and to the code/tests/probes that realise it. This is an **index** — it carries no normative prose.

```yaml
# traceability.yaml — machine-readable REQ → spec → code → test map.
# Validated against the tree by the `spec-check` target. Do not put requirement prose here.
requirements:
  - id: REQ-040
    title: Token refresh
    canonical: docs/specifications/auth.md#token-refresh-req-040
    status: draft               # spec stability:   draft | stable | deprecated
    implementation: landed      # build status:     proposed | planned | in_progress | partial | landed | shipped | deferred | retired
    packages:
      - internal/auth/refresh
    probes:                     # optional (use_probes)
      - PROBE-031
      - PROBE-073
    tests:
      - internal/auth/refresh_test.go
```

### Record fields

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | The `REQ-*` identifier. Immutable once published. |
| `title` | yes | Short human label (mirrors the index row). |
| `canonical` | yes | Link to the **single** spec section that owns this requirement's normative prose (`path#anchor`). |
| `status` | yes | Spec stability — `draft` / `stable` / `deprecated`. `draft` is binding (see methodology §6). |
| `implementation` | yes | Build status, from the vocabulary in methodology §6 — `proposed` / `planned` / `in_progress` / `partial` / `landed` / `shipped` / `deferred` / `retired`. The enforced values are `in_progress` / `partial` / `landed` / `shipped`. `retired` is allowed only when `status` is `deprecated`. |
| `packages` | when enforced | Source packages/modules that implement it. |
| `tests` | when enforced | Test files that assert it. |
| `probes` | optional | `PROBE-*` ids (conformance probes), if `use_probes`. |
| `operations` | when enforced | Runbook paths — the evidence an operations requirement has landed. |
| `draft_reason` | when draft | Why the wording is still `draft`. Required by the `draft-reason` family when the record is `status: draft` and enforced. |

An enforced record owes at least one of `packages`, `tests` and `operations` — not all three.

An unknown key on a record is reported as a warning, never an error; the retired `plans` key is one such warning.

### What the gate verifies

The gate is `sdd-check`; its families and rules are in [sdd-check.md](sdd-check.md).

> **A record has no plan axis and no `pr:` pointer.** The implementing change is found by searching the
> repository history for the `REQ` id, which every commit, PR title, and test name already carries. A
> pointer would be one more copy of a fact that can lag.

`/sdd-trace` reports drift in-session and may run the real `spec_check_target`; the full build gate before a done-claim is `<build_entrypoint> <ci_target>`, and `/sdd-close` performs the close-out.

## 3. The plan

A plan has no machine contract and no descriptor key: a temporary working file, committed or not; the
backlog, `docs/backlog.md`, is the one standing plan ([review.md](review.md) § The backlog). Marked
`kind: plan` outside the requirement, specification and ADR folders, no family reads it, and a durable
document may not link to it ([sdd-methodology.md §3, §9](sdd-methodology.md)).

## 4. Generated blocks

Three indexes are derived from the map rather than written by hand. Each one lives between a pair of
markers:

```markdown
<!-- sdd:generated requirements-index -->
…table…
<!-- /sdd:generated -->
```

The block names are `requirements-index`, `specifications-index` and `adr-index`.

Text between the markers is written by `sdd-check generate` and verified by the `generated` family; a
hand edit fails the gate. The two frontmatter lines `status:` and `implementation:` in a requirement
detail file are also written by `generate` from the map.

## 5. The `issue:` field

A requirement may name the issue it came from in its frontmatter: `issue: "#12"`,
`issue: "owner/name#12"` for another repository, or an `https://` URL. Quote a `#` value, since YAML reads
an unquoted `#` as a comment. The field is optional and never generated; the gate checks its form in any
document that carries it (the `doc-kinds` family, [sdd-check.md](sdd-check.md)). A program that drafts
documents from an issue joins them to it by this field
([headless.md § Issues and change sets](headless.md#issues-and-change-sets)).
