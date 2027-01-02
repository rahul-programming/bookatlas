#!/usr/bin/env python3
"""Validate chunked local-book summaries against >=30% per-chapter depth, diagrams, charts, and tables.

Strict rules:
  - ONLY local_file books are accepted (no memory_only / web guesses).
  - Every chapter must reach >= ceil(orig_chars * 0.30) substantive chars.
  - Validates diagram objects (flow/cycle/timeline/matrix/comparison), charts, and tables.
  - Reconciles atomic checkpoints in content/books-data/<ID>/ and updates pipeline/state.json.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = ROOT / "pipeline" / "manifest.json"
STATE_PATH = ROOT / "pipeline" / "state.json"
SOURCES_DIR = ROOT / "content" / "sources"
BOOKS_DATA_DIR = ROOT / "content" / "books-data"
ASSEMBLED_DIR = ROOT / "content" / "books-assembled"

VALID_DIAGRAM_TYPES = {"cycle", "flow", "matrix", "comparison", "timeline"}
VALID_CHART_TYPES = {"bar", "horizontal_bar", "line", "donut", "stacked_bar"}
INLINE_NUM_LIST_RE = re.compile(r"\(1\)\s+.{1,140}\(2\)\s+")
FRONT_MATTER_WARN_MARKERS = (
    "table of contents",
    "isbn 10:",
    "isbn 13:",
    "p.o. box",
    "typeset in ",
    "although this pdf file is named",
)


def validate_style(ch: dict, label: str) -> tuple[list[str], list[str]]:
    """Enforce readability & formatting rules for future books."""
    errs: list[str] = []
    warns: list[str] = []
    content = ch.get("content", "") or ""
    order = int(ch.get("order", 0))
    headline = (ch.get("headline", "") or "").lower()

    if "**" in content:
        errs.append(f"{label}: contains forbidden literal '**' markdown (use ==highlight== or plain text)")

    for line in content.splitlines():
        stripped = line.lstrip()
        if not stripped.startswith(("-", "*", "•")) and INLINE_NUM_LIST_RE.search(line):
            errs.append(f"{label}: inline '(1) ... (2) ...' list found — convert to multi-line bullets")
            break

    if content.count("==") < 2:
        warns.append(f"{label}: no ==...== emphasis highlight found")

    if order == 1:
        low_head = content[:600].lower()
        if "front matter" in headline or any(m in low_head for m in FRONT_MATTER_WARN_MARKERS):
            warns.append(f"{label}: opening chapter may contain front-matter / publication / TOC clutter")

    return errs, warns


def count_substantive_chars(obj) -> int:
    if isinstance(obj, str):
        return len(obj.strip())
    if isinstance(obj, list):
        return sum(count_substantive_chars(x) for x in obj)
    if isinstance(obj, dict):
        skip = {
            "id", "type", "color", "slug", "bookId", "stream", "streamName",
            "domain", "domainName", "diagramType", "order", "tier", "bookClass",
            "sourceMode", "sourceFile", "sourceSha256", "orig_file",
        }
        return sum(count_substantive_chars(v) for k, v in obj.items() if k not in skip)
    return 0


def validate_diagram(diagram: dict, label: str) -> list[str]:
    errs: list[str] = []
    if not isinstance(diagram, dict):
        return [f"{label}: missing diagram object"]
    dtype = diagram.get("type")
    if dtype not in VALID_DIAGRAM_TYPES:
        return [f"{label}: invalid diagram.type={dtype!r}"]
    if not diagram.get("title"):
        errs.append(f"{label}: diagram missing title")
    if dtype in ("cycle", "flow", "timeline"):
        nodes = diagram.get("nodes", [])
        if len(nodes) < 3:
            errs.append(f"{label}: {dtype} diagram requires >= 3 nodes")
        for idx, n in enumerate(nodes, start=1):
            if not isinstance(n, dict) or not (n.get("label") or n.get("title")):
                errs.append(f"{label}: {dtype} diagram node {idx} must be an object with 'label' or 'title'")
                break
    if dtype == "matrix":
        quads = diagram.get("quadrants", [])
        if len(quads) != 4:
            errs.append(f"{label}: matrix diagram requires 4 quadrants")
        for idx, q in enumerate(quads, start=1):
            if not isinstance(q, dict) or not (q.get("title") or q.get("label")):
                errs.append(f"{label}: matrix diagram quadrant {idx} must be an object with 'title' or 'label'")
                break
    if dtype == "comparison":
        comp = diagram.get("comparison", {})
        if not comp.get("sideA") or not comp.get("sideB"):
            errs.append(f"{label}: comparison diagram requires sideA and sideB")
    return errs


def validate_chart(chart: dict, label: str) -> list[str]:
    errs: list[str] = []
    if not isinstance(chart, dict):
        return [f"{label}: invalid chart entry"]
    ctype = chart.get("type")
    if ctype not in VALID_CHART_TYPES:
        errs.append(f"{label}: invalid chart.type={ctype!r}")
    if not chart.get("title"):
        errs.append(f"{label}: chart missing title")
    data = chart.get("data", [])
    if not isinstance(data, list) or len(data) < 2:
        errs.append(f"{label}: chart requires >= 2 data items")
    else:
        for item in data:
            if "label" not in item or not isinstance(item.get("value"), (int, float)):
                errs.append(f"{label}: chart datum must have string 'label' and numeric 'value'")
                break
    return errs


def validate_table(table: dict, label: str) -> list[str]:
    errs: list[str] = []
    if not isinstance(table, dict):
        return [f"{label}: invalid table entry"]
    headers = table.get("headers", [])
    rows = table.get("rows", [])
    if not table.get("title"):
        errs.append(f"{label}: table missing title")
    if not isinstance(headers, list) or len(headers) < 2:
        errs.append(f"{label}: table requires >= 2 headers")
    if not isinstance(rows, list) or len(rows) < 1:
        errs.append(f"{label}: table requires >= 1 row")
    elif headers:
        for r_idx, row in enumerate(rows, start=1):
            if not isinstance(row, list) or len(row) != len(headers):
                errs.append(f"{label}: table row {r_idx} length does not match headers ({len(headers)})")
                break
    return errs


def validate_one(book_meta: dict, existing_state: dict) -> tuple[bool, list[str], dict]:
    bid = book_meta["id"]
    errors: list[str] = []
    warnings: list[str] = []

    sm_path = SOURCES_DIR / bid / "source_manifest.json"
    if not sm_path.exists():
        return False, [f"{bid}: missing local source_manifest.json (local books only)"], {
            "status": "pending",
            "chapters_done": 0,
            "content_chars": 0,
            "actual_chars": 0,
            "pct_of_original": 0.0,
            "errors": ["missing local source_manifest.json"],
        }

    sm = json.loads(sm_path.read_text(encoding="utf-8"))
    if sm.get("sourceMode") != "local_file":
        errors.append(f"{bid}: sourceMode must be 'local_file', got {sm.get('sourceMode')!r}")

    bdir = BOOKS_DATA_DIR / bid
    meta_file = bdir / "meta.json"
    extras_file = bdir / "extras.json"
    ch_files = sorted(bdir.glob("ch-*.json")) if bdir.exists() else []

    src_chapters = {int(c["order"]): c for c in sm.get("chapters", [])}
    target_ch = len(src_chapters) or int(book_meta.get("target_chapters", 0))
    est_orig = int(sm.get("totalOrigChars", book_meta.get("estimated_orig_chars", 0)))
    min_total = math.ceil(est_orig * 0.30)

    loaded_chapters: list[dict] = []
    ch_content_total = 0
    for cf in ch_files:
        try:
            ch = json.loads(cf.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{bid}/{cf.name}: invalid JSON ({exc})")
            continue
        order = int(ch.get("order", 0))
        label = f"{bid}/ch-{order:02d}"
        s_ch = src_chapters.get(order)
        if s_ch:
            orig_c = int(s_ch["orig_chars"])
            min_c = int(s_ch["min_30pct_chars"])
        else:
            orig_c = int(ch.get("origChars", 0))
            min_c = math.ceil(orig_c * 0.30)

        ch_chars = count_substantive_chars(ch.get("content", ""))
        ch["origChars"] = orig_c
        ch["minTargetChars"] = min_c
        ch["generatedContentChars"] = ch_chars
        ch["pctOfOriginal"] = round((ch_chars / orig_c) * 100, 1) if orig_c else 0.0
        ch_content_total += ch_chars

        if min_c and ch_chars < min_c:
            errors.append(f"{label}: {ch_chars:,} chars < 30% floor ({min_c:,} of {orig_c:,})")
        if ch.get("diagram"):
            errors.extend(validate_diagram(ch["diagram"], label))
        for i, chart in enumerate(ch.get("charts", []), start=1):
            errors.extend(validate_chart(chart, f"{label}/chart-{i}"))
        for i, table in enumerate(ch.get("tables", []), start=1):
            errors.extend(validate_table(table, f"{label}/table-{i}"))
        for i, ex in enumerate(ch.get("exercises", []), start=1):
            if not isinstance(ex, dict) or not isinstance(ex.get("fullText"), str) or not ex.get("fullText", "").strip():
                errors.append(f"{label}/exercise-{i}: missing non-empty string 'fullText'")
        cp = ch.get("crossStreamParallels")
        if cp is not None:
            if not isinstance(cp, list):
                errors.append(f"{label}/crossStreamParallels: must be a list of {{stream, concept, relation}} objects, got {type(cp).__name__}")
            else:
                for i, pr in enumerate(cp, start=1):
                    if not isinstance(pr, dict) or not all(isinstance(pr.get(k), str) and pr.get(k, "").strip() for k in ("stream", "concept", "relation")):
                        errors.append(f"{label}/crossStreamParallels[{i}]: must be an object with non-empty 'stream', 'concept', and 'relation'")
        style_errs, style_warns = validate_style(ch, label)
        errors.extend(style_errs)
        warnings.extend(style_warns)

        loaded_chapters.append(ch)

    loaded_chapters.sort(key=lambda c: int(c.get("order", 0)))
    meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {}
    extras = json.loads(extras_file.read_text(encoding="utf-8")) if extras_file.exists() else {}

    if not meta_file.exists():
        errors.append(f"{bid}: missing meta.json")
    else:
        meta_title = (meta.get("title", "") or "").strip()
        meta_author = (meta.get("author", "") or "").strip()
        if re.match(r"^\s*\d{1,4}\s*[\.\)\-_:]+", meta_title):
            errors.append(f"{bid}: meta.title {meta_title!r} has a leading number prefix — verify actual book title")
        if re.match(r"^\s*\d{1,4}\s*[\.\)\-_:]+", meta_author):
            errors.append(f"{bid}: meta.author {meta_author!r} has a leading number prefix — verify actual author")
    if len(loaded_chapters) < target_ch:
        errors.append(f"{bid}: {len(loaded_chapters)}/{target_ch} chapters generated")
    if min_total and ch_content_total < min_total:
        errors.append(f"{bid}: total prose {ch_content_total:,} < 30% floor {min_total:,}")
    if not extras_file.exists():
        errors.append(f"{bid}: missing extras.json")
    else:
        for i, c in enumerate(extras.get("ideaCards", []), start=1):
            if not isinstance(c, dict) or not c.get("type") or not c.get("content"):
                errors.append(f"{bid}/ideaCards[{i}]: missing 'type' or 'content'")
        for i, a in enumerate(extras.get("textualAnalogies", []), start=1):
            if not isinstance(a, dict) or not a.get("explanation"):
                errors.append(f"{bid}/textualAnalogies[{i}]: missing 'explanation'")

    actual_total = count_substantive_chars(meta) + count_substantive_chars(loaded_chapters) + count_substantive_chars(extras)
    pct = round((ch_content_total / est_orig) * 100, 1) if est_orig else 0.0

    is_verified = len(errors) == 0 and len(loaded_chapters) == target_ch and target_ch > 0
    prev_status = existing_state.get("status", "pending")
    if is_verified:
        status = "verified"
    elif prev_status in ("paused_quota", "paused") and len(loaded_chapters) < target_ch:
        status = prev_status
    elif len(loaded_chapters) > 0 or meta_file.exists():
        status = "in_progress"
    else:
        status = "pending"

    if is_verified:
        ASSEMBLED_DIR.mkdir(parents=True, exist_ok=True)
        assembled = {
            "id": bid,
            "slug": book_meta["slug"],
            "stream": book_meta["stream"],
            "streamName": book_meta["stream_name"],
            "subtheme": book_meta["subtheme"],
            "tags": book_meta.get("tags", []),
            "tier": book_meta.get("tier", 1),
            "title": meta.get("title", book_meta["title"]),
            "author": meta.get("author", book_meta.get("author", "Unknown")),
            "sourceMode": "local_file",
            "sourceFile": sm.get("sourceFile", ""),
            "sourceSha256": sm.get("sourceSha256", ""),
            "estimatedOrigChars": est_orig,
            "minTargetChars": min_total,
            "contentChars": ch_content_total,
            "actualChars": actual_total,
            "pctOfOriginal": pct,
            "onePageSummary": meta.get("onePageSummary", {}),
            "blinks": loaded_chapters,
            "ideaCards": extras.get("ideaCards", []),
            "textualAnalogies": extras.get("textualAnalogies", []),
            "mindMap": extras.get("mindMap"),
            "bookCharts": extras.get("bookCharts", []),
            "bookTables": extras.get("bookTables", []),
            "verifiedAt": datetime.now(timezone.utc).isoformat(),
        }
        (ASSEMBLED_DIR / f"{bid}.json").write_text(
            json.dumps(assembled, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    state_entry = {
        "status": status,
        "chapters_done": len(loaded_chapters),
        "target_chapters": target_ch,
        "content_chars": ch_content_total,
        "actual_chars": actual_total,
        "pct_of_original": pct,
        "errors": errors[:15],
        "warnings": warnings[:15],
        "updatedAt": datetime.now(timezone.utc).isoformat(),
    }
    return is_verified, errors, state_entry


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate BookAtlas local-book summaries.")
    parser.add_argument("--all", action="store_true", help="Validate all books in manifest.json")
    parser.add_argument("--book", help="Validate a single book ID")
    args = parser.parse_args()

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.exists() else {"books": []}
    state = json.loads(STATE_PATH.read_text(encoding="utf-8")) if STATE_PATH.exists() else {"books": {}}
    books = manifest.get("books", [])

    if args.book:
        books = [b for b in books if b["id"].upper() == args.book.upper()]

    verified_count = 0
    for b in books:
        ok, errs, entry = validate_one(b, state["books"].get(b["id"], {}))
        state["books"][b["id"]] = entry
        if ok:
            verified_count += 1
        print(f"[{'PASS' if ok else entry['status'].upper()}] {b['id']} ({b['title']}): {entry['chapters_done']}/{entry['target_chapters']} ch, {entry['pct_of_original']}% orig")
        for e in errs[:4]:
            print(f"   - {e}")
        for w in entry.get("warnings", [])[:4]:
            print(f"   ! {w}")

    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"\nValidated {len(books)} book(s): {verified_count} verified.")


if __name__ == "__main__":
    main()
