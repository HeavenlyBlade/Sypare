# Sypare
**Visual Document Engine and Academic Change Tracker**

A Python-based web application that intelligently compares two documents (PDF, DOCX, PPTX, XLSX, and more) and generates a detailed, side-by-side visual report highlighting all changes, with automatic risk assessment for critical terms.

## 🎯 Project Overview

Sypare is designed for students, researchers, editors, and anyone who needs to track changes between document versions. It goes beyond simple text comparison by:

- **Intelligent Clause Alignment**: Uses a 3-pass algorithm to match clauses even when they're renumbered or reordered
- **Risk Assessment**: Automatically flags high-risk changes (money, dates, time periods, percentages, claim wording) and medium-risk changes (numbers and ordinals)
- **Professional Reports**: Generates standalone HTML reports with side-by-side comparison, inline word-level diffs, and clickable navigation
- **Format Support**: Handles PDF, DOCX, PPTX, XLSX, CSV, TXT, Markdown, HTML, JSON, XML and images, including complex numbering and tables

## 🚀 Features

### Core Capabilities
- **Document Parsing**
  - PDF extraction using `pdfminer.six`, with OCR fallback for image-only pages
  - DOCX parsing with full auto-numbering support (handles Word's complex `w:numPr` XML)
  - PPTX, XLSX, CSV, TXT, Markdown, HTML, JSON, XML and image parsing
  - Table detection and comparison
  - Header/footer recognition and filtering

- **Text Normalization**
  - Smart character cleanup (curly quotes → straight quotes, em-dashes, etc.)
  - Header/footer removal across pages
  - Page number stripping
  - Whitespace normalization

- **Intelligent Segmentation**
  - Recognizes multiple heading patterns: `CHAPTER I`, `ARTICLE I`, `Section 2.1`, `1.2.3`, title-case headings and `ALL CAPS HEADINGS`
  - Falls back to paragraphs for documents with no detectable headings
  - Deduplicates headings with auto-suffixes (`1.1`, `1.1 #2`, `1.1 #3`)

- **3-Pass Clause Comparison**
  1. **Exact match**: Identical wording
  2. **Similarity**: ≥50% similar using `SequenceMatcher`
  3. **Same heading**: Different content, same clause number

- **Change Detection**
  - `added`, `removed`, `modified`, `moved`, `renumbered`
  - Word-level inline diffs (red strikethrough for deletions, green highlight for additions)
  - Table cell-level comparison using `DeepDiff`

- **Risk Flagging**
  - **HIGH**: Money amounts, percentages, dates, time periods, claim and modal wording (`must`, `should`, `proves`, `suggests`)
  - **MEDIUM**: Plain numbers and ordinals, including values written as words (`fourth`, `twenty-one`)

### User Interface
- Clean, modern Gradio web UI
- Real-time comparison with progress feedback
- Downloadable standalone HTML reports
- Mobile-responsive design

### Configuration Options
- Ignore case sensitivity
- Ignore extra whitespace/blank lines
- Strip headers, footers, and page numbers
- Separate table changes from clause changes

## 📋 Requirements

```
Python 3.11+ (developed on 3.14)
gradio==6.32.0
python-docx==1.2.0
pdfminer.six==20260107
pypdfium2==5.15.2
rapidocr-onnxruntime==1.2.3
python-pptx==1.0.2
openpyxl==3.1.5
lxml==6.1.3
deepdiff==9.1.0
```

All dependencies are listed in `requirements.txt`.

## 🛠️ Installation & Usage

### Option 1: Run from Source

1. **Clone the repository**
   ```bash
   git clone https://github.com/HeavenlyBlade/Sypare.git
   cd Sypare
   ```

2. **Create virtual environment**
   ```bash
   python -m venv venv
   venv\Scripts\activate  # Windows
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Run the application**
   ```bash
   python app.py
   ```

5. **Open your browser**
   - Automatically opens at `http://127.0.0.1:7860`
   - Upload Document A (original) and Document B (revised)
   - Configure comparison options
   - Click **Compare documents**

## 📁 Project Structure

```
Sypare/
├── app.py                      # Gradio web interface (main entry point)
├── core/
│   ├── __init__.py
│   ├── pipeline.py             # Main orchestration
│   ├── parser.py               # Document parsing with auto-numbering engine
│   ├── normalizer.py           # Text cleaning and noise removal
│   ├── segmenter.py            # Clause detection and splitting
│   ├── comparer.py             # 3-pass alignment & diffing
│   ├── risk.py                 # Risk assessment
│   └── renderer.py             # HTML report generation
├── sample_docs/                # Sample document pairs for testing
├── WORKFLOW.md                 # Complete guide to how the code works
├── requirements.txt            # Python dependencies
├── Sypare.spec                 # Optional PyInstaller build configuration
├── .gitignore                  # Generated files excluded from Git
└── README.md                   # This file
```

## 🧪 Testing

Run the app and compare any of the sample pairs in `sample_docs/`:

```bash
venv\Scripts\activate
python app.py
```

Suggested pairs:

| Pair | What it exercises |
| :--- | :--- |
| `thesis_chapter_A/B.docx` | Chapter and subsection headings, tables, citations, moved sections |
| `research_paper_A/B.pdf` | PDF headings, running headers and page-number footers |
| `reflection_paper_A/B.docx` | Paragraph fallback for documents without headings |
| `Doc_A/B.docx` | Legal-style clause numbering and money/date changes |
| `datawithtable.docx` / `datawithtable_edited.docx` | Table-cell comparison |
| `numbered.docx` / `numbered_v3.docx` | Word auto-numbering reconstruction |
| `risk_check_A/B.docx` | Money, date, period, ordinal and claim risk tags |
| `thesis_defense_A/B.pptx` | PowerPoint text and table comparison |

There is no automated test suite in this repository; verify changes manually through the web UI.

## 📖 Documentation

For a complete beginner-friendly guide with:
- End-to-end workflow diagrams
- Line-by-line code explanations
- Python concept cheat sheet

See [`WORKFLOW.md`](WORKFLOW.md) for the full guide.

## 🏗️ Optional Packaging

The project is normally run directly with `python app.py`. `Sypare.spec` is kept for optional PyInstaller builds:

```bash
pip install pyinstaller
pyinstaller Sypare.spec
```

Packaging is not required. The generated `build/` and `dist/` folders are excluded from Git.

## 🔍 How It Works

### High-Level Pipeline

```
User Uploads → Parse Documents → Normalize Text → Segment Clauses →
Compare (3-pass) → Assess Risks → Render HTML Report → Display & Download
```

### Key Algorithms

1. **DOCX Auto-Numbering Reconstruction** (`core/parser.py`)
   - Reads Word's XML numbering rules (`w:numPr`, `w:abstractNum`)
   - Reconstructs list numbers (`1.`, `a.`, `I.`) not stored in paragraph text
   - Handles nested numbering and style inheritance

2. **3-Pass Clause Alignment** (`core/comparer.py`)
   - Pass 1: Exact body text match
   - Pass 2: Similarity ≥50% using `SequenceMatcher`
   - Pass 3: Same heading number, different content

3. **Risk Detection** (`core/risk.py`)
   - Regex-based pattern matching for money, dates, percentages, obligations
   - Prioritized pattern application (prevents double-counting)
   - Canonical normalization (`$1,000` == `$1000`)

## ⚠️ Known Limitations

- **Scanned PDFs**: Cannot extract text from image-based PDFs (requires OCR)
- **Complex Tables**: Nested tables in DOCX may not parse correctly
- **Large Files**: Files >100 pages may take 30+ seconds to process
- **Non-English**: Risk detection patterns optimized for English contracts

## 🎓 Final Assessment Checklist

✅ **Core Functionality**
- [x] PDF and DOCX parsing working
- [x] Clause comparison with intelligent alignment
- [x] Table comparison
- [x] Risk assessment
- [x] HTML report generation
- [x] Web UI functional

✅ **Code Quality**
- [x] Clean, well-documented code
- [x] Type hints throughout
- [x] Proper error handling
- [x] Modular architecture

✅ **Documentation**
- [x] Comprehensive WORKFLOW.md
- [x] Professional README.md
- [x] Inline code comments
- [x] Sample documents for manual testing

✅ **Deliverables**
- [x] Working source code
- [x] Sample documents for testing
- [x] Requirements file
- [x] Git repository with clean history

## 👨‍💻 Author

**HeavenlyBlade**
- GitHub: [github.com/HeavenlyBlade/Sypare](https://github.com/HeavenlyBlade/Sypare)

## 📄 License

This project was created as a final assessment project for a Python programming course.

## 🙏 Acknowledgments

Built with:
- **Gradio** - Web UI framework
- **pdfminer.six** - PDF text extraction
- **pypdfium2 / RapidOCR** - Image-only PDF fallback and OCR
- **python-docx** - DOCX parsing
- **python-pptx / openpyxl** - PPTX and XLSX parsing
- **DeepDiff** - Deep object comparison

---

**Last Updated**: December 11, 2026

**Version**: 1.0 (Final Assessment)
