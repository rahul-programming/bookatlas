# BookAtlas

Local-first visual book summary platform modeled directly on **GetEnlightened**'s reader UI, upgraded for:
- **Downloaded books on your device only** (`.epub`, `.pdf`, `.txt`, `.md`) — no `memory_only` web guesses.
- **≥30% chapter-length summaries** verified per chapter against actual extracted character counts.
- **Diagrams, charts, and sortable tables** explaining concepts inside every chapter and book overview.
- **Quota-aware pause & resume** via atomic chunk-level checkpoints and `pipeline/quota_control.py`.
- **Intelligent categorization** organizing books into a logical `Domain → Subtopic → Book` taxonomy with cross-topic concept tags.

## Preserved GetEnlightened UI Features
- Compact sticky top bar with dynamic **Domain → Subtopic** dropdown sub-menus, `All Books`, `Currently Reading (N)`, `Taxonomy Atlas`, and `Pipeline`.
- Visible reader settings strip: **Paper / Light / Dark** themes, **Serif / Sans** font toggle, **A- / A+** font size controls, and **Sync** button.
- Library view with inline search, Tier filter, Status filter (`Ready to Read`, `In Progress`, `Paused (Quota)`, `Queued`), `Currently Reading` toggle, Grid/List toggle, and chapter marker badges.
- Full `BookReader`: reading progress bar, `TOC` / `Study` rail toggle, `Chapters` / `Overview` / `Audit` / `Mind Map` / `Cards` / `Notes` tabs, inline selection popover for **Highlights** (multi-color), **Notes**, and **Dictionary lookup**, swipe/button navigation, IndexedDB offline cache, and Service Worker.

## New Visual Components
- `DiagramRenderer`: `flow`, `cycle`, `timeline`, `matrix`, and `comparison` diagrams.
- `ChartRenderer`: theme-aware pure SVG `bar`, `horizontal_bar`, `line`, `donut`, and `stacked_bar` charts.
- `TableRenderer`: sortable structured concept tables.
- `TaxonomyAtlasView`: auto-generated `Domain → Subtopic → Book` atlas with distribution chart and cross-topic tag cloud.
- `PipelineView`: live quota mode, verified/paused/pending counts, chapter completion bar, and active queue.

## Pipeline Usage
```bash
# 1. Ingest downloaded books from your local folder
python3 pipeline/ingest_local_books.py --folder /path/to/your/books

# 2. Check quota and chapter progress
python3 pipeline/quota_control.py status

# 3. Validate >=30% per-chapter depth & visual blocks
python3 pipeline/validate_book.py --all

# 4. Pause cleanly when Antigravity quota runs low
python3 pipeline/quota_control.py pause --quota --reason "Quota exhausted"

# 5. Resume from exact next missing chapter
python3 pipeline/quota_control.py resume
python3 pipeline/workflow_batch.py

# 6. Export web data & run UI
python3 pipeline/export_web_data.py
cd web && npm install && npm run dev
```

Override any book's auto-assigned category by creating `pipeline/taxonomy_overrides.json`:
```json
{
  "BK-001": {
    "domain": "psychology-behavior",
    "domainName": "Psychology & Behavior",
    "subtopic": "Decision Making & Biases",
    "tags": ["heuristics", "cognitive-bias"]
  }
}
```
