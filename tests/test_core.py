"""Tests for the TextForge core. Run with: python -m pytest -q"""

from __future__ import annotations

import codecs
import json
import tempfile
import unittest
from pathlib import Path

from textforge import core
from textforge.core import Step, make_step, parse_pipeline, text_stats


class StepTests(unittest.TestCase):
    def test_make_step_with_a_value(self) -> None:
        step = make_step("wrap", "80")
        self.assertEqual(step.name, "wrap")
        self.assertEqual(step.params["value"], "80")

    def test_make_step_with_a_mode(self) -> None:
        step = make_step("case", "UPPER")
        self.assertEqual(step.params["mode"], "upper")

    def test_make_step_replace_splits_on_the_first_equal(self) -> None:
        step = make_step("replace", "a=b=c")
        self.assertEqual(step.params["pattern"], "a")
        self.assertEqual(step.params["replacement"], "b=c")

    def test_make_step_replace_needs_an_equal_sign(self) -> None:
        with self.assertRaises(ValueError):
            make_step("replace", "foo")

    def test_unknown_operation(self) -> None:
        with self.assertRaises(ValueError):
            make_step("teleport", "x")

    def test_parse_pipeline(self) -> None:
        steps = parse_pipeline("case:upper;replace:foo=bar;wrap:80")
        self.assertEqual([s.name for s in steps], ["case", "replace", "wrap"])

    def test_parse_pipeline_ignores_empty_parts(self) -> None:
        steps = parse_pipeline("case:upper;;  ;trim:trailing")
        self.assertEqual(len(steps), 2)

    def test_pipeline_round_trip(self) -> None:
        spec = "case:upper;replace:foo=bar"
        self.assertEqual(core.pipeline_to_spec(parse_pipeline(spec)), spec)

    def test_step_label(self) -> None:
        self.assertEqual(make_step("case", "upper").label, "case -> upper")
        self.assertEqual(make_step("replace", "a=b").label, "replace -> a = b")
        self.assertEqual(make_step("wrap", "80").label, "wrap -> 80")


class CaseTests(unittest.TestCase):
    def run_case(self, mode: str, text: str) -> str:
        return core.apply_pipeline(text, [make_step("case", mode)])

    def test_upper(self) -> None:
        self.assertEqual(self.run_case("upper", "hello"), "HELLO")

    def test_lower(self) -> None:
        self.assertEqual(self.run_case("lower", "HeLLo"), "hello")

    def test_title(self) -> None:
        self.assertEqual(self.run_case("title", "hello world"), "Hello World")

    def test_sentence(self) -> None:
        self.assertEqual(self.run_case("sentence", "hello world. goodbye!"),
                         "Hello world. Goodbye!")

    def test_camel(self) -> None:
        self.assertEqual(self.run_case("camel", "hello world"), "helloWorld")
        self.assertEqual(self.run_case("camel", "HelloWorld"), "helloWorld")

    def test_pascal(self) -> None:
        self.assertEqual(self.run_case("pascal", "hello world"), "HelloWorld")

    def test_snake(self) -> None:
        self.assertEqual(self.run_case("snake", "HelloWorld"), "hello_world")
        self.assertEqual(self.run_case("snake", "hello world"), "hello_world")
        self.assertEqual(self.run_case("snake", "hello-world"), "hello_world")

    def test_kebab(self) -> None:
        self.assertEqual(self.run_case("kebab", "HelloWorld"), "hello-world")

    def test_constant(self) -> None:
        self.assertEqual(self.run_case("constant", "hello world"), "HELLO_WORLD")

    def test_alternating(self) -> None:
        self.assertEqual(self.run_case("alternating", "abc"), "aBc")

    def test_case_keeps_the_line_structure(self) -> None:
        self.assertEqual(self.run_case("snake", "Hello World\nFoo Bar"),
                         "hello_world\nfoo_bar")

    def test_unknown_case_mode(self) -> None:
        with self.assertRaises(ValueError):
            self.run_case("sideways", "hello")


class ReplaceTests(unittest.TestCase):
    def test_literal_replace(self) -> None:
        result = core.apply_pipeline("a.b a.b", [make_step("replace", "a.b=X")])
        self.assertEqual(result, "X X")

    def test_literal_replace_is_not_a_regex(self) -> None:
        result = core.apply_pipeline("axb", [make_step("replace", "a.b=X")])
        self.assertEqual(result, "axb")

    def test_regex_replace(self) -> None:
        result = core.apply_pipeline("a1 b22", [make_step("regex-replace", r"\d+=N")])
        self.assertEqual(result, "aN bN")

    def test_ignore_case_replace(self) -> None:
        result = core.apply_pipeline("Hello hello", [make_step("replace-i", "hello=hi")])
        self.assertEqual(result, "hi hi")

    def test_regex_ignore_case_replace(self) -> None:
        result = core.apply_pipeline("Hello hello", [make_step("regex-replace-i", "hello=hi")])
        self.assertEqual(result, "hi hi")

    def test_replace_keeps_the_replacement_text(self) -> None:
        result = core.apply_pipeline("x", [make_step("replace", "x=\\1")])
        self.assertEqual(result, "\\1")


class LineTests(unittest.TestCase):
    def test_sort_ascending(self) -> None:
        result = core.apply_pipeline("b\na\nc", [make_step("sort", "asc")])
        self.assertEqual(result, "a\nb\nc")

    def test_sort_descending(self) -> None:
        result = core.apply_pipeline("a\nc\nb", [make_step("sort", "desc")])
        self.assertEqual(result, "c\nb\na")

    def test_sort_natural_order(self) -> None:
        result = core.apply_pipeline("item10\nitem2", [make_step("sort", "natural")])
        self.assertEqual(result, "item2\nitem10")

    def test_unique_removes_duplicates(self) -> None:
        result = core.apply_pipeline("a\nb\na", [make_step("unique")])
        self.assertEqual(result, "a\nb")

    def test_unique_can_ignore_the_case(self) -> None:
        result = core.apply_pipeline("A\na\nb", [make_step("unique", "case=insensitive")])
        self.assertEqual(result, "A\nb")

    def test_reverse(self) -> None:
        result = core.apply_pipeline("a\nb\nc", [make_step("reverse")])
        self.assertEqual(result, "c\nb\na")

    def test_number(self) -> None:
        result = core.apply_pipeline("a\nb", [make_step("number", "1")])
        self.assertEqual(result, "1. a\n2. b")

    def test_number_starts_at_five(self) -> None:
        result = core.apply_pipeline("a\nb", [make_step("number", "5")])
        self.assertEqual(result, "5. a\n6. b")

    def test_join(self) -> None:
        result = core.apply_pipeline("a\nb", [make_step("join", ", ")])
        self.assertEqual(result, "a, b")

    def test_split(self) -> None:
        result = core.apply_pipeline("a;b;c", [make_step("split", ";")])
        self.assertEqual(result, "a\nb\nc")

    def test_split_needs_a_separator(self) -> None:
        with self.assertRaises(ValueError):
            core.apply_pipeline("abc", [make_step("split", "")])


class TextTests(unittest.TestCase):
    def test_wrap(self) -> None:
        result = core.apply_pipeline("one two three four", [make_step("wrap", "10")])
        self.assertEqual(result, "one two\nthree four")

    def test_wrap_keeps_short_lines(self) -> None:
        result = core.apply_pipeline("short\nanother long line here", [make_step("wrap", "40")])
        self.assertEqual(result, "short\nanother long line here")

    def test_truncate(self) -> None:
        result = core.apply_pipeline("abcdefgh", [make_step("truncate", "5")])
        self.assertEqual(result, "abcd…")

    def test_truncate_keeps_short_text(self) -> None:
        result = core.apply_pipeline("abc", [make_step("truncate", "50")])
        self.assertEqual(result, "abc")

    def test_trim_trailing(self) -> None:
        result = core.apply_pipeline("a   \nb  ", [make_step("trim", "trailing")])
        self.assertEqual(result, "a\nb")

    def test_trim_leading(self) -> None:
        result = core.apply_pipeline("  a\n  b", [make_step("trim", "leading")])
        self.assertEqual(result, "a\nb")

    def test_squeeze(self) -> None:
        result = core.apply_pipeline("a     b", [make_step("squeeze")])
        self.assertEqual(result, "a b")

    def test_squeeze_can_drop_blank_lines(self) -> None:
        result = core.apply_pipeline("a\n\n\nb", [make_step("squeeze", "blank=true")])
        self.assertEqual(result, "a\nb")

    def test_prefix(self) -> None:
        result = core.apply_pipeline("a\nb", [make_step("prefix", "> ")])
        self.assertEqual(result, "> a\n> b")

    def test_suffix(self) -> None:
        result = core.apply_pipeline("a\nb", [make_step("suffix", " !")])
        self.assertEqual(result, "a !\nb !")

    def test_remove_prefix(self) -> None:
        result = core.apply_pipeline("> a\n> b", [make_step("remove-prefix", "> ")])
        self.assertEqual(result, "a\nb")

    def test_remove_prefix_leaves_other_lines(self) -> None:
        result = core.apply_pipeline("> a\nb", [make_step("remove-prefix", "> ")])
        self.assertEqual(result, "a\nb")

    def test_remove_suffix(self) -> None:
        result = core.apply_pipeline("a !\nb !", [make_step("remove-suffix", " !")])
        self.assertEqual(result, "a\nb")

    def test_dedupe_words(self) -> None:
        result = core.apply_pipeline("the cat the hat", [make_step("dedupe-words")])
        self.assertEqual(result, "the cat hat")

    def test_escape_html(self) -> None:
        result = core.apply_pipeline("<b>&", [make_step("escape")])
        self.assertEqual(result, "\u0026lt;b\u0026gt;\u0026amp;")

    def test_unescape_html(self) -> None:
        result = core.apply_pipeline("\u003cb\u003e", [make_step("unescape")])
        self.assertEqual(result, "<b>")

    def test_url_encode(self) -> None:
        result = core.apply_pipeline("a b&c", [make_step("url-encode")])
        self.assertEqual(result, "a%20b%26c")

    def test_url_decode(self) -> None:
        result = core.apply_pipeline("a%20b", [make_step("url-decode")])
        self.assertEqual(result, "a b")

    def test_base64_round_trip(self) -> None:
        encoded = core.apply_pipeline("hello", [make_step("base64")])
        self.assertEqual(encoded, "aGVsbG8=")
        decoded = core.apply_pipeline(encoded, [make_step("base64-decode")])
        self.assertEqual(decoded, "hello")

    def test_base64_decode_with_bad_input(self) -> None:
        with self.assertRaises(ValueError):
            core.apply_pipeline("!!!not base64!!!", [make_step("base64-decode")])

    def test_strip_bom(self) -> None:
        result = core.apply_pipeline("\ufeffhello", [make_step("strip-bom")])
        self.assertEqual(result, "hello")

    def test_add_bom(self) -> None:
        result = core.apply_pipeline("hello", [make_step("add-bom")])
        self.assertEqual(result, "\ufeffhello")


class PipelineTests(unittest.TestCase):
    def test_the_steps_run_in_order(self) -> None:
        steps = parse_pipeline("case:upper;replace:HELLO=HI")
        self.assertEqual(core.apply_pipeline("hello", steps), "HI")

    def test_the_order_matters(self) -> None:
        steps = parse_pipeline("replace:hello=hi;case:upper")
        self.assertEqual(core.apply_pipeline("hello", steps), "HI")
        steps = parse_pipeline("case:upper;replace:HELLO=hi")
        self.assertEqual(core.apply_pipeline("hello", steps), "hi")

    def test_preview_never_raises(self) -> None:
        result, error = core.preview("x", [make_step("wrap", "-5")])
        self.assertTrue(error)
        self.assertEqual(result, "x")

    def test_apply_pipeline_with_no_steps(self) -> None:
        self.assertEqual(core.apply_pipeline("hello", []), "hello")

    def test_unknown_operation_raises(self) -> None:
        with self.assertRaises(ValueError):
            core.apply_pipeline("x", [Step("teleport")])


class StatsTests(unittest.TestCase):
    def test_text_stats(self) -> None:
        stats = text_stats("one two\nthree\n\nfour five")
        self.assertEqual(stats["words"], 5)
        self.assertEqual(stats["lines"], 4)
        self.assertEqual(stats["non_empty_lines"], 3)
        self.assertEqual(stats["paragraphs"], 2)
        self.assertEqual(stats["characters"], len("one two\nthree\n\nfour five"))
        self.assertEqual(stats["characters_no_spaces"], 19)

    def test_unique_words_ignore_the_case(self) -> None:
        stats = text_stats("Hello hello HELLO")
        self.assertEqual(stats["unique_words"], 1)

    def test_human_size(self) -> None:
        self.assertEqual(core.human_size(0), "0 B")
        self.assertEqual(core.human_size(2048), "2.0 KB")

    def test_unified_diff_shows_the_changes(self) -> None:
        diff = core.unified_diff("a\nb", "a\nc", "demo")
        self.assertIn("-b", diff)
        self.assertIn("+c", diff)

    def test_unified_diff_is_empty_when_nothing_changes(self) -> None:
        self.assertEqual(core.unified_diff("same", "same"), "")


class EncodingTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_detect_utf8(self) -> None:
        self.assertEqual(core.detect_encoding("hello".encode("utf-8")), "utf-8")

    def test_detect_utf8_sig(self) -> None:
        data = codecs.BOM_UTF8 + "hello".encode("utf-8")
        self.assertEqual(core.detect_encoding(data), "utf-8-sig")

    def test_detect_cp1256_for_arabic(self) -> None:
        data = "مرحبا بالعالم".encode("cp1256")
        self.assertEqual(core.detect_encoding(data), "cp1256")

    def test_detect_cp1252_for_western_text(self) -> None:
        data = "café".encode("cp1252")
        self.assertEqual(core.detect_encoding(data), "cp1252")

    def test_detect_cp1252_for_several_accents(self) -> None:
        data = "café naïve résumé".encode("cp1252")
        self.assertEqual(core.detect_encoding(data), "cp1252")

    def test_detect_cp1256_for_a_short_arabic_word(self) -> None:
        data = "لا".encode("cp1256")
        self.assertEqual(core.detect_encoding(data), "cp1256")

    def test_detect_cp1256_for_a_long_arabic_text(self) -> None:
        data = "هذا النص العربي يجب أن يعمل بشكل صحيح مع الأداة".encode("cp1256")
        self.assertEqual(core.detect_encoding(data), "cp1256")

    def test_read_file_detects_the_encoding(self) -> None:
        path = self.folder / "arabic.txt"
        path.write_bytes("مرحبا".encode("cp1256"))
        text, encoding = core.read_file(path)
        self.assertEqual(encoding, "cp1256")
        self.assertEqual(text, "مرحبا")

    def test_read_file_with_an_explicit_encoding(self) -> None:
        path = self.folder / "raw.txt"
        path.write_bytes("مرحبا".encode("cp1256"))
        text, encoding = core.read_file(path, "cp1256")
        self.assertEqual(encoding, "cp1256")
        self.assertEqual(text, "مرحبا")

    def test_read_file_with_a_wrong_encoding_fails_loudly(self) -> None:
        path = self.folder / "bad.txt"
        path.write_bytes(b"\xff\xfe\xfa\x00broken")
        with self.assertRaises((ValueError, UnicodeDecodeError)):
            core.read_file(path, "utf-8")

    def test_write_file_refuses_to_overwrite(self) -> None:
        path = self.folder / "out.txt"
        core.write_file(path, "first")
        with self.assertRaises(FileExistsError):
            core.write_file(path, "second")
        self.assertEqual(path.read_text(encoding="utf-8"), "first")

    def test_write_file_can_overwrite_when_asked(self) -> None:
        path = self.folder / "out.txt"
        core.write_file(path, "first")
        core.write_file(path, "second", overwrite=True)
        self.assertEqual(path.read_text(encoding="utf-8"), "second")

    def test_write_file_creates_the_folders(self) -> None:
        path = self.folder / "deep" / "out.txt"
        core.write_file(path, "hello")
        self.assertTrue(path.exists())


class CollectTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)
        (self.folder / "a.txt").write_text("a", encoding="utf-8")
        (self.folder / "b.md").write_text("b", encoding="utf-8")
        (self.folder / "c.bin").write_bytes(b"c")
        (self.folder / "sub").mkdir()
        (self.folder / "sub" / "d.txt").write_text("d", encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_collect_files_by_pattern(self) -> None:
        files = core.collect_files([self.folder])
        names = sorted(path.name for path in files)
        self.assertEqual(names, ["a.txt", "b.md", "d.txt"])

    def test_collect_files_without_recursion(self) -> None:
        files = core.collect_files([self.folder], recursive=False)
        names = sorted(path.name for path in files)
        self.assertEqual(names, ["a.txt", "b.md"])

    def test_collect_files_accepts_a_single_file(self) -> None:
        files = core.collect_files([self.folder / "a.txt"])
        self.assertEqual(len(files), 1)

    def test_collect_files_removes_duplicates(self) -> None:
        files = core.collect_files([self.folder, self.folder / "a.txt"])
        self.assertEqual(len(files), 3)


class BatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        (self.source / "a.txt").write_text("hello\nworld\n", encoding="utf-8")
        (self.source / "b.txt").write_text("  spaced  \n", encoding="utf-8")
        self.out = self.root / "out"
        self.steps = parse_pipeline("case:upper")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_plan_lists_the_files_without_writing(self) -> None:
        results = core.plan_batch([self.source], self.steps, self.out)
        self.assertEqual(len(results), 2)
        self.assertTrue(all(r.status == "planned" for r in results))
        self.assertFalse(self.out.exists())

    def test_run_writes_the_files(self) -> None:
        results, journal = core.run_batch([self.source], self.steps, self.out)
        self.assertTrue(all(r.status == "written" for r in results))
        self.assertEqual((self.out / "a.txt").read_text(encoding="utf-8"), "HELLO\nWORLD\n")
        self.assertIsNotNone(journal)
        self.assertTrue(journal.exists())

    def test_run_never_overwrites_an_existing_file(self) -> None:
        self.out.mkdir()
        (self.out / "a.txt").write_text("keep me", encoding="utf-8")
        results, _journal = core.run_batch([self.source], self.steps, self.out)
        skipped = [r for r in results if r.source.endswith("a.txt")]
        self.assertEqual(skipped[0].status, "skipped")
        self.assertEqual((self.out / "a.txt").read_text(encoding="utf-8"), "keep me")

    def test_run_can_overwrite_when_asked(self) -> None:
        self.out.mkdir()
        (self.out / "a.txt").write_text("replace me", encoding="utf-8")
        results, _journal = core.run_batch([self.source], self.steps, self.out,
                                           overwrite=True)
        written = [r for r in results if r.source.endswith("a.txt")]
        self.assertEqual(written[0].status, "written")
        self.assertEqual((self.out / "a.txt").read_text(encoding="utf-8"), "HELLO\nWORLD\n")

    def test_only_changed_skips_the_untouched_files(self) -> None:
        (self.source / "b.txt").write_text("HELLO", encoding="utf-8")
        results, _journal = core.run_batch([self.source], self.steps, self.out,
                                           only_changed=True)
        skipped = [r for r in results if r.source.endswith("b.txt")]
        self.assertEqual(skipped[0].status, "skipped")

    def test_a_broken_file_is_reported_not_crashed(self) -> None:
        # invalid utf-8 while the batch insists on utf-8
        (self.source / "bad.txt").write_bytes(b"\xff\xfe\xfa\x00broken")
        results, _journal = core.run_batch([self.source], self.steps, self.out,
                                           encoding="utf-8")
        bad = [r for r in results if r.source.endswith("bad.txt")]
        self.assertEqual(bad[0].status, "error")
        self.assertTrue(bad[0].message)

    def test_a_binary_file_is_never_lost(self) -> None:
        # without an explicit encoding the detector falls back to cp1252
        (self.source / "bad.txt").write_bytes(b"\xff\xfe\xfa\x00broken")
        results, _journal = core.run_batch([self.source], self.steps, self.out)
        bad = [r for r in results if r.source.endswith("bad.txt")]
        self.assertEqual(bad[0].status, "written")
        self.assertEqual(bad[0].encoding, "cp1252")

    def test_a_mixed_arabic_file_is_detected(self) -> None:
        (self.source / "ar.txt").write_bytes("مرحبا".encode("cp1256"))
        results, _journal = core.run_batch([self.source], self.steps, self.out)
        arabic = [r for r in results if r.source.endswith("ar.txt")]
        self.assertEqual(arabic[0].encoding, "cp1256")

    def test_the_suffix_is_added_to_the_names(self) -> None:
        core.run_batch([self.source], self.steps, self.out, suffix="_clean")
        self.assertTrue((self.out / "a_clean.txt").exists())

    def test_the_source_and_the_target_cannot_be_the_same_file(self) -> None:
        results = core.plan_batch([self.source], self.steps, self.source)
        self.assertTrue(all(r.status == "skipped" for r in results))

    def test_the_journal_can_undo_the_run(self) -> None:
        _results, journal = core.run_batch([self.source], self.steps, self.out)
        self.assertIsNotNone(journal)
        self.assertTrue((self.out / "a.txt").exists())
        messages = core.undo_journal(journal)
        self.assertTrue(any("removed" in message for message in messages))
        self.assertFalse((self.out / "a.txt").exists())
        self.assertFalse(journal.exists())

    def test_the_journal_restores_a_replaced_file(self) -> None:
        self.out.mkdir()
        (self.out / "a.txt").write_text("original", encoding="utf-8")
        _results, journal = core.run_batch([self.source], self.steps, self.out,
                                           overwrite=True)
        self.assertEqual((self.out / "a.txt").read_text(encoding="utf-8"), "HELLO\nWORLD\n")
        core.undo_journal(journal)
        self.assertEqual((self.out / "a.txt").read_text(encoding="utf-8"), "original")

    def test_list_journals(self) -> None:
        _results, journal = core.run_batch([self.source], self.steps, self.out)
        folders = core.list_journals()
        self.assertIn(journal, folders)

    def test_the_journal_is_valid_json(self) -> None:
        _results, journal = core.run_batch([self.source], self.steps, self.out)
        data = json.loads(journal.read_text(encoding="utf-8"))
        self.assertEqual(data["id"], journal.stem)
        self.assertEqual(len(data["files"]), 2)
        self.assertEqual(data["steps"][0]["name"], "case")


class MetadataTests(unittest.TestCase):
    def test_version(self) -> None:
        self.assertEqual(core.VERSION, "1.0.0")
        self.assertIn("textforge", core.PROJECT_URL)

    def test_every_operation_has_a_function(self) -> None:
        for operation in core.OPERATIONS:
            self.assertIn(operation.name, core.STEP_FUNCS)
            self.assertTrue(operation.summary)
            self.assertTrue(operation.example.startswith(operation.name))

    def test_the_operation_list_has_no_duplicates(self) -> None:
        self.assertEqual(len(core.OPERATION_NAMES), len(set(core.OPERATION_NAMES)))

    def test_the_data_folder_is_local(self) -> None:
        self.assertTrue(str(core.data_dir()).endswith(core.APP_NAME))
        self.assertTrue(str(core.journal_dir()).endswith("journals"))


if __name__ == "__main__":
    unittest.main()
