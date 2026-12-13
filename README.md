# SDD Plugin

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-0.25.0-blue)](CHANGELOG.md)
[![Claude Code](https://img.shields.io/badge/Claude_Code-plugin-D97757?logo=anthropic&logoColor=white)](https://claude.ai/code)
[![Cursor](https://img.shields.io/badge/Cursor-plugin-000?logo=cursor&logoColor=white)](https://cursor.com)
[![Keep a Changelog](https://img.shields.io/badge/Keep%20a%20Changelog-1.1.0-E05735)](CHANGELOG.md)

Spec-Driven Development (SDD) for AI coding assistants, for teams that want a versioned specification to record the contract their code is measured against, in any repository and any language. It adds skills, agents, hooks, a Cursor rule, and a vendored drift gate for **[Claude Code](https://docs.claude.com/en/docs/claude-code/plugins)** and **[Cursor](https://cursor.com/docs/plugins)**, so requirements, RFC-2119 specifications, and ADRs carry stable identifiers, a machine-checked traceability map ties them to code and tests, and CI fails on drift.

The plugin owns the spec, document, and traceability layer and the delivery pipeline that runs on it: worker fan-out, review, triage, and close-out. It operates on documentation (`docs/*.md`, a requirements index, a traceability map, `AGENTS.md`), so it is language-agnostic, and each repository declares its conventions in a small `docs/.sdd.yaml` descriptor. It does not own exploration before a requirement exists; a [general engineering plugin](#optional-a-general-engineering-plugin) can cover that end. Language-specific code review comes from the reviewers each repository declares, such as the go-coding plugin's `go-reviewer` ([example](docs/examples.md#configure-a-go-repository)).

**Requirements.** A Claude Code or Cursor host. The plugin is pure Markdown + JSON: no build step and no MCP server. Installing it needs nothing else. To get full value, the repository you apply SDD to should expose a single build entry point (`make`, `task`, `just`, or `npm`) with a `spec-check` target; `/sdd-scaffold` adds missing targets and wires `spec-check` to the vendored gate, which needs Python 3.11 or later ([install.md](docs/install.md#python-311-or-newer)). Mirroring findings to a pull request needs `gh` (GitHub) or `az` with the `azure-devops` extension (Azure DevOps); with neither, everything works on the local findings file.

## Table of contents

- [Features](#features)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Components](#components)
- [The loop](#the-loop)
- [Optional: a general engineering plugin](#optional-a-general-engineering-plugin)
- [The project descriptor](#the-project-descriptor)
- [Development](#development)
- [Documentation](#documentation)
- [License](#license)

## Features

- **Requirements, specs, and decisions:** `/sdd-specify` writes the `REQ`, the RFC-2119 `SPEC §`, and the `ADR`, assigns stable identifiers, and wires the traceability map.
- **Drift gate:** `sdd-check`, one vendored Python file, checks the chain `REQ → SPEC § → ADR → code → test` in both directions and fails the build on drift.
- **Delivery pipeline:** `/sdd-deliver` takes one change from the dispatch gate through `sdd-implementer` workers and a first review pass to a pull request; your instruction outranks a spec sentence and the lane you name is final, so an agent names the sentence once, does the work and amends it in place in the same branch. `/sdd-close` closes the change out in that pull request and, after you merge it, removes the branch, its worktree and its findings file.
- **A findings file per branch:** `/sdd-review` writes its findings into one file per branch, kept in the clone's git directory, so every worktree, Claude, Cursor and you read the same list. Each critical and important finding carries its evidence. `sdd-pr` makes every change to the file, so nobody edits it by hand. It mirrors the critical and important findings to the pull request's inline threads on GitHub or Azure DevOps, and tells you what is open, whether the branch is mergeable, and what to run next. Each pass posts one comment, even when it found nothing: who reviewed, the counts, and its lines that do not block. A review on the forge carries only the inline threads, and the pull request's body stays a description of the branch. A defect in code the change did not touch keeps its severity but blocks nothing: it goes in the pass's comment, above the suggestions, and the close-out carries it to the backlog unless it is fixed here. A defect in a file the change touched is fixed there, whatever its severity, and a reviewer files at most five suggestions.
- **A short backlog:** after merges, `/sdd-triage --backlog` carries the lines left on the pull requests to a committed `docs/backlog.md`, sorts them into themes, each what one delivery would take on, and keeps the file at about 40 lines. The next delivery that touches their files reads them.
- **A tidy pass:** `/sdd-scaffold --tidy` moves retired requirements and withdrawn ADRs to one archive page, cuts repeated citations, and rewrites each normative document in fewer words, one commit per document. `sdd-check rules-diff` lists every keyword, limit and code span a commit changed, and the document reviewer checks that no rule was lost.
- **Two profiles:** formal (requirements, RFC-2119 specifications, the traceability map and the drift gate) and informative (a knowledge base plus one binding architecture document, for repositories where code leads).
- **Two lanes:** on the formal profile, a change that adds an obligation or widens a contract takes the full lane; a refactor, a fix, or a sentence corrected to match the fixed behaviour is maintenance, skips the conformance reviewer, and the drift gate runs in both. RFC-2119 force goes only to what a caller relies on: every MUST costs a test, a guard proof and an amendment when the code moves.
- **Config-driven:** the `docs/.sdd.yaml` descriptor sets identifier style, paths, build targets, and delivery parameters, so the same skills serve a flat-numeric library or an area-prefixed service unchanged.
- **Session hooks:** an orientation line at session start with the backlog's size, a traceability reminder after a spec edit that counts the keywords the edit added, and a one-shot nudge when a session ends with uncommitted work.

## Installation

**Claude Code:** from the Cadasto marketplace:

```text
/plugin marketplace add Cadasto/plugin-marketplace
/plugin install sdd@cadasto
```

Or load a local working copy for a single session: `claude --plugin-dir /path/to/sdd-plugin`.

**Cursor:** add the plugin through Cursor's plugin flow (**Settings → Plugins**), from a Git URL or a local path. The repository root contains `.cursor-plugin/plugin.json`, which declares the `skills`, `agents`, `rules`, and `hooks` paths.

See [docs/install.md](docs/install.md) for marketplace, local-development, update, and Cursor install details.

## Quick start

```text
/sdd-scaffold                          # lay down the docs/ tree + .sdd.yaml in this repo
/sdd-specify add a capability for <X>  # capture the REQ, write the normative SPEC, record any ADR
/sdd-deliver REQ-...                   # preconditions → workers → review pass → PR
/sdd-triage                            # work the open findings: verify, fix, flip, mirror
/sdd-close <PR>                        # set the REQ shipped, write the PR body; fix or carry the leftover defects
/sdd-close <PR>                        # after you merge: remove the branch, its worktree and its findings file
/sdd-triage --backlog                  # now and then: carry merged PRs' leftovers to docs/backlog.md
```

The walkthrough is [docs/quick-start.md](docs/quick-start.md); prompts by use case are in [docs/examples.md](docs/examples.md).

## Components

### Skills

Eight `/sdd-*` skills, each also usable as a slash command, plus an always-on router.

| Skill | Use it to… |
|---|---|
| `spec-driven-development` | Auto-invoked awareness and router: explains the methodology, routes intent, states where an optional general engineering plugin still fits, keeps a new capability spec-first, and sends your instruction on shipped code to delivery, code first |
| `/sdd-scaffold` | Initialise the SDD `docs/` tree, templates, `AGENTS.md`, process docs, and the `.sdd.yaml` descriptor, suggesting `agents.reviewers` from the build manifests (idempotent: fills gaps, never clobbers); `--upgrade` tops up an older scaffold; `--tidy` archives retired requirements and withdrawn ADRs, cuts repeated citations and compacts the normative documents without changing a rule |
| `/sdd-intake` | Only when you run it: take one idea, an issue or plain text, through research to a design note and draft documents on a branch named for the issue, then stop for you at the spec gate; it pushes nothing and files no issue |
| `/sdd-specify` | The definition layer: capture a capability (`REQ`), write RFC-2119 normative behaviour into the canonical spec (`SPEC §`), and record decisions (`ADR`); assigns identifiers and wires traceability |
| `/sdd-deliver` | The delivery driver: the dispatch gate, `sdd-implementer` workers in sequence on the branch (in parallel only for large tasks with disjoint files, still on the one branch), the per-task gate when `task_review` is on, the first review pass, the pull request as a draft (ready for review only when you ask) |
| `/sdd-close` | The close-out in the pull request: sets the `REQ` to `shipped` (a `SPEC §` is promoted only when you confirm), ticks its acceptance criteria, adds the changelog line, writes the PR body and marks it ready, fixes the small `outside` defects, carries the rest to `docs/backlog.md` there and asks once which suggestions go with them; after you merge, `sdd-pr clean` removes the branch, its worktree and its findings file. It never merges or closes a pull request |
| `/sdd-review` | One review pass over the whole branch, or with `--since-last` over the commits since the last pass: dispatch the reviewers the profile, lane and changed files call for, write their findings into the branch's findings file, and mirror them to the pull request, one comment per pass |
| `/sdd-triage` | Work the open findings: verify each, fix in this branch, flip the lines, mirror to the pull request, and after your review run one re-review of the whole branch when a fix changed code or added a MUST; `--backlog` carries the suggestions and `outside` defects of pull requests merged since the last harvest to `docs/backlog.md` and consolidates it to about 40 lines |
| `/sdd-trace` | The traceability gate: assemble the one-shot context bundle for a `REQ`, and report drift and orphans (the `spec-check` analogue); `--audit` dispatches the isolated whole-tree audit. Report-only |

### Agents

The three reviewers declare no `Write` or `Edit` and return findings-file lines with evidence. `sdd-doc-reviewer` holds only `Read`, `Grep`, and `Glob`, so it is read-only outright. The other two also hold `Bash`, to run tests and, for the conformance reviewer, to remove a guard in a scratch worktree. Because `Bash` can write, not editing is a promise those two keep rather than a limit the host enforces. `sdd-implementer` is the one agent that writes. It declares a denylist rather than an allowlist: `Agent` and `Task` are denied, so it cannot dispatch further agents, and it inherits every other tool the host offers, the repository's MCP servers included.

Claude Code enforces these grants. Cursor's subagent frontmatter carries no tool grant, and a subagent inherits every tool, so on Cursor both the reviewers' no-edit rule and the implementer's no-spawn rule are contracts the agent bodies state, not sandboxes. Cursor's `subagentStart` hook is the enforceable path and is not shipped yet.

| Agent | Purpose |
|---|---|
| `sdd-traceability-auditor` | Context-isolated full-tree scan for traceability drift and orphans, dispatched by `/sdd-trace --audit` |
| `sdd-doc-reviewer` | Reviews the changed document hunks (**not** code) when a normative line, a requirement or an ADR changed: two homes for one rule, a contradiction with a merged document or the code; slips in the branch's own documents come back as a fix list; consistency on the informative profile and the maintenance lane; tidy mode on one commit of `/sdd-scaffold --tidy`; a cheaper model where the host lets a dispatch pick one |
| `sdd-spec-conformance-reviewer` | Judges whether changed code satisfies the binding sentences it cites, clause by clause, running the tests and removing the guard of each new obligation as evidence |
| `sdd-implementer` | Implements one bounded task from a brief: reads the quoted clauses and the maintainer's `Decided` line, writes each test first and proves it can fail for a new obligation, fixes a small defect in its own files, cites `REQ`/`PROBE` ids in test names and its commit message, and returns `En-route findings` |

### The gate

`sdd-check` is the plugin's drift gate: one vendored, standard-library-only Python file. It checks the traceability chain in both directions, lints the prose rules a machine can apply (document kinds, RFC-2119 keyword placement and grammar, single canonical home, repeated citations, archived identifiers still cited, link targets, changelog bullets), regenerates the requirements, specifications, and ADR indexes and the requirement status lines from the map, prints a requirement's context bundle, a cited section and the next free identifier, and tests itself against its own fixtures.

`/sdd-scaffold` copies it into the repository at the descriptor's `check.script` (`scripts/sdd-check.py` by default) and pins the copy's version in `check.version`. The gate refuses to pass when the vendored copy and the pin disagree, so a stale copy cannot keep a build green.

Run it directly with:

- `sdd-check check`
- `sdd-check generate`: rewrite the generated blocks from one source; `--verify` reports without writing
- `sdd-check context <REQ>`: the index row, the record, the canonical section, and any open strand; `sdd-check context <SPEC> §<N> [<part>]`: one cited section, or one named part of it, an outline when it is long
- `sdd-check next-id <series>`: the next free identifier of an area, `REQ` or `ADR`, archived ones counted as taken
- `sdd-check rules-diff <ref>`: per requirement, specification, ADR and constitution section, the keywords, list items, code spans and numbers changed since the merge base
- `sdd-check selftest`

Full contract: [references/sdd-check.md](references/sdd-check.md).

### The review tool

`sdd-pr` (`python3 <plugin root>/tools/sdd-pr.py`, not vendored) keeps a branch's findings file and its pull request in step. Nobody edits the file by hand: `add`, `flip`, `record`, `rename`, `pull`, `post` and `resolve` make every write.

- **`status`:** the file's path, the open counts, `Mergeable: yes|no` and the next command.
- **`start`:** prepares a review pass in one call: the pull request's threads, the lane, each reviewer's hunks, one brief, the dispatch plan. **`scope`** prints the range a pass reads.
- **`pull`, `post`, `resolve`:** mirror findings to and from the inline threads on GitHub or Azure DevOps, one comment per pass holding its counts and the lines that do not block.
- **`harvest`:** carries the open suggestions and `outside` defects of pull requests merged since the backlog's `harvested_through:` watermark to `docs/backlog.md`; `flip --carry` appends this branch's leftovers.
- **`guard`:** removes one guard in a scratch worktree, runs its test there and says whether the test noticed.
- **`clean`:** after the merge, removes the branch, its worktree and its findings file, and refuses while anything would be lost.
- **`brief`:** prints a worker brief with the branch, worktree, worker skills and code index filled in.

With `forge: none`, `status`, `scope` and `harvest`'s re-check work from the file and git alone. Contract: [references/review.md](references/review.md). A program that runs the skills without a person at the keyboard has `ready`, `ask`, `questions`, `start --json`, `start --related` and `add --json`, and the optional `agents.rereview`, `agents.roster` and `backlog: issues` keys; nothing changes for you unless it uses them: [references/headless.md](references/headless.md).

### Hooks

What each hook does on each host: [docs/install.md](docs/install.md#hooks).

- **SessionStart:** detects an SDD repository (`docs/.sdd.yaml`, `docs/specifications/`, or a traceability map) and prints a context line, the available `/sdd-*` surface, and a short orientation: the profile, the plugin version and root and any mismatch with the vendored gate, branch and tree state, the branch's open findings (those outside the change counted apart), and the drift gate's verdict when it is vendored. It also creates `.sdd/`, where the skills write the gate's log and the reviewers' diffs.
- **PostToolUse** *(Claude Code)*: after an edit to a requirement, spec, ADR, or the traceability map, reminds you to keep the traceability chain in sync: `/sdd-trace` to check it, `/sdd-specify`, `/sdd-close`, or the vendored `generate` command to regenerate; on the informative profile only a constitution edit prints one. Cursor's `afterFileEdit` event has no output channel, so there is no reminder on Cursor ([install notes](docs/install.md#cursor)).
- **Stop** *(Claude Code)* / **stop** *(Cursor)*: a one-shot nudge when the session made no commit and leaves uncommitted changes in an SDD repository; the second stop in the same session passes silently. Opt out per repo with `hooks.stop_nudge: false` in `docs/.sdd.yaml`.

### Cursor

`rules/sdd-context.mdc` mirrors the router skill for Cursor; the `.cursor-plugin/plugin.json` manifest declares the shared `skills`, `agents`, and `rules` paths and the Cursor hook config.

## The loop

```text
Constitution → Specify → (Clarify) → Plan → Tasks → Implement → Verify → Close out
```

SDD treats a structured, versioned specification as the authoritative description of a system. This plugin encodes the *spec-anchored* rung, where specs are living, version-controlled contracts, and adds the governance machinery that mainstream toolkits such as GitHub Spec Kit, AWS Kiro, and Tessl leave to the team: stable identifiers, a machine-checked traceability map, and CI that fails on drift. Its job is to keep the specification the contract the code is measured against and the chain `REQ → SPEC § → ADR → code → test` intact from the first requirement to the merged PR.

The rules behind each step, the rigour ladder, and the sources are in the [methodology](references/sdd-methodology.md#2-the-canonical-loop).

## Optional: a general engineering plugin

A general engineering plugin such as superpowers is optional: exploration workflows help before `/sdd-specify`, and this plugin covers everything after that. The router skill `spec-driven-development` states where the seam lies.

## The project descriptor

`/sdd-scaffold` writes `docs/.sdd.yaml`, and every other skill reads it; that is how one plugin serves repositories with different conventions. An excerpt (the full template, with every key, is [references/templates/sdd.yaml](references/templates/sdd.yaml)):

```yaml
sdd:
  profile: formal                   # formal | informative

  req_style: area-prefixed          # area-prefixed | flat-numeric
  req_areas: [FOUND, AUTH, API, DATA]   # only for area-prefixed
  excluded_areas: []                # area-prefixed only; tokens deliberately not areas
  doc_kinds: [requirement, specification, adr, guide, analysis, operations, reference, upstream, constitution]
  default_mode: spec-first          # the mode a specification has when its frontmatter names none

  paths:
    requirements: docs/requirements
    specifications: docs/specifications
    adr: docs/adr
    constitution: docs/architecture.md   # informative profile only
    archive: docs/archive.md      # the archive page a tidy pass writes
  traceability: docs/specifications/traceability.yaml
  forge: auto                       # auto | github | azure-devops | none
  build_entrypoint: make            # make | task | just | npm
  ci_target: ci                     # `make ci`, `task ci`, `npm run ci`
  spec_check_target: spec-check
  ground_truth: "<the authoritative source for this repo's domain facts>"

  check:
    script: scripts/sdd-check.py    # where /sdd-scaffold vendors the gate
    version: "0.25.0"               # must equal the vendored tool's own version
    families: {}                    # per-family error | warn | off overrides — see references/sdd-check.md

  # Delivery parameters. /sdd-deliver and /sdd-review read these instead of asking.
  # Every value here is an EXAMPLE — no model and no reviewer is required by the plugin.
  agents:
    worker_model: inherit           # per-dispatch model override; inherit = no override, or a host model id
    mechanical_worker_model: inherit  # a mechanical task's model (a version bump, a wording fix, a test pin); inherit = worker_model's
    max_parallel_workers: 3
    worktree_per_worker: false      # true: each parallel worker on its own branch and worktree, merged; false: one shared branch
    worker_skills: []               # skills named in the worker's brief, e.g. [go-coding:go-testing]
    reviewers: []                   # this repo's own language reviewers, by agent name; or a map of path patterns to names
    skip: []                        # path patterns no reviewer reads (a vendored corpus, fixture data), e.g. ["testdata/**"]
    task_review: off                # off | on | lane  (off: the first review pass is the gate; lane = on for full and informative, off for maintenance)
```

## Development

Validate locally before opening a pull request:

```bash
./scripts/validate.sh             # manifests, dual-host parity, frontmatter, links, then the hook tests
claude plugin validate .          # manifest + component structure
```

What each check covers and the manual smoke test are in [docs/testing.md](docs/testing.md); component conventions are in [docs/authoring.md](docs/authoring.md); release steps are in [docs/versioning.md](docs/versioning.md).

## Documentation

- [docs/quick-start.md](docs/quick-start.md): one capability from idea to a ready pull request
- [docs/examples.md](docs/examples.md): prompts by use case
- [docs/install.md](docs/install.md): install on both hosts
- [docs/upgrading.md](docs/upgrading.md): moving a repository from an earlier version
- [docs/testing.md](docs/testing.md): validate and dogfood
- [docs/versioning.md](docs/versioning.md): SemVer and release steps
- [docs/authoring.md](docs/authoring.md): skill, agent, and rule authoring conventions
- [references/sdd-methodology.md](references/sdd-methodology.md): the methodology this plugin encodes
- [references/review.md](references/review.md): the findings file, severities, evidence and the forge mirror
- [references/artefact-prose.md](references/artefact-prose.md): the prose rules

## License

[MIT](LICENSE) © 2026 Cadasto B.V.
