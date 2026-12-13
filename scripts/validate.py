#!/usr/bin/env python3
"""Validate this plugin's manifests and skill/agent/command frontmatter.

This is a single-plugin repository (the plugin lives at the repo root), supporting
both Claude Code (``.claude-plugin/plugin.json``) and Cursor (``.cursor-plugin/plugin.json``).
Checks:
  * both manifests parse as JSON and carry the required fields;
  * dual-host parity (name/version/description/author/license/repository/keywords agree across manifests);
  * every component path declared in a manifest exists inside the plugin dir;
  * kebab-case directory/file names for skills, agents, commands, and rules;
  * hook-config JSON validity when present;
  * SKILL.md / agent / command frontmatter — required keys, and ``name`` matching the
    directory/filename. Agents MUST declare a grant — ``tools:`` (allowlist) or
    ``disallowedTools:`` (denylist) — and never the ``allowed-tools`` key, which Claude Code
    silently ignores so the agent inherits *all* tools (both flagged as errors);
  * every relative link in a ``*.md`` file resolves, and a ``#fragment`` on a ``.md`` target
    resolves to a heading slug or an explicit anchor; a template's links are checked where
    ``sdd-scaffold`` writes it, on each profile, not where it is stored here;
  * retired vocabulary does not reappear in any git-tracked file outside ``CHANGELOG.md`` and
    ``docs/upgrading.md``;
  * the vendored gate's version, the template's pinned ``check.version``, and both manifests'
    ``version`` agree, and the gate script is executable.

This plugin has no MCP backend, so there is intentionally no ``.mcp.json`` check.

Dependency-free (stdlib only) so the ``scripts/validate.sh`` soft-skip is the *only*
reason it wouldn't run. Usage: python3 scripts/validate.py   (from the repo root)
"""
import json
import posixpath
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
errors = []

PLUGIN_NAME_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$")
KEBAB_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
# Component-path fields a manifest may declare (Cursor lists them explicitly). No
# `mcpServers` — this plugin bundles no MCP server.
MANIFEST_PATH_FIELDS = ("logo", "rules", "skills", "agents", "commands", "hooks")
# Fields that must agree across the Claude and Cursor manifests.
SYNCED_FIELDS = ("name", "version", "description", "author", "license", "repository", "keywords")


def err(msg):
    errors.append(msg)


def load_json(path: Path, label: str):
    try:
        return json.loads(path.read_text())
    except Exception as e:
        err(f"{path.relative_to(ROOT)}: cannot parse JSON ({label}): {e}")
        return None


def check_kebab(name: str, label: str):
    if not KEBAB_RE.match(name):
        err(f"{label}: name '{name}' is not kebab-case")


def check_frontmatter_scalars(front: str, rel: str):
    """Stdlib-only guard for the most common frontmatter YAML breakage: an unquoted scalar
    value containing a ': ' (colon-space) or ' #', which a real YAML parser reads as a nested
    mapping / comment — so at runtime the component loads with EMPTY metadata (every field
    silently dropped). This is NOT a full YAML parser (`claude plugin validate` does that); it
    exists because CI runs only this Python validator, so this class of error must fail here too."""
    for line in front.splitlines():
        m = re.match(r"^([A-Za-z0-9_-]+):\s(.+)$", line)
        if not m:
            continue
        value = m.group(2).strip()
        if value[:1] in ('"', "'", "[", "{", "|", ">", "&", "*", "#"):
            continue  # quoted or structured — trust the author / real parser
        if ": " in value:
            err(f"{rel}: frontmatter '{m.group(1)}' has an unquoted ': ' in its value — "
                f"quote the value or YAML parses it as a nested mapping (metadata silently dropped)")
        if " #" in value:
            err(f"{rel}: frontmatter '{m.group(1)}' has an unquoted ' #' in its value — quote the value")


def validate_skills():
    skills_dir = ROOT / "skills"
    if not skills_dir.is_dir():
        return
    for skill_dir in sorted(d for d in skills_dir.iterdir() if d.is_dir()):
        check_kebab(skill_dir.name, f"skills/{skill_dir.name}")
        skill_md = skill_dir / "SKILL.md"
        rel = skill_md.relative_to(ROOT)
        if not skill_md.is_file():
            err(f"{rel}: missing SKILL.md")
            continue
        m = re.match(r"\A---\n(.*?)\n---\n", skill_md.read_text(), re.DOTALL)
        if not m:
            err(f"{rel}: missing YAML frontmatter")
            continue
        front = m.group(1)
        check_frontmatter_scalars(front, str(rel))
        for field in ("name", "description"):
            if not re.search(rf"^{field}:", front, re.MULTILINE):
                err(f"{rel}: frontmatter missing '{field}'")
        fm_name = re.search(r"^name:\s*(\S+)", front, re.MULTILINE)
        if fm_name and fm_name.group(1) != skill_dir.name:
            err(f"{rel}: frontmatter name '{fm_name.group(1)}' != directory '{skill_dir.name}'")


def validate_md_components(subdir: str, *, require_name: bool, is_agent: bool = False):
    """Validate flat .md components (agents/, commands/): kebab-case filename, frontmatter
    present with the required fields, and any `name` matching the filename stem. Non-recursive,
    so nested material is intentionally skipped (shared command references live in top-level
    references/). Agents are additionally checked for a declared grant and the `allowed-tools` foot-gun."""
    comp_dir = ROOT / subdir
    if not comp_dir.is_dir():
        return
    for md in sorted(comp_dir.glob("*.md")):
        rel = md.relative_to(ROOT)
        check_kebab(md.stem, str(rel))
        m = re.match(r"\A---\n(.*?)\n---\n", md.read_text(), re.DOTALL)
        if not m:
            err(f"{rel}: missing YAML frontmatter")
            continue
        front = m.group(1)
        check_frontmatter_scalars(front, str(rel))
        for field in (("name", "description") if require_name else ("description",)):
            if not re.search(rf"^{field}:", front, re.MULTILINE):
                err(f"{rel}: frontmatter missing '{field}'")
        fm_name = re.search(r"^name:\s*(\S+)", front, re.MULTILINE)
        if fm_name and fm_name.group(1) != md.stem:
            err(f"{rel}: frontmatter name '{fm_name.group(1)}' != filename '{md.stem}'")
        if is_agent and re.search("^" + re.escape(ALLOWED_TOOLS_TERM), front, re.MULTILINE):
            err(f"{rel}: agents declare a grant with 'tools:' or 'disallowedTools:', never "
                f"the 'allowed-tools' key (it is silently ignored, so the agent inherits ALL tools)")
        if is_agent and not re.search(r"^(tools|disallowedTools):", front, re.MULTILINE):
            err(f"{rel}: agents must declare a tool grant — 'tools:' (allowlist) or "
                f"'disallowedTools:' (denylist); with neither, the grant is implicit")


def validate_rules():
    """Cursor rule files (rules/*.mdc): kebab-case filename plus a `description` in
    frontmatter. Rules carry their own frontmatter contract (description/alwaysApply/globs)."""
    rules_dir = ROOT / "rules"
    if not rules_dir.is_dir():
        return
    for rule in sorted(rules_dir.glob("*.mdc")):
        rel = rule.relative_to(ROOT)
        check_kebab(rule.stem, str(rel))
        m = re.match(r"\A---\n(.*?)\n---\n", rule.read_text(), re.DOTALL)
        if not m:
            err(f"{rel}: missing YAML frontmatter")
            continue
        check_frontmatter_scalars(m.group(1), str(rel))
        if not re.search(r"^description:", m.group(1), re.MULTILINE):
            err(f"{rel}: frontmatter missing 'description'")


def validate_manifest_paths(manifest: dict, label: str):
    for field in MANIFEST_PATH_FIELDS:
        value = manifest.get(field)
        if value is None:
            continue
        paths = [value] if isinstance(value, str) else value if isinstance(value, list) else []
        for path_value in paths:
            if not isinstance(path_value, str) or path_value.startswith(("http://", "https://")):
                continue
            resolved = (ROOT / path_value).resolve()
            try:
                resolved.relative_to(ROOT.resolve())
            except ValueError:
                err(f"{label}: {field} path '{path_value}' escapes the plugin directory")
                continue
            if not resolved.exists():
                err(f"{label}: {field} references missing path '{path_value}'")


def validate_json_file(path: Path, label: str):
    if path.is_file():
        load_json(path, label)


def validate_hook_scripts():
    """Every shell script under hooks/ must be executable: both hook configs invoke them by path,
    and a script without the execute bit fails silently at session start."""
    for sh in sorted((ROOT / "hooks").glob("*.sh")):
        if not sh.stat().st_mode & 0o111:
            err(f"{sh.relative_to(ROOT)}: hook script is not executable (chmod +x)")


# Directories the link and retired-vocabulary scans below skip: version control internals, this
# plan's own gitignored working area, a JS-tooling convention this repo doesn't use, and compiled
# Python caches (never text, never worth opening).
SCAN_EXCLUDE_DIR_NAMES = {".git", ".superpowers", "node_modules", "__pycache__"}

# references/templates/ holds documents `sdd-scaffold` copies into a consuming repo's docs/ tree;
# their relative links resolve from THAT destination, not from where this repository stores the
# template — e.g. `ai-workflow.md` links `../AGENTS.md`, correct once scaffolded to
# `docs/ai-workflow.md`, dead here. validate_template_links() checks them against the scaffolded
# trees instead, so validate_links() skips the directory rather than mis-flagging it.
TEMPLATES_DIR = ROOT / "references" / "templates"

FENCE_RE = re.compile(r"```.*?```", re.DOTALL)
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)")
HEADING_RE = re.compile(r"^(?:#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$", re.MULTILINE)
ANCHOR_RE = re.compile(r'<a\s[^>]*(?:id|name)="([^"]+)"', re.IGNORECASE)


def _scanned_files(pattern):
    """Every file under ROOT matching `pattern`, skipping SCAN_EXCLUDE_DIR_NAMES."""
    for p in sorted(ROOT.rglob(pattern)):
        if not p.is_file():
            continue
        if set(p.relative_to(ROOT).parts) & SCAN_EXCLUDE_DIR_NAMES:
            continue
        yield p


def _tracked_files(pattern):
    """Every git-tracked file under ROOT whose name matches `pattern` (e.g. `"*.md"` or `"*"`),
    skipping SCAN_EXCLUDE_DIR_NAMES. `.gitignore` deliberately excludes local working areas
    (e.g. docs/plans/ drafts) that a filesystem walk would otherwise pick up; tracked files are
    what actually ships. Falls back to _scanned_files(), with a printed note, when git itself is
    unavailable — the check keeps running rather than going silent."""
    try:
        out = subprocess.run(
            ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError) as e:
        print(f"NOTE: 'git ls-files' unavailable ({e}); scanning the filesystem instead — "
              f"untracked files may be included", file=sys.stderr)
        yield from _scanned_files(pattern)
        return
    for name in out.decode().split("\0"):
        if not name:
            continue
        if set(Path(name).parts) & SCAN_EXCLUDE_DIR_NAMES:
            continue
        if not Path(name).match(pattern):
            continue
        p = ROOT / name
        if p.is_file():
            yield p


def _github_slug(heading: str) -> str:
    """The GitHub heading-anchor rule this project documents in references/sdd-check.md, mirrored
    character-for-character from tools/sdd-check.py's slugify(): lower-case; keep a character
    only when it is alphanumeric (Unicode-aware — 'café' and '中文' keep their letters) or one of
    space/hyphen/underscore; spaces to hyphens; no run-collapsing. Kept local, not imported — the
    tool that also implements this is a vendorable artefact — so tools/tests/ pins the two
    functions to agreement."""
    kept = []
    for char in heading.strip().lower():
        if char.isalnum() or char in " -_":
            kept.append(char)
    return "".join(kept).replace(" ", "-")


def _strip_fences(text: str) -> str:
    """Blank fenced code blocks. Shared by validate_links() (link-target extraction) and
    _anchors_in() (heading/anchor collection) so a heading-shaped line or comment inside a
    fenced example is never offered as a link target by one path and a real anchor by the
    other — matching tools/sdd-check.py's headings(), which is fence-aware the same way."""
    return FENCE_RE.sub("", text)


def _anchors_in(path: Path):
    """Heading slugs and explicit `<a id=…>` / `<a name=…>` anchors available as link targets
    inside one Markdown file. Fenced code is stripped first (see _strip_fences) so a fenced
    example's contents can never be mistaken for a real heading."""
    try:
        text = path.read_text()
    except OSError:
        return None
    text = _strip_fences(text)
    slugs = {_github_slug(m.group(1)) for m in HEADING_RE.finditer(text)}
    slugs.update(m.group(1) for m in ANCHOR_RE.finditer(text))
    return slugs


def _link_target(raw: str) -> str:
    """A link's target without an optional `"title"` after the URL, and unwrapped from `<...>`."""
    return re.split(r'\s+["\']', raw.strip(), maxsplit=1)[0].strip().strip("<>")


def validate_links():
    """Every relative link target in a `*.md` file must exist; a `#fragment` on a `.md` target
    must resolve to a heading slug or an explicit anchor in that file. Fenced code is skipped for
    both link targets and anchors (see _strip_fences); inline code is additionally skipped for
    link targets, so a code sample's literal `[...]( ...)` text is never mistaken for a real
    link. A leading `/` is treated as repository-root-relative (what a reader and the forge both
    do), not filesystem-root-relative. External (http(s)/mailto/tel) links are out of scope, and
    so — not yet checked — are reference-style `[text][ref]` links, angle-bracket autolinks, and
    URL-encoded (`%xx`) targets. references/templates/ is excluded — see TEMPLATES_DIR above for
    why."""
    anchor_cache = {}

    for md in _scanned_files("*.md"):
        if TEMPLATES_DIR in md.parents:
            continue
        rel = md.relative_to(ROOT)
        text = INLINE_CODE_RE.sub("", _strip_fences(md.read_text()))
        for m in LINK_RE.finditer(text):
            target = _link_target(m.group(1))
            if not target or target.startswith(("http://", "https://", "mailto:", "tel:")):
                continue
            path_part, _, frag = target.partition("#")
            if path_part == "":
                dest = md
            elif path_part.startswith("/"):
                dest = (ROOT / path_part.lstrip("/")).resolve()
            else:
                dest = (md.parent / path_part).resolve()
            try:
                dest_label = dest.relative_to(ROOT)
            except ValueError:
                dest_label = dest
            if not dest.exists():
                err(f"{rel}: link target '{target}' does not exist (resolves to {dest_label})")
                continue
            if frag and dest.suffix == ".md":
                if dest not in anchor_cache:
                    anchor_cache[dest] = _anchors_in(dest)
                slugs = anchor_cache[dest]
                if slugs is not None and frag not in slugs:
                    err(f"{rel}: link '{target}' — fragment '#{frag}' matches no heading or "
                        f"anchor in {dest_label}")


# Where `/sdd-scaffold` writes each template, per profile (its steps 3 and 3c); None is a file it
# writes from no template file. The gate's `links` family reads AGENTS.md and the docs tree, so a
# link dead in either tree fails the consuming repository's first check.
_SCAFFOLD_BOTH = {
    "AGENTS.md": "AGENTS.md",
    "CHANGELOG.md": None,
    ".github/PULL_REQUEST_TEMPLATE.md": None,
    "docs/.sdd.yaml": "sdd.yaml",
    "docs/development-process.md": "development-process.md",
    "docs/ai-workflow.md": "ai-workflow.md",
    "docs/ci.md": "ci.md",
    "docs/specifications/README.md": "specifications-README.md",
    "docs/specifications/_template.md": "specification.md",
    "docs/adr/README.md": "adr-README.md",
    "docs/adr/_template.md": "adr.md",
}
SCAFFOLD_TREES = {
    "formal": {**_SCAFFOLD_BOTH, "docs/requirements/README.md": "requirements-README.md",
               "docs/requirements/_template.md": "requirement.md",
               "docs/specifications/traceability.yaml": "traceability.yaml"},
    "informative": {**_SCAFFOLD_BOTH, "docs/architecture.md": "constitution.md"},
}
# Templates the skills read from the plugin at dispatch, authoring or tidy time; the scaffold writes none.
NOT_SCAFFOLDED = {"brief.md", "task-review.md", "gap-draft.md", "archive.md"}


def validate_template_links():
    """Each template's relative links, fragments included, resolve inside the tree `/sdd-scaffold`
    writes, on each profile; every Markdown template is in a tree or in NOT_SCAFFOLDED."""
    placed = {name for tree in SCAFFOLD_TREES.values() for name in tree.values() if name}
    for path in sorted(TEMPLATES_DIR.glob("*.md")):
        if path.name not in placed | NOT_SCAFFOLDED:
            err(f"references/templates/{path.name}: in no SCAFFOLD_TREES entry and not in NOT_SCAFFOLDED")
    for profile, tree in SCAFFOLD_TREES.items():
        for dest, name in tree.items():
            if not name or not name.endswith(".md"):
                continue
            source = TEMPLATES_DIR / name
            if not source.is_file():
                err(f"references/templates/{name}: missing, though the scaffold writes it to {dest}")
                continue
            text = INLINE_CODE_RE.sub("", _strip_fences(source.read_text()))
            for m in LINK_RE.finditer(text):
                target = _link_target(m.group(1))
                if not target or target.startswith(("http://", "https://", "mailto:", "tel:")):
                    continue
                path_part, _, frag = target.partition("#")
                resolved = posixpath.normpath(posixpath.join(posixpath.dirname(dest), path_part)) if path_part else dest
                if resolved not in tree:
                    err(f"references/templates/{name}: link '{target}' is dead in a scaffolded "
                        f"{profile} repository ({dest})")
                    continue
                linked = tree[resolved]
                if frag and linked and linked.endswith(".md"):
                    slugs = _anchors_in(TEMPLATES_DIR / linked)
                    if slugs is not None and frag not in slugs:
                        err(f"references/templates/{name}: link '{target}' — fragment '#{frag}' matches "
                            f"no heading or anchor in {linked}")


def _retired(*parts: str) -> str:
    """Join a retired term from parts. RETIRED_TERMS below never spells a full retired term as
    one contiguous literal, because this file is itself scanned for retired vocabulary and is
    not on the exemption list — a literal here would trip the check on its own source. Each
    part stays plainly readable; add a new term the same way, split anywhere between two parts."""
    return "".join(parts)


# Vocabulary the lean redesign retired. A past rename is legitimately still named in the
# changelog and the upgrading guide; anywhere else it is a document that never got updated.
RETIRED_TERMS = (
    _retired("plans", "_archive"),
    _retired("sdd-with-", "superpowers"),
    _retired("docs/superpowers", "/"),
    _retired("Definition of ", "Ready"),
    _retired("Definition of ", "Done"),
    _retired("allowed-tools", ":"),
    _retired("not yet ", "enforced"),
    _retired("sdd-", "finalize"),
    _retired("Review ", "ledger"),
    _retired("review ", "ledger"),
    _retired("round ", "0"),
    _retired("carried ", "from"),
    _retired("completion ", "accounting"),
    _retired("Deferred ", "table"),
    _retired(".sdd/", "reviewers"),
    _retired("Claim: ", "session"),
    _retired("fixed", "@"),
    _retired("sweep the ", "axis"),
    _retired("--from ", "F"),
    _retired("sdd-", "archive"),
    _retired("paths.", "plans"),
    _retired("templates/", "plan.md"),
    _retired("should-", "fix"),
    _retired("block", "er"),
)
ALLOWED_TOOLS_TERM = RETIRED_TERMS[5]  # the retired frontmatter key, also checked directly in agents/
# CHANGELOG.md, docs/upgrading.md and the upgrade procedure legitimately name a past rename, and the
# gate, its contract and its tests name the retired descriptor keys they report; nothing else may
# reuse this vocabulary, including this script itself — RETIRED_TERMS is built from parts above
# precisely so a self-referential exemption is unnecessary.
RETIRED_VOCAB_EXEMPT_FILES = {
    "CHANGELOG.md",
    "docs/upgrading.md",
    "skills/sdd-scaffold/references/upgrade.md",
    "references/sdd-check.md",
    "tools/sdd-check.py",
    "tools/tests/test_sdd_check.py",
}


def validate_retired_vocabulary():
    """None of RETIRED_TERMS may appear in any git-tracked file outside
    RETIRED_VOCAB_EXEMPT_FILES. The 'allowed-tools' key is scoped to agents/ — that is where it is a
    foot-gun, and validate_md_components() already flags it there; this repeats the term list
    for one shared exemption rule, not the check."""
    for path in _tracked_files("*"):
        rel = str(path.relative_to(ROOT))
        if rel in RETIRED_VOCAB_EXEMPT_FILES:
            continue
        try:
            text = path.read_text()
        except (OSError, UnicodeDecodeError):
            continue
        for term in RETIRED_TERMS:
            if term == ALLOWED_TOOLS_TERM and not rel.startswith("agents/"):
                continue
            if term in text:
                err(f"{rel}: retired term {term!r} — see docs/upgrading.md")


# Word budgets for every skill and for the review and delivery path. Prose grows one reasonable
# sentence at a time; a budget the validator enforces is what stops it. A change that needs more words raises
# the number here, in the same pull request, with the maintainer's yes.
WORD_BUDGETS = {
    "skills/sdd-review/SKILL.md": 875,
    "skills/sdd-triage/SKILL.md": 1000,
    "skills/sdd-deliver/SKILL.md": 1250,
    "skills/sdd-close/SKILL.md": 920,
    "skills/sdd-scaffold/SKILL.md": 1000,
    "skills/sdd-scaffold/references/tidy.md": 1100,
    "skills/sdd-scaffold/references/upgrade.md": 1370,
    "skills/sdd-scaffold/references/build-wiring.md": 190,
    "skills/sdd-deliver/references/parallel-waves.md": 265,
    "skills/sdd-deliver/references/task-gate.md": 160,
    "skills/sdd-triage/references/backlog.md": 145,
    "skills/sdd-specify/SKILL.md": 991,
    "skills/sdd-trace/SKILL.md": 430,
    "skills/sdd-intake/SKILL.md": 705,
    "skills/spec-driven-development/SKILL.md": 700,
    "references/review.md": 3250,
    "references/artefact-prose.md": 850,
    "agents/sdd-doc-reviewer.md": 1265,
    "agents/sdd-spec-conformance-reviewer.md": 1010,
    "agents/sdd-traceability-auditor.md": 745,
    "agents/sdd-implementer.md": 1395,
    "references/templates/ai-workflow.md": 1248,
    "references/templates/brief.md": 536,
    "references/templates/task-review.md": 215,
    "references/templates/development-process.md": 1259,
}


def validate_word_budgets():
    """Each budgeted file stays at or under its word count (whitespace-split, like `wc -w`)."""
    for rel, budget in WORD_BUDGETS.items():
        path = ROOT / rel
        if not path.exists():
            err(f"{rel}: budgeted file is missing")
            continue
        words = len(path.read_text().split())
        if words > budget:
            err(f"{rel}: {words} words, budget {budget} — cut, or raise the budget with the maintainer's yes")


# Skills, agents, templates and hooks never call a forge CLI directly: sdd-pr's backends do, and the
# docs that say which CLI a backend needs. The pattern is built from parts, like RETIRED_TERMS, so
# this file does not trip its own check.
FORGE_CLI_RE = re.compile("g" + r"h (pr|api|repo)\b|a" + r"z (repos|devops)\b")
FORGE_CLI_EXEMPT = ("tools/", "docs/install.md", "references/review.md", "CHANGELOG.md")


def validate_forge_neutrality():
    """No tracked file outside FORGE_CLI_EXEMPT names a forge CLI command."""
    for path in _tracked_files("*"):
        rel = str(path.relative_to(ROOT))
        if rel.startswith(FORGE_CLI_EXEMPT):
            continue
        try:
            text = path.read_text()
        except (OSError, UnicodeDecodeError):
            continue
        m = FORGE_CLI_RE.search(text)
        if m:
            err(f"{rel}: names the forge CLI ({m.group(0)!r}) — go through sdd-pr (references/review.md § The tool)")


def _yaml_child_block(text: str, key: str) -> str:
    """The indented body of a top-level `key:` block in a simple YAML document: every line more
    indented than `key:` itself, stopping at the first line that dedents back to `key:`'s own
    indent or less. Not a YAML parser — just enough to scope a search to one block instead of
    the whole file, the same trick hooks/session-start.sh's desc_get() uses with awk."""
    block_indent = None
    body = []
    in_block = False
    for line in text.split("\n"):
        if not in_block:
            m = re.match(rf"^([ \t]*){re.escape(key)}:", line)
            if m:
                block_indent = len(m.group(1))
                in_block = True
            continue
        if not line.strip():
            body.append(line)
            continue
        indent = len(line) - len(line.lstrip(" \t"))
        if indent <= block_indent:
            break
        body.append(line)
    return "\n".join(body)


def validate_descriptor_defaults():
    """The descriptor template, the schema's copy of it and the README's agree on the default the methodology
    relies on: `task_review: off` (review.md § Passes: the first review pass is the gate)."""
    for rel in ("references/templates/sdd.yaml", "references/traceability-schema.md", "README.md"):
        path = ROOT / rel
        if not path.is_file():
            err(f"missing {rel}")
            continue
        m = re.search(r"^\s*task_review:\s*(\S+)", path.read_text(), re.MULTILINE)
        if not m:
            err(f"{rel}: no task_review line to pin the default on")
        elif m.group(1) != "off":
            err(f"{rel}: task_review defaults to {m.group(1)!r}; the methodology's default is 'off'")


def validate_tool_version(manifests):
    """The vendored gate's and sdd-pr's own __version__, the template's pinned check.version, and both
    manifests' version must all agree — drift here means the wrong gate ships with the plugin.
    Read as text, never imported: tools/sdd-check.py is a vendorable artefact."""
    versions = {}

    for tool in ("sdd-check.py", "sdd-pr.py"):
        tool_path = ROOT / "tools" / tool
        if tool_path.is_file():
            m = re.search(r'^__version__\s*=\s*"([^"]+)"', tool_path.read_text(), re.MULTILINE)
            if m:
                versions[f"tools/{tool}"] = m.group(1)
            else:
                err(f"tools/{tool}: no __version__ = \"...\" assignment found")
            if not tool_path.stat().st_mode & 0o111:
                err(f"tools/{tool}: not executable (chmod +x)")
        else:
            err(f"missing tools/{tool}")

    template_path = ROOT / "references" / "templates" / "sdd.yaml"
    if template_path.is_file():
        check_block = _yaml_child_block(template_path.read_text(), "check")
        m = re.search(r'^\s*version:\s*"([^"]+)"', check_block, re.MULTILINE)
        if m:
            versions["references/templates/sdd.yaml (check.version)"] = m.group(1)
        else:
            err("references/templates/sdd.yaml: no check.version found")
    else:
        err("missing references/templates/sdd.yaml")

    for subdir in (".claude-plugin", ".cursor-plugin"):
        data = manifests.get(subdir)
        if data and data.get("version"):
            versions[f"{subdir}/plugin.json (version)"] = data["version"]

    if len(set(versions.values())) > 1:
        detail = ", ".join(f"{k}={v}" for k, v in versions.items())
        err(f"version disagreement across the gate, the template pin, and the manifests: {detail}")


def main():
    manifests = {}
    for subdir, label in ((".claude-plugin", "Claude manifest"), (".cursor-plugin", "Cursor manifest")):
        manifest_path = ROOT / subdir / "plugin.json"
        if not manifest_path.is_file():
            err(f"missing {manifest_path.relative_to(ROOT)}")
            continue
        data = load_json(manifest_path, label)
        if data is None:
            continue
        manifests[subdir] = data

        name = data.get("name")
        if not name or not PLUGIN_NAME_RE.match(name):
            err(f"{label}: 'name' must be lowercase alphanumerics, hyphens, and periods")
        for field in ("name", "version", "description"):
            if not data.get(field):
                err(f"{label}: required field '{field}' is missing or empty")
        validate_manifest_paths(data, label)

    # Cross-manifest agreement (dual-host parity).
    if len(manifests) == 2:
        claude, cursor = manifests[".claude-plugin"], manifests[".cursor-plugin"]
        for field in SYNCED_FIELDS:
            if claude.get(field) != cursor.get(field):
                err(f"manifests disagree on '{field}': "
                    f"claude={claude.get(field)!r} cursor={cursor.get(field)!r}")

    # Hook configs must be valid JSON when present.
    validate_json_file(ROOT / "hooks" / "hooks.json", "Claude hooks")
    validate_json_file(ROOT / "hooks" / "cursor-hooks.json", "Cursor hooks")
    validate_hook_scripts()

    validate_skills()
    validate_md_components("agents", require_name=True, is_agent=True)
    validate_md_components("commands", require_name=False)
    validate_rules()

    validate_links()
    validate_template_links()
    validate_retired_vocabulary()
    validate_word_budgets()
    validate_forge_neutrality()
    validate_descriptor_defaults()
    validate_tool_version(manifests)


if __name__ == "__main__":
    main()
    if errors:
        print(f"FAIL: {len(errors)} problem(s)")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)
    print("OK: manifests, dual-host parity, component paths, kebab-case names, "
          "hook configs and scripts, skills, agents, commands, rules, links, "
          "retired vocabulary, word budgets, forge-neutral text, and tool/template/manifest "
          "version agreement are valid")
