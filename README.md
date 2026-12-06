# TextForge

Batch text transformations with a safe pipeline - one file or a whole folder.

![screenshot](docs/screenshot.png)

## Problem

Cleaning a list of names, normalising a log file, upper-casing a CSV column or
fixing the encoding of a folder of Arabic text usually means opening Notepad,
copy-pasting, and repeating the same edit hundreds of times. TextForge turns
those edits into a **pipeline** you can preview, save and re-run.

## Features

- **28 operations**: case, replace (literal and regex), trim, squeeze, sort,
  unique, reverse, number, prefix/suffix, wrap, truncate, join, split,
  dedupe words, HTML escape, URL encode, base64, BOM handling.
- **Ordered pipelines**: `case:upper;replace:foo=bar;wrap:80` - the order is
  what you write, and the result updates live in the GUI.
- **Batch mode**: apply a pipeline to every `.txt` / `.md` file in a folder.
- **Never overwrites**: the batch writes into a separate output folder and
  refuses to replace a file that already exists.
- **Undo journal**: every batch run records what it created, so
  `textforge undo <journal>` puts everything back.
- **Encoding detection**: utf-8, utf-8-sig, cp1256 (Arabic), cp1252, latin-1.
- **Preview before writing**: `batch plan` shows exactly what would happen,
  `--diff` shows a unified diff of the change.
- **Statistics**: characters, words, unique words, lines, paragraphs, size.
- Desktop app (Tkinter) and CLI. No runtime dependencies, no network code.

## Install

Download `TextForge.exe` from the
[Releases](https://github.com/hassanelsayed91/textforge/releases) page, or run
from source:

```powershell
git clone https://github.com/hassanelsayed91/textforge.git
cd textforge
python -m textforge gui
```

## Examples

```powershell
# transform one file and print the result
textforge transform notes.txt --pipeline "case:upper;trim:trailing"

# write the result to a new file (it never overwrites by accident)
textforge transform notes.txt --case title -o notes-clean.txt

# see what would change, without writing anything
textforge transform notes.txt --replace "old=new" --diff

# statistics about a file
textforge stats notes.txt

# batch: preview first, then run
textforge batch plan .\docs --out .\docs-clean --pipeline "case:upper;trim:trailing"
textforge batch run  .\docs --out .\docs-clean --pipeline "case:upper;trim:trailing"

# undo the whole batch
textforge journals
textforge undo C:\Users\<you>\AppData\Local\TextForge\journals\20260101-120000.json

# every operation, with an example
textforge ops

# the desktop app
textforge gui
```

### The pipeline language

A pipeline is a list of operations separated by `;`. Each operation is
`name` or `name:argument`.

```text
case:upper               upper / lower / title / sentence / camel / pascal
                         / snake / kebab / constant / alternating
replace:old=new          literal replacement
replace-i:old=new        literal, ignore case
regex-replace:\d+=N      regular expression
trim:trailing            trailing / leading / both
squeeze:blank=true       collapse repeated spaces, drop the empty lines
sort:natural             asc / desc / natural (item2 before item10)
unique:case=insensitive  drop the duplicate lines
number:1                 number the lines
prefix:"> "              add a prefix to every line
wrap:80                  wrap the long lines
truncate:200             cut the text to 200 characters
join:", "                join all the lines into one
split:;                  split the text into lines
```

## Safety and privacy

- **Nothing is overwritten.** `transform -o` refuses to replace an existing
  file unless you pass `--overwrite`, and the batch mode writes into a
  separate output folder. A file that already exists there is reported as
  `skipped`, never replaced.
- **Preview first.** `batch plan` and `--diff` show the changes without
  touching a single file.
- **Undo.** Every batch run writes a journal in
  `%LOCALAPPDATA%\TextForge\journals`. `textforge undo <journal>` removes the
  files the run created and restores the ones it replaced.
- **The source is never modified.** TextForge only ever writes to the output
  folder (or to the file you name with `-o`).
- **No network code at all.** Every byte stays on your machine.
- **No data is lost.** The encoding detector falls back to latin-1, so a file
  is always readable, and a file that cannot be decoded is reported as an
  error instead of being dropped.

## Arabic / العربية

**TextForge** — تحويلات نصية جماعية بخط أنابيب (pipeline) آمن. 28 عملية:
تغيير حالة الأحرف (upper/lower/title/camel/snake/kebab)، استبدال نصي حرفي أو
بو.RegEx، فرز طبيعي (`item2` قبل `item10`)، إزالة المكرر، ترقيم الأسطر،
بادئة/لاحقة، لف الأسطر، قصّ النص، دمج/فصل، ترميز HTML و URL و base64،
وإزالة BOM. يعمل على ملف واحد أو على كل ملفات `.txt` و `.md` في مجلد.
🔒 **السلامة:** لا يستبدل أي ملف موجود — المخرجات تكتب في مجلد منفصل، والملف
الموجود يُعلَّم `skipped`. كل تشغيل للعمليات الجماعية يكتب **سجل تراجع** يمكن
تنفيذه بـ `textforge undo`. كما يدعم **كشف الترميز** تلقائيًا: utf-8،
utf-8-sig، cp1256 (العربية)، cp1252، latin-1 — فلا يُفقد أي ملف. لا يوجد أي
اتصال بالإنترنت.

```powershell
textforge transform file.txt --pipeline "case:upper;trim:trailing"
textforge batch plan .\notes --out .\notes-clean --pipeline "case:upper"
textforge batch run  .\notes --out .\notes-clean --pipeline "case:upper"
textforge undo <journal>
```

## License

MIT
