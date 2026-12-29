"""Quota-resumable Antigravity `run_workflow` batch script for BookAtlas.

Synthesizes downloaded local books ONLY (`content/sources/<ID>/orig-ch-XX.txt`)
at >=30% per-chapter character depth with structured diagrams, charts, and tables.

Usage:
  1. Ingest books from your device folder:
       python3 pipeline/ingest_local_books.py --folder /path/to/your/books
  2. Run a batch inside Antigravity (`run_workflow`):
       ScriptPath="<repo>/pipeline/workflow_batch.py"
       Args={"batch_size": 1, "chapters_per_chunk": 2}
  3. Pause / resume cleanly when quota runs low:
       python3 pipeline/quota_control.py pause --quota --reason "Hourly quota reached"
       python3 pipeline/quota_control.py resume
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent if "__file__" in globals() else Path.cwd().resolve()
MANIFEST_PATH = ROOT / "pipeline" / "manifest.json"
STATE_PATH = ROOT / "pipeline" / "state.json"
QUOTA_PATH = ROOT / "pipeline" / "quota_state.json"
SOURCES_DIR = ROOT / "content" / "sources"
BOOKS_DATA = ROOT / "content" / "books-data"


def load_json(path: Path, default: dict) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def check_quota_active() -> tuple[bool, str]:
    qs = load_json(QUOTA_PATH, {"mode": "active", "reason": ""})
    if qs.get("mode") != "active":
        return False, f"Pipeline is {qs.get('mode')}: {qs.get('reason', '')}"
    return True, "active"


def build_next_plan(batch_size: int = 1, chapters_per_chunk: int = 2) -> dict:
    """Return the exact next missing checkpoints so any runner can execute & resume atomically."""
    subprocess.run(["python3", str(ROOT / "pipeline" / "validate_book.py"), "--all"], check=False)
    active, msg = check_quota_active()
    if not active:
        return {"canRun": False, "reason": msg, "targets": []}

    manifest = load_json(MANIFEST_PATH, {"books": []})
    state = load_json(STATE_PATH, {"books": {}}).get("books", {})
    unfinished = [
        b for b in manifest.get("books", [])
        if state.get(b["id"], {}).get("status") != "verified"
    ]
    unfinished.sort(
        key=lambda b: (
            0 if state.get(b["id"], {}).get("status") == "in_progress" else 1,
            b.get("priority_rank", 999),
        )
    )

    targets = []
    for book in unfinished[:batch_size]:
        bid = book["id"]
        sm_path = SOURCES_DIR / bid / "source_manifest.json"
        if not sm_path.exists():
            continue
        sm = json.loads(sm_path.read_text(encoding="utf-8"))
        bdir = BOOKS_DATA / bid
        missing_ch = [
            c for c in sm.get("chapters", [])
            if not (bdir / f"ch-{int(c['order']):02d}.json").exists()
        ]
        targets.append(
            {
                "id": bid,
                "title": book["title"],
                "needsMeta": not (bdir / "meta.json").exists(),
                "nextChapters": missing_ch[:chapters_per_chunk],
                "totalMissingChapters": len(missing_ch),
                "needsExtras": not (bdir / "extras.json").exists(),
                "sourceDir": str(SOURCES_DIR / bid),
                "outputDir": str(bdir),
            }
        )

    return {"canRun": bool(targets), "reason": "ok" if targets else "all_verified", "targets": targets}


if __name__ == "__main__":
    plan = build_next_plan()
    print(json.dumps(plan, indent=2))
