# Changelog

## 1.0.0 (2026-12-06)

- Initial release.
- 28 text operations: case (10 modes), literal and regex replace, trim,
  squeeze, sort, unique, reverse, number, prefix/suffix, wrap, truncate,
  join, split, dedupe words, HTML escape/unescape, URL encode/decode,
  base64 encode/decode, BOM add/strip.
- Ordered pipelines (`case:upper;replace:foo=bar;wrap:80`) with a live
  preview in the desktop app.
- Batch mode: apply a pipeline to a whole folder, with `plan` before `run`.
- Never overwrites an existing file - the batch writes into a separate
  output folder and skips the files that already exist there.
- Undo journal for every batch run (`textforge undo`).
- Automatic encoding detection: utf-8, utf-8-sig, cp1256 (Arabic), cp1252,
  latin-1.
- Statistics (characters, words, unique words, lines, paragraphs, size) and
  a unified diff for the before/after preview.
- Tkinter desktop app and CLI. No runtime dependencies, no network code.
