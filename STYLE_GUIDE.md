# BookAtlas Writing & Pipeline Style Guide

All future books added to BookAtlas must follow these rules so summaries stay warm, clear, and visually easy to read on the website.

## 1. Tone & Language
- Write in **simple, everyday English** — never dense PhD-thesis prose.
- Keep the **authentic tone and spirit of the original book** (calm, practical, reflective, direct, etc.).
- Explain unfamiliar or Pali/Sanskrit terms gently the first time they appear.

## 2. Visual Formatting (Rendered by `RichProse.tsx`)
- **Zero literal `**`** anywhere in content.
- Use **`==key sentence or insight==`** for soft emphasis highlights in every chapter (rendered in amber/yellow across all 3 themes).
- Put lists, steps, and enumerations with **more than 2 items** on **new lines as bullet points** (`- ` and nested `  - `), never inline like `(1) ..., (2) ..., (3) ...` or `item 1, item 2, item 3, and item 4`.
- Use clean subheadings (`###` / `####`) and occasional blockquotes (`> ==...==`) to break up long sections.

## 3. Titles, Authors & Chapter Structure
- **No number prefixes** in book titles or authors (strip `14. `, `15_`, `16 - `, etc.).
- **Verify the actual title and author from inside the book** (title page / copyright / opening), never rely blindly on the filename.
- **Skip pure front-matter chapters**: publication details, street addresses, ISBN/DDC, edition history, tables of contents, copyright pages, and PDF-filename notes.
- Align chapter breaks as closely as possible to the **original book's chapters**.
- Keep substantive depth at **>= 30%** of the original book (and per-chapter floor in `validate_book.py`).

## 4. Automated Pipeline Gates
1. `python3 pipeline/validate_book.py --book BK-XXX`
   - **Errors** (block verification): `<30%` depth floor, invalid diagrams/charts/tables, literal `**`, inline `(1) ... (2) ...` lists.
   - **Warnings** (review before shipping): missing `==...==` highlights, suspected front-matter/publication clutter in `ch-01`.
2. `python3 pipeline/export_web_data.py`
   - Automatically keeps `book.blinks` (what `BookReader.tsx` renders) synced with `book.chapters`.
3. **Commit and push to `main` after every book completion.**
