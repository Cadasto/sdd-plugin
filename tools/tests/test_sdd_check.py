"""Unit tests for tools/sdd-check.py.

The tool is a script, not a package, so it is loaded by path. Every test that needs a
repository calls ``sdd_check.write_baseline(tmp)`` — the minimal passing repository the
tool carries — and mutates its own copy.
"""
import importlib.util
import io
import contextlib
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location("sdd_check", TOOLS_DIR / "sdd-check.py")
sdd_check = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sdd_check)


def yaml_blocks(text):
    """Every ```yaml fenced block in a markdown document, in order."""
    blocks, current, inside = [], [], False
    for line in text.split("\n"):
        if not inside and line.strip() == "```yaml":
            inside, current = True, []
        elif inside and line.strip() == "```":
            blocks.append("\n".join(current))
            inside = False
        elif inside:
            current.append(line)
    return blocks


class BaselineCase(unittest.TestCase):
    """A fresh baseline repository per test."""

    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.tmp = Path(holder.name)
        sdd_check.write_baseline(self.tmp)

    # --- fixture helpers -------------------------------------------------
    def edit(self, rel, old, new):
        path = self.tmp / rel
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text, "fixture drift: %r not in %s" % (old, rel))
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    def write(self, rel, text):
        path = self.tmp / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def line_of(self, rel, needle):
        """The 1-based line a fixture string sits on, so a test never hard-codes one."""
        for index, line in enumerate((self.tmp / rel).read_text(encoding="utf-8").split("\n")):
            if needle in line:
                return index + 1
        self.fail("fixture drift: %r not in %s" % (needle, rel))

    # --- run helpers -----------------------------------------------------
    def run_only(self, family):
        return sdd_check.run_check(self.tmp, only=[family], changelog_all=False)

    def levelled(self, report, level):
        return [f for f in report.findings if f.level == level]

    def assert_finding(self, report, fragment, level="ERROR", family=None):
        hits = [
            f
            for f in self.levelled(report, level)
            if fragment in f.message and (family is None or f.family == family)
        ]
        self.assertTrue(
            hits,
            "no %s finding containing %r\n%s" % (level, fragment, report.render(self.tmp)),
        )
        return hits[0]

    def assert_clean(self, report):
        loud = [f for f in report.findings if f.level in ("ERROR", "WARN")]
        self.assertEqual([], loud, report.render(self.tmp))


class TestBaseline(BaselineCase):
    def test_baseline_fixture_is_clean(self):
        root = self.tmp
        report = sdd_check.run_check(root, only=None, changelog_all=False)
        self.assertEqual(
            [], [f for f in report.findings if f.level in ("ERROR", "WARN")], report.render(root)
        )
        self.assertEqual(0, report.exit_code())


# ---------------------------------------------------------------------------
# YAML subset parser
# ---------------------------------------------------------------------------
class TestYamlSubset(unittest.TestCase):
    def test_block_mapping_with_nested_mapping_and_comment(self):
        text = "# leading comment\nsdd:\n  profile: full      # trailing comment\n  paths:\n    adr: docs/adr\n"
        self.assertEqual(
            {"sdd": {"profile": "full", "paths": {"adr": "docs/adr"}}},
            sdd_check.load_yaml(text),
        )

    def test_block_sequence_of_scalars(self):
        text = "areas:\n  - FOUND\n  - AUTH\n"
        self.assertEqual({"areas": ["FOUND", "AUTH"]}, sdd_check.load_yaml(text))

    def test_block_sequence_of_mappings(self):
        text = (
            "requirements:\n"
            "  - id: REQ-FOUND-001\n"
            "    title: Environment boundary\n"
            "    tests:\n"
            "      - tests/env_test.py\n"
            "  - id: REQ-FOUND-002\n"
            "    title: Second\n"
        )
        self.assertEqual(
            {
                "requirements": [
                    {
                        "id": "REQ-FOUND-001",
                        "title": "Environment boundary",
                        "tests": ["tests/env_test.py"],
                    },
                    {"id": "REQ-FOUND-002", "title": "Second"},
                ]
            },
            sdd_check.load_yaml(text),
        )

    def test_a_duplicate_key_is_a_parse_error_with_its_line(self):
        with self.assertRaises(sdd_check.YamlError) as caught:
            sdd_check.load_yaml("a: 1\nb: 2\na: 3\n")
        self.assertIn("duplicate key 'a'", caught.exception.message)
        self.assertEqual(3, caught.exception.line)

    def test_a_doubled_single_quote_is_one_quote(self):
        self.assertEqual({"k": "Don't panic"}, sdd_check.load_yaml("k: 'Don''t panic'\n"))

    def test_a_backslash_escaped_double_quote_is_kept(self):
        self.assertEqual({"k": 'a "b" c'}, sdd_check.load_yaml('k: "a \\"b\\" c"\n'))

    def test_text_after_a_closing_quote_is_a_parse_error(self):
        with self.assertRaises(sdd_check.YamlError):
            sdd_check.load_yaml('k: "foo" bar\n')

    def test_a_comment_after_a_closing_quote_is_allowed(self):
        self.assertEqual({"k": "foo"}, sdd_check.load_yaml('k: "foo"   # note\n'))

    def test_inline_list_quoted_and_unquoted_with_comment(self):
        text = "globs: [a, \"b c\", 'd']   # a trailing comment\nempty: []\n"
        self.assertEqual({"globs": ["a", "b c", "d"], "empty": []}, sdd_check.load_yaml(text))

    def test_folded_block_scalar(self):
        text = "note: >-\n  one\n  two\n  three\nafter: x\n"
        self.assertEqual({"note": "one two three", "after": "x"}, sdd_check.load_yaml(text))

    def test_literal_block_scalar(self):
        text = "note: |\n  one\n  two\nafter: x\n"
        self.assertEqual({"note": "one\ntwo\n", "after": "x"}, sdd_check.load_yaml(text))

    def test_empty_value_is_none(self):
        text = "upstream:\nground_truth: \n"
        self.assertEqual({"upstream": None, "ground_truth": None}, sdd_check.load_yaml(text))

    def test_scalar_coercion(self):
        text = "yes_: true\nno_: false\nn: 42\nneg: -7\nquoted: \"0.6.0\"\nver: 0.6.0\n"
        self.assertEqual(
            {"yes_": True, "no_": False, "n": 42, "neg": -7, "quoted": "0.6.0", "ver": "0.6.0"},
            sdd_check.load_yaml(text),
        )

    def test_null_keyword_is_none_in_both_block_and_inline_form(self):
        # AI2: the block scalar and each inline-list item share one coercion table, so
        # `null`/`~` yield the same Python value in both forms.
        text = "value: null\nother: ~\nglobs: [a, null, ~, b]\n"
        self.assertEqual(
            {"value": None, "other": None, "globs": ["a", None, None, "b"]},
            sdd_check.load_yaml(text),
        )

    def test_inline_list_item_containing_a_hash_is_not_mistaken_for_a_comment(self):
        # M7: `_scalar` used to strip everything from the first " #" onward before
        # `_inline_list` ever saw the line, so a quoted item containing " #" truncated
        # the list and failed as unterminated. An inline list is now parsed whole.
        text = 'globs: ["a # b", c]   # a real trailing comment\n'
        self.assertEqual({"globs": ["a # b", "c"]}, sdd_check.load_yaml(text))

    def test_comment_after_a_key_that_opens_a_mapping(self):
        text = "check:\n  families:   # error | warn | off\n    descriptor: error\n    links: warn\n"
        self.assertEqual(
            {"check": {"families": {"descriptor": "error", "links": "warn"}}},
            sdd_check.load_yaml(text),
        )

    def test_comment_after_a_key_that_opens_a_sequence(self):
        text = "probes:                # optional (use_probes)\n  - PROBE-031\n  - PROBE-073\n"
        self.assertEqual({"probes": ["PROBE-031", "PROBE-073"]}, sdd_check.load_yaml(text))

    def test_inline_list_followed_by_a_comment_carrying_brackets(self):
        text = "worker_skills: []      # skills named in the brief, e.g. [go-coding:go-testing]\n"
        self.assertEqual({"worker_skills": []}, sdd_check.load_yaml(text))

    def test_trailing_content_after_an_inline_list_is_refused(self):
        self.assertEqual(1, self._error_line("globs: [a, b] and more\n"))

    def test_inline_list_quoted_items_decode_like_block_scalars(self):
        # L1.4: one shared quoted-scalar path.
        self.assertEqual({"k": ["Don't", "b"]}, sdd_check.load_yaml("k: ['Don''t', b]\n"))
        self.assertEqual({"k": ['a"b']}, sdd_check.load_yaml('k: ["a\\"b"]\n'))
        self.assertEqual({"k": ["C:\\x"]}, sdd_check.load_yaml("k: ['C:\\x']\n"))
        self.assertEqual(
            sdd_check.load_yaml("k: 'C:\\x'\n")["k"], sdd_check.load_yaml("k: ['C:\\x']\n")["k"][0]
        )

    def test_text_after_a_closing_quote_inside_an_inline_list_is_refused(self):
        self.assertEqual(1, self._error_line("k: ['a', 'b' c]\n"))
        with self.assertRaises(sdd_check.YamlError) as caught:
            sdd_check.load_yaml("k: ['a', 'b' c]\n")
        self.assertIn("text after a closing quote", caught.exception.message)

    def test_every_yaml_sample_in_the_schema_reference_loads(self):
        reference = TOOLS_DIR.parent / "references" / "traceability-schema.md"
        blocks = yaml_blocks(reference.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(blocks), 2, "the schema reference carries no YAML samples")
        for index, block in enumerate(blocks):
            with self.subTest(block=index):
                if block.lstrip().startswith("---"):
                    mapping, _ = sdd_check.frontmatter(block)
                    self.assertIsInstance(mapping, dict)
                else:
                    self.assertIsInstance(sdd_check.load_yaml(block), dict)
        descriptor = sdd_check.load_yaml(blocks[0])["sdd"]
        self.assertEqual("formal", descriptor["profile"])
        self.assertEqual("error", descriptor["check"]["families"]["descriptor"])
        self.assertEqual("off", descriptor["check"]["families"]["draft-reason"])
        self.assertEqual([], descriptor["agents"]["worker_skills"])
        self.assertEqual([], descriptor["agents"]["skip"])
        self.assertNotIn("review_panel", descriptor["agents"])
        record = sdd_check.load_yaml(blocks[1])["requirements"][0]
        self.assertEqual("REQ-040", record["id"])
        self.assertEqual(["PROBE-031", "PROBE-073"], record["probes"])
        self.assertEqual("docs/specifications/auth.md#token-refresh-req-040", record["canonical"])

    def _error_line(self, text):
        with self.assertRaises(sdd_check.YamlError) as caught:
            sdd_check.load_yaml(text)
        return caught.exception.line

    def test_tab_indent_raises(self):
        self.assertEqual(2, self._error_line("sdd:\n\tprofile: full\n"))

    def test_anchor_raises(self):
        self.assertEqual(2, self._error_line("a: 1\nb: &anchor value\n"))

    def test_alias_raises(self):
        self.assertEqual(2, self._error_line("a: 1\nb: *alias\n"))

    def test_flow_mapping_raises(self):
        self.assertEqual(1, self._error_line("a: {b: 1}\n"))

    def test_tag_raises(self):
        self.assertEqual(1, self._error_line("a: !!str 1\n"))

    def test_second_document_raises(self):
        self.assertEqual(4, self._error_line("---\na: 1\nb: 2\n---\nc: 3\n"))

    def test_bad_dedent_raises(self):
        text = "a:\n    b: 1\n  c: 2\n"
        self.assertEqual(3, self._error_line(text))


# ---------------------------------------------------------------------------
# Markdown helpers
# ---------------------------------------------------------------------------
SAMPLE_DOC = """---
kind: specification
status: draft
---

# SPEC-ENV — Environment

Prose with an `inline code` span.

## §1 — Environment boundary (REQ-FOUND-001)

<a id="legacy-boundary"></a>
<a name="older-boundary"></a>

**Implements:** REQ-FOUND-001

```yaml
## not a heading
```

<!-- a comment
spanning two lines -->

### §1.1 — A deeper section

Still inside section one.

## §2 — Second section

Outside section one.
"""


class TestMarkdownHelpers(unittest.TestCase):
    def test_slugify_drops_symbols_and_keeps_double_hyphen(self):
        self.assertEqual(
            "1--environment-boundary-req-found-001",
            sdd_check.slugify("§1 — Environment boundary (REQ-FOUND-001)"),
        )

    def test_slugify_keeps_underscore(self):
        self.assertEqual("event_context-stays", sdd_check.slugify("EVENT_CONTEXT stays"))

    def test_headings_report_level_and_slug(self):
        found = sdd_check.headings(SAMPLE_DOC)
        levels = [(level, slug) for _, level, _, slug in found]
        self.assertIn((1, "spec-env--environment"), levels)
        self.assertIn((2, "1--environment-boundary-req-found-001"), levels)
        self.assertIn((3, "11--a-deeper-section"), levels)
        self.assertNotIn((2, "not-a-heading"), levels)

    def test_explicit_anchors(self):
        self.assertEqual(
            {"legacy-boundary", "older-boundary"}, sdd_check.explicit_anchors(SAMPLE_DOC)
        )

    def test_anchor_span_requires_a_bare_anchor_line_to_name_the_next_heading(self):
        # M8: an anchor line carrying nothing but the tag names the heading right below
        # it (through a run of blank lines).
        bare = '# Title\n\n<a id="legacy"></a>\n\n## Section\n\nBody.\n'
        self.assertEqual((5, 9), sdd_check._anchor_span(bare, "legacy"))

        # An anchor line with trailing prose is not a floating label for "## Section"
        # any more — it is content of the section that encloses it ("# Title" here).
        prose = '# Title\n\n<a id="legacy"></a> Some trailing prose.\n\n## Section\n\nBody.\n'
        self.assertEqual((1, 9), sdd_check._anchor_span(prose, "legacy"))

    def test_section_slice_stops_at_same_level_not_deeper(self):
        span = sdd_check.section_slice(SAMPLE_DOC, "1--environment-boundary-req-found-001")
        self.assertIsNotNone(span)
        start, end = span
        body = "\n".join(SAMPLE_DOC.split("\n")[start - 1 : end - 1])
        self.assertIn("**Implements:** REQ-FOUND-001", body)
        self.assertIn("A deeper section", body)
        self.assertNotIn("Second section", body)
        self.assertIsNone(sdd_check.section_slice(SAMPLE_DOC, "no-such-anchor"))

    def test_frontmatter_on_line_one(self):
        mapping, after = sdd_check.frontmatter(SAMPLE_DOC)
        self.assertEqual("specification", mapping["kind"])
        self.assertEqual(5, after)

    def test_frontmatter_after_leading_html_comment(self):
        text = "<!-- generated: do not edit -->\n---\nkind: guide\n---\n\n# Title\n"
        mapping, after = sdd_check.frontmatter(text)
        self.assertEqual({"kind": "guide"}, mapping)
        self.assertEqual(5, after)

    def test_frontmatter_absent_when_prose_comes_first(self):
        text = "# Title\n\nSome prose.\n\n---\nkind: guide\n---\n"
        self.assertEqual((None, 0), sdd_check.frontmatter(text))

    def test_strip_noncontent_blanks_fences_code_spans_and_comments(self):
        rows = dict(sdd_check.strip_noncontent(SAMPLE_DOC))
        lines = SAMPLE_DOC.split("\n")
        self.assertEqual(len(lines), len(rows))
        fence_line = lines.index("## not a heading") + 1
        self.assertEqual("", rows[fence_line].strip())
        prose_line = lines.index("Prose with an `inline code` span.") + 1
        self.assertNotIn("inline code", rows[prose_line])
        self.assertIn("Prose with an", rows[prose_line])
        comment_line = lines.index("spanning two lines -->") + 1
        self.assertEqual("", rows[comment_line].strip())
        self.assertEqual("", rows[2].strip())

    def test_table_rows_skips_the_separator(self):
        text = (
            "| ID | Title | Impl. |\n"
            "|---|---|---|\n"
            "| REQ-FOUND-001 | Boundary | shipped |\n"
            "| REQ-FOUND-002 | Second | planned |\n"
            "\nprose\n"
        )
        rows = sdd_check.table_rows(text)
        self.assertEqual(2, len(rows))
        line, header, cells = rows[0]
        self.assertEqual(3, line)
        self.assertEqual(["ID", "Title", "Impl."], header)
        self.assertEqual(["REQ-FOUND-001", "Boundary", "shipped"], cells)
        self.assertEqual(["REQ-FOUND-002", "Second", "planned"], rows[1][2])


# ---------------------------------------------------------------------------
# descriptor and map-schema
# ---------------------------------------------------------------------------
class TestDescriptorFamily(BaselineCase):
    def test_unknown_req_style(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "req_style: area-prefixed", "req_style: other")
        self.assert_finding(self.run_only("descriptor"), "req_style")

    def test_area_prefixed_without_areas(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "  req_areas: [FOUND]\n", "")
        self.assert_finding(self.run_only("descriptor"), "req_areas")

    def test_excluded_area_must_be_disjoint(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "excluded_areas: [BENCH]", "excluded_areas: [FOUND]")
        self.assert_finding(self.run_only("descriptor"), "disjoint")

    def test_pinned_version_must_equal_the_tool(self):
        self.edit(sdd_check.DESCRIPTOR_REL, 'version: "%s"' % sdd_check.__version__, 'version: "0.5.0"')
        self.assert_finding(self.run_only("descriptor"), "version")

    def test_rfc2119_sections_vocabulary(self):
        self.edit(sdd_check.DESCRIPTOR_REL, '    probes_catalogue: ""',
                  '    probes_catalogue: ""\n    rfc2119:\n      sections: heading')
        finding = self.assert_finding(self.run_only("descriptor"), "check.rfc2119.sections: 'heading'")
        line = self.line_of(sdd_check.DESCRIPTOR_REL, "sections: heading")
        self.assertEqual("%s:%d" % (sdd_check.DESCRIPTOR_REL, line), finding.anchor)

    def test_rfc2119_sections_error_names_its_own_line_after_families(self):
        # families: carries its own rfc2119 key; the anchor must not land on it.
        self.edit(sdd_check.DESCRIPTOR_REL, "      draft-reason: off",
                  "      draft-reason: off\n    rfc2119:\n      sections: heading")
        finding = self.assert_finding(self.run_only("descriptor"), "check.rfc2119.sections: 'heading'")
        line = self.line_of(sdd_check.DESCRIPTOR_REL, "sections: heading")
        self.assertEqual("%s:%d" % (sdd_check.DESCRIPTOR_REL, line), finding.anchor)

    def test_rfc2119_sections_accepts_each_convention(self):
        self.edit(sdd_check.DESCRIPTOR_REL, '    probes_catalogue: ""',
                  '    probes_catalogue: ""\n    rfc2119:\n      sections: either')
        self.assert_clean(self.run_only("descriptor"))

    def test_family_severity_vocabulary(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "rfc2119: warn", "rfc2119: loud")
        self.assert_finding(self.run_only("descriptor"), "error | warn | off")

    def test_unknown_family_key(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "      draft-reason: off", "      lanes: error")
        self.assert_finding(self.run_only("descriptor"), "unknown family")

    def test_formal_profile_accepts_a_file_form_requirements_index(self):
        self.write("docs/requirements.md", (self.tmp / "docs/requirements/README.md").read_text())
        self.edit(sdd_check.DESCRIPTOR_REL, "profile: full", "profile: formal")
        self.edit(sdd_check.DESCRIPTOR_REL, "requirements: docs/requirements", "requirements: docs/requirements.md")
        self.assert_clean(self.run_only("descriptor"))

    def test_an_unknown_profile_is_an_error(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "profile: full", "profile: strict")
        self.assert_finding(self.run_only("descriptor"), "formal | informative")


class TestProfiles(BaselineCase):
    """formal (full still read) and informative; lightweight folds into formal with a note."""

    def _set_profile(self, value):
        self.edit(sdd_check.DESCRIPTOR_REL, "profile: full", "profile: %s" % value)

    def _check(self):
        return sdd_check.run_check(self.tmp, None, False)

    def test_formal_is_the_new_name_and_full_still_works(self):
        for value in ("formal", "full"):
            self._set_profile(value)
            report = self._check()
            self.assertEqual(report.exit_code(), 0, report.render(self.tmp))
            self.assertEqual("formal", report.profile)
            self._set_profile_back(value)

    def _set_profile_back(self, value):
        self.edit(sdd_check.DESCRIPTOR_REL, "profile: %s" % value, "profile: full")

    def test_lightweight_is_a_note_and_still_runs(self):
        self._set_profile("lightweight")
        report = self._check()
        self.assertEqual(report.exit_code(), 0, report.render(self.tmp))
        self.assert_finding(report, "lightweight", level="NOTE", family="descriptor")

    def test_informative_profile_runs_without_a_map(self):
        self._set_profile("informative")
        (self.tmp / MAP_REL).unlink()
        shutil.rmtree(self.tmp / "docs" / "requirements")
        report = self._check()
        self.assertEqual(report.exit_code(), 0, report.render(self.tmp))
        for fam in ("map-schema", "map-to-tree", "index-sync", "tree-to-map", "rfc2119", "one-home", "draft-reason"):
            self.assertEqual("profile informative", report.families_skipped.get(fam), fam)
        for fam in ("descriptor", "doc-kinds", "links", "changelog", "generated"):
            self.assertIn(fam, report.families_run, fam)
        self.assertEqual([], [f for f in report.findings if f.level in ("ERROR", "WARN")], report.render(self.tmp))

    def test_informative_profile_skips_a_family_the_descriptor_names(self):
        # The families block lists map-schema: error explicitly, and the profile still wins.
        self.assertIn("      map-schema: error", (self.tmp / sdd_check.DESCRIPTOR_REL).read_text())
        self._set_profile("informative")
        report = self._check()
        self.assertEqual(report.exit_code(), 0, report.render(self.tmp))
        self.assertEqual("profile informative", report.families_skipped.get("map-schema"))

    def test_informative_profile_reads_the_constitution_kind(self):
        self._set_profile("informative")
        self.write(
            "docs/architecture.md",
            "---\nkind: constitution\n---\n# Architecture\n\nThe transport MUST be the only place that builds a URL.\n",
        )
        report = self._check()
        self.assertEqual(report.exit_code(), 0, report.render(self.tmp))
        self.assertEqual(
            [], [f for f in report.findings if f.anchor.startswith("docs/architecture.md")], report.render(self.tmp)
        )

    def test_the_constitution_kind_is_informative_elsewhere_too(self):
        # can-fail control for the kind: on formal a constitution kind is unknown unless listed.
        self.write("docs/architecture.md", "---\nkind: constitution\n---\n# Architecture\n")
        report = self.run_only("doc-kinds")
        self.assert_finding(report, "kind 'constitution' is not declared", level="WARN")

    def test_a_declared_constitution_must_exist_on_informative(self):
        self._set_profile("informative")
        self.edit(
            sdd_check.DESCRIPTOR_REL, "    adr: docs/adr\n", "    adr: docs/adr\n    constitution: docs/arch.md\n"
        )
        self.assert_finding(self.run_only("descriptor"), "paths.constitution")
        self.write("docs/arch.md", "---\nkind: constitution\n---\n# Architecture\n")
        self.assert_clean(self.run_only("descriptor"))

    def test_paths_plans_is_a_note(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "    adr: docs/adr\n", "    adr: docs/adr\n    plans: docs/plans\n")
        report = self._check()
        self.assertEqual(report.exit_code(), 0, report.render(self.tmp))
        self.assert_finding(report, "paths.plans", level="NOTE", family="descriptor")


MAP_REL = "docs/specifications/traceability.yaml"


class TestMapSchemaFamily(BaselineCase):
    def test_duplicate_id(self):
        text = (self.tmp / MAP_REL).read_text()
        self.write(MAP_REL, text + "  - id: REQ-FOUND-001\n    title: Twin\n"
                   "    canonical: docs/specifications/env.md#1--boundary-req-found-001\n"
                   "    status: draft\n    implementation: planned\n")
        self.assert_finding(self.run_only("map-schema"), "duplicate")

    def test_excluded_area(self):
        self.edit(MAP_REL, "id: REQ-FOUND-001", "id: REQ-BENCH-001")
        self.assert_finding(self.run_only("map-schema"), "excluded")

    def test_undeclared_area(self):
        self.edit(MAP_REL, "id: REQ-FOUND-001", "id: REQ-OTHER-001")
        self.assert_finding(self.run_only("map-schema"), "not declared")

    def test_implementation_vocabulary(self):
        self.edit(MAP_REL, "implementation: shipped", "implementation: done")
        self.assert_finding(self.run_only("map-schema"), "implementation")

    def test_retired_on_a_deprecated_record_is_clean(self):
        self.edit(MAP_REL, "    status: draft", "    status: deprecated")
        self.edit(MAP_REL, "implementation: shipped", "implementation: retired")
        self.edit(MAP_REL, "    packages:\n      - src/env\n    tests:\n      - tests/env_test.py\n", "")
        report = sdd_check.run_check(self.tmp, only=["map-schema", "map-to-tree"], changelog_all=False)
        self.assertEqual([], self.levelled(report, "ERROR"), report.render(self.tmp))
        self.assertNotIn("carries no evidence", report.render(self.tmp))

    def test_retired_on_a_draft_record_is_refused(self):
        self.edit(MAP_REL, "implementation: shipped", "implementation: retired")
        finding = self.assert_finding(self.run_only("map-schema"), "belongs only to a deprecated requirement")
        self.assertIn("'draft'", finding.message)

    def test_retired_on_a_stable_record_is_refused(self):
        self.edit(MAP_REL, "    status: draft", "    status: stable")
        self.edit(MAP_REL, "implementation: shipped", "implementation: retired")
        finding = self.assert_finding(self.run_only("map-schema"), "belongs only to a deprecated requirement")
        self.assertIn("'stable'", finding.message)

    def test_deprecated_is_not_a_build_status(self):
        self.edit(MAP_REL, "    status: draft", "    status: deprecated")
        self.edit(MAP_REL, "implementation: shipped", "implementation: deprecated")
        self.assert_finding(self.run_only("map-schema"), "implementation 'deprecated' is not")

    def test_canonical_needs_an_anchor(self):
        self.edit(MAP_REL, "canonical: docs/specifications/env.md#1--boundary-req-found-001",
                  "canonical: docs/specifications/env.md")
        self.assert_finding(self.run_only("map-schema"), "path#anchor")

    def test_retired_plans_key_warns(self):
        self.edit(MAP_REL, "    status: draft", "    plans: [x]\n    status: draft")
        report = self.run_only("map-schema")
        self.assertEqual([], self.levelled(report, "ERROR"), report.render(self.tmp))
        warnings = self.levelled(report, "WARN")
        self.assertEqual(1, len(warnings), report.render(self.tmp))
        self.assertIn("plans", warnings[0].message)
        self.assertIn("retired", warnings[0].message)

    def test_zero_records(self):
        self.write(MAP_REL, "requirements: []\n")
        report = self.run_only("map-schema")
        self.assert_finding(report, "zero records")
        self.assertEqual(1, report.exit_code())

    def test_map_error_anchor_names_the_file(self):
        self.write(MAP_REL, "requirements: []\n")
        finding = self.assert_finding(self.run_only("map-schema"), "zero records")
        self.assertIn(MAP_REL, finding.anchor)


# ---------------------------------------------------------------------------
# map-to-tree
# ---------------------------------------------------------------------------
SPEC_REL = "docs/specifications/env.md"


class TestMapToTreeFamily(BaselineCase):
    def test_canonical_file_missing(self):
        (self.tmp / SPEC_REL).unlink()
        self.assert_finding(self.run_only("map-to-tree"), "canonical file missing")

    def test_anchor_missing(self):
        self.edit(MAP_REL, "#1--boundary-req-found-001", "#1--no-such-section")
        self.assert_finding(self.run_only("map-to-tree"), "anchor")

    def test_implements_marker_outside_the_section(self):
        # The slug is derived by lower-casing the heading, so swapping the case of the
        # parenthetical id keeps the anchor resolving to the same section while taking
        # the heading itself out of contention for the (case-sensitive) back-edge match.
        self.edit(SPEC_REL, "(REQ-FOUND-001)", "(req-found-001)")
        self.edit(SPEC_REL, "**Implements:** REQ-FOUND-001\n\n", "")
        self.edit(SPEC_REL, "## §1 — Boundary (req-found-001)",
                  "## §1 — Boundary (req-found-001)\n\nNo marker here.\n\n## §2 — Later\n\n**Implements:** REQ-FOUND-001")
        self.assert_finding(self.run_only("map-to-tree"), "Implements")

    def test_implements_marker_matches_on_identifier_boundary(self):
        self.edit(SPEC_REL, "(REQ-FOUND-001)", "(req-found-001)")
        self.edit(SPEC_REL, "**Implements:** REQ-FOUND-001", "**Implements:** REQ-FOUND-0011")
        self.assert_finding(self.run_only("map-to-tree"), "Implements")

    def test_heading_naming_the_identifier_with_no_marker_is_clean(self):
        # Route the canonical anchor through an explicit <a id> so the heading text can be
        # replaced freely without also having to keep the GitHub slug in step.
        self.edit(SPEC_REL, "**Implements:** REQ-FOUND-001\n\n", "")
        self.edit(MAP_REL, "#1--boundary-req-found-001", "#legacy-boundary")
        self.edit(
            SPEC_REL,
            "## §1 — Boundary (REQ-FOUND-001)",
            '<a id="legacy-boundary"></a>\n\n### REQ-FOUND-001 — Boundary',
        )
        self.assert_clean(self.run_only("map-to-tree"))

    def test_heading_naming_a_similar_id_still_requires_the_marker(self):
        self.edit(SPEC_REL, "**Implements:** REQ-FOUND-001\n\n", "")
        self.edit(MAP_REL, "#1--boundary-req-found-001", "#legacy-boundary")
        self.edit(
            SPEC_REL,
            "## §1 — Boundary (REQ-FOUND-001)",
            '<a id="legacy-boundary"></a>\n\n### REQ-FOUND-0010 — Other',
        )
        self.assert_finding(self.run_only("map-to-tree"), "Implements")

    def test_back_edge_message_names_both_the_marker_and_the_heading_form(self):
        # M4: the heading form (the section's own heading names the identifier) is
        # equally accepted since Task 4's ruling, so the finding must name both — an
        # author reading only the old wording would "fix" the marker and stay broken.
        self.edit(SPEC_REL, "**Implements:** REQ-FOUND-001\n\n", "")
        self.edit(MAP_REL, "#1--boundary-req-found-001", "#legacy-boundary")
        self.edit(
            SPEC_REL,
            "## §1 — Boundary (REQ-FOUND-001)",
            '<a id="legacy-boundary"></a>\n\n### REQ-FOUND-0010 — Other',
        )
        finding = self.assert_finding(self.run_only("map-to-tree"), "Implements")
        self.assertIn("**Implements:**", finding.message)
        self.assertIn("heading", finding.message)

    def test_missing_package_path(self):
        self.edit(MAP_REL, "      - src/env\n", "      - src/nowhere\n")
        self.assert_finding(self.run_only("map-to-tree"), "missing package path")

    def test_test_entry_must_be_a_file(self):
        self.edit(MAP_REL, "      - tests/env_test.py", "      - tests")
        self.assert_finding(self.run_only("map-to-tree"), "must be a file")

    def test_probe_without_catalogue_or_citing_test(self):
        self.edit(MAP_REL, "    tests:", "    probes:\n      - PROBE-001\n    tests:")
        self.assert_finding(self.run_only("map-to-tree"), "PROBE-001")

    def test_probe_resolved_by_the_catalogue(self):
        self.edit(MAP_REL, "    tests:", "    probes:\n      - PROBE-001\n    tests:")
        self.write("docs/specifications/conformance.md",
                   "---\nkind: specification\nspec: SPEC-CONF\nstatus: draft\nmode: spec-first\n---\n\n"
                   "# Conformance probes\n\n#### PROBE-001 — the refusal names the variable\n\nA probe.\n")
        self.edit(sdd_check.DESCRIPTOR_REL, 'probes_catalogue: ""',
                  'probes_catalogue: docs/specifications/conformance.md')
        self.assert_clean(self.run_only("map-to-tree"))

    def test_enforced_record_needs_evidence(self):
        self.edit(MAP_REL, "    packages:\n      - src/env\n    tests:\n      - tests/env_test.py\n", "")
        self.assert_finding(self.run_only("map-to-tree"), "no evidence")

    def test_operations_alone_is_evidence(self):
        self.edit(MAP_REL, "    packages:\n      - src/env\n    tests:\n      - tests/env_test.py\n",
                  "    operations:\n      - docs/operations/run.md\n")
        self.write("docs/operations/run.md", "---\nkind: operations\n---\n\n# Run the service\n\nStart it.\n")
        self.assert_clean(self.run_only("map-to-tree"))


# ---------------------------------------------------------------------------
# index-sync
# ---------------------------------------------------------------------------
INDEX_REL = "docs/requirements/README.md"
INDEX_ROW = (
    "| [REQ-FOUND-001](REQ-FOUND-001.md) | Environment boundary | "
    "[`SPEC-ENV §1`](../specifications/env.md#1--boundary-req-found-001) | Draft | shipped |"
)
SECOND_RECORD = (
    "  - id: REQ-FOUND-002\n"
    "    title: Second\n"
    "    canonical: docs/specifications/env.md#1--boundary-req-found-001\n"
    "    status: draft\n"
    "    implementation: proposed\n"
)


class TestIndexSyncFamily(BaselineCase):
    def test_row_without_a_record(self):
        self.edit(INDEX_REL, INDEX_ROW, INDEX_ROW + "\n| REQ-FOUND-002 | Second | — | Draft | proposed |")
        self.assert_finding(self.run_only("index-sync"), "missing from traceability")

    def test_record_without_a_row(self):
        text = (self.tmp / MAP_REL).read_text()
        self.write(MAP_REL, text + SECOND_RECORD)
        self.assert_finding(self.run_only("index-sync"), "missing from the index")

    def test_implementation_cell_disagrees(self):
        self.edit(INDEX_REL, "| Draft | shipped |", "| Draft | proposed |")
        self.assert_finding(self.run_only("index-sync"), "Implementation")

    def test_detail_file_status_disagrees(self):
        self.edit("docs/requirements/REQ-FOUND-001.md", "status: draft", "status: stable")
        self.assert_finding(self.run_only("index-sync"), "detail file")

    def test_columns_are_found_by_header_not_position(self):
        self.edit(
            INDEX_REL,
            "| ID | Title | Spec | Stability | Implementation |",
            "| ID | Title | Spec | Impl. | Status |",
        )
        self.edit(
            INDEX_REL,
            "(../specifications/env.md#1--boundary-req-found-001) | Draft | shipped |",
            "(../specifications/env.md#1--boundary-req-found-001) | shipped | Draft |",
        )
        self.assert_clean(self.run_only("index-sync"))

    def test_index_with_no_req_rows(self):
        self.edit(INDEX_REL, INDEX_ROW, "| none yet | — | — | — | — |")
        self.assert_finding(self.run_only("index-sync"), "zero rows")

    def test_specification_requirements_frontmatter_warns(self):
        self.edit(SPEC_REL, "requirements: [REQ-FOUND-001]", "requirements: [REQ-FOUND-001, REQ-FOUND-002]")
        self.assert_finding(self.run_only("index-sync"), "requirements:", level="WARN")

    def test_lightweight_profile_skips_the_detail_file_check(self):
        index = (self.tmp / INDEX_REL).read_text().replace("[REQ-FOUND-001](REQ-FOUND-001.md)", "REQ-FOUND-001")
        self.write("docs/requirements.md", index)
        for child in sorted((self.tmp / "docs/requirements").iterdir()):
            child.unlink()
        (self.tmp / "docs/requirements").rmdir()
        self.edit(sdd_check.DESCRIPTOR_REL, "profile: full", "profile: lightweight")
        self.edit(sdd_check.DESCRIPTOR_REL, "requirements: docs/requirements", "requirements: docs/requirements.md")
        report = self.run_only("index-sync")
        self.assert_clean(report)
        notes = [f for f in self.levelled(report, "NOTE") if "detail" in f.message]
        self.assertTrue(notes, report.render(self.tmp))
        self.assertIn("skipped", notes[0].message)


# ---------------------------------------------------------------------------
# tree-to-map, draft-reason
# ---------------------------------------------------------------------------
class GitCase(BaselineCase):
    """A baseline repository plus the helpers that turn it into a git work tree."""

    def git(self, *args):
        try:
            subprocess.run(
                ["git", "-C", str(self.tmp)] + list(args),
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            # A missing or failing git must fail this one test with a reason, not
            # abort with a raw traceback (M3 — the same fail-closed shape the tool's
            # own selftest mutation helper carries).
            self.fail("git unavailable: %s" % exc)

    def init_git(self):
        self.git("init", "-q")
        self.git("config", "user.email", "tests@example.invalid")
        self.git("config", "user.name", "sdd-check tests")
        self.git("config", "commit.gpgsign", "false")

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)


class TestChangedSince(GitCase):
    """check --changed-since <ref>: the findings on lines changed since <ref> are marked NEW."""

    NOTES = "docs/notes.md"

    def setUp(self):
        super().setUp()
        self.init_git()
        self.write(self.NOTES, "---\nkind: analysis\n---\n\n# Notes\n\nThe old line MUST stay.\n")
        self.commit("baseline with one warning")

    def run_main(self, argv):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = sdd_check.main([str(a) for a in argv])
        return code, buffer.getvalue()

    def rfc_lines(self, out):
        return [line for line in out.splitlines() if line.startswith("[rfc2119]")]

    def test_a_warning_on_a_changed_line_is_new_and_an_old_one_is_not(self):
        self.edit(self.NOTES, "The old line MUST stay.\n", "The old line MUST stay.\n\nA new line SHOULD be marked.\n")
        code, out = self.run_main(["check", "--root", self.tmp, "--changed-since", "HEAD"])
        self.assertEqual(0, code, out)
        lines = self.rfc_lines(out)
        self.assertEqual(2, len(lines), out)
        new_line = self.line_of(self.NOTES, "A new line")
        self.assertIn("[rfc2119] WARN NEW %s:%d:" % (self.NOTES, new_line), out)
        self.assertIn("[rfc2119] WARN %s:%d:" % (self.NOTES, self.line_of(self.NOTES, "The old line")), out)
        self.assertIn("2 warnings (1 new since HEAD)", out)

    def test_every_finding_in_a_file_added_since_is_new(self):
        self.write("docs/more.md", "---\nkind: analysis\n---\n\n# More\n\nThis MUST be new.\n")
        code, out = self.run_main(["check", "--root", self.tmp, "--changed-since", "HEAD"])
        self.assertIn("[rfc2119] WARN NEW docs/more.md:", out)
        self.assertIn("(1 new since HEAD)", out)

    def test_new_only_prints_only_the_new_findings(self):
        self.write("docs/more.md", "---\nkind: analysis\n---\n\n# More\n\nThis MUST be new.\n")
        code, out = self.run_main(["check", "--root", self.tmp, "--changed-since", "HEAD", "--new-only"])
        self.assertEqual(["docs/more.md"], [l.split()[3].split(":")[0] for l in self.rfc_lines(out)])
        self.assertIn("2 warnings (1 new since HEAD)", out)

    def new_lines(self, out):
        return [line for line in out.splitlines() if " NEW " in line]

    def test_a_finding_about_a_whole_file_the_branch_edited_is_new(self):
        self.edit(self.NOTES, "---\nkind: analysis\n---\n\n", "")
        code, out = self.run_main(["check", "--root", self.tmp, "--changed-since", "HEAD", "--new-only"])
        self.assertTrue([l for l in self.new_lines(out) if "[doc-kinds]" in l and "declares no kind" in l], out)

    def test_a_finding_about_a_record_the_branch_broke_is_new(self):
        self.edit(MAP_REL, "canonical: docs/specifications/env.md#1--boundary-req-found-001",
                  "canonical: docs/specifications/env.md#no-such-section")
        code, out = self.run_main(["check", "--root", self.tmp, "--changed-since", "HEAD", "--new-only"])
        self.assertTrue([l for l in self.new_lines(out) if "REQ-FOUND-001" in l], out)
        self.assertNotIn("(0 new since HEAD)", out)

    def test_a_finding_the_base_changed_after_the_fork_is_not_new(self):
        self.write("docs/nokind.md", "# No kind\n")
        self.commit("a warning on the base")
        self.git("branch", "trunk")
        self.git("checkout", "-q", "-b", "feat")
        self.git("checkout", "-q", "trunk")
        self.git("rm", "-q", "docs/nokind.md")
        self.commit("the base drops it after the fork")
        self.git("checkout", "-q", "feat")
        code, out = self.run_main(["check", "--root", self.tmp, "--changed-since", "trunk", "--new-only"])
        self.assertEqual([], self.new_lines(out), out)
        self.assertIn("(0 new since trunk)", out)

    def test_a_file_with_a_non_ascii_name_is_new(self):
        self.write("docs/café.md", "---\nkind: analysis\n---\n\n# Café\n\nThis MUST be new.\n")
        code, out = self.run_main(["check", "--root", self.tmp, "--changed-since", "HEAD", "--new-only"])
        self.assertTrue([l for l in self.new_lines(out) if "docs/café.md" in l], out)

    def test_a_finding_a_change_elsewhere_caused_is_new(self):
        self.write("docs/b.md", "---\nkind: analysis\n---\n\n# B\n")
        self.write("docs/a.md", "---\nkind: analysis\n---\n\n# A\n\nSee [b](b.md).\n")
        self.commit("a links to b")
        self.git("rm", "-q", "docs/b.md")
        code, out = self.run_main(["check", "--root", self.tmp, "--changed-since", "HEAD", "--new-only"])
        self.assertTrue([l for l in self.new_lines(out) if "[links]" in l and "docs/a.md" in l], out)

    def test_a_finding_that_only_moved_is_not_new(self):
        self.edit(self.NOTES, "# Notes\n", "# Notes\n\nA plain line above.\n")
        code, out = self.run_main(["check", "--root", self.tmp, "--changed-since", "HEAD", "--new-only"])
        self.assertEqual([], self.new_lines(out), out)

    def test_a_third_copy_of_a_finding_is_the_one_new(self):
        self.edit(self.NOTES, "The old line MUST stay.\n", "The old line MUST stay.\n\nAnother MUST stay.\n")
        self.commit("two of the same warning")
        self.edit(self.NOTES, "Another MUST stay.\n", "Another MUST stay.\n\nA third MUST stay.\n")
        code, out = self.run_main(["check", "--root", self.tmp, "--changed-since", "HEAD"])
        self.assertIn("(1 new since HEAD)", out)

    def test_a_root_below_the_top_of_the_repository_is_compared_in_place(self):
        outer = Path(tempfile.mkdtemp(dir=self.tmp.parent))
        self.addCleanup(shutil.rmtree, outer, True)
        inner = outer / "svc"
        sdd_check.write_baseline(inner)
        (inner / self.NOTES).parent.mkdir(parents=True, exist_ok=True)
        (inner / self.NOTES).write_text("---\nkind: analysis\n---\n\n# Notes\n\nThe old line MUST stay.\n", encoding="utf-8")
        for args in (("init", "-q"), ("config", "user.email", "t@example.invalid"), ("config", "user.name", "t"),
                     ("config", "commit.gpgsign", "false"), ("add", "-A"), ("commit", "-q", "-m", "base")):
            subprocess.run(["git", "-C", str(outer)] + list(args), check=True, stdout=subprocess.DEVNULL)
        (inner / "docs" / "more.md").write_text("---\nkind: analysis\n---\n\n# More\n\nThis MUST be new.\n", encoding="utf-8")
        code, out = self.run_main(["check", "--root", inner, "--changed-since", "HEAD"])
        self.assertIn("(1 new since HEAD)", out)

    def test_an_unknown_ref_is_a_configuration_failure(self):
        code, out = self.run_main(["check", "--root", self.tmp, "--changed-since", "no-such-ref"])
        self.assertEqual(2, code)
        self.assertIn("no-such-ref", out)

    def test_the_flags_belong_to_check(self):
        code, out = self.run_main(["generate", "--root", self.tmp, "--changed-since", "HEAD"])
        self.assertEqual(2, code)
        code, out = self.run_main(["check", "--root", self.tmp, "--new-only"])
        self.assertEqual(2, code)
        self.assertIn("--changed-since", out)


class TestPlans(BaselineCase):
    """A document marked `kind: plan` is a temporary working file: no family reads it."""

    PLAN = "docs/plans/2026-10-01-thing.md"
    BODY = "# Plan\n\nThe worker MUST read [the notes](missing.md) and SHOULD stop.\n"

    def test_a_plan_is_left_alone_by_every_family(self):
        self.write(self.PLAN, "---\nkind: plan\n---\n\n" + self.BODY)
        report = sdd_check.run_check(self.tmp, only=None, changelog_all=False)
        self.assertEqual([], [f for f in report.findings if self.PLAN in f.anchor], report.render(self.tmp))
        self.assertEqual(0, report.exit_code(), report.render(self.tmp))

    def test_a_plan_inside_a_requirements_specifications_or_adr_folder_is_refused(self):
        for folder in ("docs/requirements", "docs/specifications", "docs/adr"):
            self.write(folder + "/plan-x.md", "---\nkind: plan\n---\n\n# Plan\n")
        report = sdd_check.run_check(self.tmp, only=None, changelog_all=False)
        hits = [f for f in report.findings if f.family == "doc-kinds" and f.level == "ERROR" and "plan-x.md" in f.anchor]
        self.assertEqual(3, len(hits), report.render(self.tmp))

    def test_the_report_counts_the_plans_it_left_alone(self):
        self.write(self.PLAN, "---\nkind: plan\n---\n\n" + self.BODY)
        report = sdd_check.run_check(self.tmp, only=None, changelog_all=False)
        self.assertIn("plans: 1 left alone (kind: plan)", report.render(self.tmp))

    def test_a_durable_document_that_cites_a_plan_fails(self):
        self.write(self.PLAN, "---\nkind: plan\n---\n\n" + self.BODY)
        self.edit(SPEC_REL, "\n## ", "\nSee [the plan](../plans/2026-10-01-thing.md).\n\n## ")
        report = self.run_only("links")
        self.assert_finding(report, "cites a plan", level="ERROR")
        # can-fail control: a guide may point at a plan.
        self.edit(SPEC_REL, "\nSee [the plan](../plans/2026-10-01-thing.md).\n\n## ", "\n## ")
        self.write("docs/guide.md", "---\nkind: guide\n---\n\n# Guide\n\nSee [the plan](plans/2026-10-01-thing.md).\n")
        self.assertEqual([], [f for f in self.run_only("links").findings if "cites a plan" in f.message])

    def test_can_fail_control_the_same_file_unmarked_is_read(self):
        self.write(self.PLAN, self.BODY)
        report = sdd_check.run_check(self.tmp, only=None, changelog_all=False)
        self.assertTrue([f for f in report.findings if self.PLAN in f.anchor], report.render(self.tmp))


class TestTreeToMapFamily(BaselineCase):
    def test_unknown_identifier_cited(self):
        self.write("src/env/thing.py", "# implements REQ-FOUND-077\n")
        self.assert_finding(self.run_only("tree-to-map"), "unknown identifier cited", level="WARN")

    def test_unknown_sub_area_identifier_cited(self):
        self.write("src/env/thing.py", "# implements REQ-FOUND-SCAL-077\n")
        self.assert_finding(self.run_only("tree-to-map"), "REQ-FOUND-SCAL-077", level="WARN")

    def test_test_file_citing_a_record_with_no_tests(self):
        self.edit(MAP_REL, "    tests:\n      - tests/env_test.py\n", "")
        self.write("tests/other_test.py", "def test_boundary():\n    # REQ-FOUND-001\n    assert True\n")
        self.assert_finding(self.run_only("tree-to-map"), "lists no tests", level="WARN")

    def test_docs_are_not_scanned(self):
        self.write("docs/notes.md", "---\nkind: analysis\n---\n\n# Notes\n\nREQ-FOUND-077 was considered.\n")
        self.assert_clean(self.run_only("tree-to-map"))

    def test_the_vendored_gate_is_not_scanned_as_this_repositorys_code(self):
        # check.script names scripts/sdd-check.py; the gate's own fixtures cite ids that
        # belong to no record here, and they are not this repository's citations.
        self.write("scripts/sdd-check.py", "# fixture: REQ-FOUND-077\n")
        self.assert_clean(self.run_only("tree-to-map"))
        # can-fail control: the very same text anywhere else is still reported.
        self.write("scripts/helper.py", "# fixture: REQ-FOUND-077\n")
        self.assert_finding(self.run_only("tree-to-map"), "unknown identifier cited", level="WARN")


class TestDraftReasonFamily(BaselineCase):
    def test_off_by_default(self):
        report = self.run_only("draft-reason")
        self.assertEqual("off", report.families_skipped.get("draft-reason"))
        self.assertNotIn("draft-reason", report.families_run)

    def test_enabled_draft_and_enforced_needs_a_reason(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "draft-reason: off", "draft-reason: error")
        self.assert_finding(self.run_only("draft-reason"), "draft_reason")

    def test_enabled_with_a_reason_is_clean(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "draft-reason: off", "draft-reason: error")
        self.edit(MAP_REL, "    status: draft", "    draft_reason: wording under review\n    status: draft")
        self.assert_clean(self.run_only("draft-reason"))


# ---------------------------------------------------------------------------
# doc-kinds
# ---------------------------------------------------------------------------
class TestDocKindsFamily(BaselineCase):
    def test_document_without_frontmatter(self):
        self.write("docs/notes.md", "# Notes\n\nProse.\n")
        self.assert_finding(self.run_only("doc-kinds"), "no kind", level="WARN")

    def test_kind_outside_the_declared_vocabulary(self):
        self.write("docs/notes.md", "---\nkind: memo\n---\n\n# Notes\n")
        self.assert_finding(self.run_only("doc-kinds"), "not declared in doc_kinds", level="WARN")

    def test_upstream_document_uses_state_not_status(self):
        self.write("docs/upstream/note.md",
                   "---\nkind: upstream\nstatus: proposed\n---\n\n# Upstream note\n")
        self.assert_finding(self.run_only("doc-kinds"), "state:")

    def test_upstream_state_outside_its_vocabulary(self):
        self.write("docs/upstream/note.md",
                   "---\nkind: upstream\nstate: bogus\n---\n\n# Upstream note\n")
        finding = self.assert_finding(self.run_only("doc-kinds"), "state 'bogus' is not")
        self.assertIn("landed-upstream", finding.message)

    def test_upstream_document_with_a_state_is_clean(self):
        self.write("docs/upstream/note.md",
                   "---\nkind: upstream\nstate: submitted\n---\n\n# Upstream note\n")
        self.assert_clean(self.run_only("doc-kinds"))

    def test_informative_kind_carrying_a_status(self):
        self.edit("docs/development-process.md", "kind: guide", "kind: guide\nstatus: draft")
        self.assert_finding(self.run_only("doc-kinds"), "informative", level="WARN")

    def test_severity_override_turns_the_missing_kind_into_an_error(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "doc-kinds: warn", "doc-kinds: error")
        self.write("docs/notes.md", "# Notes\n\nProse.\n")
        self.assert_finding(self.run_only("doc-kinds"), "no kind")

    def test_a_template_file_is_checked(self):
        self.write("docs/requirements/_template.md", "# Requirement template\n\nFill this in.\n")
        self.assert_finding(self.run_only("doc-kinds"), "no kind", level="WARN")

    def test_every_document_waived_is_not_a_family_that_ran(self):
        for path in sorted((self.tmp / "docs").rglob("*.md")):
            text = path.read_text(encoding="utf-8")
            path.write_text("<!-- sdd-check: allow doc-kinds -->\n" + text, encoding="utf-8")
        report = self.run_only("doc-kinds")
        self.assertEqual("every document is waived", report.families_skipped.get("doc-kinds"))
        self.assertNotIn("doc-kinds", report.families_run)

    def test_an_issue_field_takes_three_forms(self):
        for value in ('"#12"', '"o/r#12"', "https://example.test/o/r/issues/12"):
            self.edit(REQ_REL, "status: draft\n", "status: draft\nissue: %s\n" % value)
            self.assert_clean(self.run_only("doc-kinds"))
            self.edit(REQ_REL, "issue: %s\n" % value, "")

    def test_a_malformed_issue_field_is_an_error_in_any_document(self):
        for value in ("12", "PR 12", "http://example.test/issues/12", "o/r#x"):
            self.edit(GUIDE_REL, "kind: guide\n", "kind: guide\nissue: %s\n" % value)
            self.assert_finding(self.run_only("doc-kinds"), "is not \"#N\"")
            self.edit(GUIDE_REL, "issue: %s\n" % value, "")

    def test_an_unquoted_issue_number_is_a_comment_and_named(self):
        self.edit(REQ_REL, "status: draft\n", "status: draft\nissue: #12\n")
        self.assert_finding(self.run_only("doc-kinds"), "quote")

    def test_frontmatter_after_a_leading_html_comment_is_accepted(self):
        self.write("docs/notes.md",
                   "<!-- generated: do not edit -->\n---\nkind: guide\n---\n\n# Notes\n")
        self.assert_clean(self.run_only("doc-kinds"))


# ---------------------------------------------------------------------------
# rfc2119
# ---------------------------------------------------------------------------
GUIDE_REL = "docs/development-process.md"
REQ_REL = "docs/requirements/REQ-FOUND-001.md"
NORMATIVE_SENTENCE = "The service MUST refuse a start with a declared variable absent."


class TestPlansOutOfScope(GitCase):
    """A plan is a working file: no family reads it, and the gate knows no plan path."""

    PLAN = "docs/plans/2026-03-03-scratch.md"
    PLAN_TEXT = "# Plan\n\nThe service MUST do this.\n\nSee [gone](nope.md).\n\n- [ ] T1\n"

    def test_plans_is_not_a_family_and_plan_is_not_a_kind(self):
        self.assertNotIn("plans", sdd_check.FAMILIES)
        self.assertNotIn("plans", sdd_check.DEFAULT_SEVERITY)
        self.assertNotIn("plans", sdd_check.RECORD_FAMILIES)
        self.assertNotIn("plans", sdd_check.DEFAULT_PATHS)
        self.assertEqual(("plans",), sdd_check.RETIRED_FAMILIES)
        self.assertNotIn("plan", sdd_check.DEFAULT_KINDS)
        self.assertNotIn("plan", sdd_check.NORMATIVE_KINDS)
        self.assertNotIn("plan", sdd_check.RFC2119_CITING_KINDS)
        self.assertNotIn("Plans", sdd_check._CONTEXT_HEADINGS)

    def test_a_git_ignored_plan_is_read_by_no_family(self):
        # A keyword, a dead link and no frontmatter: every family that reads the docs tree
        # would report one of these, so a clean full run proves an ignored file is skipped.
        self.init_git()
        self.write(".gitignore", "docs/plans/\n")
        self.write(self.PLAN, self.PLAN_TEXT)
        self.assert_clean(sdd_check.run_check(self.tmp, only=None, changelog_all=False))

    def test_a_tracked_plan_under_an_ignore_rule_is_read_by_no_family(self):
        # A repository that committed its plans before 0.7.0 ignored the directory keeps them
        # tracked; an ignore rule that matches them still keeps every family out.
        self.init_git()
        self.write(self.PLAN, self.PLAN_TEXT)
        self.commit("a plan committed before the directory was ignored")
        self.write(".gitignore", "docs/plans/\n")
        self.assert_clean(sdd_check.run_check(self.tmp, only=None, changelog_all=False))

    def test_a_link_to_a_git_ignored_file_is_refused(self):
        # The plan is on this disk, so the link resolves here, and in no clean checkout.
        self.init_git()
        self.write(".gitignore", "docs/plans/\n")
        self.write(self.PLAN, self.PLAN_TEXT)
        self.write("docs/adr/0002-cites.md", "---\nkind: adr\nstatus: accepted\n---\n\n# ADR\n\n[plan](../plans/2026-03-03-scratch.md)\n")
        self.assert_finding(self.run_only("links"), "git-ignored", family="links")
        # can-fail control: the same link to a file git keeps resolves.
        self.write(".gitignore", "")
        report = self.run_only("links")
        self.assertEqual([], [f for f in report.findings if f.anchor.startswith("docs/adr/0002-cites.md")], report.render(self.tmp))

    def test_an_unignored_plan_is_an_ordinary_document(self):
        # can-fail control: the same file, not ignored, is read like any other document.
        self.init_git()
        self.write(self.PLAN, self.PLAN_TEXT)
        report = sdd_check.run_check(self.tmp, only=None, changelog_all=False)
        self.assertTrue([f for f in report.findings if f.anchor.startswith(self.PLAN)], report.render(self.tmp))

    def test_the_retired_plans_family_key_is_a_note(self):
        for value in ("error", "off"):
            self.edit(
                sdd_check.DESCRIPTOR_REL,
                "      tree-to-map: warn",
                "      plans: %s\n      tree-to-map: warn" % value,
            )
            report = self.run_only("descriptor")
            self.assert_finding(report, "check.families.plans", level="NOTE")
            self.assertEqual(0, report.exit_code())
            self.edit(sdd_check.DESCRIPTOR_REL, "      plans: %s\n" % value, "")

    def test_plan_is_still_accepted_as_an_extension_kind(self):
        self.edit(
            sdd_check.DESCRIPTOR_REL,
            "doc_kinds: [requirement, specification, adr, guide",
            "doc_kinds: [requirement, specification, adr, plan, guide",
        )
        self.assert_clean(self.run_only("descriptor"))

    def test_the_context_bundle_has_no_plans_section(self):
        desc = sdd_check.Descriptor.load(self.tmp)
        ctx = sdd_check.Context(self.tmp, desc, sdd_check.load_map(desc))
        bundle = sdd_check.context_bundle(ctx, "REQ-FOUND-001")
        self.assertNotIn("Plans", bundle)


class TestProseHelpers(unittest.TestCase):
    def test_waivers_names_every_family_in_the_comment(self):
        text = "# Title\n\n<!-- sdd-check: allow rfc2119, one-home -->\n\nProse.\n"
        self.assertEqual({"rfc2119", "one-home"}, sdd_check.waivers(text))

    def test_waivers_of_a_document_without_one(self):
        self.assertEqual(set(), sdd_check.waivers("# Title\n\nProse.\n"))

    def test_normalise_sentence_strips_markup_and_trailing_punctuation(self):
        self.assertEqual(
            "the service must read the config file",
            sdd_check.normalise_sentence("The *service* **MUST** read the `[config](x.md)` file."),
        )

    def test_keyword_sentences_carry_their_line_and_skip_keyword_free_prose(self):
        text = "# Title\n\nPlain prose here.\n\nThe gate MUST refuse the start.\n"
        self.assertEqual([(5, "The gate MUST refuse the start.")], sdd_check.keyword_sentences(text))

    def test_keyword_re_matches_whole_upper_case_words(self):
        found = sdd_check.KEYWORD_RE.findall(
            "MUST MUST NOT SHALL SHALL NOT SHOULD SHOULD NOT REQUIRED RECOMMENDED MAY OPTIONAL"
        )
        self.assertEqual(
            ["MUST", "MUST NOT", "SHALL", "SHALL NOT", "SHOULD", "SHOULD NOT",
             "REQUIRED", "RECOMMENDED", "MAY", "OPTIONAL"],
            found,
        )

    def test_keyword_re_ignores_a_longer_word_and_lower_case(self):
        self.assertEqual([], sdd_check.KEYWORD_RE.findall("MAYBE must MUSTARD shall"))


class TestRfc2119Family(BaselineCase):
    def test_keyword_in_a_requirement(self):
        self.edit(REQ_REL, "- A start with every declared variable set is accepted.",
                  "- " + NORMATIVE_SENTENCE)
        self.assert_finding(self.run_only("rfc2119"), "RFC-2119")

    def test_keyword_in_an_adr(self):
        self.write("docs/adr/ADR-001-environment.md",
                   "---\nkind: adr\nstatus: accepted\n---\n\n# ADR-001 — Environment\n\n"
                   + NORMATIVE_SENTENCE + "\n")
        finding = self.assert_finding(self.run_only("rfc2119"), "RFC-2119")
        # M5: the article agrees with the kind ("an adr", not "a adr").
        self.assertIn("belong in an adr document", finding.message)

    def test_keyword_in_a_reference(self):
        self.write("docs/reference/variables.md",
                   "---\nkind: reference\n---\n\n# Variables\n\n" + NORMATIVE_SENTENCE + "\n")
        self.assert_finding(self.run_only("rfc2119"), "RFC-2119")

    def test_keyword_in_an_operations_document(self):
        # M5: another vowel-leading kind, so the fix is not special-cased to "adr".
        # "operations" is not an RFC2119-citing kind, so this warns at the family's
        # configured severity rather than erroring.
        self.write("docs/operations/runbook.md",
                   "---\nkind: operations\n---\n\n# Runbook\n\n" + NORMATIVE_SENTENCE + "\n")
        finding = self.assert_finding(self.run_only("rfc2119"), "RFC-2119", level="WARN")
        self.assertIn("belong in an operations document", finding.message)

    def test_keyword_in_a_guide_warns_by_default(self):
        self.edit(GUIDE_REL, "Write the specification first",
                  NORMATIVE_SENTENCE + " Write the specification first")
        self.assert_finding(self.run_only("rfc2119"), "RFC-2119", level="WARN")

    def test_keyword_in_a_guide_errors_when_the_family_is_error(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "rfc2119: warn", "rfc2119: error")
        self.edit(GUIDE_REL, "Write the specification first",
                  NORMATIVE_SENTENCE + " Write the specification first")
        self.assert_finding(self.run_only("rfc2119"), "RFC-2119")

    def test_a_waived_guide_is_skipped_and_counted(self):
        self.edit(GUIDE_REL, "# Development process",
                  "<!-- sdd-check: allow rfc2119 -->\n\n# Development process")
        self.edit(GUIDE_REL, "Write the specification first",
                  NORMATIVE_SENTENCE + " Write the specification first")
        report = self.run_only("rfc2119")
        self.assert_clean(report)
        self.assertIn(GUIDE_REL, report.waived["rfc2119"])

    def test_specification_section_without_a_keyword(self):
        self.edit(SPEC_REL, "The service MUST refuse to start when a declared variable is absent.\n",
                  "The service MUST refuse to start when a declared variable is absent.\n"
                  "\n## §2 — Parity\n\nThe two manifests carry the same version.\n")
        self.assert_finding(self.run_only("rfc2119"), "no RFC-2119 keyword", level="WARN")

    def test_lower_case_modal_in_a_keyword_free_sentence(self):
        self.edit(SPEC_REL, "This document owns how the service reads its environment.",
                  "This document owns how the service reads its environment.\n\n"
                  "The gate must exit non-zero.")
        self.assert_finding(self.run_only("rfc2119"), "lower-case", level="WARN")

    def test_malformed_keyword_form(self):
        self.edit(SPEC_REL, "The service MUST refuse to start when a declared variable is absent.",
                  "The refusal is MUST when a declared variable is absent.")
        self.assert_finding(self.run_only("rfc2119"), "malformed")

    def test_keywords_outside_prose_are_not_counted(self):
        self.write("docs/notes.md",
                   "---\nkind: guide\nnote: MUST\n---\n\n# Notes\n\n"
                   "A fenced block:\n\n```\nThe service MUST refuse.\n```\n\n"
                   "An inline `MUST` span.\n\n<!-- MUST in a comment -->\n")
        self.assert_clean(self.run_only("rfc2119"))

    def test_maybe_is_not_a_keyword(self):
        self.write("docs/notes.md",
                   "---\nkind: guide\n---\n\n# Notes\n\nMAYBE the service refuses the start.\n")
        self.assert_clean(self.run_only("rfc2119"))

    def test_no_declared_kind_falls_back_to_location_and_stays_clean(self):
        for path in sorted((self.tmp / "docs").rglob("*.md")):
            text = path.read_text(encoding="utf-8")
            path.write_text(
                "\n".join(l for l in text.split("\n") if not l.startswith("kind:")),
                encoding="utf-8",
            )
        report = self.run_only("rfc2119")
        self.assertIn("rfc2119", report.families_run)
        self.assertNotIn("rfc2119", report.families_skipped)
        self.assert_clean(report)

    def test_every_document_waived_is_not_a_family_that_ran(self):
        for path in sorted((self.tmp / "docs").rglob("*.md")):
            text = path.read_text(encoding="utf-8")
            path.write_text("<!-- sdd-check: allow rfc2119 -->\n" + text, encoding="utf-8")
        report = self.run_only("rfc2119")
        self.assertEqual("every document is waived", report.families_skipped.get("rfc2119"))
        self.assertNotIn("rfc2119", report.families_run)

    def test_a_specification_without_sections_skips_that_rule(self):
        self.edit(SPEC_REL, "## §1 — Boundary (REQ-FOUND-001)", "## Boundary")
        report = self.run_only("rfc2119")
        self.assertIn("rfc2119", report.families_run)
        self.assertIn("§", report.families_skipped.get("rfc2119", ""))

    # check.rfc2119.sections: which headings open a normative section
    def set_sections(self, value):
        self.edit(sdd_check.DESCRIPTOR_REL, '    probes_catalogue: ""',
                  '    probes_catalogue: ""\n    rfc2119:\n      sections: %s' % value)

    def drop_keywords(self):
        self.edit(SPEC_REL, "The service MUST read every declared variable from the environment when it starts.",
                  "The service reads every declared variable from the environment when it starts.")
        self.edit(SPEC_REL, "The service MUST refuse to start when a declared variable is absent.",
                  "The service refuses to start when a declared variable is absent.")

    def sectionless(self, report):
        return report.families_skipped.get("rfc2119", "")

    def test_by_default_an_id_only_heading_is_not_a_section(self):
        self.edit(SPEC_REL, "## §1 — Boundary (REQ-FOUND-001)", "## Boundary (REQ-FOUND-001)")
        report = self.run_only("rfc2119")
        self.assertIn(SPEC_REL, self.sectionless(report), report.render(self.tmp))
        self.assertIn("the § section rule", self.sectionless(report))

    def test_requirement_id_counts_a_heading_that_names_an_id(self):
        self.set_sections("requirement-id")
        self.edit(SPEC_REL, "## §1 — Boundary (REQ-FOUND-001)", "## Boundary (REQ-FOUND-001)")
        report = self.run_only("rfc2119")
        self.assertNotIn(SPEC_REL, self.sectionless(report), report.render(self.tmp))
        self.assertFalse(
            [f for f in report.findings if "carries no RFC-2119 keyword" in f.message],
            report.render(self.tmp),
        )

    def test_requirement_id_warns_on_a_section_without_a_keyword(self):
        self.set_sections("requirement-id")
        self.edit(SPEC_REL, "## §1 — Boundary (REQ-FOUND-001)", "## Boundary (REQ-FOUND-001)")
        self.drop_keywords()
        self.assert_finding(self.run_only("rfc2119"), "is normative and carries no RFC-2119 keyword",
                            level="WARN")

    def test_requirement_id_does_not_count_a_section_sign_heading(self):
        self.set_sections("requirement-id")
        self.edit(SPEC_REL, "## §1 — Boundary (REQ-FOUND-001)", "## §1 — Boundary")
        report = self.run_only("rfc2119")
        self.assertIn(SPEC_REL, self.sectionless(report), report.render(self.tmp))
        self.assertIn("the requirement-id section rule", self.sectionless(report))

    def test_requirement_id_matches_on_identifier_boundaries(self):
        self.set_sections("requirement-id")
        self.edit(SPEC_REL, "## §1 — Boundary (REQ-FOUND-001)", "## Boundary (REQ-FOUND-001x, XREQ-FOUND-001)")
        report = self.run_only("rfc2119")
        self.assertIn(SPEC_REL, self.sectionless(report), report.render(self.tmp))

    def test_either_counts_both_kinds_of_heading(self):
        self.set_sections("either")
        self.edit(SPEC_REL, "## §1 — Boundary (REQ-FOUND-001)", "## §1 — Boundary")
        self.write(SPEC_REL, (self.tmp / SPEC_REL).read_text(encoding="utf-8")
                   + "\n## Reload (REQ-FOUND-001)\n\nThe service reads the variables once.\n")
        report = self.run_only("rfc2119")
        self.assertNotIn(SPEC_REL, self.sectionless(report), report.render(self.tmp))
        warned = [f.message for f in report.findings if "carries no RFC-2119 keyword" in f.message]
        self.assertEqual(1, len(warned), report.render(self.tmp))
        self.assertIn("Reload (REQ-FOUND-001)", warned[0])

    # A retired requirement keeps its heading, so its anchor still resolves, and binds nothing
    def retire(self, implementation="retired"):
        self.edit(MAP_REL, "    status: draft\n    implementation: shipped",
                  "    status: deprecated\n    implementation: %s" % implementation)

    def add_live_record(self, canonical):
        self.write(MAP_REL, (self.tmp / MAP_REL).read_text(encoding="utf-8")
                   + "  - id: REQ-FOUND-002\n    title: Reload\n"
                   "    canonical: docs/specifications/env.md#%s\n"
                   "    status: draft\n    implementation: proposed\n" % canonical)

    def keyword_warnings(self, report):
        return [f.message for f in report.findings if "carries no RFC-2119 keyword" in f.message]

    def assert_quiet_section(self, report):
        self.assertFalse(self.keyword_warnings(report), report.render(self.tmp))
        # The rule found the section; it is retired, not missing.
        self.assertNotIn(SPEC_REL, self.sectionless(report), report.render(self.tmp))

    def test_a_retired_requirement_heading_is_not_warned(self):
        self.set_sections("requirement-id")
        self.edit(SPEC_REL, "## §1 — Boundary (REQ-FOUND-001)", "## Boundary (REQ-FOUND-001)")
        self.drop_keywords()
        self.retire()
        self.assert_quiet_section(self.run_only("rfc2119"))

    def test_a_retired_requirement_heading_is_not_warned_under_every_convention(self):
        # The baseline heading carries both § and the id, so every convention reads it as a section.
        for convention in sdd_check.RFC2119_SECTIONS:
            with self.subTest(convention=convention):
                sdd_check.write_baseline(self.tmp)
                self.set_sections(convention)
                self.drop_keywords()
                self.retire()
                self.assert_quiet_section(self.run_only("rfc2119"))

    def test_a_retired_section_named_only_on_its_implements_line_is_not_warned(self):
        # The template's shape: the id sits on **Implements:**, not on the heading.
        self.edit(SPEC_REL, "## §1 — Boundary (REQ-FOUND-001)", "## §1 — Boundary")
        self.drop_keywords()
        self.retire()
        self.assert_quiet_section(self.run_only("rfc2119"))

    def test_an_implements_line_naming_a_live_requirement_still_warns(self):
        self.edit(SPEC_REL, "## §1 — Boundary (REQ-FOUND-001)", "## §1 — Boundary")
        self.drop_keywords()
        self.assert_finding(self.run_only("rfc2119"), "is normative and carries no RFC-2119 keyword",
                            level="WARN")

    def test_a_live_section_after_a_retired_one_still_warns(self):
        self.drop_keywords()
        self.retire()
        self.write(SPEC_REL, (self.tmp / SPEC_REL).read_text(encoding="utf-8")
                   + "\n## §2 — Reload\n\n**Implements:** REQ-FOUND-002\n\n"
                   "The service reads the variables once.\n")
        self.add_live_record("2--reload")
        warned = self.keyword_warnings(self.run_only("rfc2119"))
        self.assertEqual(1, len(warned), warned)
        self.assertIn("§2 — Reload", warned[0])

    def test_an_id_the_map_lacks_beside_a_retired_one_still_warns(self):
        self.set_sections("requirement-id")
        self.edit(SPEC_REL, "## §1 — Boundary (REQ-FOUND-001)", "## Boundary (REQ-FOUND-001, REQ-FOUND-099)")
        self.drop_keywords()
        self.retire()
        self.assert_finding(self.run_only("rfc2119"), "is normative and carries no RFC-2119 keyword",
                            level="WARN")

    def test_a_deprecated_requirement_still_shipped_still_warns(self):
        self.set_sections("requirement-id")
        self.edit(SPEC_REL, "## §1 — Boundary (REQ-FOUND-001)", "## Boundary (REQ-FOUND-001)")
        self.drop_keywords()
        self.retire(implementation="shipped")
        self.assert_finding(self.run_only("rfc2119"), "is normative and carries no RFC-2119 keyword",
                            level="WARN")

    def test_a_heading_naming_a_live_id_beside_a_retired_one_still_warns(self):
        self.set_sections("requirement-id")
        self.edit(SPEC_REL, "## §1 — Boundary (REQ-FOUND-001)", "## Boundary (REQ-FOUND-001, REQ-FOUND-002)")
        self.drop_keywords()
        self.retire()
        self.add_live_record("boundary-req-found-001-req-found-002")
        self.assert_finding(self.run_only("rfc2119"), "is normative and carries no RFC-2119 keyword",
                            level="WARN")


# ---------------------------------------------------------------------------
# A document with no declared kind takes its kind from its location
# ---------------------------------------------------------------------------
class TestEffectiveKindFallback(BaselineCase):
    def strip_all_kinds(self):
        for path in sorted((self.tmp / "docs").rglob("*.md")):
            text = path.read_text(encoding="utf-8")
            path.write_text(
                "\n".join(l for l in text.split("\n") if not l.startswith("kind:")),
                encoding="utf-8",
            )

    def test_one_home_also_runs_and_stays_clean(self):
        self.strip_all_kinds()
        report = sdd_check.run_check(self.tmp, only=["one-home"], changelog_all=False)
        self.assertIn("one-home", report.families_run)
        self.assertNotIn("one-home", report.families_skipped)
        self.assert_clean(report)

    def test_a_keyword_in_the_now_kindless_requirement_file_still_errors(self):
        self.strip_all_kinds()
        self.edit(
            REQ_REL,
            "The service reads its configuration from the environment when it starts.",
            "The service MUST read its configuration from the environment when it starts.",
        )
        self.assert_finding(
            self.run_only("rfc2119"), "does not belong in a requirement document"
        )

    def test_doc_kinds_still_warns_for_every_stripped_file(self):
        self.strip_all_kinds()
        report = self.run_only("doc-kinds")
        findings = [f for f in report.findings if "declares no kind" in f.message]
        stripped = sorted((self.tmp / "docs").rglob("*.md"))
        self.assertEqual(len(stripped), len(findings), report.render(self.tmp))


# ---------------------------------------------------------------------------
# The registry model: paths.requirements and paths.specifications can coincide (a
# shared directory, or a single-file requirements index beside the specifications)
# ---------------------------------------------------------------------------
class TestRegistryModelLocationFallback(BaselineCase):
    def test_specifications_wins_when_requirements_names_the_same_directory(self):
        self.edit(
            sdd_check.DESCRIPTOR_REL,
            "requirements: docs/requirements",
            "requirements: docs/specifications",
        )
        self.edit(SPEC_REL, "kind: specification\n", "")
        report = sdd_check.run_check(self.tmp, only=["rfc2119"], changelog_all=False)
        self.assertIn("rfc2119", report.families_run)
        self.assert_clean(report)

    def test_lightweight_registry_file_infers_requirement_a_spec_beside_it_does_not(self):
        self.write(
            "docs/requirements.md",
            "# Requirements\n\nThe service MUST accept configuration.\n",
        )
        self.edit(
            sdd_check.DESCRIPTOR_REL,
            "requirements: docs/requirements",
            "requirements: docs/requirements.md",
        )
        self.edit(SPEC_REL, "kind: specification\n", "")
        report = sdd_check.run_check(self.tmp, only=["rfc2119"], changelog_all=False)
        self.assert_finding(report, "does not belong in a requirement document")
        # The kind-less specification, in its own directory, must not also be pulled
        # into the "requirement" classification just because a registry file exists.
        spec_hits = [f for f in report.findings if f.anchor.startswith(SPEC_REL)]
        self.assertEqual([], spec_hits, report.render(self.tmp))


# ---------------------------------------------------------------------------
# one-home
# ---------------------------------------------------------------------------
PARITY_REL = "docs/specifications/parity.md"
SPEC_SENTENCE = "The service MUST refuse to start when a declared variable is absent."
PARITY_HEAD = """---
kind: specification
spec: SPEC-PARITY
status: draft
mode: spec-first
---

# SPEC-PARITY — Parity

## §1 — Parity

**Implements:** REQ-FOUND-001

"""


class TestOneHomeFamily(BaselineCase):
    def second_specification(self, body):
        self.write(PARITY_REL, PARITY_HEAD + body)

    def test_the_same_sentence_in_two_specifications(self):
        self.second_specification(SPEC_SENTENCE + "\n")
        finding = self.assert_finding(self.run_only("one-home"), "one home")
        self.assertEqual(
            "docs/specifications/env.md:%d" % self.line_of(SPEC_REL, SPEC_SENTENCE),
            finding.anchor,
        )
        self.assertIn(
            "%s:%d" % (PARITY_REL, self.line_of(PARITY_REL, SPEC_SENTENCE)), finding.message
        )

    def test_emphasis_and_a_missing_full_stop_still_duplicate(self):
        self.second_specification(
            "The service **MUST** refuse to start when a declared variable is absent\n"
        )
        self.assert_finding(self.run_only("one-home"), PARITY_REL)

    def test_the_same_sentence_in_a_blockquote_is_not_duplicated(self):
        # A blockquoted copy — quoting the specification to explain it — is a note, not
        # a second home for the sentence, in either document.
        self.edit(SPEC_REL, SPEC_SENTENCE, "> " + SPEC_SENTENCE)
        self.second_specification("> " + SPEC_SENTENCE + "\n")
        self.assert_clean(self.run_only("one-home"))

    def test_a_five_word_sentence_is_below_the_floor(self):
        self.edit(SPEC_REL, SPEC_SENTENCE, "The gate MUST exit non-zero.")
        self.second_specification("The gate MUST exit non-zero.\n")
        self.assert_clean(self.run_only("one-home"))

    def test_a_specification_sentence_copied_into_a_requirement(self):
        self.edit(
            REQ_REL,
            "- A start with a declared variable absent is refused, and the refusal names the variable.",
            "- " + SPEC_SENTENCE,
        )
        finding = self.assert_finding(self.run_only("one-home"), "duplicated normative prose")
        self.assertEqual(
            "%s:%d" % (REQ_REL, self.line_of(REQ_REL, SPEC_SENTENCE)), finding.anchor
        )

    def test_the_implements_marker_is_never_a_sentence(self):
        self.second_specification(
            "The two manifests MUST carry the same version at every release.\n"
        )
        self.assert_clean(self.run_only("one-home"))
        for text in ((self.tmp / SPEC_REL).read_text(), (self.tmp / PARITY_REL).read_text()):
            found = [s for _, s in sdd_check.sentences(text)]
            self.assertNotIn("**Implements:** REQ-FOUND-001", found)

    def test_every_document_waived_is_not_a_family_that_ran(self):
        for path in sorted((self.tmp / "docs").rglob("*.md")):
            text = path.read_text(encoding="utf-8")
            path.write_text("<!-- sdd-check: allow one-home -->\n" + text, encoding="utf-8")
        report = self.run_only("one-home")
        self.assertEqual("every document is waived", report.families_skipped.get("one-home"))
        self.assertNotIn("one-home", report.families_run)

    def test_a_repository_without_specifications_skips_the_family(self):
        (self.tmp / SPEC_REL).unlink()
        report = self.run_only("one-home")
        self.assertIn("specification", report.families_skipped.get("one-home", ""))
        self.assertNotIn("one-home", report.families_run)

    def test_an_empty_docs_tree_is_distinguished_from_every_document_waived(self):
        # M6: with no markdown documents at all, the skip reason must not claim every
        # document is waived — there was nothing to waive in the first place.
        for path in sorted((self.tmp / "docs").rglob("*.md")):
            path.unlink()
        report = self.run_only("one-home")
        self.assertEqual("no markdown documents", report.families_skipped.get("one-home"))
        self.assertNotIn("one-home", report.families_run)


# ---------------------------------------------------------------------------
# links
# ---------------------------------------------------------------------------
SPEC_INDEX_REL = "docs/specifications/README.md"


class TestLinksFamily(BaselineCase):
    def guide_link(self, target):
        """Put one inline link into the guide at the top of docs/."""
        self.edit(
            GUIDE_REL,
            "Write the specification first",
            "See [x](%s). Write the specification first" % target,
        )

    def test_a_target_that_does_not_exist(self):
        self.guide_link("../missing.md")
        self.assert_finding(self.run_only("links"), "no such file")

    def test_a_fragment_that_resolves_to_nothing(self):
        self.edit(SPEC_INDEX_REL, "[`SPEC-ENV`](env.md)", "[`SPEC-ENV`](env.md#nope)")
        self.assert_finding(self.run_only("links"), "fragment")

    def test_a_fragment_that_resolves_to_a_heading(self):
        self.edit(
            SPEC_INDEX_REL, "[`SPEC-ENV`](env.md)", "[`SPEC-ENV`](env.md#1--boundary-req-found-001)"
        )
        self.assert_clean(self.run_only("links"))

    def test_a_bare_fragment_in_the_same_file(self):
        self.guide_link("#development-process")
        self.assert_clean(self.run_only("links"))

    def test_a_bare_fragment_that_resolves_to_nothing(self):
        self.guide_link("#zone")
        self.assert_finding(self.run_only("links"), "fragment")

    def test_each_document_answers_for_its_own_bare_fragments(self):
        # A document's fragments resolve against its own headings, whichever document was parsed before it.
        self.write("docs/a.md", "# Alpha only\n\nSee [x](#alpha-only).\n")
        self.write("docs/b.md", "# Beta only\n\nSee [y](#beta-only).\n\nSee [z](#alpha-only).\n")
        report = self.run_only("links")
        loud = [f.anchor for f in report.findings if f.level in ("ERROR", "WARN")]
        self.assertEqual(["docs/b.md:%d" % self.line_of("docs/b.md", "[z]")], loud, report.render(self.tmp))

    def test_an_explicit_anchor_counts_as_a_fragment(self):
        self.edit(GUIDE_REL, "# Development process", '<a id="legacy-zone"></a>\n\n# Development process')
        self.guide_link("#legacy-zone")
        self.assert_clean(self.run_only("links"))

    def test_a_host_absolute_target(self):
        self.guide_link("/etc/hosts")
        self.assert_finding(self.run_only("links"), "host-absolute")

    def test_schemes_and_protocol_relative_targets_are_skipped(self):
        self.edit(
            GUIDE_REL,
            "Write the specification first",
            "See [a](https://example.org/x), [b](mailto:someone@example.org) and "
            "[c](//cdn.example.org/x.js). Write the specification first",
        )
        self.assert_clean(self.run_only("links"))

    def test_a_link_inside_a_fenced_block_is_skipped(self):
        self.edit(
            GUIDE_REL,
            "Write the specification first",
            "```\nSee [x](../missing.md).\n```\n\nWrite the specification first",
        )
        self.assert_clean(self.run_only("links"))

    def test_a_reference_definition_is_checked(self):
        self.edit(
            SPEC_INDEX_REL, "# Specifications", "# Specifications\n\n[spec]: env.md#missing"
        )
        self.assert_finding(self.run_only("links"), "fragment")

    def test_a_link_in_the_root_agents_file(self):
        self.edit(
            "AGENTS.md", "docs/development-process.md", "docs/no-such-process.md"
        )
        finding = self.assert_finding(self.run_only("links"), "no such file")
        self.assertTrue(finding.anchor.startswith("AGENTS.md:"), finding.anchor)

    def test_a_link_in_the_root_readme(self):
        self.write("README.md", "# Project\n\nSee [x](docs/nope.md).\n")
        finding = self.assert_finding(self.run_only("links"), "no such file")
        self.assertTrue(finding.anchor.startswith("README.md:"), finding.anchor)

    def test_a_target_that_resolves_outside_the_repository(self):
        self.guide_link("../../etc/hosts")
        self.assert_finding(self.run_only("links"), "target resolves outside the repository")

    def test_a_declared_path_outside_docs_is_scanned(self):
        (self.tmp / "docs/adr").rename(self.tmp / "decisions")
        self.edit(sdd_check.DESCRIPTOR_REL, "    adr: docs/adr", "    adr: decisions")
        self.edit("decisions/README.md", "# Decision records", "# Decision records\n\n[x](gone.md)")
        finding = self.assert_finding(self.run_only("links"), "no such file")
        self.assertTrue(finding.anchor.startswith("decisions/README.md:"), finding.anchor)

    def test_an_exclusion_glob_skips_the_file_and_is_printed(self):
        self.write("docs/notes-link.md", "---\nkind: guide\n---\n\n[x](gone.md)\n")
        self.assert_finding(self.run_only("links"), "no such file")
        self.edit(sdd_check.DESCRIPTOR_REL, "      exclude: []", '      exclude: ["docs/notes-link.md"]')
        report = self.run_only("links")
        self.assert_clean(report)
        self.assertEqual(["docs/notes-link.md"], report.link_exclusions)
        self.assertIn("link exclusions: docs/notes-link.md", report.render(self.tmp).split("\n"))

    def test_a_percent_encoded_space_is_decoded(self):
        self.write("docs/a file.md", "---\nkind: guide\n---\n\n# A file\n")
        self.guide_link("a%20file.md")
        self.assert_clean(self.run_only("links"))

    def test_a_percent_encoded_target_that_does_not_exist(self):
        self.guide_link("no%20file.md")
        self.assert_finding(self.run_only("links"), "no such file: no file.md")

    def test_a_waived_document_is_skipped_and_counted(self):
        self.edit(
            GUIDE_REL, "# Development process",
            "<!-- sdd-check: allow links -->\n\n# Development process",
        )
        self.guide_link("../missing.md")
        report = self.run_only("links")
        self.assert_clean(report)
        self.assertEqual([GUIDE_REL], report.waived["links"])

    def test_every_document_waived_is_not_a_family_that_ran(self):
        for path in sorted((self.tmp / "docs").rglob("*.md")) + [self.tmp / "AGENTS.md"]:
            text = path.read_text(encoding="utf-8")
            path.write_text("<!-- sdd-check: allow links -->\n" + text, encoding="utf-8")
        report = self.run_only("links")
        self.assertEqual("every document is waived", report.families_skipped.get("links"))
        self.assertNotIn("links", report.families_run)

    def test_a_repository_with_no_document_skips_the_family(self):
        for path in sorted((self.tmp / "docs").rglob("*.md")):
            path.unlink()
        (self.tmp / "AGENTS.md").unlink()
        report = self.run_only("links")
        self.assertIn("links", report.families_skipped)
        self.assertNotIn("links", report.families_run)


# ---------------------------------------------------------------------------
# changelog
# ---------------------------------------------------------------------------
CHANGELOG_REL = "CHANGELOG.md"
CHANGELOG_BULLET = (
    "- Config: the service reads every declared variable from the environment when it starts."
)
OLDER_SECTION = "\n## [0.1.0] - 2026-01-01\n\n### Added\n- Tools: fixed the path. Also fixed the name.\n"


class TestChangelogFamily(BaselineCase):
    def bullet(self, text):
        self.edit(CHANGELOG_REL, CHANGELOG_BULLET, text)

    def test_a_bullet_over_the_word_budget(self):
        self.bullet("- Tools: " + " ".join(["word"] * 40))
        finding = self.assert_finding(self.run_only("changelog"), "words", level="WARN")
        self.assertTrue(finding.anchor.startswith("CHANGELOG.md:"), finding.anchor)

    def test_a_bullet_with_a_second_sentence(self):
        self.bullet("- Tools: fixed the path. Also fixed the name.")
        self.assert_finding(self.run_only("changelog"), "one sentence", level="WARN")

    def test_a_bullet_that_argues_its_case(self):
        self.bullet("- Tools: the gate reads the descriptor because the old path rotted.")
        self.assert_finding(self.run_only("changelog"), "rationale", level="WARN")

    def test_a_bullet_that_is_an_inventory(self):
        self.bullet("- Tools: `a`, `b`, `c`, `d` and `e` are added.")
        self.assert_finding(self.run_only("changelog"), "inventory", level="WARN")

    def test_a_continuation_line_belongs_to_its_bullet(self):
        self.bullet("- Tools: fixed the path.\n  Also fixed the name.")
        self.assert_finding(self.run_only("changelog"), "one sentence", level="WARN")

    def test_an_indented_sub_bullet_is_not_folded_into_its_parent(self):
        self.bullet("- Tools: the gate reads the descriptor.\n  - A sub-point. And another.")
        self.assert_clean(self.run_only("changelog"))

    def test_an_older_section_is_left_alone_without_the_flag(self):
        self.bullet(CHANGELOG_BULLET + "\n" + OLDER_SECTION)
        self.assert_clean(self.run_only("changelog"))

    def test_an_older_section_is_linted_with_the_flag(self):
        self.bullet(CHANGELOG_BULLET + "\n" + OLDER_SECTION)
        report = sdd_check.run_check(self.tmp, only=["changelog"], changelog_all=True)
        self.assert_finding(report, "one sentence", level="WARN")

    def test_no_unreleased_section_is_a_note_and_the_family_still_ran(self):
        self.edit(CHANGELOG_REL, "## [Unreleased]", "## [0.1.0] - 2026-01-01")
        report = self.run_only("changelog")
        self.assert_finding(report, "no Unreleased section", level="NOTE")
        self.assertIn("changelog", report.families_run)
        self.assertEqual(0, report.exit_code())

    def test_a_wider_budget_lifts_the_word_count(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "      max_words: 35", "      max_words: 50")
        self.bullet("- Tools: " + " ".join(["word"] * 40))
        self.assert_clean(self.run_only("changelog"))

    def test_a_changelog_path_that_names_no_file(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "      path: CHANGELOG.md", "      path: docs/CHANGELOG.md")
        self.assert_finding(self.run_only("changelog"), "docs/CHANGELOG.md")

    def test_a_waived_changelog_is_skipped_and_counted(self):
        self.edit(CHANGELOG_REL, "# Changelog", "# Changelog\n\n<!-- sdd-check: allow changelog -->")
        self.bullet("- Tools: fixed the path. Also fixed the name.")
        report = self.run_only("changelog")
        self.assert_clean(report)
        self.assertEqual([CHANGELOG_REL], report.waived["changelog"])
        self.assertNotIn("changelog", report.families_run)

    def test_an_unreleased_section_without_a_bullet_skips_the_rules(self):
        self.bullet("")
        report = self.run_only("changelog")
        self.assertIn("changelog", report.families_run)
        self.assertIn("bullet", report.families_skipped.get("changelog", ""))


# ---------------------------------------------------------------------------
# The report and the command line
# ---------------------------------------------------------------------------
class TestReport(BaselineCase):
    def test_first_line_states_what_ran_against_what(self):
        report = sdd_check.run_check(self.tmp, only=None, changelog_all=False)
        first = report.render(self.tmp).split("\n")[0]
        self.assertRegex(first, r"^sdd-check %s · .* · profile formal · 1 REQ records$" % re.escape(sdd_check.__version__))

    def test_finding_line_format(self):
        (self.tmp / SPEC_REL).unlink()
        report = self.run_only("map-to-tree")
        lines = report.render(self.tmp).split("\n")
        wanted = [l for l in lines if l.startswith("[map-to-tree] ERROR REQ-FOUND-001: ")]
        self.assertTrue(wanted, report.render(self.tmp))
        self.assertIn("canonical file missing", wanted[0])

    def test_summary_line_for_a_clean_run(self):
        report = sdd_check.run_check(self.tmp, only=None, changelog_all=False)
        expected = "sdd-check: OK — %d checks, 0 errors, 0 warnings" % len(report.families_run)
        self.assertIn(expected, report.render(self.tmp).split("\n"))

    def test_summary_line_for_a_failed_run(self):
        (self.tmp / SPEC_REL).unlink()
        report = self.run_only("map-to-tree")
        self.assertIn(
            "sdd-check: FAILED — %d errors, %d warnings" % (report.errors(), report.warnings()),
            report.render(self.tmp).split("\n"),
        )

    def test_families_run_and_skipped_are_named(self):
        report = sdd_check.run_check(self.tmp, only=None, changelog_all=False)
        expected = [
            f for f in sdd_check.FAMILIES if f in sdd_check.CHECKS and f not in ("draft-reason", "archive")
        ]
        self.assertEqual(expected, report.families_run)
        rendered = report.render(self.tmp)
        self.assertIn("families run: %s;" % ", ".join(expected), rendered)
        self.assertIn("draft-reason (off)", rendered)
        self.assertIn("archive (no archive page)", rendered)
        for family, reason in report.families_skipped.items():
            self.assertIn("%s (%s)" % (family, reason), rendered)

    def test_waived_families_are_counted_in_the_summary(self):
        self.write(
            "docs/notes.md",
            "<!-- sdd-check: allow doc-kinds -->\n\n# Notes\n\nProse with no frontmatter.\n",
        )
        report = self.run_only("doc-kinds")
        self.assert_clean(report)
        self.assertEqual(["docs/notes.md"], report.waived["doc-kinds"])
        lines = report.render(self.tmp).split("\n")
        self.assertIn("waived: doc-kinds (1 files)", lines)
        families_at = [i for i, l in enumerate(lines) if l.startswith("families run: ")][0]
        self.assertEqual(families_at + 1, lines.index("waived: doc-kinds (1 files)"))

    def test_no_waiver_line_when_nothing_is_waived(self):
        # Nothing in the baseline waives doc-kinds, so that family prints no waiver line.
        self.assertNotIn("waived:", self.run_only("doc-kinds").render(self.tmp))

    def test_the_baseline_waiver_is_named_in_a_full_run(self):
        report = sdd_check.run_check(self.tmp, only=None, changelog_all=False)
        self.assertIn("waived: rfc2119 (1 files)", report.render(self.tmp).split("\n"))
        self.assertEqual(["docs/specifications/README.md"], report.waived["rfc2119"])

    def test_link_exclusions_are_printed_when_set(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "      exclude: []", '      exclude: ["docs/vendor/**"]')
        report = sdd_check.run_check(self.tmp, only=None, changelog_all=False)
        self.assertIn("link exclusions: docs/vendor/**", report.render(self.tmp).split("\n"))

    def test_missing_map_skips_the_record_families(self):
        (self.tmp / MAP_REL).unlink()
        report = sdd_check.run_check(self.tmp, only=None, changelog_all=False)
        self.assertEqual(1, report.exit_code())
        rendered = report.render(self.tmp)
        self.assertIn("[map-schema] ERROR docs/specifications/traceability.yaml: ", rendered)
        for family in ("map-to-tree", "index-sync", "tree-to-map"):
            self.assertEqual("map unavailable", report.families_skipped.get(family), rendered)

    def test_unparseable_map_names_the_file_and_line(self):
        self.write(MAP_REL, "requirements:\n  - id: REQ-FOUND-001\n\tbroken: true\n")
        report = sdd_check.run_check(self.tmp, only=None, changelog_all=False)
        finding = [f for f in report.findings if f.family == "map-schema"][0]
        self.assertEqual("ERROR", finding.level)
        self.assertEqual("docs/specifications/traceability.yaml:3", finding.anchor)
        self.assertEqual(1, report.exit_code())

    def test_note_never_changes_the_exit_code(self):
        report = sdd_check.Report()
        report.mark_run("doc-kinds")
        report.add("doc-kinds", "NOTE", "docs/x.md", "a note")
        self.assertEqual(0, report.exit_code())

    def test_a_run_in_which_no_family_ran_is_not_exit_zero(self):
        report = sdd_check.Report()
        self.assertEqual(2, report.exit_code())


class TestCommandLine(BaselineCase):
    def run_main(self, argv):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = sdd_check.main(argv)
        return code, buffer.getvalue()

    def test_check_returns_zero_on_a_clean_repository(self):
        code, out = self.run_main(["check", "--root", str(self.tmp)])
        self.assertEqual(0, code, out)
        self.assertIn("sdd-check: OK", out)

    def test_check_returns_one_on_an_error(self):
        (self.tmp / SPEC_REL).unlink()
        code, out = self.run_main(["check", "--root", str(self.tmp)])
        self.assertEqual(1, code, out)
        self.assertIn("sdd-check: FAILED", out)

    def test_exit_two_report_is_two_lines(self):
        (self.tmp / sdd_check.DESCRIPTOR_REL).unlink()
        report = sdd_check.run_check(self.tmp, only=None, changelog_all=False)
        lines = report.render(self.tmp).split("\n")
        self.assertEqual(2, len(lines), lines)
        self.assertTrue(lines[0].startswith("sdd-check %s · " % sdd_check.__version__), lines[0])
        self.assertTrue(lines[1].startswith("sdd-check: FAILED — "), lines[1])
        self.assertIn("docs/.sdd.yaml", lines[1])
        self.assertEqual(2, report.exit_code())

    def test_missing_descriptor_returns_two(self):
        (self.tmp / sdd_check.DESCRIPTOR_REL).unlink()
        code, out = self.run_main(["check", "--root", str(self.tmp)])
        self.assertEqual(2, code, out)
        self.assertIn("docs/.sdd.yaml", out)

    def test_unparseable_descriptor_returns_two(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "  profile: full", "  profile: full\n\tbroken: true")
        code, out = self.run_main(["check", "--root", str(self.tmp)])
        self.assertEqual(2, code, out)
        self.assertIn("docs/.sdd.yaml", out)

    def test_wrong_shape_sdd_key_returns_two(self):
        # AI1: a wrong-shape `sdd:` key (a scalar, not a mapping) must fail closed with
        # one clear message naming the file and the line — never fall back every field
        # to its default and produce a cascade of misleading findings.
        self.write(sdd_check.DESCRIPTOR_REL, "sdd: hello\n")
        code, out = self.run_main(["check", "--root", str(self.tmp)])
        self.assertEqual(2, code, out)
        self.assertIn("docs/.sdd.yaml:1", out)
        self.assertIn("sdd:", out)
        self.assertIn("mapping", out)

    def test_unknown_family_returns_two(self):
        code, out = self.run_main(["check", "--root", str(self.tmp), "--only", "links,nope"])
        self.assertEqual(2, code, out)
        self.assertIn("unknown family", out)

    def test_only_an_off_family_verifies_nothing_and_returns_two(self):
        code, out = self.run_main(["check", "--root", str(self.tmp), "--only", "draft-reason"])
        self.assertEqual(2, code, out)
        self.assertIn("families run: none", out)
        # P5: a run that verified nothing never prints OK.
        self.assertNotIn("sdd-check: OK", out)
        self.assertIn("sdd-check: FAILED — no family ran (not selected; off)", out)

    def test_every_family_off_says_no_family_ran(self):
        text = (self.tmp / "docs/.sdd.yaml").read_text(encoding="utf-8")
        for family in sdd_check.FAMILIES:
            text = text.replace("      %s: error\n" % family, "      %s: off\n" % family)
            text = text.replace("      %s: warn\n" % family, "      %s: off\n" % family)
        self.write("docs/.sdd.yaml", text)
        code, out = self.run_main(["check", "--root", str(self.tmp)])
        self.assertEqual(2, code, out)
        self.assertIn("sdd-check: FAILED — no family ran (off)", out)

    def test_cli_errors_print_one_line(self):
        # P9: each invalid command line is exit 2 and one line naming the problem.
        cases = [
            (["frobnicate"], "unknown command 'frobnicate'"),
            (["check", "--root", str(self.tmp), "--only", "nope"], "unknown family 'nope'"),
            (["check", "--bogus"], "unknown option '--bogus'"),
            (["generate", "--root", str(self.tmp), "extra"], "generate takes no positional"),
            (["selftest", "extra"], "selftest takes no positional"),
            (["check", "--root", str(self.tmp), "--verify"], "--verify"),
        ]
        for argv, fragment in cases:
            code, out = self.run_main(argv)
            self.assertEqual(2, code, (argv, out))
            self.assertEqual(1, len(out.strip().split("\n")), (argv, out))
            self.assertIn(fragment, out)

    def test_verify_on_check_returns_two(self):
        code, out = self.run_main(["check", "--root", str(self.tmp), "--verify"])
        self.assertEqual(2, code, out)
        self.assertIn("--verify", out)

    def test_changelog_all_on_generate_returns_two(self):
        code, out = self.run_main(["generate", "--root", str(self.tmp), "--changelog-all"])
        self.assertEqual(2, code, out)
        self.assertIn("--changelog-all", out)

    def test_unknown_command_returns_two(self):
        code, out = self.run_main(["frobnicate"])
        self.assertEqual(2, code, out)
        self.assertIn("unknown command", out)

    def test_version(self):
        code, out = self.run_main(["--version"])
        self.assertEqual(0, code)
        self.assertEqual("0.26.0", out.strip())
        self.assertEqual("0.26.0", sdd_check.__version__)

    def test_only_on_generate_returns_two(self):
        # M1: --only is common to the command line but only `check` honours it; the
        # other commands must reject it with exit 2 rather than silently ignore it.
        code, out = self.run_main(["generate", "--root", str(self.tmp), "--only", "links"])
        self.assertEqual(2, code, out)
        self.assertIn("--only", out)
        self.assertIn("generate", out)

    def test_only_on_context_returns_two(self):
        code, out = self.run_main(
            ["context", "REQ-FOUND-001", "--root", str(self.tmp), "--only", "links"]
        )
        self.assertEqual(2, code, out)
        self.assertIn("--only", out)
        self.assertIn("context", out)

    def test_only_on_selftest_returns_two(self):
        code, out = self.run_main(["selftest", "--root", str(self.tmp), "--only", "links"])
        self.assertEqual(2, code, out)
        self.assertIn("--only", out)
        self.assertIn("selftest", out)

    def test_generate_command_is_clean_on_a_current_baseline(self):
        code, out = self.run_main(["generate", "--root", str(self.tmp)])
        self.assertEqual(0, code, out)
        self.assertEqual("", out.strip())

    def test_generate_verify_command_is_clean_on_a_current_baseline(self):
        code, out = self.run_main(["generate", "--verify", "--root", str(self.tmp)])
        self.assertEqual(0, code, out)
        self.assertEqual("", out.strip())

    def test_context_command_prints_the_bundle(self):
        code, out = self.run_main(["context", "REQ-FOUND-001", "--root", str(self.tmp)])
        self.assertEqual(0, code, out)
        self.assertIn("Index row", out)
        self.assertIn("tests/env_test.py", out)

    def test_context_command_unknown_id_returns_two(self):
        code, out = self.run_main(["context", "REQ-FOUND-999", "--root", str(self.tmp)])
        self.assertEqual(2, code, out)
        self.assertIn("no record", out)

    def test_selftest_command_returns_zero(self):
        code, out = self.run_main(["selftest", "--root", str(self.tmp)])
        self.assertEqual(0, code, out)
        self.assertIn("selftest: OK", out)


# ---------------------------------------------------------------------------
# The interfaces later builds call
# ---------------------------------------------------------------------------
class TestInterfaces(BaselineCase):
    def test_descriptor_accessors(self):
        desc = sdd_check.Descriptor.load(self.tmp)
        self.assertEqual(r"REQ-[A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*){0,2}-\d{3,}", desc.req_pattern().pattern)
        self.assertEqual(self.tmp / "docs/requirements/README.md", desc.requirements_index_path())
        self.assertEqual(self.tmp / "docs/requirements", desc.requirements_dir())
        self.assertIn(self.tmp / "docs/specifications/env.md", desc.specification_files())
        self.assertEqual([self.tmp / "docs"], desc.docs_roots())
        self.assertEqual(["the specifications in docs/specifications"], desc.ground_truth_sources())
        self.assertEqual({}, desc.upstream_relations())
        self.assertEqual("error", desc.severity("descriptor"))
        self.assertEqual("off", desc.severity("draft-reason"))

    def test_flat_numeric_pattern(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "req_style: area-prefixed", "req_style: flat-numeric")
        desc = sdd_check.Descriptor.load(self.tmp)
        self.assertEqual(r"REQ-\d{3,}", desc.req_pattern().pattern)

    def test_named_upstream_relations(self):
        self.edit(sdd_check.DESCRIPTOR_REL, '  upstream: ""',
                  "  upstream:\n    core:\n      repo: example.org/core\n      role: consumed")
        desc = sdd_check.Descriptor.load(self.tmp)
        self.assertEqual({"core": {"repo": "example.org/core", "role": "consumed"}},
                         desc.upstream_relations())

    def test_scalar_upstream_normalises_to_a_named_relation(self):
        # BI1: references/cross-repo-gap.md documents the scalar form as one relation
        # NAMED "upstream" with role: consumed — not one keyed by the repo string,
        # which would give an unpredictable key any caller deriving a path or message
        # from the relation name would have to special-case.
        self.edit(sdd_check.DESCRIPTOR_REL, '  upstream: ""', '  upstream: "example.org/core"')
        desc = sdd_check.Descriptor.load(self.tmp)
        self.assertEqual(
            {"upstream": {"repo": "example.org/core", "role": "consumed"}},
            desc.upstream_relations(),
        )

    def test_context_reads_files_and_lists_docs(self):
        desc = sdd_check.Descriptor.load(self.tmp)
        ctx = sdd_check.Context(self.tmp, desc, sdd_check.load_map(desc))
        self.assertIn("REQ-FOUND-001", ctx.records_by_id)
        self.assertIn("SPEC-ENV", ctx.read(self.tmp / SPEC_REL))
        names = [ctx.rel(path) for path in ctx.docs_files()]
        self.assertIn("docs/specifications/env.md", names)
        self.assertNotIn("AGENTS.md", names)
        self.assertIsNone(ctx.git("status", "--short"))

    def test_records_carry_their_line_number(self):
        desc = sdd_check.Descriptor.load(self.tmp)
        records = sdd_check.load_map(desc)
        self.assertEqual(1, len(records))
        self.assertEqual(3, records[0].line)
        self.assertEqual([], records[0].unknown_keys)
        self.assertTrue(records[0].enforced())
        self.assertEqual(["src/env", "tests/env_test.py"], records[0].evidence())


# ---------------------------------------------------------------------------
# Rules the first build shipped without a test
# ---------------------------------------------------------------------------
class TestDescriptorRules(BaselineCase):
    def test_flat_numeric_declares_no_areas(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "req_style: area-prefixed", "req_style: flat-numeric")
        self.assert_finding(self.run_only("descriptor"), "req_areas", family="descriptor")

    def test_declared_path_must_exist(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "adr: docs/adr", "adr: docs/decisions")
        self.assert_finding(self.run_only("descriptor"), "does not exist", family="descriptor")

    def test_traceability_path_must_exist(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "traceability: docs/specifications/traceability.yaml",
                  "traceability: docs/specifications/nope.yaml")
        self.assert_finding(self.run_only("descriptor"), "traceability", family="descriptor")

    def test_default_mode_vocabulary(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "default_mode: spec-first", "default_mode: guessing")
        self.assert_finding(self.run_only("descriptor"), "default_mode", family="descriptor")

    def test_doc_kinds_may_be_extended(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "reference, upstream]", "reference, upstream, benchmark]")
        self.assert_clean(self.run_only("descriptor"))

    def test_doc_kinds_must_keep_the_normative_kinds(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "specification, adr, guide", "specification, guide")
        self.assert_finding(self.run_only("descriptor"), "adr", family="descriptor")


class TestMapSchemaRules(BaselineCase):
    def test_id_style_mismatch(self):
        self.edit(MAP_REL, "id: REQ-FOUND-001", "id: REQ-001")
        self.assert_finding(self.run_only("map-schema"), "style", family="map-schema")

    def test_id_with_sub_areas(self):
        self.edit(MAP_REL, "id: REQ-FOUND-001", "id: REQ-FOUND-SCAL-001")
        self.assert_clean(self.run_only("map-schema"))
        self.edit(MAP_REL, "id: REQ-FOUND-SCAL-001", "id: REQ-FOUND-SCAL-P99-001")
        self.assert_clean(self.run_only("map-schema"))

    def test_id_with_three_sub_areas(self):
        self.edit(MAP_REL, "id: REQ-FOUND-001", "id: REQ-FOUND-A-B-C-001")
        self.assert_finding(self.run_only("map-schema"), "style", family="map-schema")

    def test_sub_areas_leave_the_area_checked(self):
        self.edit(MAP_REL, "id: REQ-FOUND-001", "id: REQ-OTHER-SCAL-001")
        self.assert_finding(self.run_only("map-schema"), "not declared in req_areas: 'OTHER'")
        self.edit(MAP_REL, "id: REQ-OTHER-SCAL-001", "id: REQ-BENCH-SCAL-001")
        self.assert_finding(self.run_only("map-schema"), "excluded area 'BENCH'")

    def test_required_field_missing(self):
        self.edit(MAP_REL, "    title: Environment boundary\n", "")
        self.assert_finding(self.run_only("map-schema"), "title is required", family="map-schema")

    def test_status_vocabulary(self):
        self.edit(MAP_REL, "    status: draft", "    status: rough")
        self.assert_finding(self.run_only("map-schema"), "status", family="map-schema")

    def test_list_field_that_is_not_a_list(self):
        self.edit(MAP_REL, "    packages:\n      - src/env\n", "    packages: src/env\n")
        self.assert_finding(self.run_only("map-schema"), "must be a list of strings", family="map-schema")


class TestMapToTreeRules(BaselineCase):
    def anchor_above_the_section(self):
        self.edit(SPEC_REL, "## §1 — Boundary", '<a id="legacy-boundary"></a>\n\n## §1 — Boundary')
        self.edit(MAP_REL, "#1--boundary-req-found-001", "#legacy-boundary")

    def move_the_marker_into_a_later_section(self):
        # Neutralize the id's case in the §1 heading too, so the heading-names-the-
        # identifier back-edge (case-sensitive) doesn't paper over the marker having
        # moved out of the section — the anchor still resolves the same slug either way.
        self.edit(SPEC_REL, "(REQ-FOUND-001)", "(req-found-001)")
        self.edit(SPEC_REL, "**Implements:** REQ-FOUND-001\n\n", "")
        path = self.tmp / SPEC_REL
        path.write_text(path.read_text() + "\n## §2 — Later\n\n**Implements:** REQ-FOUND-001\n")

    def test_anchor_above_a_heading_slices_that_heading(self):
        self.anchor_above_the_section()
        self.assert_clean(self.run_only("map-to-tree"))

    def test_anchor_above_a_heading_does_not_reach_the_next_section(self):
        self.anchor_above_the_section()
        self.move_the_marker_into_a_later_section()
        self.assert_finding(self.run_only("map-to-tree"), "Implements", family="map-to-tree")

    def test_anchor_inside_a_section_uses_that_section(self):
        self.edit(SPEC_REL, "**Implements:** REQ-FOUND-001",
                  '<a id="legacy-boundary"></a>\n\n**Implements:** REQ-FOUND-001')
        self.edit(MAP_REL, "#1--boundary-req-found-001", "#legacy-boundary")
        self.assert_clean(self.run_only("map-to-tree"))

    def test_missing_tests_path(self):
        self.edit(MAP_REL, "      - tests/env_test.py", "      - tests/nope.py")
        self.assert_finding(self.run_only("map-to-tree"), "missing tests path", family="map-to-tree")

    def test_missing_operations_path(self):
        self.edit(MAP_REL, "    tests:", "    operations:\n      - docs/operations/nope.md\n    tests:")
        self.assert_finding(self.run_only("map-to-tree"), "missing operations path", family="map-to-tree")

    def test_operations_entry_must_be_a_file(self):
        self.edit(MAP_REL, "    tests:", "    operations:\n      - docs\n    tests:")
        finding = self.assert_finding(self.run_only("map-to-tree"), "must be a file", family="map-to-tree")
        self.assertIn("an operations entry", finding.message)

    def test_probe_resolved_by_a_citing_test(self):
        self.edit(MAP_REL, "    tests:", "    probes:\n      - PROBE-001\n    tests:")
        self.edit("tests/env_test.py", "REQ-FOUND-001", "REQ-FOUND-001 / PROBE-001")
        self.assert_clean(self.run_only("map-to-tree"))


class TestIndexSyncRules(BaselineCase):
    def test_stability_cell_disagrees(self):
        self.edit(INDEX_REL, "| Draft | shipped |", "| Stable | shipped |")
        self.assert_finding(self.run_only("index-sync"), "Stability", family="index-sync")

    def test_one_named_column_and_one_positional(self):
        self.edit(
            INDEX_REL,
            "| ID | Title | Spec | Stability | Implementation |",
            "| ID | Title | Spec | Stability | Build |",
        )
        self.edit(INDEX_REL, "| Draft | shipped |", "| Draft | planned |")
        self.assert_finding(self.run_only("index-sync"), "Implementation", family="index-sync")

    def test_an_unnamed_axis_in_a_narrow_table_warns_instead_of_guessing(self):
        self.edit(
            INDEX_REL, "| ID | Title | Spec | Stability | Implementation |", "| ID | Title | Implementation |"
        )
        self.edit(INDEX_REL, "|---|---|---|---|---|", "|---|---|---|")
        self.edit(
            INDEX_REL,
            "| Environment boundary | [`SPEC-ENV §1`](../specifications/env.md#1--boundary-req-found-001) "
            "| Draft | shipped |",
            "| Environment boundary | shipped |",
        )
        report = self.run_only("index-sync")
        self.assertEqual([], self.levelled(report, "ERROR"), report.render(self.tmp))
        finding = self.assert_finding(
            report, "the index table names no Stability column", level="WARN"
        )
        self.assertEqual("index-sync", finding.family)
        self.assertEqual("docs/requirements/README.md:11", finding.anchor)

    def test_the_five_column_template_shape_is_clean(self):
        self.assert_clean(self.run_only("index-sync"))

    def test_last_two_columns_when_no_header_matches(self):
        self.edit(
            INDEX_REL,
            "| ID | Title | Spec | Stability | Implementation |",
            "| ID | Title | Spec | Stage | Build |",
        )
        self.edit(INDEX_REL, "| Draft | shipped |", "| Draft | planned |")
        self.assert_finding(self.run_only("index-sync"), "Implementation", family="index-sync")


class TestTreeToMapRules(BaselineCase):
    def test_the_baseline_test_file_cites_its_requirement(self):
        self.assertIn("REQ-FOUND-001", (self.tmp / "tests/env_test.py").read_text())
        self.assert_clean(self.run_only("tree-to-map"))
        self.edit(MAP_REL, "    tests:\n      - tests/env_test.py\n", "")
        self.assert_finding(self.run_only("tree-to-map"), "lists no tests", level="WARN")

    def test_missing_code_root_is_reported(self):
        # L1.1: a configured root that does not exist is a descriptor ERROR (it used to be
        # a tree-to-map WARN); the roots that do exist are still scanned.
        self.edit(sdd_check.DESCRIPTOR_REL, "code_roots: []", "code_roots: [src, nowhere]")
        self.assert_finding(self.run_only("descriptor"), "check.code_roots: 'nowhere' does not exist")
        self.write("src/env/extra.py", "# REQ-FOUND-077\n")
        report = self.run_only("tree-to-map")
        self.assertIn("tree-to-map", report.families_run)
        self.assert_finding(report, "unknown identifier cited", level="WARN")

    def test_no_existing_code_root_skips_tree_to_map(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "code_roots: []", "code_roots: [nowhere, gone]")
        report = self.run_only("tree-to-map")
        self.assertNotIn("tree-to-map", report.families_run)
        self.assertEqual("no configured code root exists", report.families_skipped.get("tree-to-map"))

    def test_wrong_shape_code_roots_and_test_globs_are_descriptor_errors(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "code_roots: []", "code_roots: src")
        self.edit(sdd_check.DESCRIPTOR_REL, 'test_globs: ["*_test.py"]', "test_globs: [1, 2]")
        report = self.run_only("descriptor")
        self.assert_finding(report, "check.code_roots must be a list of strings")
        self.assert_finding(report, "check.test_globs must be a list of strings")
        report = self.run_only("tree-to-map")
        self.assertNotIn("tree-to-map", report.families_run)
        self.assertIn("not a list of strings", report.families_skipped.get("tree-to-map", ""))

    def test_wrong_type_max_words_is_a_descriptor_error(self):
        # L1.2
        for value in ('"thirty"', "true", "3.5"):
            with self.subTest(value=value):
                sdd_check.write_baseline(self.tmp)
                self.edit(sdd_check.DESCRIPTOR_REL, "max_words: 35", "max_words: %s" % value)
                self.assert_finding(
                    self.run_only("descriptor"), "check.changelog.max_words must be an integer"
                )

    def test_dot_files_are_scanned(self):
        self.write("src/.hidden.py", "# REQ-FOUND-077\n")
        self.assert_finding(self.run_only("tree-to-map"), "unknown identifier cited", level="WARN")

    def test_a_nested_docs_directory_is_scanned(self):
        self.write("src/docs/note.txt", "REQ-FOUND-077\n")
        self.assert_finding(self.run_only("tree-to-map"), "unknown identifier cited", level="WARN")

    def test_a_file_that_is_not_utf8_is_skipped(self):
        (self.tmp / "src/env/blob.bin").write_bytes(b"\xff\xfe REQ-FOUND-077 \x00\x01")
        self.assert_clean(self.run_only("tree-to-map"))


class TestMapUnavailable(BaselineCase):
    def test_map_schema_reports_even_when_it_is_off(self):
        self.edit(sdd_check.DESCRIPTOR_REL, "map-schema: error", "map-schema: off")
        (self.tmp / MAP_REL).unlink()
        report = sdd_check.run_check(self.tmp, only=None, changelog_all=False)
        self.assert_finding(report, "traceability map is missing", family="map-schema")
        self.assertIn("map-schema", report.families_run)
        self.assertNotIn("map-schema", report.families_skipped)

    def test_map_schema_reports_even_when_it_is_not_selected(self):
        (self.tmp / MAP_REL).unlink()
        report = sdd_check.run_check(self.tmp, only=["tree-to-map"], changelog_all=False)
        self.assert_finding(report, "traceability map is missing", family="map-schema")
        self.assertEqual(["map-schema"], report.families_run)
        self.assertEqual("map unavailable", report.families_skipped.get("tree-to-map"))


class TestTreeToMapUnderGit(GitCase):
    def test_an_ignored_directory_is_not_scanned(self):
        self.write(".gitignore", "scratch/\n")
        self.write("scratch/note.py", "# REQ-FOUND-077\n")
        self.init_git()
        self.commit("baseline")
        self.assert_clean(self.run_only("tree-to-map"))

    def test_an_untracked_file_that_is_not_ignored_is_scanned(self):
        # M9: the file must stay untracked (created after the baseline commit) so this
        # test actually depends on --others --exclude-standard. Committing it first (as
        # an earlier version of this test did) makes --cached alone find it, so a
        # regression dropping those flags would pass anyway.
        self.init_git()
        self.commit("baseline")
        self.write("scratch/note.py", "# REQ-FOUND-077\n")
        self.assert_finding(self.run_only("tree-to-map"), "unknown identifier cited", level="WARN")


# ---------------------------------------------------------------------------
# Generators: the requirements-index, specifications-index and adr-index tables, and
# the requirement detail-file status lines
# ---------------------------------------------------------------------------
EXPECTED_REQUIREMENTS_INDEX = (
    "| ID | Title | Spec | Stability | Implementation |\n"
    "|---|---|---|---|---|\n"
    "| [REQ-FOUND-001](REQ-FOUND-001.md) | Environment boundary | "
    "[`SPEC-ENV §1`](../specifications/env.md#1--boundary-req-found-001) | Draft | shipped |"
)


class TestGenerators(BaselineCase):
    def ctx(self):
        desc = sdd_check.Descriptor.load(self.tmp)
        return sdd_check.Context(self.tmp, desc, sdd_check.load_map(desc))

    def test_render_requirements_index_matches_the_fixture(self):
        self.assertEqual(EXPECTED_REQUIREMENTS_INDEX, sdd_check.render_requirements_index(self.ctx()))

    def test_a_retired_record_renders_retired(self):
        self.edit(MAP_REL, "    status: draft", "    status: deprecated")
        self.edit(MAP_REL, "implementation: shipped", "implementation: retired")
        rendered = sdd_check.render_requirements_index(self.ctx())
        self.assertIn("| Deprecated | retired |", rendered)

    def test_id_cell_is_plain_when_the_detail_file_is_missing(self):
        (self.tmp / REQ_REL).unlink()
        rendered = sdd_check.render_requirements_index(self.ctx())
        self.assertIn("| REQ-FOUND-001 | Environment boundary |", rendered)
        self.assertNotIn("[REQ-FOUND-001]", rendered)

    def test_generate_rewrites_stale_blocks_and_detail_frontmatter(self):
        self.edit(INDEX_REL, "Draft | shipped |", "Landed | proposed |")
        self.edit(REQ_REL, "status: draft", "status: stable")
        code, written = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(0, code)
        self.assertIn("docs/requirements/README.md", written)
        self.assertIn("docs/requirements/REQ-FOUND-001.md", written)
        self.assertIn(EXPECTED_REQUIREMENTS_INDEX, (self.tmp / INDEX_REL).read_text(encoding="utf-8"))
        self.assertIn("status: draft", (self.tmp / REQ_REL).read_text(encoding="utf-8"))
        self.assertNotIn("status: stable", (self.tmp / REQ_REL).read_text(encoding="utf-8"))

    def test_generate_preserves_an_inline_comment_and_every_other_byte(self):
        original = (self.tmp / REQ_REL).read_text(encoding="utf-8")
        modified = original.replace(
            "status: draft\n", "status: draft  # under review\n"
        ).replace(
            "implementation: shipped\n", "implementation: shipped  # verified in prod\n"
        )
        self.assertNotEqual(original, modified, "fixture drift: nothing to comment on")
        self.write(REQ_REL, modified)
        self.edit(MAP_REL, "status: draft", "status: stable")
        self.edit(MAP_REL, "implementation: shipped", "implementation: landed")
        code, written = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(0, code, written)
        self.assertIn(REQ_REL, written)
        rewritten = (self.tmp / REQ_REL).read_text(encoding="utf-8")
        expected = modified.replace(
            "status: draft  # under review", "status: stable  # under review"
        ).replace(
            "implementation: shipped  # verified in prod",
            "implementation: landed  # verified in prod",
        )
        # Every byte outside the two value tokens is untouched — not just "the comments
        # survived", the whole file diffs only at the two rewritten words.
        self.assertEqual(expected, rewritten)

    def test_generate_a_second_time_writes_nothing(self):
        self.edit(INDEX_REL, "Draft | shipped |", "Landed | proposed |")
        sdd_check.generate(self.tmp, verify=False)
        code, written = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(0, code)
        self.assertEqual([], written)

    def test_generate_verify_reports_a_diff_when_stale_and_nothing_when_current(self):
        self.edit(INDEX_REL, "Draft | shipped |", "Landed | proposed |")
        code, diff = sdd_check.generate(self.tmp, verify=True)
        self.assertEqual(1, code)
        self.assertTrue(any("Landed | proposed" in line for line in diff), diff)
        sdd_check.generate(self.tmp, verify=False)
        code, diff = sdd_check.generate(self.tmp, verify=True)
        self.assertEqual(0, code)
        self.assertEqual([], diff)

    def test_generate_reuses_checks_descriptor_failure_report(self):
        (self.tmp / sdd_check.DESCRIPTOR_REL).unlink()
        code, lines = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(2, code)
        self.assertEqual(2, len(lines), lines)
        self.assertTrue(lines[1].startswith("sdd-check: FAILED — "), lines[1])

    def test_a_block_in_agents_md_links_relative_to_its_own_home(self):
        agents = (self.tmp / "AGENTS.md").read_text(encoding="utf-8")
        self.write(
            "AGENTS.md",
            agents + "\n<!-- sdd:generated requirements-index -->\n\n<!-- /sdd:generated -->\n",
        )
        code, written = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(0, code, written)
        self.assertIn("AGENTS.md", written)
        text = (self.tmp / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("[REQ-FOUND-001](docs/requirements/REQ-FOUND-001.md)", text)
        self.assertIn("docs/specifications/env.md#1--boundary-req-found-001", text)
        report = sdd_check.run_check(self.tmp, only=["links", "generated"], changelog_all=False)
        self.assert_clean(report)

    def test_generate_reports_a_skipped_unclosed_block_and_exits_one(self):
        self.write(
            "docs/requirements/orphan.md",
            "---\nkind: reference\n---\n\n<!-- sdd:generated requirements-index -->\n\nno close\n",
        )
        code, lines = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(1, code, lines)
        self.assertTrue(
            any("unclosed generated block" in line for line in lines), lines
        )

    def test_generate_reports_a_skipped_unknown_block_and_exits_one(self):
        self.write(
            "docs/requirements/orphan.md",
            "---\nkind: reference\n---\n\n<!-- sdd:generated plans-index -->\n\n<!-- /sdd:generated -->\n",
        )
        code, lines = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(1, code, lines)
        self.assertTrue(any("unknown block" in line for line in lines), lines)

    def test_generate_regenerates_a_well_formed_block_that_follows_an_unclosed_opener(
        self,
    ):
        # I1 regression: an opener with no closer used to annex the next block's
        # closer, so `generate` would overwrite everything in between — the heading and
        # the whole second block — silently, at exit 0. The fix must leave that span
        # untouched and still generate the second block from its own real closer.
        orphan = (
            "---\nkind: reference\n---\n\n"
            "<!-- sdd:generated requirements-index -->\n\n"
            "stale requirements content that is never closed\n\n"
            "## An important heading\n\n"
            "<!-- sdd:generated adr-index -->\n"
            "| ID | Title | Status | Date | Resolves / amends |\n"
            "|----|-------|--------|------|-------------------|\n"
            "<!-- /sdd:generated -->\n"
        )
        self.write("docs/requirements/orphan.md", orphan)
        code, written = sdd_check.generate(self.tmp, verify=False)
        # Exit 1: the first opener is genuinely unclosed and stays skipped — that part
        # of the contract does not change. What must change is *what else* happens.
        self.assertEqual(1, code, written)
        self.assertTrue(
            any("unclosed generated block 'requirements-index'" in line for line in written),
            written,
        )
        self.assertIn("docs/requirements/orphan.md", written)
        rewritten = (self.tmp / "docs/requirements/orphan.md").read_text(encoding="utf-8")
        # The heading and the unclosed opener's own stale content survive byte-for-byte
        # — the destructive bug would have deleted them along with the marker between.
        self.assertIn("stale requirements content that is never closed", rewritten)
        self.assertIn("## An important heading", rewritten)
        self.assertIn("<!-- sdd:generated requirements-index -->", rewritten)
        # And the second block is genuinely regenerated from the map, not left stale
        # and not merged into the first — assert the whole file's bytes, not just that
        # exit code and a substring look right.
        # The stale content is a table, not prose: a non-table line inside a block is
        # refused rather than deleted (P3), so the regenerable case is a stale layout.
        expected = orphan.replace(
            "-->\n| ID | Title | Status | Date | Resolves / amends |\n"
            "|----|-------|--------|------|-------------------|\n<!-- /sdd:generated -->",
            "-->\n\n| ID | Title | Status | Date | Resolves / amends |\n"
            "|---|---|---|---|---|\n\n<!-- /sdd:generated -->",
        )
        self.assertNotEqual(orphan, expected, "fixture drift: nothing to regenerate")
        self.assertEqual(expected, rewritten)


class TestGenerateSafety(BaselineCase):
    """generate's write-safety guarantees: containment, a write-free schema preflight,
    refusal to drop a hand-written row, exact id matching, one write per file, and
    line-ending preservation."""

    def _add_orphan_row(self):
        self.edit(
            INDEX_REL,
            "| [REQ-FOUND-001](REQ-FOUND-001.md)",
            "| [REQ-FOUND-002](REQ-FOUND-002.md) | Second | "
            "[`SPEC-ENV \u00a71`](../specifications/env.md#1--boundary-req-found-001) | "
            "Draft | shipped |\n| [REQ-FOUND-001](REQ-FOUND-001.md)",
        )

    def test_an_absolute_path_key_is_exit_two(self):
        self.edit("docs/.sdd.yaml", "    adr: docs/adr", "    adr: /tmp/escape")
        code = sdd_check.run_generate(self.tmp, verify=False)
        self.assertEqual(2, code)

    def test_a_parent_traversal_path_fails_the_load_and_names_the_key(self):
        self.edit("docs/.sdd.yaml", "    adr: docs/adr", "    adr: ../outside")
        report = sdd_check.run_check(self.tmp, only=None, changelog_all=False)
        self.assertEqual(2, report.exit_code())
        self.assertIn("escapes the repository", report.render(self.tmp))

    def test_the_containment_error_names_the_nested_keys_own_line(self):
        # L1.7: the anchor is the offending key's line, not line 1 of the descriptor.
        self.edit("docs/.sdd.yaml", "    adr: docs/adr", "    adr: ../outside")
        report = sdd_check.run_check(self.tmp, only=None, changelog_all=False)
        line = self.line_of("docs/.sdd.yaml", "adr: ../outside")
        self.assertIn("docs/.sdd.yaml:%d: paths.adr escapes" % line, report.render(self.tmp))

    def test_the_containment_error_names_the_code_roots_item_line(self):
        self.edit("docs/.sdd.yaml", "    code_roots: []", "    code_roots:\n      - src\n      - ../elsewhere")
        report = sdd_check.run_check(self.tmp, only=None, changelog_all=False)
        line = self.line_of("docs/.sdd.yaml", "- ../elsewhere")
        self.assertIn("docs/.sdd.yaml:%d: check.code_roots escapes" % line, report.render(self.tmp))

    def test_a_file_form_requirements_path_outside_docs_is_scanned_and_generated(self):
        # L1.3: the lightweight profile's single requirements file is part of the docs set,
        # so `generated` sees it and `generate` rewrites it.
        index = (self.tmp / INDEX_REL).read_text(encoding="utf-8")
        self.write("REQUIREMENTS.md", index.replace("Draft | shipped |", "Draft | landed |"))
        for child in sorted((self.tmp / "docs/requirements").iterdir()):
            child.unlink()
        (self.tmp / "docs/requirements").rmdir()
        self.edit("docs/.sdd.yaml", "profile: full", "profile: lightweight")
        self.edit("docs/.sdd.yaml", "requirements: docs/requirements", "requirements: REQUIREMENTS.md")
        report = sdd_check.run_check(self.tmp, only=["generated"], changelog_all=False)
        self.assertTrue(
            any(f.anchor.startswith("REQUIREMENTS.md:") for f in report.findings), report.render(self.tmp)
        )
        code, written = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(0, code, written)
        self.assertIn("REQUIREMENTS.md", written)
        self.assertIn("| REQ-FOUND-001 | Environment boundary |", (self.tmp / "REQUIREMENTS.md").read_text(encoding="utf-8"))

    def test_a_scalar_requirements_item_fails_the_load_and_writes_nothing(self):
        self.edit(MAP_REL, "requirements:\n  - id: REQ-FOUND-001",
                  "requirements:\n  - REQ-FOUND-999\n  - id: REQ-FOUND-001")
        before = (self.tmp / INDEX_REL).read_bytes()
        report = sdd_check.run_check(self.tmp, only=["map-schema"], changelog_all=False)
        self.assert_finding(report, "is not a mapping", family="map-schema")
        code, _ = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(1, code)
        self.assertEqual(before, (self.tmp / INDEX_REL).read_bytes())

    def test_an_unknown_record_key_warns_and_does_not_block_generate(self):
        # P4: the retired `plans:` key (every un-cleaned 0.5.x map) and an extension key
        # are WARNs in check and in generate; the write still happens.
        self.edit(MAP_REL, "    status: draft", "    plans: [docs/plans/x.md]\n    owner: team-a\n    status: draft")
        self.edit(INDEX_REL, "Draft | shipped |", "Draft | landed |")
        report = self.run_only("map-schema")
        self.assert_finding(report, "unknown key 'plans'", level="WARN")
        self.assertEqual(0, report.errors())
        code, lines = sdd_check.generate(self.tmp, verify=True)
        self.assertEqual(1, code, lines)
        self.assertTrue(any(line.startswith("+| [REQ-FOUND-001]") for line in lines), lines)
        code, lines = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(0, code, lines)
        self.assertIn(INDEX_REL, lines)
        self.assertTrue(any("WARN" in line and "unknown key 'owner'" in line for line in lines), lines)
        self.assertFalse(any("ERROR" in line for line in lines), lines)
        self.assertIn("Draft | shipped |", (self.tmp / INDEX_REL).read_text(encoding="utf-8"))

    def test_the_preflight_blocks_an_error_even_with_map_schema_off(self):
        self.edit("docs/.sdd.yaml", "map-schema: error", "map-schema: off")
        self.edit(MAP_REL, "status: draft", "status: typo")
        before = (self.tmp / INDEX_REL).read_bytes()
        code, lines = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(1, code, lines)
        self.assertTrue(any("[map-schema] ERROR" in line for line in lines), lines)
        self.assertEqual(before, (self.tmp / INDEX_REL).read_bytes())

    def _stale_adr_block_and_a_map_error(self):
        adr = (self.tmp / "docs/adr/README.md").read_text(encoding="utf-8")
        self.write(
            "docs/adr/README.md",
            adr.replace("| ID | Title | Status | Date | Resolves / amends |\n|---|---|---|---|---|\n", ""),
        )
        self.edit(MAP_REL, "status: draft", "status: typo")
        self.edit(INDEX_REL, "Draft | shipped |", "Draft | landed |")
        self.edit(REQ_REL, "status: draft", "status: stable")
        self.edit(SPEC_INDEX_REL, "| Draft | spec-first |", "| Stable | spec-first |")

    def test_a_map_error_still_regenerates_the_blocks_that_read_no_record(self):
        self._stale_adr_block_and_a_map_error()
        code, lines = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(1, code, lines)
        self.assertIn("docs/adr/README.md", lines)
        self.assertIn(
            "| ID | Title | Status | Date | Resolves / amends |",
            (self.tmp / "docs/adr/README.md").read_text(encoding="utf-8"),
        )
        self.assertIn(SPEC_INDEX_REL, lines)
        self.assertIn("| Draft | spec-first |", (self.tmp / SPEC_INDEX_REL).read_text(encoding="utf-8"))
        self.assertTrue(
            any(line.startswith(INDEX_REL + ":") and "skipped — block 'requirements-index'" in line
                for line in lines),
            lines,
        )
        self.assertTrue(any("[map-schema] ERROR" in line for line in lines), lines)

    def test_a_map_error_leaves_every_record_derived_output_byte_identical(self):
        self._stale_adr_block_and_a_map_error()
        index_before = (self.tmp / INDEX_REL).read_bytes()
        detail_before = (self.tmp / REQ_REL).read_bytes()
        code, lines = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(1, code, lines)
        self.assertEqual(index_before, (self.tmp / INDEX_REL).read_bytes())
        self.assertEqual(detail_before, (self.tmp / REQ_REL).read_bytes())
        self.assertNotIn(INDEX_REL, lines)
        self.assertNotIn(REQ_REL, lines)
        self.assertTrue(any("detail-file status lines left as they are" in line for line in lines), lines)

    def test_a_map_that_fails_to_load_still_regenerates_the_adr_block(self):
        self._stale_adr_block_and_a_map_error()
        (self.tmp / MAP_REL).unlink()
        index_before = (self.tmp / INDEX_REL).read_bytes()
        code, lines = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(1, code, lines)
        self.assertIn("docs/adr/README.md", lines)
        self.assertEqual(index_before, (self.tmp / INDEX_REL).read_bytes())
        self.assertTrue(any("the traceability map is missing" in line for line in lines), lines)

    def test_a_map_error_exits_one_with_nothing_record_derived_to_skip(self):
        # A file-form requirements path with no requirements-index block: nothing is
        # named as skipped, yet the map error must still fail the run in both modes.
        for child in sorted((self.tmp / "docs/requirements").iterdir()):
            child.unlink()
        (self.tmp / "docs/requirements").rmdir()
        self.write("REQUIREMENTS.md", "# Requirements\n\n| ID | Title |\n|---|---|\n| REQ-FOUND-001 | Boundary |\n")
        self.edit("docs/.sdd.yaml", "profile: full", "profile: lightweight")
        self.edit("docs/.sdd.yaml", "requirements: docs/requirements", "requirements: REQUIREMENTS.md")
        self.edit(MAP_REL, "status: draft", "status: typo")
        for verify in (True, False):
            code, lines = sdd_check.generate(self.tmp, verify=verify)
            self.assertEqual(1, code, (verify, lines))
            self.assertFalse(any("skipped" in line for line in lines), lines)

    def test_verify_on_a_map_error_diffs_the_adr_block_and_names_the_skip(self):
        self._stale_adr_block_and_a_map_error()
        code, lines = sdd_check.generate(self.tmp, verify=True)
        self.assertEqual(1, code, lines)
        self.assertTrue(any(line.startswith("+| ID | Title |") for line in lines), lines)
        self.assertFalse(any(line.startswith("+| [REQ-FOUND-001]") for line in lines), lines)
        self.assertTrue(any("skipped — block 'requirements-index'" in line for line in lines), lines)

    def test_verify_prints_the_refusals_and_exits_one(self):
        # P6: a dry run shows the same refusal a writing run would print.
        self._add_orphan_row()
        code, lines = sdd_check.generate(self.tmp, verify=True)
        self.assertEqual(1, code, lines)
        self.assertTrue(
            any("refused — row REQ-FOUND-002 has no record in the map" in line for line in lines),
            lines,
        )
        _, written_run = sdd_check.generate(self.tmp, verify=False)
        refused = [line for line in written_run if "refused" in line]
        self.assertEqual(refused, [line for line in lines if "refused" in line])

    def test_verify_exits_one_on_a_refusal_even_when_nothing_else_is_stale(self):
        self.edit(INDEX_REL, "\n<!-- /sdd:generated -->", "> Note\n<!-- /sdd:generated -->")
        code, lines = sdd_check.generate(self.tmp, verify=True)
        self.assertEqual(1, code, lines)
        self.assertTrue(any("refused" in line for line in lines), lines)

    def test_no_generated_block_anywhere_is_said_out_loud(self):
        for rel in (INDEX_REL, SPEC_INDEX_REL, "docs/adr/README.md"):
            text = (self.tmp / rel).read_text(encoding="utf-8")
            self.write(rel, text.replace("<!-- sdd:generated", "<!-- was").replace("<!-- /sdd:generated -->", ""))
        code, lines = sdd_check.generate(self.tmp, verify=True)
        self.assertEqual(0, code, lines)
        self.assertIn("sdd-check: no generated blocks found", lines)

    def test_generate_fails_closed_on_an_out_of_vocabulary_status_and_writes_nothing(self):
        self.edit(MAP_REL, "status: draft", "status: typo")
        index_before = (self.tmp / INDEX_REL).read_bytes()
        detail_before = (self.tmp / REQ_REL).read_bytes()
        code, lines = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(1, code, lines)
        self.assertEqual(index_before, (self.tmp / INDEX_REL).read_bytes())
        self.assertEqual(detail_before, (self.tmp / REQ_REL).read_bytes())

    def test_generate_refuses_to_drop_a_hand_written_row_and_writes_nothing(self):
        self._add_orphan_row()
        before = (self.tmp / INDEX_REL).read_bytes()
        code, lines = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(1, code, lines)
        self.assertTrue(any("REQ-FOUND-002" in line and "refused" in line for line in lines), lines)
        self.assertEqual(before, (self.tmp / INDEX_REL).read_bytes())

    def test_a_reformatted_but_present_row_is_not_a_drop(self):
        # Can-fail control: a value change on an existing row is regenerated, not refused.
        self.edit(INDEX_REL, "Draft | shipped |", "Landed | proposed |")
        code, written = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(0, code, written)
        self.assertIn(INDEX_REL, written)

    def _index_block(self, rel, body):
        """Replace everything between the markers of ``rel`` with ``body`` (padded)."""
        path = self.tmp / rel
        text = path.read_text(encoding="utf-8")
        head, rest = text.split(" -->\n", 1)
        _, tail = rest.split("<!-- /sdd:generated -->", 1)
        path.write_text(
            head + " -->\n\n" + body + "\n\n<!-- /sdd:generated -->" + tail, encoding="utf-8"
        )

    def _refused_and_unchanged(self, rel, *fragments):
        before = (self.tmp / rel).read_bytes()
        code, lines = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(1, code, lines)
        for fragment in fragments:
            self.assertTrue(any(fragment in line for line in lines), (fragment, lines))
        self.assertEqual(before, (self.tmp / rel).read_bytes())
        return lines

    def test_a_placeholder_row_is_not_protected(self):
        # L1.8: a real 0.5.x table — header, separator, placeholder row — inside the
        # markers is regenerated at exit 0, and the placeholder is gone.
        self._index_block(
            INDEX_REL,
            "| ID | Title | Spec | Stability | Implementation |\n"
            "|----|-------|------|-----------|----------------|\n"
            "| <REQ-FOUND-001> | <capability> | `<SPEC-NAME \u00a7N>` | Draft | proposed |",
        )
        code, written = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(0, code, written)
        self.assertEqual([INDEX_REL], written)
        text = (self.tmp / INDEX_REL).read_text(encoding="utf-8")
        self.assertNotIn("<REQ-FOUND-001>", text)
        self.assertIn("| [REQ-FOUND-001](REQ-FOUND-001.md) | Environment boundary |", text)

    def test_the_same_row_without_the_placeholder_brackets_is_refused(self):
        # Can-fail control for the placeholder test: the guard is reached for this table,
        # and it is only the `<...>` form that exempts the row.
        self._index_block(
            INDEX_REL,
            "| ID | Title | Spec | Stability | Implementation |\n"
            "|----|-------|------|-----------|----------------|\n"
            "| REQ-FOUND-077 | <capability> | `<SPEC-NAME \u00a7N>` | Draft | proposed |",
        )
        self._refused_and_unchanged(INDEX_REL, "row REQ-FOUND-077 has no record in the map")

    def test_generate_over_the_real_scaffold_requirements_template(self):
        # L1.8: the README /sdd-scaffold emits generates its first table cleanly.
        template = TOOLS_DIR.parent / "references" / "templates" / "requirements-README.md"
        (self.tmp / INDEX_REL).write_bytes(template.read_bytes())
        code, written = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(0, code, written)
        self.assertEqual([INDEX_REL], written)
        text = (self.tmp / INDEX_REL).read_text(encoding="utf-8")
        self.assertIn("| [REQ-FOUND-001](REQ-FOUND-001.md) | Environment boundary |", text)
        code, lines = sdd_check.generate(self.tmp, verify=True)
        self.assertEqual(0, code, lines)

    def test_a_refusal_in_one_file_withholds_every_other_write(self):
        # L1.8: an orphan row in the index AND a stale detail-file status — the refusal
        # aborts the whole run, so BOTH files keep their bytes.
        self._add_orphan_row()
        self.edit(REQ_REL, "status: draft", "status: stable")
        index_before = (self.tmp / INDEX_REL).read_bytes()
        detail_before = (self.tmp / REQ_REL).read_bytes()
        code, lines = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(1, code, lines)
        self.assertTrue(any("REQ-FOUND-002" in line and "refused" in line for line in lines), lines)
        self.assertEqual(index_before, (self.tmp / INDEX_REL).read_bytes())
        self.assertEqual(detail_before, (self.tmp / REQ_REL).read_bytes())

    # --- P1 / P2: a row is identified by what it refers to -------------------
    def _assert_regenerated(self, rel):
        code, written = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(0, code, written)
        self.assertIn(rel, written)
        code, lines = sdd_check.generate(self.tmp, verify=True)
        self.assertEqual(0, code, lines)

    def test_a_bare_id_for_a_present_record_is_not_a_drop(self):
        self.edit(INDEX_REL, "| [REQ-FOUND-001](REQ-FOUND-001.md) |", "| REQ-FOUND-001 |")
        self._assert_regenerated(INDEX_REL)

    def test_a_row_naming_a_record_only_in_a_later_cell_is_refused_not_deleted(self):
        # Only the first cell identifies a row: a hand-written row that merely mentions an
        # existing id in a later cell must be protected, not deleted as if it were that record's row.
        index = self.tmp / INDEX_REL
        text = index.read_text()
        row = "| Legacy login | superseded by REQ-FOUND-001 | — | Draft | deferred |\n"
        first = "| [REQ-FOUND-001](REQ-FOUND-001.md) |"
        index.write_text(text.replace(first, row + first, 1))
        before = index.read_bytes()
        code, written = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(1, code, written)
        self.assertEqual(before, index.read_bytes())
        verify_code, _ = sdd_check.generate(self.tmp, verify=True)
        self.assertEqual(1, verify_code)

    def test_a_dot_slash_linked_id_for_a_present_record_is_not_a_drop(self):
        self.edit(INDEX_REL, "(REQ-FOUND-001.md)", "(./REQ-FOUND-001.md)")
        self._assert_regenerated(INDEX_REL)

    def test_a_backticked_bold_id_with_trailing_text_is_not_a_drop(self):
        self.edit(
            INDEX_REL, "| [REQ-FOUND-001](REQ-FOUND-001.md) |", "| **`REQ-FOUND-001`** (core) |"
        )
        self._assert_regenerated(INDEX_REL)

    def test_a_differently_linked_spec_row_is_not_a_drop(self):
        self.edit(SPEC_INDEX_REL, "[`SPEC-ENV`](env.md)", "[env.md](./env.md)")
        self._assert_regenerated(SPEC_INDEX_REL)

    def test_a_bare_spec_name_is_not_a_drop(self):
        self.edit(SPEC_INDEX_REL, "[`SPEC-ENV`](env.md)", "SPEC-ENV")
        self._assert_regenerated(SPEC_INDEX_REL)

    def test_a_spec_row_naming_no_document_is_refused_as_no_matching_document(self):
        self.edit(
            SPEC_INDEX_REL,
            "| [`SPEC-ENV`](env.md) | Environment | Draft | spec-first |",
            "| [`SPEC-ENV`](env.md) | Environment | Draft | spec-first |\n"
            "| [`SPEC-GONE`](gone.md) | Gone | Draft | spec-first |",
        )
        lines = self._refused_and_unchanged(SPEC_INDEX_REL, "row SPEC-GONE has no matching document")
        self.assertFalse(any("no record" in line for line in lines), lines)

    def _add_adr(self, stem, front_id):
        self.write(
            "docs/adr/%s.md" % stem,
            "---\nkind: adr\nid: %s\ntitle: Pick one\nstatus: accepted\ndate: 2026-01-02\n---\n\n"
            "# %s — Pick one\n" % (front_id, front_id),
        )

    def test_a_linked_adr_id_for_a_present_record_is_not_a_drop(self):
        self._add_adr("ADR-0001-pick-one", "ADR-0001")
        self._index_block(
            "docs/adr/README.md",
            "| ID | Title | Status | Date | Resolves / amends |\n|---|---|---|---|---|\n"
            "| [ADR-0001](ADR-0001-pick-one.md) | Pick one | Accepted | 2026-01-02 | — |",
        )
        self._assert_regenerated("docs/adr/README.md")

    def test_an_adr_row_naming_no_document_is_refused_as_no_matching_document(self):
        self._add_adr("ADR-0001-pick-one", "ADR-0001")
        self._index_block(
            "docs/adr/README.md",
            "| ID | Title | Status | Date | Resolves / amends |\n|---|---|---|---|---|\n"
            "| ADR-0009 | Lost | Accepted | 2026-01-02 | — |",
        )
        self._refused_and_unchanged("docs/adr/README.md", "row ADR-0009 has no matching document")

    def test_a_refusal_names_the_file_and_line(self):
        self._add_orphan_row()
        lines = self._refused_and_unchanged(INDEX_REL, "refused")
        line = self.line_of(INDEX_REL, "REQ-FOUND-002")
        self.assertTrue(
            any(entry.startswith("%s:%d: refused" % (INDEX_REL, line)) for entry in lines), lines
        )

    # --- P3: non-row content inside a block is protected ---------------------
    def test_a_note_inside_the_markers_is_refused_and_the_file_is_byte_identical(self):
        self.edit(INDEX_REL, "\n<!-- /sdd:generated -->", "> Note: keep this.\n<!-- /sdd:generated -->")
        lines = self._refused_and_unchanged(INDEX_REL, "not part of the table")
        line = self.line_of(INDEX_REL, "> Note: keep this.")
        self.assertTrue(any(entry.startswith("%s:%d:" % (INDEX_REL, line)) for entry in lines), lines)

    def test_a_bullet_a_heading_and_a_comment_inside_the_markers_are_each_refused(self):
        self.edit(
            INDEX_REL,
            "\n<!-- /sdd:generated -->",
            "- a bullet\n\n### A heading\n\n<!-- a comment -->\n<!-- /sdd:generated -->",
        )
        lines = self._refused_and_unchanged(INDEX_REL, "not part of the table")
        self.assertEqual(3, len([l for l in lines if "not part of the table" in l]), lines)

    def test_an_extra_column_is_refused(self):
        self.edit(INDEX_REL, "| Implementation |\n|---|---|---|---|---|", "| Implementation | Owner |\n|---|---|---|---|---|---|")
        self.edit(INDEX_REL, "| Draft | shipped |", "| Draft | shipped | team-a |")
        self._refused_and_unchanged(INDEX_REL, "column 'Owner' is not in the generated table")

    def test_an_id_cell_with_markup_is_refused_even_when_the_record_exists(self):
        self.edit(INDEX_REL, "| [REQ-FOUND-001](REQ-FOUND-001.md) |", "| REQ-FOUND-001<br>core |")
        self._refused_and_unchanged(INDEX_REL, "row REQ-FOUND-001: the id cell carries")

    def test_verify_leaves_a_note_inside_the_markers_in_place(self):
        self.edit(INDEX_REL, "\n<!-- /sdd:generated -->", "> Note: keep this.\n<!-- /sdd:generated -->")
        before = (self.tmp / INDEX_REL).read_bytes()
        sdd_check.generate(self.tmp, verify=True)
        self.assertEqual(before, (self.tmp / INDEX_REL).read_bytes())

    def test_detail_files_match_the_id_exactly_or_with_a_dash_suffix(self):
        self.write("docs/requirements/REQ-FOUND-0011.md", "---\nkind: requirement\nstatus: draft\nimplementation: shipped\n---\n")
        desc = sdd_check.Descriptor.load(self.tmp)
        found = [p.name for p in sdd_check._detail_files(desc.requirements_dir(), "REQ-FOUND-001")]
        self.assertIn("REQ-FOUND-001.md", found)
        self.assertNotIn("REQ-FOUND-0011.md", found)

    def test_generate_writes_a_detail_file_once_when_it_holds_a_block_and_a_stale_status(self):
        detail = (self.tmp / REQ_REL).read_text(encoding="utf-8")
        self.write(REQ_REL, detail + "\n<!-- sdd:generated requirements-index -->\n\n<!-- /sdd:generated -->\n")
        self.edit(REQ_REL, "status: draft", "status: stable")
        code, written = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(0, code, written)
        self.assertEqual(1, written.count(REQ_REL), written)
        text = (self.tmp / REQ_REL).read_text(encoding="utf-8")
        self.assertIn("status: draft", text)
        self.assertIn("[REQ-FOUND-001](REQ-FOUND-001.md)", text)
        code, diff = sdd_check.generate(self.tmp, verify=True)
        self.assertEqual(0, code, diff)

    def test_generate_preserves_crlf_line_endings(self):
        # Make the block stale and store it CRLF, without round-tripping through read_text
        # (which would normalise the endings before generate ever runs).
        text = (self.tmp / INDEX_REL).read_text(encoding="utf-8").replace(
            "Draft | shipped |", "Landed | proposed |"
        )
        (self.tmp / INDEX_REL).write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
        code, written = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(0, code, written)
        raw = (self.tmp / INDEX_REL).read_bytes()
        self.assertIn(b"\r\n", raw)
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))

    def test_generate_leaves_a_fenced_marker_example_untouched(self):
        guide = (
            "---\nkind: guide\n---\n\n# How markers work\n\n"
            "```markdown\n<!-- sdd:generated requirements-index -->\n\n"
            "<!-- /sdd:generated -->\n```\n"
        )
        self.write("docs/guide.md", guide)
        before = (self.tmp / "docs/guide.md").read_bytes()
        code, written = sdd_check.generate(self.tmp, verify=False)
        self.assertNotIn("docs/guide.md", written)
        self.assertEqual(before, (self.tmp / "docs/guide.md").read_bytes())

    def test_a_wrong_shape_links_block_does_not_crash(self):
        self.edit("docs/.sdd.yaml", "    links:\n      exclude: []", '    links: ["docs/*"]')
        # Any command used to traceback with AttributeError; now it runs.
        report = sdd_check.run_check(self.tmp, only=["links"], changelog_all=False)
        self.assertIn("links", report.families_run)
        code, _ = sdd_check.generate(self.tmp, verify=True)
        self.assertIn(code, (0, 1))

    def test_a_bom_on_the_descriptor_is_ignored(self):
        path = self.tmp / sdd_check.DESCRIPTOR_REL
        path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
        report = sdd_check.run_check(self.tmp, only=["descriptor"], changelog_all=False)
        self.assert_clean(report)


class TestGenerateContentSafety(BaselineCase):
    """P7, P8, L1.5, L1.6: marker near misses, undecodable files, BOM and line endings,
    and a write that fails part-way."""

    def _stale(self):
        self.edit(INDEX_REL, "Draft | shipped |", "Draft | landed |")

    def test_a_near_miss_marker_is_a_generated_error_naming_file_and_line(self):
        self.edit(INDEX_REL, "<!-- /sdd:generated -->", "<!-- /sdd:generated -->\n\n<!-- sdd:generated adr-index-->")
        report = sdd_check.run_check(self.tmp, only=["generated"], changelog_all=False)
        line = self.line_of(INDEX_REL, "adr-index-->")
        hits = [f for f in report.findings if f.family == "generated" and f.level == "ERROR"
                and f.anchor == "%s:%d" % (INDEX_REL, line)]
        self.assertTrue(hits, report.render(self.tmp))
        self.assertIn("malformed generated marker", hits[0].message)

    def test_a_stray_closer_is_a_generated_error(self):
        self.edit(GUIDE_REL, "Write the specification first", "<!-- /sdd:generated -->\n\nWrite the specification first")
        report = sdd_check.run_check(self.tmp, only=["generated"], changelog_all=False)
        self.assert_finding(report, "no opening marker", family="generated")
        code, lines = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(1, code, lines)
        self.assertTrue(any(line.startswith(GUIDE_REL + ":") and "no opening marker" in line for line in lines), lines)

    def test_an_indented_marker_pair_is_never_rewritten(self):
        text = (self.tmp / GUIDE_REL).read_text(encoding="utf-8")
        self.write(GUIDE_REL, text + "\nExample:\n\n    <!-- sdd:generated requirements-index -->\n    stale\n    <!-- /sdd:generated -->\n")
        before = (self.tmp / GUIDE_REL).read_bytes()
        code, lines = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(0, code, lines)
        self.assertEqual(before, (self.tmp / GUIDE_REL).read_bytes())
        report = sdd_check.run_check(self.tmp, only=["generated"], changelog_all=False)
        self.assert_clean(report)

    def test_an_undecodable_index_is_refused_and_byte_identical(self):
        # P8: a Latin-1 byte in a file generate would rewrite.
        self._stale()
        path = self.tmp / INDEX_REL
        path.write_bytes(path.read_bytes().replace(b"Each row links", b"Each r\xf6w links"))
        before = path.read_bytes()
        code, lines = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(1, code, lines)
        self.assertTrue(any(line.startswith(INDEX_REL + ": refused") and "not valid UTF-8" in line for line in lines), lines)
        self.assertEqual(before, path.read_bytes())
        code, lines = sdd_check.generate(self.tmp, verify=True)
        self.assertEqual(1, code, lines)
        self.assertTrue(any("not valid UTF-8" in line for line in lines), lines)

    def test_check_reports_an_undecodable_document_as_a_doc_kinds_error(self):
        path = self.tmp / GUIDE_REL
        path.write_bytes(path.read_bytes() + b"\xff\xfe\n")
        report = self.run_only("doc-kinds")
        self.assert_finding(report, "is not valid UTF-8", family="doc-kinds")

    def test_a_bom_survives_regeneration(self):
        # L1.5
        self._stale()
        path = self.tmp / INDEX_REL
        path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
        code, written = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(0, code, written)
        raw = path.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertFalse(raw[3:].startswith(b"\xef\xbb\xbf"))
        self.assertIn(b"Draft | shipped |", raw)

    def test_one_stray_crlf_does_not_convert_an_lf_file(self):
        # L1.5: the dominant ending wins.
        self._stale()
        path = self.tmp / INDEX_REL
        path.write_bytes(path.read_bytes().replace(b"# Requirements\n", b"# Requirements\r\n"))
        code, written = sdd_check.generate(self.tmp, verify=False)
        self.assertEqual(0, code, written)
        raw = path.read_bytes()
        self.assertEqual(0, raw.count(b"\r\n"), raw)
        self.assertIn(b"Draft | shipped |", raw)

    def test_a_failed_write_reports_what_was_already_written(self):
        # L1.6: two files to write; the second write fails.
        self._stale()
        self.edit(REQ_REL, "status: draft", "status: stable")
        original = sdd_check._write_preserving_eol
        calls = []

        def flaky(path, text):
            calls.append(path)
            if len(calls) == 2:
                raise OSError(28, "No space left on device")
            original(path, text)

        sdd_check._write_preserving_eol = flaky
        try:
            code, lines = sdd_check.generate(self.tmp, verify=False)
        finally:
            sdd_check._write_preserving_eol = original
        self.assertEqual(1, code, lines)
        first, second = (sdd_check.Context(self.tmp, None, []).rel(p) for p in calls)
        self.assertIn(first, lines)
        self.assertTrue(
            any(line.startswith(second + ": write failed") and "No space left" in line for line in lines),
            lines,
        )


class TestGeneratedFamily(BaselineCase):
    def test_hand_edited_cell_is_an_error(self):
        self.edit(INDEX_REL, "Environment boundary", "Environment boundary, hand-edited")
        self.assert_finding(self.run_only("generated"), "hand-edited or stale")

    def test_unclosed_marker_is_an_error(self):
        self.write(
            "docs/requirements/orphan.md",
            "---\nkind: reference\n---\n\n<!-- sdd:generated requirements-index -->\n\nno closing marker\n",
        )
        self.assert_finding(self.run_only("generated"), "unclosed")

    def test_unknown_block_name_is_an_error(self):
        self.write(
            "docs/requirements/orphan.md",
            "---\nkind: reference\n---\n\n<!-- sdd:generated plans-index -->\n\n<!-- /sdd:generated -->\n",
        )
        self.assert_finding(self.run_only("generated"), "unknown block")

    def test_no_generated_blocks_anywhere_is_skipped(self):
        self.write("docs/requirements/README.md", "---\nkind: guide\n---\n\n# Requirements\n")
        self.write("docs/specifications/README.md", "---\nkind: guide\n---\n\n# Specifications\n")
        self.write("docs/adr/README.md", "---\nkind: guide\n---\n\n# Decision records\n")
        report = self.run_only("generated")
        self.assertEqual("no generated blocks", report.families_skipped.get("generated"))
        self.assertNotIn("generated", report.families_run)

    def test_an_unclosed_opener_before_a_well_formed_block_names_only_the_opener(self):
        # I1: the unclosed opener must be reported by name, and the well-formed block
        # that follows it must be seen and judged on its own merits — never silently
        # annexed into the first block's (nonexistent) span. Its content here matches
        # the map exactly, so a correctly-scanning tool raises nothing about it at all.
        self.write(
            "docs/requirements/orphan.md",
            "---\nkind: reference\n---\n\n"
            "<!-- sdd:generated requirements-index -->\n\n"
            "stale requirements content that is never closed\n\n"
            "## An important heading\n\n"
            "<!-- sdd:generated adr-index -->\n\n"
            "| ID | Title | Status | Date | Resolves / amends |\n"
            "|---|---|---|---|---|\n\n"
            "<!-- /sdd:generated -->\n",
        )
        report = self.run_only("generated")
        self.assert_finding(report, "unclosed generated block 'requirements-index'")
        self.assertFalse(
            any("adr-index" in f.message for f in report.findings),
            report.render(self.tmp),
        )


# ---------------------------------------------------------------------------
# generated_blocks(): the closing-marker scan must stop at the next opening marker,
# not run past it looking for a closer that belongs to a later block (I1)
# ---------------------------------------------------------------------------
UNCLOSED_THEN_WELL_FORMED = "\n".join(
    [
        "line one",  # 1
        "line two",  # 2
        "<!-- sdd:generated requirements-index -->",  # 3 — opens, never closes
        "",  # 4
        "some stale content",  # 5
        "",  # 6
        "",  # 7
        "## An important heading",  # 8
        "",  # 9
        "<!-- sdd:generated adr-index -->",  # 10 — a second, well-formed block
        "",  # 11
        "| ID | Title | Status | Date | Resolves / amends |",  # 12
        "|---|---|---|---|---|",  # 13
        "",  # 14
        "<!-- /sdd:generated -->",  # 15
    ]
)


class TestGeneratedBlocksScan(unittest.TestCase):
    """``generated_blocks()`` in isolation, independent of ``check``/``generate``."""

    def test_an_unclosed_opener_followed_by_a_well_formed_block(self):
        # The exact reproduction from the regression finding. The bug paired the
        # unclosed opener at line 3 with the *second* block's closer at line 15 and
        # returned exactly one (wrong) entry: ('requirements-index', 3, 15) — hiding
        # the real adr-index block entirely. Fixed, each block stands on its own: the
        # first is unclosed (end 0) and the second is the only well-formed one.
        self.assertEqual(
            [("requirements-index", 3, 0), ("adr-index", 10, 15)],
            sdd_check.generated_blocks(UNCLOSED_THEN_WELL_FORMED),
        )

    def test_an_info_string_line_does_not_close_a_fence(self):
        # L1.11: "```js" opens nothing and closes nothing; the fence stays open, so the
        # marker pair after it is still quoted, not live.
        text = "\n".join(
            [
                "```",
                "```js",
                "<!-- sdd:generated requirements-index -->",
                "<!-- /sdd:generated -->",
                "```",
            ]
        )
        self.assertEqual([], sdd_check.generated_blocks(text))
        self.assertFalse(sdd_check._closes_fence("```js", "```"))
        self.assertTrue(sdd_check._closes_fence("```  ", "```"))

    def test_a_marker_indented_four_spaces_is_code(self):
        # P7: an indented code block quoting the markers is never a live block, and is
        # not a near miss either.
        text = "\n".join(
            ["Example:", "", "    <!-- sdd:generated requirements-index -->", "    <!-- /sdd:generated -->"]
        )
        self.assertEqual([], sdd_check.generated_blocks(text))
        self.assertEqual([], sdd_check.generated_marker_problems(text))

    def test_near_miss_and_orphan_closer_lines_are_problems(self):
        text = "\n".join(
            [
                "<!-- sdd:generated requirements-index-->",
                "<!-- /sdd:generated -->",
                "prose naming `<!-- sdd:generated x -->` in code is fine",
            ]
        )
        problems = sdd_check.generated_marker_problems(text)
        self.assertEqual([1, 2], [line for line, _ in problems], problems)
        self.assertIn("malformed generated marker", problems[0][1])
        self.assertIn("no opening marker", problems[1][1])

    def test_a_marker_pair_inside_a_fence_is_not_a_block(self):
        # The schema reference documents the marker syntax by quoting it inside a fenced
        # code block; that example must never be seen as a live block and overwritten.
        text = "\n".join(
            [
                "# Guide",
                "",
                "```markdown",
                "<!-- sdd:generated requirements-index -->",
                "| ID |",
                "<!-- /sdd:generated -->",
                "```",
                "",
                "prose after the fence",
            ]
        )
        self.assertEqual([], sdd_check.generated_blocks(text))

    def test_a_four_backtick_fence_is_not_closed_by_a_three_backtick_line(self):
        # The inner ``` line must not close the ```` fence, or the marker after it leaks
        # out as a live block.
        text = "\n".join(
            [
                "````markdown",
                "```",
                "<!-- sdd:generated adr-index -->",
                "<!-- /sdd:generated -->",
                "````",
            ]
        )
        self.assertEqual([], sdd_check.generated_blocks(text))

    def test_an_unclosed_opener_with_nothing_after_it(self):
        text = "# Doc\n\n<!-- sdd:generated requirements-index -->\n\ntrailing prose, never closed\n"
        self.assertEqual(
            [("requirements-index", 3, 0)],
            sdd_check.generated_blocks(text),
        )

    def test_two_consecutive_unclosed_openers(self):
        text = "\n".join(
            [
                "<!-- sdd:generated requirements-index -->",
                "",
                "stale",
                "",
                "<!-- sdd:generated adr-index -->",
                "",
                "also stale, also never closed",
            ]
        )
        self.assertEqual(
            [("requirements-index", 1, 0), ("adr-index", 5, 0)],
            sdd_check.generated_blocks(text),
        )

    def test_a_closing_marker_is_still_found_normally_when_one_exists(self):
        # Regression guard: two back-to-back well-formed blocks must each be paired
        # with their own (nearer) closer, not just the unclosed case.
        text = "\n".join(
            [
                "<!-- sdd:generated requirements-index -->",
                "",
                "content",
                "",
                "<!-- /sdd:generated -->",
                "",
                "<!-- sdd:generated adr-index -->",
                "",
                "more content",
                "",
                "<!-- /sdd:generated -->",
            ]
        )
        self.assertEqual(
            [("requirements-index", 1, 5), ("adr-index", 7, 11)],
            sdd_check.generated_blocks(text),
        )


# ---------------------------------------------------------------------------
# render_adr_index and render_specifications_index directly
# ---------------------------------------------------------------------------
ADR_WITH_REFS = """---
id: ADR-0001
title: Use a single YAML subset
status: accepted
date: 2026-01-01
---

# ADR-0001 — Use a single YAML subset

## Traceability

- Resolves: ADR-0000
- Amends: ADR-0002
"""

ADR_WITH_EMPHASISED_REFS = """---
id: ADR-0005
title: Emphasised traceability labels
status: accepted
date: 2026-01-05
---

# ADR-0005 — Emphasised traceability labels

## Traceability

- **Resolves:** STRAND-01
- **Amends**: REQ-CORE-001, REQ-CORE-002
"""

ADR_WITH_WRAPPED_REFS = """---
id: ADR-0006
title: Wrapped traceability bullets
status: accepted
date: 2026-01-06
---

# ADR-0006 — Wrapped traceability bullets

## Traceability

- **Amends:** REQ-CORE-001 and REQ-CORE-002 (their ordering rules change),
  REQ-CORE-003 (constrains the planner)
- Resolves: STRAND-02;
continued lazily on a line with no indent
  - a nested item is its own entry, not part of the value
- **Spec:** the ordering contract in
  SPEC-CORE §2
- Amends: REQ-CORE-004
- **Resolves:**
  STRAND-03

  a paragraph after a blank line is not part of the value
"""

ADR_BARE = """---
id: ADR-0002
title: Vendor the tool as one file
status: proposed
date: 2026-01-02
---

# ADR-0002 — Vendor the tool as one file

No traceability section here.
"""

ADR_NO_TITLE = """---
id: ADR-0003
status: superseded
date: 2026-01-03
---

# Untitled decision
"""

ADR_NO_FRONTMATTER = """# Not even frontmatter

Just prose, no opening `---`.
"""


class TestAdrIndexRendering(BaselineCase):
    def ctx(self):
        desc = sdd_check.Descriptor.load(self.tmp)
        return sdd_check.Context(self.tmp, desc, sdd_check.load_map(desc))

    def test_exact_rows_for_refs_bare_and_missing_title(self):
        self.write("docs/adr/ADR-0001-yaml.md", ADR_WITH_REFS)
        self.write("docs/adr/ADR-0002-vendor.md", ADR_BARE)
        self.write("docs/adr/ADR-0003-untitled.md", ADR_NO_TITLE)
        rendered = sdd_check.render_adr_index(self.ctx())
        rows = rendered.split("\n")[2:]
        self.assertEqual(
            [
                "| ADR-0001 | Use a single YAML subset | Accepted | 2026-01-01 | "
                "Resolves: ADR-0000; Amends: ADR-0002 |",
                "| ADR-0002 | Vendor the tool as one file | Proposed | 2026-01-02 | — |",
                "| ADR-0003 | — | Superseded | 2026-01-03 | — |",
            ],
            rows,
        )

    def test_a_label_wrapped_in_emphasis_still_counts(self):
        # `- **Amends:** X` and `- **Amends**: X` render exactly like `- Amends: X`.
        self.write("docs/adr/ADR-0005-emphasis.md", ADR_WITH_EMPHASISED_REFS)
        rendered = sdd_check.render_adr_index(self.ctx())
        rows = rendered.split("\n")[2:]
        self.assertEqual(
            [
                "| ADR-0005 | Emphasised traceability labels | Accepted | 2026-01-05 | "
                "Resolves: STRAND-01; Amends: REQ-CORE-001, REQ-CORE-002 |",
            ],
            rows,
        )

    def test_a_wrapped_label_keeps_its_continuation_lines(self):
        # A Markdown list item goes on until a blank line or the next item: an indented
        # or lazy continuation line belongs to the value, a nested item and a paragraph
        # after a blank line do not, a later item with no label adds nothing, and a
        # value may start on the line after its label.
        self.write("docs/adr/ADR-0006-wrapped.md", ADR_WITH_WRAPPED_REFS)
        rendered = sdd_check.render_adr_index(self.ctx())
        rows = rendered.split("\n")[2:]
        self.assertEqual(
            [
                "| ADR-0006 | Wrapped traceability bullets | Accepted | 2026-01-06 | "
                "Amends: REQ-CORE-001 and REQ-CORE-002 (their ordering rules change), "
                "REQ-CORE-003 (constrains the planner); "
                "Resolves: STRAND-02; continued lazily on a line with no indent; "
                "Amends: REQ-CORE-004; Resolves: STRAND-03 |",
            ],
            rows,
        )

    def test_an_adr_with_no_frontmatter_at_all_still_gets_a_row(self):
        self.write("docs/adr/ADR-0004-bare.md", ADR_NO_FRONTMATTER)
        rendered = sdd_check.render_adr_index(self.ctx())
        rows = rendered.split("\n")[2:]
        self.assertEqual(["| — | — | — | — | — |"], rows)


SPEC_TEMPLATE = """---
kind: specification
spec: <SPEC-NAME>
status: draft
mode: spec-first
---

# <SPEC-NAME> — <topic>

## §1 — <section title>

<RFC-2119 normative prose stating how the system MUST/SHOULD/MAY behave.>
"""

SPEC_NO_MODE = """---
kind: specification
status: draft
requirements: []
---

# OTHER

No em-dash in this heading, and no mode: key.
"""


class TestSpecificationsIndexRendering(BaselineCase):
    def ctx(self):
        desc = sdd_check.Descriptor.load(self.tmp)
        return sdd_check.Context(self.tmp, desc, sdd_check.load_map(desc))

    def test_topic_splits_on_em_dash_kind_is_filtered_and_mode_falls_back(self):
        self.write("docs/specifications/other.md", SPEC_NO_MODE)
        rendered = sdd_check.render_specifications_index(self.ctx())
        rows = rendered.split("\n")[2:]
        # env.md: kind: specification, H1 "SPEC-ENV — Environment" -> Topic "Environment".
        self.assertIn(
            "| [`SPEC-ENV`](env.md) | Environment | Draft | spec-first |", rows
        )
        # other.md: no `spec:` key -> file stem upper-cased; no em-dash -> whole H1 is the
        # Topic; no `mode:` key -> the descriptor's default_mode.
        self.assertIn("| [`OTHER`](other.md) | OTHER | Draft | spec-first |", rows)
        # docs/specifications/README.md is `kind: guide` and must not appear at all.
        self.assertFalse(any("README" in row for row in rows))
        self.assertEqual(2, len(rows))

    def test_a_kindless_specification_under_paths_specifications_still_gets_a_row(self):
        # M2: a document with no declared `kind:` at all still resolves to "specification"
        # through the location fallback (`effective_kind`) — the exact shape `--upgrade`
        # leaves an unmigrated content file in. Filtering on the declared `kind:` alone
        # would drop it from the generated index.
        self.write(
            "docs/specifications/other.md",
            "# OTHER — Untitled\n\nNo frontmatter at all: no kind, no status.\n",
        )
        rendered = sdd_check.render_specifications_index(self.ctx())
        rows = rendered.split("\n")[2:]
        self.assertTrue(any(row.startswith("| [`OTHER`]") for row in rows), rendered)
        self.assertEqual(2, len(rows))

    def test_the_specification_template_is_not_a_row(self):
        # /sdd-scaffold copies the specification template to _template.md, and it correctly
        # declares `kind: specification`. It is a template, not a spec, so it gets no row.
        self.write("docs/specifications/_template.md", SPEC_TEMPLATE)
        rendered = sdd_check.render_specifications_index(self.ctx())
        rows = rendered.split("\n")[2:]
        self.assertEqual(
            ["| [`SPEC-ENV`](env.md) | Environment | Draft | spec-first |"], rows
        )


# ---------------------------------------------------------------------------
# The context bundle
# ---------------------------------------------------------------------------
class TestContextBundle(BaselineCase):
    def ctx(self):
        desc = sdd_check.Descriptor.load(self.tmp)
        return sdd_check.Context(self.tmp, desc, sdd_check.load_map(desc))

    def test_bundle_headings_are_in_order_with_content(self):
        bundle = sdd_check.context_bundle(self.ctx(), "REQ-FOUND-001")
        headings = [
            "Index row",
            "Traceability record",
            "Canonical section",
            "Acceptance criteria",
            "Tests citing it",
            "Open strands",
        ]
        positions = [bundle.index(heading) for heading in headings]
        self.assertEqual(positions, sorted(positions), bundle)
        self.assertIn("**Implements:** REQ-FOUND-001", bundle)
        self.assertIn("A start with every declared variable set is accepted.", bundle)
        self.assertIn("tests/env_test.py", bundle)
        self.assertIn("Open strands\nnone", bundle)

    def test_unknown_id_returns_two_via_run_context(self):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = sdd_check.run_context(self.tmp, "REQ-FOUND-999")
        self.assertEqual(2, code)
        self.assertIn("no record", buffer.getvalue())

    def test_a_missing_map_is_reported_as_map_schema_not_no_record(self):
        (self.tmp / MAP_REL).unlink()
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = sdd_check.run_context(self.tmp, "REQ-FOUND-001")
        self.assertEqual(1, code)
        out = buffer.getvalue()
        self.assertIn("traceability map is missing", out)
        self.assertNotIn("no record", out)

    def test_index_row_matches_on_identifier_boundary_not_substring(self):
        self.edit(
            INDEX_REL,
            "| [REQ-FOUND-001]",
            "| REQ-FOUND-0010 | Other | — | Draft | proposed |\n| [REQ-FOUND-001]",
        )
        row = sdd_check._index_row(self.ctx(), "REQ-FOUND-001")
        self.assertIsNotNone(row)
        self.assertIn("REQ-FOUND-001]", row)
        self.assertNotIn("REQ-FOUND-0010", row)

    def test_an_unparseable_map_is_reported_as_map_schema_not_no_record(self):
        self.edit(MAP_REL, "requirements:", "requirements:\n\tbroken: true")
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = sdd_check.run_context(self.tmp, "REQ-FOUND-001")
        self.assertEqual(1, code)
        out = buffer.getvalue()
        self.assertIn("does not parse", out)
        self.assertNotIn("no record", out)


# ---------------------------------------------------------------------------
# context for one section, or one named part of it
# ---------------------------------------------------------------------------
CONF_REL = "docs/specifications/conf.md"
#: Ten thousand characters of prose, so two of them put a section past the budget.
FILLER = "This sentence fills the section out. " * 270
CONF_SPEC = """---
kind: specification
spec: SPEC-CONF
status: draft
mode: spec-first
---

# SPEC-CONF — Conformance

The opening paragraph.

## §1 — Refusals

The engine refuses a query it cannot run.

**Refusal order.** The engine refuses in this order:

- **Parse.** A query that does not parse answers 400.
- **Type.** A query wrong by the model answers 400.

**`If-Match` header:** A write without it answers 428.

**Example.** One example.

1. **Example.** A nested example with the same name.

**Value ordering ([ADR-0022](../adr/0022-ordering.md)).** Values compare by type first.

**Retry window (§2.1):** A retry waits one second.

## §2 — Paths

The paths of the model.

### §2.1 — Grammar

The grammar of a path.

### §2.2 — Predicates

The predicates of a path.

**Paths.** A path is read from its root.

## §4 — Large

The lead of the large section.

**Big item.** %s

### Examples

An example without a number of its own.

### §4.1 — Part one

%s

## §3 — Last

The last section.

Its final line.""" % (FILLER, FILLER)


class TestContextSection(BaselineCase):
    def setUp(self):
        super().setUp()
        self.write(CONF_REL, CONF_SPEC)

    def run_main(self, argv):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = sdd_check.main(argv + ["--root", str(self.tmp)])
        return code, buffer.getvalue()

    def assert_runs(self, argv):
        code, out = self.run_main(argv)
        self.assertEqual(0, code, out)
        return out

    # --- a section by its citation ----------------------------------------
    def test_a_section_prints_its_path_heading_and_text_only(self):
        out = self.assert_runs(["context", "SPEC-CONF", "§1"])
        first = out.split("\n")[0]
        self.assertEqual("%s:%d-%d" % (CONF_REL, self.line_of(CONF_REL, "## §1"),
                                       self.line_of(CONF_REL, "A retry waits one second.")), first)
        self.assertIn("## §1 — Refusals", out)
        self.assertIn("**Refusal order.**", out)
        self.assertNotIn("## §2", out)
        self.assertNotIn("The paths of the model", out)

    def test_the_citation_is_accepted_as_prose_writes_it(self):
        expected = self.assert_runs(["context", "SPEC-CONF", "§2.1"])
        for argv in (["context", "SPEC-CONF §2.1"], ["context", "SPEC-CONF", "2.1"],
                     ["context", "SPEC-CONF", "§ 2.1"], ["context", "spec-conf", "§2.1"]):
            with self.subTest(argv=argv):
                self.assertEqual(expected, self.assert_runs(argv))

    def test_a_nested_subsection_stops_at_its_sibling(self):
        out = self.assert_runs(["context", "SPEC-CONF", "§2.1"])
        self.assertIn("The grammar of a path.", out)
        self.assertNotIn("§2.2", out)
        self.assertNotIn("The paths of the model", out)

    def test_a_parent_section_holds_its_subsections(self):
        out = self.assert_runs(["context", "SPEC-CONF", "§2"])
        self.assertIn("### §2.1 — Grammar", out)
        self.assertIn("**Paths.** A path is read from its root.", out)
        self.assertNotIn("§4", out)

    def test_the_last_section_runs_to_the_end_of_the_file(self):
        out = self.assert_runs(["context", "SPEC-CONF", "§3"])
        self.assertTrue(out.rstrip("\n").endswith("Its final line."), out)
        self.assertNotIn("§2", out)

    # --- a named part ------------------------------------------------------
    def test_a_named_item_runs_from_its_lead_in_to_the_next_sibling(self):
        out = self.assert_runs(["context", "SPEC-CONF", "§1", "Refusal order"])
        self.assertIn("**Refusal order.** The engine refuses in this order:", out)
        self.assertIn("- **Type.** A query wrong by the model answers 400.", out)
        self.assertNotIn("If-Match", out)
        self.assertNotIn("The engine refuses a query it cannot run.", out)
        self.assertIn("(in ## §1 — Refusals)", out.split("\n")[0])

    def test_a_list_item_ends_at_its_sibling(self):
        out = self.assert_runs(["context", "SPEC-CONF", "§1", "Parse"])
        self.assertIn("A query that does not parse answers 400.", out)
        self.assertNotIn("Type", out)

    def test_an_item_name_matches_as_a_citation_writes_it(self):
        expected = self.assert_runs(["context", "SPEC-CONF", "§1", "Refusal order"])
        for argv in (["context", "SPEC-CONF", "§1", "refusal ORDER."],
                     ["context", "SPEC-CONF", "§1", "*Refusal order*"],
                     ["context", "SPEC-CONF §1 *Refusal order*"]):
            with self.subTest(argv=argv):
                self.assertEqual(expected, self.assert_runs(argv))
        out = self.assert_runs(["context", "SPEC-CONF", "§1", "If-Match header"])
        self.assertIn("A write without it answers 428.", out)

    def test_a_trailing_citation_is_not_part_of_an_item_name(self):
        out = self.assert_runs(["context", "SPEC-CONF", "§1", "Value ordering"])
        self.assertIn("Values compare by type first.", out)
        self.assertIn("A retry waits one second.", self.assert_runs(["context", "SPEC-CONF", "§1", "Retry window"]))
        # The whole lead-in, citation and all, still names the part.
        self.assertEqual(out, self.assert_runs(
            ["context", "SPEC-CONF", "§1", "Value ordering ([ADR-0022](../adr/0022-ordering.md))."]))
        self.assertEqual(out, self.assert_runs(["context", "SPEC-CONF", "§1", "*Value ordering*"]))

    def test_the_outline_shows_and_fetches_an_item_by_its_short_name(self):
        self.edit(CONF_REL, "One example.", "One example. %s" % (FILLER * 2))
        out = self.assert_runs(["context", "SPEC-CONF", "§1"])
        self.assertIn("- *Value ordering* · ", out)
        self.assertIn("sdd-check context SPEC-CONF §1 'Value ordering'", out)
        self.assertIn("sdd-check context SPEC-CONF §1 'Retry window'", out)
        self.assertNotIn("ADR-0022", out)
        code, unknown = self.run_main(["context", "SPEC-CONF", "§1", "Nothing"])
        self.assertIn("Value ordering, Retry window", unknown)

    def test_an_item_in_a_subsection_is_found_from_its_parent(self):
        out = self.assert_runs(["context", "SPEC-CONF", "§2", "Paths"])
        self.assertIn("A path is read from its root.", out)
        self.assertIn("(in ### §2.2 — Predicates)", out.split("\n")[0])

    def test_an_ambiguous_item_name_exits_two_and_lists_the_names(self):
        code, out = self.run_main(["context", "SPEC-CONF", "§1", "Example"])
        self.assertEqual(2, code, out)
        self.assertEqual(1, len(out.strip().split("\n")), out)
        self.assertIn("2 parts named 'Example'", out)
        self.assertIn("Refusal order", out)

    def test_an_unknown_item_name_exits_two_and_lists_the_names(self):
        code, out = self.run_main(["context", "SPEC-CONF", "§1", "Ordering"])
        self.assertEqual(2, code, out)
        self.assertEqual(1, len(out.strip().split("\n")), out)
        self.assertIn("no part named 'Ordering'", out)
        self.assertIn("Refusal order, Parse, Type, If-Match header, Example", out)

    # --- the budget --------------------------------------------------------
    def test_a_section_over_the_budget_prints_its_lead_and_an_outline(self):
        out = self.assert_runs(["context", "SPEC-CONF", "§4"])
        self.assertLess(len(out), sdd_check.CONTEXT_BUDGET)
        self.assertIn("## §4 — Large", out)
        self.assertIn("The lead of the large section.", out)
        self.assertNotIn(FILLER, out)
        self.assertIn("over the 16,000-character budget", out)
        self.assertIn("sdd-check context SPEC-CONF §4 'Big item'", out)
        self.assertIn("sdd-check context SPEC-CONF §4 Examples", out)
        self.assertIn("sdd-check context SPEC-CONF §4.1", out)
        first = self.line_of(CONF_REL, "**Big item.**")
        self.assertIn("lines %d-%d" % (first, first), out)

    def test_every_outlined_command_fetches_its_part(self):
        for argv in (["context", "SPEC-CONF", "§4", "Big item"], ["context", "SPEC-CONF", "§4", "Examples"],
                     ["context", "SPEC-CONF", "§4.1"]):
            with self.subTest(argv=argv):
                self.assertEqual(0, self.run_main(argv)[0])
        self.assertIn("An example without a number", self.assert_runs(["context", "SPEC-CONF", "§4", "Examples"]))

    def test_full_prints_the_whole_section(self):
        out = self.assert_runs(["context", "SPEC-CONF", "§4", "--full"])
        self.assertEqual(2, out.count(FILLER.strip()))
        self.assertNotIn("budget", out)

    def test_the_bundle_keeps_a_section_under_the_budget_as_it_was(self):
        out = self.assert_runs(["context", "REQ-FOUND-001"])
        self.assertIn("Canonical section\n%s\n\n## §1 — Boundary (REQ-FOUND-001)\n\n**Implements:**" % SPEC_REL, out)
        self.assertNotIn("budget", out)

    def test_the_bundle_outlines_a_canonical_section_over_the_budget(self):
        self.write(SPEC_REL, (self.tmp / SPEC_REL).read_text(encoding="utf-8")
                   + "\n**Big rule.** %s\n\n**Small rule.** It stays small.\n" % (FILLER * 2))
        out = self.assert_runs(["context", "REQ-FOUND-001"])
        self.assertNotIn(FILLER, out)
        self.assertIn("sdd-check context SPEC-ENV §1 'Big rule'", out)
        self.assertIn("sdd-check context SPEC-ENV §1 'Small rule'", out)
        self.assertIn("Acceptance criteria\n- A start with every declared variable set is accepted.", out)
        full = self.assert_runs(["context", "REQ-FOUND-001", "--full"])
        self.assertIn(FILLER, full)
        self.assertNotIn("budget", full)

    # --- errors ------------------------------------------------------------
    def test_an_unknown_specification_exits_two_naming_those_there_are(self):
        code, out = self.run_main(["context", "SPEC-NOPE", "§1"])
        self.assertEqual(2, code, out)
        self.assertEqual(1, len(out.strip().split("\n")), out)
        self.assertIn("no specification SPEC-NOPE", out)
        self.assertIn("SPEC-CONF, SPEC-ENV", out)

    def test_an_unknown_section_exits_two_naming_the_nearest(self):
        for wanted, nearest in (("§2.7", "§2.1, §2.2"), ("§9", "§1, §2, §3, §4"), ("§1.3", "§1, §2, §3, §4")):
            with self.subTest(wanted=wanted):
                code, out = self.run_main(["context", "SPEC-CONF", wanted])
                self.assertEqual(2, code, out)
                self.assertEqual(1, len(out.strip().split("\n")), out)
                self.assertIn("SPEC-CONF has no %s; nearest: %s" % (wanted, nearest), out)

    def test_a_malformed_citation_is_a_command_line_error(self):
        for argv, message in ((["context", "SPEC-CONF"], "a specification and a section"),
                              (["context", "SPEC-CONF", "seven"], "'seven' is not a section"),
                              (["context", "SPEC-CONF", "§1", "Parse", "Type"], "one part name"),
                              (["check", "--full"], "--full applies to 'context' only")):
            with self.subTest(argv=argv):
                code, out = self.run_main(argv)
                self.assertEqual(2, code, out)
                self.assertIn(message, out)

    def test_a_section_needs_no_map_and_no_version_pin(self):
        (self.tmp / MAP_REL).unlink()
        self.edit(sdd_check.DESCRIPTOR_REL, 'version: "%s"' % sdd_check.__version__, 'version: "0.0.1"')
        self.assertIn("The grammar of a path.", self.assert_runs(["context", "SPEC-CONF", "§2.1"]))

    def test_the_requirement_id_heading_style_cites_a_section_by_its_id(self):
        self.edit(sdd_check.DESCRIPTOR_REL, '    probes_catalogue: ""',
                  '    probes_catalogue: ""\n    rfc2119:\n      sections: requirement-id')
        self.edit(SPEC_REL, "## §1 — Boundary (REQ-FOUND-001)", "## Boundary (REQ-FOUND-001)")
        out = self.assert_runs(["context", "SPEC-ENV", "REQ-FOUND-001"])
        self.assertIn("## Boundary (REQ-FOUND-001)", out)
        self.assertIn("MUST refuse to start", out)
        # A § heading opens no section under this rule, so it is not cited by its number.
        code, out = self.run_main(["context", "SPEC-CONF", "§1"])
        self.assertEqual(2, code, out)


# ---------------------------------------------------------------------------
# The built-in selftest
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# citations — a paragraph cites an identifier once, and never as a chain
# ---------------------------------------------------------------------------
REFUSE_LINE = "The service MUST refuse to start when a declared variable is absent."


class TestCitationsFamily(BaselineCase):
    def cite(self, text):
        self.edit(SPEC_REL, REFUSE_LINE, text)

    def test_the_same_identifier_twice_in_a_paragraph(self):
        self.cite(REFUSE_LINE[:-1] + " (ADR-0007),\nas ADR-0007 decided.")
        finding = self.assert_finding(self.run_only("citations"), "ADR-0007 is cited 2 times", level="WARN")
        # The anchor is the line of the second citation: the one to cut.
        self.assertEqual("%s:%d" % (SPEC_REL, self.line_of(SPEC_REL, "as ADR-0007 decided")), finding.anchor)

    def test_the_same_identifier_in_two_paragraphs_is_clean(self):
        self.cite(REFUSE_LINE[:-1] + " (ADR-0007).\n\nADR-0007 records why.")
        self.assert_clean(self.run_only("citations"))

    def test_a_chain_of_three_in_one_parenthesis(self):
        self.cite(REFUSE_LINE[:-1] + " (REQ-FOUND-001, ADR-0007, SPEC-ENV §1).")
        finding = self.assert_finding(self.run_only("citations"), "3 citations in one parenthesis", level="WARN")
        self.assertIn("SPEC-ENV §1", finding.message)

    def test_two_in_one_parenthesis_is_clean(self):
        self.cite(REFUSE_LINE[:-1] + " (REQ-FOUND-001, ADR-0007).")
        self.assert_clean(self.run_only("citations"))

    def test_a_section_sign_spelled_with_a_space_is_the_same_citation(self):
        self.cite(REFUSE_LINE[:-1] + " under §2, which § 2 owns.")
        self.assert_finding(self.run_only("citations"), "§2 is cited 2 times", level="WARN")

    def test_an_implements_line_and_a_heading_are_not_counted(self):
        self.edit(SPEC_REL, "**Implements:** REQ-FOUND-001", "**Implements:** REQ-FOUND-001, REQ-FOUND-001")
        self.cite(REFUSE_LINE + "\n\n## §2 — ADR-0007 and ADR-0007 (REQ-FOUND-001, ADR-0007, ADR-0008)\n\nText.")
        self.assert_clean(self.run_only("citations"))

    def test_a_chain_wrapped_across_lines_is_found_where_it_opens(self):
        self.cite(REFUSE_LINE[:-1] + " (REQ-FOUND-001, ADR-0007,\nSPEC-ENV §1) here.")
        finding = self.assert_finding(self.run_only("citations"), "3 citations in one parenthesis", level="WARN")
        self.assertEqual("%s:%d" % (SPEC_REL, self.line_of(SPEC_REL, "(REQ-FOUND-001, ADR-0007,")), finding.anchor)

    def test_a_table_without_leading_pipes_is_a_row_per_paragraph(self):
        self.cite(REFUSE_LINE + "\n\nA | B\n--|--\nADR-0007 | x\nADR-0007 | y")
        self.assert_clean(self.run_only("citations"))

    def test_a_capitalised_word_before_a_section_sign_is_no_document_name(self):
        self.cite(REFUSE_LINE[:-1] + " under §2, as A §2 says.")
        self.assert_finding(self.run_only("citations"), "§2 is cited 2 times", level="WARN")

    def test_a_link_to_a_file_named_for_the_identifier_is_one_citation(self):
        self.cite(REFUSE_LINE[:-1] + " ([REQ-FOUND-001](../requirements/REQ-FOUND-001.md)).")
        self.assert_clean(self.run_only("citations"))

    def test_each_list_item_and_table_row_is_its_own_paragraph(self):
        self.cite(REFUSE_LINE + "\n\n- ADR-0007 holds.\n- ADR-0007 again.\n\n| a | b |\n|---|---|\n| ADR-0008 | x |\n| ADR-0008 | y |")
        self.assert_clean(self.run_only("citations"))

    def test_a_code_span_is_not_a_citation(self):
        self.cite(REFUSE_LINE[:-1] + " (ADR-0007): `ADR-0007` is its id.")
        self.assert_clean(self.run_only("citations"))

    def test_a_guide_is_not_read(self):
        self.write("docs/guide.md", "---\nkind: guide\n---\n\n# Guide\n\nADR-0007 and ADR-0007 again.\n")
        self.assert_clean(self.run_only("citations"))

    def test_a_waiver_is_honoured_and_counted(self):
        self.cite("<!-- sdd-check: allow citations -->\n" + REFUSE_LINE[:-1] + " (ADR-0007), as ADR-0007 says.")
        report = self.run_only("citations")
        self.assert_clean(report)
        self.assertEqual([SPEC_REL], report.waived["citations"])

    def test_the_informative_profile_skips_it(self):
        self.edit("docs/.sdd.yaml", "profile: full", "profile: informative")
        report = sdd_check.run_check(self.tmp, only=None, changelog_all=False)
        self.assertEqual("profile informative", report.families_skipped.get("citations"))


# ---------------------------------------------------------------------------
# archive — an archived identifier is gone from the live tree
# ---------------------------------------------------------------------------
ARCHIVE_REL = "docs/archive.md"
ARCHIVE_HEAD = "---\nkind: reference\n---\n\n# Archive\n\n| ID | Title | Why | Replaced by |\n|---|---|---|---|\n"
ADR_0007 = "---\nkind: adr\nid: ADR-0007\ntitle: Read the environment\nstatus: superseded\ndate: 2026-01-01\n---\n\n# ADR-0007\n"


class TestArchiveFamily(BaselineCase):
    def archive(self, *rows, head=ARCHIVE_HEAD):
        self.write(ARCHIVE_REL, head + "".join(row + "\n" for row in rows))

    def test_no_archive_page_skips_the_family(self):
        self.assertEqual("no archive page", self.run_only("archive").families_skipped.get("archive"))

    def test_a_clean_archive(self):
        self.archive("| ADR-0007 | Read the environment | superseded | ADR-0009 |")
        report = self.run_only("archive")
        self.assert_clean(report)
        self.assertIn("archive", report.families_run)

    def test_the_page_must_be_a_reference(self):
        self.archive("| ADR-0007 | x | y | z |", head=ARCHIVE_HEAD.replace("kind: reference", "kind: guide"))
        self.assert_finding(self.run_only("archive"), "must be 'reference'")

    def test_an_archived_requirement_that_keeps_its_record(self):
        self.archive("| REQ-FOUND-001 | Environment boundary | withdrawn | nothing |")
        finding = self.assert_finding(self.run_only("archive"), "still has a record in the map")
        self.assertEqual("%s:%d" % (ARCHIVE_REL, self.line_of(ARCHIVE_REL, "| REQ-FOUND-001")), finding.anchor)

    def test_an_archived_adr_whose_file_remains(self):
        self.write("docs/adr/0007-read-the-environment.md", ADR_0007)
        self.archive("| ADR-0007 | Read the environment | superseded | ADR-0009 |")
        self.assert_finding(self.run_only("archive"), "its decision record docs/adr/0007-read-the-environment.md")

    def test_an_adr_file_named_by_number_alone_is_found(self):
        self.write("docs/adr/0007-read-the-environment.md", ADR_0007.replace("id: ADR-0007\n", ""))
        self.archive("| ADR-0007 | Read the environment | superseded | ADR-0009 |")
        self.assert_finding(self.run_only("archive"), "still exists")

    def test_an_identifier_archived_twice(self):
        self.archive("| ADR-0007 | a | b | c |", "| [`ADR-0007`](x) | a | b | c |")
        self.assert_finding(self.run_only("archive"), "archived twice")

    def test_a_live_specification_citing_an_archived_identifier(self):
        self.archive("| ADR-0007 | Read the environment | superseded | ADR-0009 |")
        self.edit(SPEC_REL, REFUSE_LINE, REFUSE_LINE[:-1] + ", as ADR-0007 decided.")
        finding = self.assert_finding(self.run_only("archive"), "cites ADR-0007, which is archived", level="WARN")
        self.assertTrue(finding.anchor.startswith(SPEC_REL + ":"))

    def test_a_guide_citing_an_archived_identifier_is_not_read(self):
        self.archive("| ADR-0007 | Read the environment | superseded | ADR-0009 |")
        self.write("docs/guide.md", "---\nkind: guide\n---\n\n# Guide\n\nADR-0007 was the old way.\n")
        self.assert_clean(self.run_only("archive"))

    def test_code_citing_an_archived_requirement(self):
        self.archive("| REQ-FOUND-002 | Old boundary | folded | REQ-FOUND-001 |")
        self.write("src/env/old.py", "# REQ-FOUND-002\n")
        self.assert_finding(self.run_only("tree-to-map"), "cites REQ-FOUND-002, which is archived", level="WARN")

    def test_paths_archive_may_move_the_page(self):
        self.edit("docs/.sdd.yaml", "    adr: docs/adr\n", "    adr: docs/adr\n    archive: docs/adr/archive.md\n")
        self.write("docs/adr/archive.md", ARCHIVE_HEAD + "| REQ-FOUND-001 | a | b | c |\n")
        self.assert_finding(self.run_only("archive"), "still has a record in the map")

    def test_paths_archive_naming_a_directory(self):
        self.edit("docs/.sdd.yaml", "    adr: docs/adr\n", "    adr: docs/adr\n    archive: docs/adr\n")
        self.assert_finding(self.run_only("descriptor"), "paths.archive: 'docs/adr' must name a file")

    def test_the_archive_stays_out_of_the_adr_index(self):
        self.archive("| ADR-0007 | Read the environment | superseded | ADR-0009 |")
        code, _ = sdd_check.generate(self.tmp)
        self.assertEqual(0, code)
        self.assertNotIn("ADR-0007", (self.tmp / "docs/adr/README.md").read_text(encoding="utf-8"))
        self.assert_clean(sdd_check.run_check(self.tmp, only=None, changelog_all=False))


class TestArchivedIdentifiersStayTaken(BaselineCase):
    """An archived identifier is reserved: the next id skips it, the gate's fix for a reuse
    is another id, `context` names where it went, and released history keeps it."""

    ROW = "| REQ-FOUND-002 | Old boundary | 2026-01-01 | folded into its successor | REQ-FOUND-001 |"
    HEAD = ARCHIVE_HEAD.replace(
        "| ID | Title | Why | Replaced by |\n|---|---|---|---|\n",
        "| ID | Title | Archived | Why | Replaced by |\n|---|---|---|---|---|\n",
    )

    def archive(self, *rows):
        self.write(ARCHIVE_REL, self.HEAD + "".join(row + "\n" for row in rows))

    def run_main(self, argv):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = sdd_check.main([str(a) for a in argv] + ["--root", str(self.tmp)])
        return code, buffer.getvalue()

    # --- the next identifier skips the archive ---------------------------------
    def test_next_id_skips_an_archived_requirement(self):
        self.archive(self.ROW)
        self.assertEqual((0, "REQ-FOUND-003\n"), self.run_main(["next-id", "FOUND"]))

    def test_next_id_for_an_area_whose_only_ids_are_archived(self):
        self.edit("docs/.sdd.yaml", "req_areas: [FOUND]", "req_areas: [FOUND, OPS]")
        self.archive(
            "| REQ-OPS-001 | a | 2026-01-01 | b | nothing |", "| REQ-OPS-002 | a | 2026-01-01 | b | nothing |"
        )
        self.assertEqual((0, "REQ-OPS-003\n"), self.run_main(["next-id", "OPS"]))

    def test_next_id_for_a_fresh_area_and_a_sub_area(self):
        self.edit("docs/.sdd.yaml", "req_areas: [FOUND]", "req_areas: [FOUND, OPS]")
        self.assertEqual((0, "REQ-OPS-001\n"), self.run_main(["next-id", "OPS"]))
        self.assertEqual((0, "REQ-FOUND-ENV-001\n"), self.run_main(["next-id", "FOUND-ENV"]))

    def test_next_id_for_a_decision_counts_files_and_the_archive(self):
        self.write("docs/adr/0003-a.md", ADR_0007.replace("0007", "0003"))
        self.archive("| ADR-0007 | Read the environment | 2026-01-01 | superseded | ADR-0003 |")
        self.assertEqual((0, "ADR-0008\n"), self.run_main(["next-id", "ADR"]))

    def test_next_id_on_flat_numeric_keeps_the_gap(self):
        self.edit("docs/.sdd.yaml", "req_style: area-prefixed\n  req_areas: [FOUND]\n", "req_style: flat-numeric\n")
        self.edit("docs/.sdd.yaml", "excluded_areas: [BENCH]\n", "")
        self.archive("| REQ-020 | a | 2026-01-01 | b | nothing |")
        self.assertEqual((0, "REQ-030\n"), self.run_main(["next-id", "REQ"]))

    def test_next_id_refuses_an_area_the_repository_does_not_use(self):
        for area in ("BENCH", "NOPE", "found"):
            code, out = self.run_main(["next-id", area])
            self.assertEqual(2, code, out)
            self.assertIn(area, out)

    # --- the gate's fix for a reuse is another id -----------------------------
    def test_a_record_reusing_an_archived_id_is_told_to_take_another(self):
        self.archive("| REQ-FOUND-001 | Environment boundary | 2026-01-01 | withdrawn | nothing |")
        finding = self.assert_finding(self.run_only("archive"), "still has a record in the map")
        self.assertIn("reserved", finding.message)
        self.assertIn("another id", finding.message)
        self.assertNotIn("archive line", finding.message)

    def test_a_decision_record_reusing_an_archived_number_is_told_to_take_another(self):
        self.write("docs/adr/0007-read-the-environment.md", ADR_0007)
        self.archive("| ADR-0007 | Read the environment | 2026-01-01 | superseded | ADR-0009 |")
        finding = self.assert_finding(self.run_only("archive"), "still exists")
        self.assertIn("reserved", finding.message)
        self.assertIn("next free number", finding.message)
        self.assertNotIn("archive line", finding.message)

    # --- context on an archived id ----------------------------------------------
    def test_context_on_an_archived_id_prints_its_row_and_the_successor(self):
        self.archive(self.ROW)
        code, out = self.run_main(["context", "REQ-FOUND-002"])
        self.assertEqual(2, code, out)
        self.assertNotIn("no record for", out)
        self.assertIn("REQ-FOUND-002 is archived", out)
        self.assertIn("Title: Old boundary", out)
        self.assertIn("Archived: 2026-01-01", out)
        self.assertIn("Why: folded into its successor", out)
        self.assertIn("Replaced by: REQ-FOUND-001", out)
        self.assertIn("context REQ-FOUND-001", out)

    def test_context_on_an_archived_id_with_no_successor(self):
        self.archive("| REQ-FOUND-002 | Old boundary | 2026-01-01 | withdrawn | nothing |")
        code, out = self.run_main(["context", "REQ-FOUND-002"])
        self.assertEqual(2, code, out)
        self.assertIn("REQ-FOUND-002 is archived", out)
        self.assertNotIn("context REQ-", out)

    # --- released changelog sections are history ----------------------------
    def test_a_released_changelog_section_keeps_its_archived_ids(self):
        self.archive(self.ROW, "| REQ-FOUND-003 | Older | 2026-01-01 | withdrawn | nothing |")
        self.write(
            "CHANGELOG.md",
            "# Changelog\n\n## [Unreleased]\n\n### Added\n- Config: REQ-FOUND-002 is cited here.\n\n"
            "## [0.1.0] - 2026-01-01\n\n### Added\n- Config: the old boundary (REQ-FOUND-003).\n",
        )
        report = self.run_only("tree-to-map")
        archived = [f for f in report.findings if "which is archived" in f.message]
        self.assertEqual(["CHANGELOG.md:6"], [f.anchor for f in archived], report.render(self.tmp))

    def test_a_released_line_before_the_unreleased_one_still_lets_it_warn(self):
        self.archive(self.ROW)
        self.write(
            "CHANGELOG.md",
            "# Changelog\n\n## [0.1.0] - 2026-01-01\n\n- Config: the old boundary (REQ-FOUND-002).\n\n"
            "## [Unreleased]\n\n- Config: REQ-FOUND-002 again.\n",
        )
        report = self.run_only("tree-to-map")
        archived = [f.anchor for f in report.findings if "which is archived" in f.message]
        self.assertEqual(["CHANGELOG.md:9"], archived, report.render(self.tmp))

    def test_only_released_history_cites_it_and_the_run_is_clean(self):
        self.archive(self.ROW)
        self.write(
            "CHANGELOG.md",
            "# Changelog\n\n## [Unreleased]\n\n## [0.1.0] - 2026-01-01\n\n- Config: REQ-FOUND-002 landed.\n",
        )
        self.assert_clean(self.run_only("tree-to-map"))

    def test_an_unknown_id_in_released_history_still_warns(self):
        self.write("CHANGELOG.md", "# Changelog\n\n## [0.1.0] - 2026-01-01\n\n- Config: REQ-FOUND-077 landed.\n")
        self.assert_finding(self.run_only("tree-to-map"), "unknown identifier cited: REQ-FOUND-077", level="WARN")

    def test_another_file_citing_an_archived_id_still_warns(self):
        self.archive(self.ROW)
        self.write("NOTES.md", "## [0.1.0] - 2026-01-01\n\n- REQ-FOUND-002 landed.\n")
        self.assert_finding(self.run_only("tree-to-map"), "cites REQ-FOUND-002, which is archived", level="WARN")


# ---------------------------------------------------------------------------
# rules-diff — what a rewrite did to keywords, code spans and numbers
# ---------------------------------------------------------------------------
class TestRulesDiff(GitCase):
    def setUp(self):
        super().setUp()
        self.init_git()
        self.edit(SPEC_REL, REFUSE_LINE, REFUSE_LINE + "\n\n## §2 — Limits\n\nA name MUST NOT exceed 64 bytes in `NAME_MAX` (ADR-0007).\n")
        self.commit("baseline")
        self.git("branch", "base")

    def run_main(self, argv):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = sdd_check.main(argv)
        return code, buffer.getvalue()

    def diff(self):
        return self.run_main(["rules-diff", "base", "--root", str(self.tmp)])

    def test_no_change_is_ok(self):
        code, out = self.diff()
        self.assertEqual(0, code, out)
        self.assertIn("rules-diff: OK", out)

    def test_a_dropped_citation_and_a_reworded_title_are_no_change(self):
        self.edit(SPEC_REL, " (ADR-0007)", "")
        self.edit(SPEC_REL, "## §2 — Limits", "## §2 — Name limits")
        code, out = self.diff()
        self.assertEqual(0, code, out)

    def test_a_dropped_keyword_code_span_and_number(self):
        self.edit(SPEC_REL, "A name MUST NOT exceed 64 bytes in `NAME_MAX`", "A name is short")
        code, out = self.diff()
        self.assertEqual(1, code, out)
        self.assertIn(SPEC_REL + "\n", out)
        self.assertIn("  §2: MUST NOT 1 → 0; code − `NAME_MAX`; number − 64", out)
        self.assertIn("1 section in 1 file changed since base", out)

    def test_content_moved_between_sections_says_so(self):
        self.edit(SPEC_REL, "\n\nThe service MUST refuse", "\n\n## §3 — Refusal\n\nThe service MUST refuse")
        self.edit(SPEC_REL, "## §3 — Refusal\n\n" + REFUSE_LINE + "\n\n## §2 — Limits\n", "## §2 — Limits\n")
        self.edit(SPEC_REL, "(ADR-0007).\n", "(ADR-0007).\n\n" + REFUSE_LINE + "\n")
        code, out = self.diff()
        self.assertEqual(1, code, out)
        self.assertIn("totals unchanged: content moved between sections", out)

    def test_a_removed_section_is_named(self):
        text = (self.tmp / SPEC_REL).read_text(encoding="utf-8")
        self.write(SPEC_REL, text.split("## §2")[0])
        code, out = self.diff()
        self.assertEqual(1, code, out)
        self.assertIn("§2 (section gone): MUST NOT 1 → 0", out)

    def test_a_removed_requirement_file_is_named(self):
        (self.tmp / REQ_REL).unlink()
        code, out = self.diff()
        self.assertEqual(1, code, out)
        self.assertIn(REQ_REL + " (file gone)", out)
        self.assertIn("Acceptance criteria (section gone): list items 2 → 0", out)

    def test_a_merged_acceptance_criterion_is_named(self):
        self.edit(
            REQ_REL,
            "- A start with every declared variable set is accepted.\n- A start",
            "- A start with every declared variable set is accepted, and a start",
        )
        code, out = self.diff()
        self.assertEqual(1, code, out)
        self.assertIn("  Acceptance criteria: list items 2 → 1", out)

    def test_an_adr_is_compared_and_a_removed_one_is_named(self):
        self.write("docs/adr/0007-read-the-environment.md", ADR_0007 + "\nThe service reads `ENV_FILE` first.\n")
        self.commit("an adr")
        self.git("branch", "-f", "base")
        (self.tmp / "docs/adr/0007-read-the-environment.md").unlink()
        code, out = self.diff()
        self.assertEqual(1, code, out)
        self.assertIn("docs/adr/0007-read-the-environment.md (file gone)", out)
        self.assertIn("code − `ENV_FILE`", out)

    def test_a_not_lost_across_a_line_break_is_named(self):
        self.edit(SPEC_REL, "A name MUST NOT exceed", "A name MUST\nNOT exceed")
        self.commit("split keyword")
        self.git("branch", "-f", "base")
        self.edit(SPEC_REL, "A name MUST\nNOT exceed", "A name MUST exceed")
        code, out = self.diff()
        self.assertEqual(1, code, out)
        self.assertIn("MUST 0 → 1; MUST NOT 1 → 0", out)

    def test_a_reflowed_sentence_is_no_change(self):
        self.edit(SPEC_REL, "A name MUST NOT exceed 64 bytes in `NAME_MAX`", "A name MUST\nNOT exceed 64\nbytes in `NAME_MAX`")
        code, out = self.diff()
        self.assertEqual(0, code, out)

    def test_a_section_sign_late_in_a_heading_is_not_its_key(self):
        self.edit(SPEC_REL, "## §2 — Limits", "## §2 — Limits\n\n### Name tier (§1)")
        self.commit("sub-heading")
        self.git("branch", "-f", "base")
        self.edit(SPEC_REL, "### Name tier (§1)", "### Name tier")
        code, out = self.diff()
        self.assertEqual(0, code, out)

    def test_numbers_are_read_whole(self):
        content = sdd_check.rule_content(
            "# T\n\nA 3.5x limit of 1,000 rows in v2, on 2026-01-02.\n\n* * *\n", sdd_check.Descriptor(self.tmp, {})
        )["T"]
        self.assertEqual({"1,000": 1}, dict(content["numbers"]))
        self.assertEqual({}, dict(content["items"]))

    def test_a_guide_is_not_compared(self):
        self.edit("docs/development-process.md", "Write the specification first", "You MUST write the spec first")
        code, out = self.diff()
        self.assertEqual(0, code, out)

    def test_an_unknown_ref_exits_two(self):
        code, out = self.run_main(["rules-diff", "no-such-ref", "--root", str(self.tmp)])
        self.assertEqual(2, code, out)
        self.assertIn("no merge base", out)

    def test_rules_diff_needs_one_ref(self):
        code, out = self.run_main(["rules-diff", "--root", str(self.tmp)])
        self.assertEqual(2, code, out)
        self.assertIn("rules-diff takes exactly one ref", out)


class TestSelftest(unittest.TestCase):
    def test_selftest_returns_zero(self):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = sdd_check.selftest()
        self.assertEqual(0, code, buffer.getvalue())
        self.assertIn("selftest: OK", buffer.getvalue())

    def test_selftest_needs_no_git(self):
        # No selftest case shells out, so a machine without git runs every case.
        original_run = sdd_check.subprocess.run

        def fake_run(cmd, *args, **kwargs):
            if cmd and cmd[0] == "git":
                raise FileNotFoundError(2, "No such file or directory", "git")
            return original_run(cmd, *args, **kwargs)

        sdd_check.subprocess.run = fake_run
        try:
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = sdd_check.selftest()
        finally:
            sdd_check.subprocess.run = original_run
        out = buffer.getvalue()
        self.assertEqual(0, code, out)
        self.assertIn("selftest: OK — %d cases" % len(sdd_check.SELFTEST_CASES), out)
        self.assertNotIn("SKIP", out)
        self.assertNotIn("FAIL", out)

    def test_selftest_is_mutation_detectable(self):
        original = sdd_check.CHECKS["links"]
        sdd_check.CHECKS["links"] = lambda ctx, report: None
        try:
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = sdd_check.selftest()
        finally:
            sdd_check.CHECKS["links"] = original
        self.assertEqual(1, code)
        self.assertIn("FAIL link-dead", buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
