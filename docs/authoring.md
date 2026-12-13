# Skill, agent, and rule authoring conventions

This page is for contributors adding or changing a skill, agent, or Cursor rule in this plugin. It is the detailed companion to [AGENTS.md](../AGENTS.md), which is authoritative, and expands on the *how*. The shipped components are the reference examples.

## Naming & layout

- **Components are kebab-case** and namespaced `<plugin>:<component>` (for example `sdd:sdd-specify`). A component's frontmatter `name` MUST equal its directory (skills) or filename stem (agents); `scripts/validate.py` enforces this.
- `skills/<name>/SKILL.md` (includes user-invoked slash commands) · `agents/<name>.md` · `rules/<name>.mdc`. The legacy `commands/<name>.md` layout is not used.
- **References come in two tiers.** Top-level `references/` holds what more than one component reads (the methodology, the schemas, `review.md`, the scaffold templates). `skills/<name>/references/` holds what only that skill reads: a mode (`--upgrade`, `--tidy`, `--backlog`) or a branch most runs skip (a parallel wave, the per-task gate). A file moves up when a second component cites it.
- Skill/command prefix is `sdd-`; the awareness skill is `spec-driven-development` (kept distinct from the plugin name `sdd` to avoid a `sdd:sdd` collision).
- **`tools/` holds the two shipped programs, not another skill, agent, or rule.** Each is a single, executable, standard-library-only Python file (3.11+): `tools/sdd-check.py`, the gate `/sdd-scaffold` copies into a consuming repository, and `tools/sdd-pr.py`, the findings file's forge mirror, run from the plugin root and never vendored. Every forge call in `sdd-pr` goes through one `run_cli()` the tests replace. Their unit tests live in `tools/tests/` (`unittest`, no pytest). `scripts/` is this repository's own validation and never imports them: read them as text or shell out to them, the way a consuming repository would.

## Skill vs agent vs rule

- **Skill (auto-invoked router):** `spec-driven-development`, with an always-on `description` only, routes intent. Keep its body lean.
- **Skill (loop or lifecycle):** each `sdd-*` skill owns one stage or one artefact lifecycle. They carry `argument-hint` + `allowed-tools` so they are both auto-invoked on intent and user-invocable as `/sdd-*`. Bodies are imperative, checklist-driven, and cite `references/` rather than restating rules.
- **Agent:** a context-isolated specialist. Three are report-only (`sdd-traceability-auditor`, `sdd-doc-reviewer`, `sdd-spec-conformance-reviewer`) and one, `sdd-implementer`, mutates within its brief.
  - Declare the grant with `tools:` (an allowlist) or `disallowedTools:` (a denylist over everything the host offers, MCP servers included), never `allowed-tools:`. In an agent that key is silently ignored and the agent inherits *all* tools.
  - Write the `description` in the prose-summary form: open with the trigger condition ("Use this agent when…"), name 2–4 trigger scenarios, and end with a "See *When to invoke* in the agent body" pointer. Put the worked scenarios in a `When to invoke` body section, not an `<example>` block in the frontmatter.
  - The body is the agent's system prompt: open it in the second person ("You are a report-only specialist that…"), then continue in the imperative.
  - Call an agent read-only only when its grant really is. `Bash` writes (`sed -i`, a redirect), so an agent holding it is report-only, and its body should say that no-edit is a contract it keeps rather than a sandbox.
  - A worker agent is kept from spawning workers by denying `Agent` (and its older name `Task`) through `disallowedTools:`, which leaves every other tool reachable; the reviewers keep allowlists because their no-edit contract matters more than reach. Do not move the worker to an allowlist.
  - The three reviewers share the *Rules every finding meets* heading and one *Output format* (findings-file lines with evidence), both owned by `references/review.md`. The auditor's rules drop the range and `outside`, as it reads the whole tree; change the two other reviewers' rules together, and the auditor's to match where the rule applies to it.
  - Both grants are Claude Code fields. Cursor subagents inherit every tool, so on Cursor the same rules hold as contracts stated in the body; write the body so it stands alone.
- **Cursor rule:** a Cursor-only `.mdc` with `description` / `globs` / `alwaysApply` mirroring the router. See `rules/sdd-context.mdc`.

## The `description` (the trigger)

For skills the `description` is always-on metadata. Keep it lean and in the third person: *what + scope*, 3–5 representative triggers ("This skill should be used when…"), and a short "Not for …" anti-trigger that disambiguates it from the neighbouring skills. Name the pair a reader would otherwise confuse (for example `sdd-specify` vs `sdd-deliver`, or `sdd-review` vs `sdd-triage`).

**YAML gotcha:** a `description` value with an unquoted `: ` (colon-space) makes a real YAML parser read it as a nested mapping, so the component loads with *empty* metadata (every field silently dropped). `claude plugin validate` catches this, and `scripts/validate.py` guards against it too. Reword or quote the value.

## Body

- **Link a reference relative to the skill's folder**, `[review.md § Severity](../../references/review.md#severity)`, never by a bare `references/…` path, which Claude Code reads against the skill's base directory; `scripts/validate.py` checks every link and anchor.
- **Keep the main path in `SKILL.md`, and a branch most runs skip in the skill's `references/`.** A step that every run takes stays in the body; a mode, or a path behind a descriptor switch that is off by default, becomes one line that names its condition and links the file, which says at its top when to read it. A file every run must open is no saving: leave that text in the body. Aim for 1,000 words or fewer per `SKILL.md`.
- **One rule, one home.** When a reference, a template's placeholders or the brief already state a rule, the skill links it and does not repeat it.
- **Cite the methodology; don't re-derive it.** The single source of truth for the rules is `references/sdd-methodology.md` (and `references/traceability-schema.md` for the machine-readable formats). A skill body states *its* procedure and points at the canonical reference for the *why*, which keeps skills lean and the rules in one place.
- **Operate on Markdown, not source code.** The `sdd-*` skills operate on documents; the one component that touches source is the `sdd-implementer` agent, and only inside the files its brief names. The skills read and write docs, the requirements index, the traceability map, and `AGENTS.md`. They are language-agnostic by construction and **read `docs/.sdd.yaml` first** rather than hard-coding paths or identifier styles.
- **Enforce boundaries; don't invent rules.** A skill keeps document kinds separate, identifiers stable, and the chain intact. It never adds a normative rule that isn't already in a spec.
- **Verification is part of the skill.** A skill that lands an artefact runs (or instructs the agent to run) the relevant gate before claiming done.
- **Name no forge CLI.** A skill, agent, template or hook reaches the pull request through `sdd-pr`, never `gh` or `az` directly; `scripts/validate.py` fails a file that does.
- **Stay within the word budget.** Every skill, and each file on the review and delivery path, has a budget in `scripts/validate.py` (`WORD_BUDGETS`); a change that needs more words raises the number in the same pull request, with the maintainer's yes.
- **Retired vocabulary stays retired.** `RETIRED_TERMS` in `scripts/validate.py` lists the words the ledger, the plan lifecycle and the archive skill used; only the changelog, the upgrade documents and the gate that reports the retired keys may name them.

## Public-safety constraint

This repo may be published. Author all content as **general-purpose, language-agnostic SDD tooling**. Do **not** name specific internal or consumer repositories, reproduce absolute filesystem paths, or embed organisation-private project details. Ground claims in the public methodology lineage (Spec Kit, Kiro, the Thoughtworks rigour ladder, RFC-2119); see the Sources section of `references/sdd-methodology.md`.

## Dual-host parity

Skills, agents, and rules are shared by both hosts. The **Cursor** manifest (`.cursor-plugin/plugin.json`) declares each component path; **Claude** discovers the default folders automatically. Keep the two manifests' `name`/`version`/`description`/`author`/`license`/`repository`/`keywords` identical (`scripts/validate.py` checks parity), and keep the Cursor hook commands **workspace-relative** (`bash hooks/session-start.sh`), never `${CLAUDE_PLUGIN_ROOT}` (a Claude-Code-only variable).

## Before committing

Run `./scripts/validate.sh` and `claude plugin validate .`, then test triggering locally; see [testing.md](testing.md). When adding or renaming a component, sync **AGENTS.md**, **README.md**, **CHANGELOG.md**, the Cursor rule **`rules/sdd-context.mdc`**, and the `/sdd-*` list in **`hooks/session-start.sh`** in lockstep.

Then run the **disclosure grep**: search the working tree, `CHANGELOG.md`, and this branch's commit messages for internal or consumer repository names, absolute local paths, organisation-private project details, and private issue references. This repository may be published, so the check covers the commit history too, not just the files.
