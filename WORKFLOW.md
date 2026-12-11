# Sypare: How It Works

**Visual Document Engine and Academic Change Tracker**

A beginner-friendly guide to what Sypare does, how one comparison travels from upload to report, and what each module is for.

Sypare is built mainly for **academic documents** (thesis chapters, research papers, essays, manuscripts revised after feedback). It also handles legal-style documents such as policies and contracts, because both are "two versions of a structured document".

> **About this guide:** it describes the code after the academic segmenter update (chapter headings, title-case headings, paragraph fallback). Functions are referred to by name instead of by line number, because line numbers go stale with every edit.

---

## 1. What Sypare does

Picture a careful proofreader who is handed two drafts of the same chapter. She ignores everything that does not change the meaning (fonts, page numbers, curly versus straight quotes, extra spaces) and circles everything that does (a new sentence, a changed percentage, a section that moved). Sypare is that proofreader, running on your own computer.

| Sypare ignores (noise) | Sypare reports (real changes) |
| :--- | :--- |
| Running headers, footers and page numbers | Added, removed or reworded text |
| Curly versus straight quotes, different dash styles | Changed numbers, percentages, dates and years |
| Extra spaces and blank lines | Sections that moved or were renumbered |
| Bold, italics, fonts and layout | Table cells and rows that changed |
| Upper/lower case (only if you tick the option) | Words that raise the stakes (for example `may` becoming `proves` or `must`) |

Everything runs locally. The web page is served from `127.0.0.1` (your own machine) and Gradio's analytics are switched off, so your documents never leave your computer.

---

## 2. The big picture

Think of an **assembly line**. Each station receives the previous station's output, does one job, and passes the result on.

```mermaid
flowchart TD
    U["1. Upload Document A and B, pick options<br/>(app.py)"] --> P["2. Parse: read pages, tables, headers<br/>(core/parser.py)"]
    P --> N["3. Normalize: clean the text<br/>(core/normalizer.py)"]
    N --> S{"4. Segment: enough headings?<br/>(core/segmenter.py)"}
    S -- "yes" --> H["Sections by heading<br/>CHAPTER I, 1.1, Methodology"]
    S -- "no, and both files are Word" --> G["Paragraphs<br/>Para 1, Para 2, ..."]
    H --> C["5. Compare: align, diff, classify<br/>(core/comparer.py)"]
    G --> C
    C --> R["6. Tag risks and build the HTML report<br/>(core/risk.py, core/renderer.py)"]
    R --> O["7. Show in the page and offer a download<br/>(app.py)"]
```

In words:

1. **Upload.** You give Sypare Document A (the original) and Document B (the revised version), plus four checkboxes.
2. **Parse.** Each file becomes a standard `ParsedDocument`, no matter whether it was a PDF or a Word file.
3. **Normalize.** The text is washed: odd characters fixed, running headers and page numbers removed.
4. **Segment.** The text is cut into labeled pieces called *clauses* (a chapter, a subsection, an article, or a paragraph).
5. **Compare.** Clauses from A are matched to clauses from B, then each pair is classified and compared word by word.
6. **Risk and report.** Changes that touch numbers, dates, percentages or claim/modal words get a red tag, and everything is laid out as an HTML page.
7. **Show.** The report appears inside the app and can be downloaded as one standalone `.html` file.

---

## 3. The objects that get passed around

These small containers (all `@dataclass` classes) are what travels between stations.

| Object | Made by | Holds |
| :--- | :--- | :--- |
| `ParsedDocument` | `parser.py` | `source_name`, `file_type` (`pdf` or `docx`), `pages` (list of text), `tables` (list of grids), `header_footer_text` |
| `NormalizedDocument` | `normalizer.py` | `source_name`, cleaned `text`, `removed_lines` (what was filtered out) |
| `Clause` | `segmenter.py` | `key` (unique ID such as `1.1` or `BACKGROUND OF THE STUDY`), `label`, `heading`, `text`, `auto` (True for automatic `Para N` names) |
| `ClauseChange` | `comparer.py` | `key` (display title), `status`, `old_text`, `new_text`, `inline` (word-level edits), `moved`, `old_key`, `new_key` |
| `TableChange` | `comparer.py` | `table`, `kind`, `row`, `col`, `old`, `new` |
| `RiskTag` | `risk.py` | `kind`, `label`, `level` (`high` or `medium`), `removed` and `added` values |
| `CompareResult` | `pipeline.py` | the finished `html`, plus `clause_count` and `table_count` |

---

## 4. Module by module

### 4.1 `app.py`: the front desk

`app.py` is the file you run. It builds the web page with **Gradio** and hands the real work to `core/pipeline.py`.

| Piece | What it does |
| :--- | :--- |
| `_viewer(report_html)` | Wraps the report in an `<iframe srcdoc="...">`, a sealed window inside the page, so the report's styling cannot clash with Gradio's. `html.escape` makes the report safe to place inside the attribute. |
| `_save_report(report_html)` | Writes the report to a new temporary folder with a timestamped name such as `sypare_report_20261202_113000.html`, and returns the path for the download box. Temp is used because a packaged `.exe` may not be allowed to write beside itself. |
| `compare(...)` | The function the button runs. Checks both files were uploaded, calls `run_comparison`, turns a `ParserError` into a friendly red `gr.Error` pop-up, and returns three things: a status line, the viewer HTML, and the download path. |
| `gr.Blocks(...)` layout | Two upload boxes (`.pdf` and `.docx` only), four checkboxes, a **Compare documents** button, and three output areas. |
| `run.click(...)` | The wiring: when the button is clicked, Gradio reads the inputs in order, calls `compare`, and places the three results into the outputs in order. |
| `if __name__ == "__main__"` | Starts the server on `127.0.0.1` and opens the browser. The guard matters for PyInstaller. |

### 4.2 `core/pipeline.py`: the manager

`run_comparison(...)` calls each station in order. It knows nothing about Gradio, which keeps it easy to test.

1. `parse_document` on both files.
2. `normalize_document` on both, using the checkbox settings (`strip_page_numbers` shares the "headers, footers and page numbers" checkbox).
3. If **tables are shown separately** (default), `_drop_table_lines` removes the `| cell | cell |` rows from the text, so a table edit is reported once, in the table section, instead of twice.
4. Work out `by_paragraph`: it is `True` only when **both** files are Word documents. In a Word file each paragraph is its own line, so paragraphs are real. In a PDF every wrapped line is its own line, so "paragraphs" would really be fragments, and the PDF keeps heading mode only.
5. `segment_text(..., paragraphs_if_flat=by_paragraph)` on both texts, then `compare_clauses` and `compare_tables`.
6. `render_report` builds the HTML, and the result is returned as a `CompareResult`.

### 4.3 `core/parser.py`: the mail room

Letters arrive in different envelopes (PDF, Word). The parser opens each the right way and hands everyone the same standardized form, `ParsedDocument`.

**PDF**

| Function | What it does |
| :--- | :--- |
| `_collect_text` | Walks a page layout and collects text. If it meets a figure frame (`LTFigure`) it looks inside, because some PDFs put all their text in a frame. |
| `_parse_pdf` | Uses `LAParams(all_texts=True)` so text inside figures is organized into lines, collects each page's text, and returns a `ParsedDocument`. |

pdfminer does not detect tables, so a PDF table comes out as plain text lines.

**Word: auto-numbering.** In Word, a list number like `1.2.` is not part of the paragraph's text. The paragraph only carries a tag ("I am item 2 of list 5, level 1") and the numbering recipe lives elsewhere in the file. The parser replays Word's counting so the numbers come back.

| Function | What it does |
| :--- | :--- |
| `_roman`, `_letters`, `_format_number` | Turn a count into Word's style: `4` into `IV`, `2` into `b`, `5` into `05`, and so on. |
| `_read_num_pr` | Reads a paragraph's list tag (`numId`) and level (`ilvl`). |
| `_paragraph_numbering` | Checks the paragraph, then its style and parent styles, because heading styles often carry the list tag. |
| `_Numbering` | Loads the recipes once, then `_next_label` counts like an odometer (when a level counts up, deeper levels reset) and fills `%1.%2` patterns. `prefix` returns the label plus a space, and fails softly to an empty string if anything is unexpected. |

**Word: body and tables**

| Function | What it does |
| :--- | :--- |
| `_iter_block_items` | Walks the document body in true order, yielding paragraphs and tables as they appear. |
| `_table_to_rows` | Turns a table into a grid of trimmed cell strings. |
| `_parse_docx` | For each paragraph adds its number prefix. For each table saves the grid in `tables` **and** writes each row into the text as `\| a \| b \|`. Also collects header and footer text from every section. |
| `parse_document` | The front door: checks the file exists, picks the PDF or Word parser by extension, wraps unexpected errors in `ParserError`, and raises a clear error if no text was found (a scanned PDF has no text layer). |

### 4.4 `core/normalizer.py`: the laundry cycle

The normalizer washes the text so that two versions differ only where the content differs.

| Piece | What it does |
| :--- | :--- |
| `NormalizeOptions` | The on/off switches: `ignore_whitespace`, `strip_headers_footers`, `strip_page_numbers`. Case is **not** here, because lowercasing early would break heading detection. It is applied at comparison time instead. |
| `_CHAR_MAP`, `_INVISIBLE`, `_SPACES` | Curly quotes become straight, all dash styles become `-`, tabs and non-breaking spaces become spaces, invisible characters (soft hyphen, zero-width space, byte-order mark) are deleted, and repeated spaces collapse. |
| `clean_line` | Applies those fixes plus Unicode `NFKC` normalization (a `fi` ligature becomes `fi`) and trims the line. |
| `find_repeating_lines` | For documents with at least 3 pages, masks digits as `#` (so `Page 1` and `Page 2` look alike) and returns lines that appear on at least half of the pages. These are running headers and footers. |
| `_drop_page_number` | Looks only at the first and last non-empty line of a page and blanks it if it is a bare page number (`3`, `Page 3 of 10`, `- 3 -`). Edges only, so real numbers in the body are safe. |
| `normalize_document` | Cleans every line, removes Word header/footer text and repeating lines, removes PDF page numbers, then joins the lines (dropping blank lines when `ignore_whitespace` is on). Removed lines are recorded so nothing disappears silently. |

### 4.5 `core/segmenter.py`: the librarian with dividers

The segmenter reads the cleaned text from top to bottom and slips in a divider every time it sees a heading. Each stack of pages between two dividers is one `Clause`. It is the station that matters most for academic work, because the comparer matches and reports by clause.

**Heading kinds, tried in this order**

| Kind | Example | Becomes the clause label |
| :--- | :--- | :--- |
| `article` | `ARTICLE IV Payment` | `ARTICLE IV` |
| `section` | `Section 2.1 Scope` | `SECTION 2.1` |
| `chapter` | `CHAPTER I`, `Chapter Two` | `CHAPTER I`, `CHAPTER TWO` |
| `appendix` | `Appendix A` | `APPENDIX A` |
| `dotted` | `1.1 Background of the Study`, `2.3.1 Sampling` | `1.1`, `2.3.1` |
| `single` | `1. Introduction` (short, no sentence punctuation at the end) | `1` |
| `lettered` | `III. METHODOLOGY`, `A. Dataset` | the whole line in upper case |
| `known` | `Statement of the Problem`, `References`, `Abstract:` | the line in upper case |
| `caps` | `SCOPE OF WORK` (any short ALL-CAPS line) | the line |
| `title` (weak guess) | `Wireless Local Area Network (WLAN)` | the line in upper case |

**Never a heading:** blank lines, table rows (`| ... |`), captions (lines starting with Table, Figure, Fig., Source or Note), and anything that looks like a sentence (the weaker kinds reject lines ending in `. , ; : ? !`). That is why `1. What is the profile of the respondents?` stays body text, and `3.5 million pesos` is not mistaken for clause `3.5`.

**How the pieces work**

| Piece | What it does |
| :--- | :--- |
| Patterns (`_ARTICLE`, `_CHAPTER`, `_DOTTED`, ...) | One regex per heading style. Roman numerals are case-sensitive on purpose, so an ordinary word like "Mix" is not read as one. |
| `_KNOWN_HEADINGS` | A set of common thesis and paper headings (Abstract, Methodology, Definition of Terms, References, ...). Add your school's own headings here. |
| `_is_caps_heading` | 3 to 60 characters, at least 3 letters, all upper case, no ending sentence punctuation. |
| `_is_title_heading` | The weakest rule: 2 to 12 words, every word capitalized except small words like `of`, `the`, `and`, and no digits, `\|`, `:` or `_`. Occasionally wrong (an author name looks like a heading), which is why it does not count as "structure" below. |
| `_heading` | Runs the checks in order and returns `(label, kind)`, or `None` for body text. |
| `segment_text` | Fills the trays. Lines before the first heading go into `PREAMBLE`. A one-line `CHAPTER` or `APPENDIX` tray absorbs the heading right after it (so `CHAPTER I` plus `INTRODUCTION` is one clause), and two ALL-CAPS lines in a row merge. Duplicate labels get `#2`, `#3` so every key is unique. |
| Paragraph fallback | If there are fewer than 2 **strong** headings (anything except `title`) and `paragraphs_if_flat` is on, `_paragraph_clauses` names each non-empty line `Para 1`, `Para 2`, ... and marks it `auto=True`. Used for plain essays with no headings. |

### 4.6 `core/comparer.py`: spot-the-difference with two tools

The first tool (**DeepDiff**) is a security guard with a checklist: which rooms were added, removed, changed or moved. The second tool (**difflib**) is a magnifying glass: for each changed room, exactly which words differ.

**Matching clauses by face, not by seat number.** If a new subsection is inserted, every later number shifts. Matching by label would report a pile of false changes, so `_align` pairs clauses in three passes:

| Pass | Rule | Typical result |
| :--- | :--- | :--- |
| 1 | Identical wording (the heading is stripped by `_body` first) | Same text under a new number is *renumbered*. Duplicates prefer the one with the same key. |
| 2 | Similar wording, at least 50% of words in common (`_MATCH_THRESHOLD`) | Edited and renumbered at the same time is *modified*. Best scores are paired first, using the cheap `real_quick_ratio` and `quick_ratio` checks to skip hopeless pairs. |
| 3 | Same key, different wording | A rewritten clause is *modified*. |

Anything still unpaired is genuinely *added* or *removed*. A clause that is both heavily reworded (under 50% similar) and renumbered will therefore show as one removal plus one addition.

**Statuses**

| Status | Meaning |
| :--- | :--- |
| `added` / `removed` | The clause exists in only one version. |
| `modified` | The wording changed. Shown with word-level highlights from `inline_diff`. |
| `moved` | Same wording, different position. `_find_moved` finds the longest run of clauses that stayed in order and flags the rest, so a swap reports the smaller group. |
| `renumbered` | Same wording, different number. Never used for automatic `Para N` names, so inserting one paragraph does not flag every later paragraph. |

Other pieces: `inline_diff` splits on whitespace (so `$5,000` and `91.2%` stay whole), `_fold` lowercases only when "ignore case" is on, `_title` builds titles such as `1.2 -> 1.3`, and `compare_tables` uses the path length from DeepDiff (1 = whole table, 2 = row, 3 = cell) to report `table_added`, `table_removed`, `row_added`, `row_removed` and `cell_changed`.

### 4.7 `core/risk.py`: the reviewer with red sticky notes

The comparer says **what** changed. The risk tagger sticks a note on anything that raises the stakes.

| Rule (in this order) | Level | Catches |
| :--- | :--- | :--- |
| `money` | high | `$5,000`, `PHP 300,000`, `USD 5 million` |
| `percent` | high | `91.2%`, `2 %` |
| `date` | high | `January 5, 2026`, `5 January 2026`, `2026-01-05` |
| `period` | high | `30 days`, `2 business days`, `6 months` |
| `claim` | high | `must`, `should`, `may`, `cannot`, `significant`, `statistically`, `proves`, `demonstrates`, `confirms`, `rejects`, `concludes`, ... |
| `number` | medium | any other plain number (years, sample sizes, p-values) |

How it works:
1. `_extract` runs the rules **in order** and blanks out each match once it is counted, so `30 days` is claimed by `period` and its `30` is not counted again as a plain number.
2. `_canon` standardizes values before comparing (lowercase, `1,000` equals `1000`), so formatting-only differences are not flagged. The original wording is kept in a `shown` table, so the report prints `$5,000`, not `$5000`.
3. `analyze_text` subtracts the old tally from the new one. Only values that actually appeared or disappeared become a `RiskTag`.
4. `assess_clause` skips `moved` and `renumbered` clauses and strips each clause's own number first, so a new label never counts as a changed number.

> **Note:** the rules above highlight numeric, date, percentage, period, and claim/modal shifts in academic text, though p-values and citation formatting are still treated as plain numbers/text.

### 4.8 `core/renderer.py`: the print shop

`render_report` lays everything out as one self-contained HTML page with the style sheet and script embedded, so it opens anywhere and can be emailed.

| Piece | What it does |
| :--- | :--- |
| `_CSS` | Styling: side-by-side columns, red struck-through `<del>`, green `<ins>`, and colored badges for Added, Removed, Modified, Moved and Renumbered. Color is never the only signal, since deleted text is also struck through. |
| `_SCRIPT` | Catches clicks on the "Changes at a glance" links and scrolls to the card. Needed because the report lives in an iframe with no address of its own, so a plain `#link` would load the whole Sypare page inside itself. |
| `escape` (everywhere) | Turns `<`, `>` and `&` in your text into safe characters so they cannot break the layout. |
| `_side_html` | Builds the left (A) and right (B) columns: all `<ins>` for an added clause, all `<del>` for a removed one, plain text for moved or renumbered, word-by-word highlights for modified. |
| `_clause_card`, `_table_row` | One card per clause change, one row per table change (locations are 1-based: `Table 1, row 2, col 3`). |
| `render_report` | Runs the risk tagger on every change, builds the summary table with links, the cards, and the table section, counts the high-risk flags, and assembles the page. |

### 4.9 `core/__init__.py`

`__init__.py` is an empty file that tells Python `core` is an importable package. Modules resolve file paths directly with `pathlib` when they need one.

---

## 5. A change, followed through the whole line

Suppose Document A says `... delay students every semester (Santos, 2022).` and Document B says `(Santos, 2024).`, in a thesis chapter under `Background of the Study`.

1. **Parse:** both Word files become `ParsedDocument` objects. The paragraph text is the same except for the year.
2. **Normalize:** nothing to clean here, so both texts pass through unchanged. (A header saying "Thesis Draft 1" versus "Thesis Draft 2" would be removed here.)
3. **Segment:** `Background of the Study` matches the `known` heading list, so a clause with key `BACKGROUND OF THE STUDY` starts. The paragraph below it becomes the clause body.
4. **Compare:** Pass 1 sees the bodies are not identical. Pass 2 finds them far more than 50% alike and pairs them. DeepDiff reports the pair as changed, and `inline_diff` produces one replacement: `(Santos, 2022).` becomes `(Santos, 2024).` (the word-level pieces include the surrounding punctuation).
5. **Risk:** `2022` is a plain number, so the tag is `Number: 2022 -> 2024` at **medium** level.
6. **Render:** a card titled `BACKGROUND OF THE STUDY` with an amber **Modified** badge, the old year struck through in red on the left, the new year in green on the right, and the medium tag in the footer. The summary table at the top links straight to it.

---

## 6. The four checkboxes

| Checkbox | Default | Effect |
| :--- | :--- | :--- |
| Ignore upper/lower case | off | Compares as if everything were lowercase. Off by default because capitalization can matter. |
| Ignore extra whitespace and blank lines | on | Blank lines are dropped before comparing. |
| Ignore headers, footers and page numbers | on | Removes Word header/footer text, lines repeated across PDF pages, and PDF page numbers. |
| Show table edits only in the Table section | on | Keeps table rows out of the clause text so each table edit appears once. |

---

## 7. Running and testing

**Run the app**

```bash
venv\Scripts\activate      # Windows (macOS/Linux: source venv/bin/activate)
python app.py              # opens http://127.0.0.1:7860
```

There is no automated test suite. Run the app and compare the sample pairs in `sample_docs/` through the web UI.

**Sample files** (in `sample_docs/`):

| Pair | Good for testing |
| :--- | :--- |
| `thesis_chapter_A/B.docx` | Chapters, subsections, a results table, citations, references, a moved section, a renamed heading |
| `research_paper_A/B.pdf` | `I. INTRODUCTION` style headings, running header, "Page X of Y" footer, a new section that renumbers the next one |
| `reflection_paper_A/B.docx` | A plain essay with no headings (paragraph fallback) |
| `Doc_A/B.docx` | Legal-style clause numbering, money and date changes |
| `datawithtable.docx` / `datawithtable_edited.docx` | Table-cell comparison |
| `numbered.docx` / `numbered_v3.docx` | Word auto-numbering reconstruction |
| `risk_check_A/B.docx` | Money, date, period, ordinal and claim risk tags |
| `thesis_defense_A/B.pptx` | PowerPoint text and table parsing |

**Optional packaging:** `Sypare.spec` is kept for optional PyInstaller builds. Generated `build/` and `dist/` folders are excluded from Git.

---

## 8. Known limits

1. **Scanned PDFs** have no text layer. Sypare falls back to OCR with RapidOCR and pypdfium2; if OCR is unavailable, the page is reported as empty.
2. **PDF tables** are read as plain text lines (pdfminer does not detect tables). **PDF paragraphs** cannot be recovered, because every wrapped line is a separate line.
3. **Risk flag limits** (see 4.7). Month-year dates (`September 2025`) are not recognized because a day is required; bare years are treated as plain numbers.
4. **A chapter with no subheadings** is a single clause. The word-level highlights still show exactly what changed inside it.
5. **Title-case headings are a guess.** A line such as `Issued by the Office of Student Affairs` can become its own tiny clause. It is harmless unless that line itself changes.
6. **A numbered sentence** such as `1. The Client shall pay within 30 days.` is not treated as a heading, because it ends with a period. Dotted clauses (`1.1 The Client ...`) are.
7. **A run-in heading** such as `Abstract - This paper presents ...` on one line is not recognized. A line that is just `Abstract` is.
8. **Inserting a row in the middle of a table** makes every row below it look changed, because tables are compared by position.
9. **Repeated headings** are numbered by order (`NETWORK MEDIA #2`), so adding another earlier shifts the numbers. The content-based matching in the comparer limits the damage.

## 9. What comes next

1. Remaining **academic risk patterns**: p-values, stand-alone years, and citations such as `(Santos, 2024)` and `[12]`. Claim and hedging wording (`prove`, `suggest`, `may`) is already flagged.

Ideas for later: use Word's own Heading styles to find headings, and compare paragraph by paragraph inside long sections.

---

## 10. Glossary

| Term | Meaning |
| :--- | :--- |
| Clause | One labeled piece of a document: a chapter, subsection, article, or paragraph. |
| Normalize | Clean text so formatting noise does not look like a change. |
| Segment | Cut text into clauses at the headings. |
| Redline | A comparison view with deletions struck through in red and insertions in green. |
| DeepDiff | A library that compares structures (here, dictionaries of clauses and grids of table cells) and reports added, removed and changed items. |
| difflib | Python's built-in tool for comparing two sequences; Sypare uses it on words. |
| Gradio | The library that turns Python functions into a web page. |
| PyInstaller | The tool that bundles the app and Python into a standalone Windows program. |
