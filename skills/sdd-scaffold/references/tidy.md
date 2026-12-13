# `/sdd-scaffold --tidy` — archive the dead, cut the repeated, keep every rule

A tidy pass makes the normative documents cheaper to read without changing what they bind. Text grows
with every delivery: a requirement retired in place, a superseded ADR kept as a stub, a rule restated
beside its home, a paragraph that cites the same section three times. Each one is a file or a hop an agent
pays for on every read. The pass removes them: archive the dead, then cut and compact one document at a
time, each checked. It runs on request, never inside a delivery, so it costs a normal pull request nothing.

`<check.script>`, `sdd-check <cmd>` and `<plugin-root>` mean what they mean in
`skills/sdd-scaffold/SKILL.md`. The rules it applies have one home each: the archive in
[sdd-methodology.md](../../../references/sdd-methodology.md) §6, citations in [artefact-prose.md](../../../references/artefact-prose.md), the
gate's families and `rules-diff` in [sdd-check.md](../../../references/sdd-check.md).

## The contract

**Same rules, fewer words, fewer files.** The pass changes no keyword's force, no status, limit, field
or other value a caller builds against, no condition or exception of a binding sentence, and no § number;
a § it removes keeps its number unused. Every exception is one `rules-diff` line the maintainer approves
by name, and one approved exception makes the pull request full lane
([sdd-methodology.md](../../../references/sdd-methodology.md) §12); without one it is maintenance lane. It never hand-edits a
generated block or a requirement's `status:` or `implementation:` line, and never touches a plan.

## Steps

1. **Start clean.** Read `docs/.sdd.yaml`. A gate not vendored at the plugin's version stops the pass,
   naming `/sdd-scaffold --upgrade`; so does a `sdd-check check` that does not exit 0, since the pass
   cannot tell its own breakage from what was there. Branch from the default branch (`docs/tidy-<date>`);
   `<base>` is that branch point. Record the warning count per family.

2. **Inventory, then ask once.** Report-only; edit nothing yet.
   - **Archive, mechanical:** every record `implementation: retired`, every ADR `superseded` or
     `deprecated`.
   - **Archive, judged:** a live requirement or ADR another one repeats, or one the maintainer names
     obsolete, each with the successor it would name. Code that no longer does what a live document says
     is drift, a lead for the report, never a reason to archive.
   - **Citations:** `sdd-check check --only citations`, counted per document.
   - **Reach:** for each requirement, `sdd-check context <REQ>`; note one whose canonical section sends
     the reader to more than two other documents for the rules it needs. These are leads for the pull
     request; moving a rule between sections is not this pass.

   Show the inventory in one message. The mechanical list proceeds. Ask the maintainer about each judged
   candidate (`AskUserQuestion` where available), with the reason. A confirmed one is first retired by
   `/sdd-specify` (its acceptance folded into the successor, in place), or its ADR marked `superseded by`
   or `deprecated`, one commit each; each is an approved exception. Then it joins the mechanical list.

3. **Archive — one commit.** Move each document on the list to the archive as
   [sdd-methodology.md](../../../references/sdd-methodology.md) §6 *The archive* says, writing the page from
   [templates/archive.md](../../../references/templates/archive.md) when it is missing. Delete a requirement's record, detail
   file and section, and an ADR's file; `sdd-check generate` drops their index rows. A code comment citing
   an archived requirement names its successor instead, or loses the id when nothing replaced it; a test
   name carrying one is listed for the maintainer, never renamed unasked. `sdd-check rules-diff <base>`
   then shows each archived document as gone, with the reason `archived`; any other line is a defect of
   this step. `check` shows no `archive` finding and no new `links` error. Commit:
   `docs(archive): archive <n> retired requirements and <m> withdrawn ADRs`.

4. **Cut and compact — one commit per document,** specifications first, then requirement detail files,
   then ADRs. Same rules in fewer words:
   - each `citations` warning: keep the citation the sentence rests on and cut the rest
     ([artefact-prose.md](../../../references/artefact-prose.md) *One citation per source*);
   - restated upstream or standard text → a citation of it, and only this project's choice written;
   - an example, a reason or a known gap inside a list under a keyword sentence → after the list, or cut;
   - a rule stated in two places → it stays in its home, and the other place links to it;
   - a § that holds only a link → removed, and the links to it pointed at the target;
   - mechanism (an algorithm, a flow, DDL) in an implementation-aligned specification → to its guide, when
     the repository has one;
   - an ADR's text that restates its specification § → the decision and its reason only.

   Before committing, run `sdd-check rules-diff <base>` and give each line for this document a reason
   (`duplicate of §4.2`, `example`, `upstream text, cited`, `moved to §5.1`). A line with no reason is
   restored. A line that changes a rule goes to the maintainer by name (`AskUserQuestion`); it is restored
   unless the answer is yes. Commit: `docs(<kind>): compact <document>`.

   Then review that commit. Write `.sdd/tidy/<short-sha>.md` holding `git show <sha>` for its documents,
   the `rules-diff` lines for them and their reasons, and dispatch `sdd-doc-reviewer` in tidy mode,
   report-only, with a brief naming the checkout, the profile, that file and the plugin's `references/review.md` path. A critical or important
   finding is fixed or the text restored, with the fix list applied, in one follow-up commit before the
   next document; one left open goes to the pull request's open questions.

5. **Close.** `sdd-check generate`, then `sdd-check check`: 0 errors, and no family's warnings above step
   1's except `tree-to-map` lines for the test names step 3 listed; `archive` ends with no finding. Run
   `sdd-check rules-diff <base>` over the whole branch: it exits 1 throughout a tidy pass, and every line
   carries its reason. Push and open the pull request as a draft, as `/sdd-deliver` step 8 does, on the
   maintenance lane unless an exception was approved. Its body: what was archived and retired, the
   warning counts before and after, the `rules-diff` lines with their reasons, the reach and drift leads
   from step 2, and the questions still open. The review is `/sdd-review`.

## Guardrails

- **One document per commit,** so a reviewer and `git revert` each see one document.
- **Never in a delivery branch,** and never two tidy passes at once: the second rewrites the first's
  context.
- **The archive answers one question,** where an id went. A skill, an agent brief or a context bundle that
  reads it for a rule has found a defect: the rule belongs in a live §.
- **Informative profile:** step 3 for ADRs only, step 4 for the constitution and the ADRs; `citations`
  does not run there, so step 4 finds repeated citations by reading.
