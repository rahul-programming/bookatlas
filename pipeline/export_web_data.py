#!/usr/bin/env python3
"""Export BookAtlas manifest, taxonomy, pipeline quota state, and verified books to web/public/data/."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from categorize_library import rebuild_taxonomy
from quota_control import load_quota_state

ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = ROOT / "pipeline" / "manifest.json"
STATE_PATH = ROOT / "pipeline" / "state.json"
ASSEMBLED_DIR = ROOT / "content" / "books-assembled"
OUT_DIR = ROOT / "web" / "public" / "data"
BOOKS_OUT = OUT_DIR / "books"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def write_json(path: Path, payload: dict) -> str:
    raw = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return sha256_bytes(raw)


def sync_blinks_from_chapters(payload: dict) -> bool:
    """Keep book.blinks (rendered by BookReader) aligned with book.chapters."""
    chapters = payload.get("chapters")
    if not isinstance(chapters, list):
        return False
    old_blinks = payload.get("blinks") if isinstance(payload.get("blinks"), list) else []
    old_by_id = {b.get("id"): b for b in old_blinks if isinstance(b, dict) and b.get("id")}
    needs_sync = len(old_blinks) != len(chapters)
    new_blinks: list[dict] = []
    for idx, ch in enumerate(chapters, 1):
        nb = dict(ch)
        nb["order"] = idx
        ob = old_by_id.get(ch.get("id"))
        if ob:
            for k in ("origChars", "minTargetChars", "pctOfOriginal"):
                if k in ob:
                    nb[k] = ob[k]
            if (
                ob.get("content") != ch.get("content")
                or ob.get("headline") != ch.get("headline")
                or ob.get("sectionScope") != ch.get("sectionScope")
                or ob.get("order") != idx
            ):
                needs_sync = True
        else:
            needs_sync = True
        nb["generatedContentChars"] = len(ch.get("content", "") or "")
        if nb.get("origChars", 0) > 0:
            nb["pctOfOriginal"] = round(100.0 * nb["generatedContentChars"] / nb["origChars"], 1)
        new_blinks.append(nb)
    if needs_sync:
        payload["blinks"] = new_blinks
        return True
    return False


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    BOOKS_OUT.mkdir(parents=True, exist_ok=True)

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.exists() else {"books": []}
    state = json.loads(STATE_PATH.read_text(encoding="utf-8")) if STATE_PATH.exists() else {"books": {}}
    quota = load_quota_state()
    taxonomy = rebuild_taxonomy()

    catalog_books: list[dict] = []
    file_hashes: dict[str, str] = {}
    queue_items: list[dict] = []
    verified_count = 0

    for b in manifest.get("books", []):
        bid = b["id"]
        st = state.get("books", {}).get(bid, {})
        status = st.get("status", "pending")
        assembled_path = ASSEMBLED_DIR / f"{bid}.json"
        content_hash = ""
        assembled_title = ""
        assembled_author = ""
        if assembled_path.exists():
            payload = json.loads(assembled_path.read_text(encoding="utf-8"))
            if sync_blinks_from_chapters(payload):
                raw = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
                assembled_path.write_bytes(raw)
            else:
                raw = assembled_path.read_bytes()
            assembled_title = (payload.get("title") or "").strip()
            assembled_author = (payload.get("author") or "").strip()
            content_hash = sha256_bytes(raw)
            (BOOKS_OUT / f"{bid}.json").write_bytes(raw)
            file_hashes[f"books/{bid}.json"] = content_hash
        if status == "verified":
            verified_count += 1

        raw_title = assembled_title or b["title"]
        raw_author = assembled_author or b.get("author", "Unknown")
        clean_title = re.sub(r"^\s*\d{1,4}\s*[\.\)\-_:]+[\s_]*", "", raw_title).strip() or raw_title
        clean_author = re.sub(r"^\s*\d{1,4}\s*[\.\)\-_:]+[\s_]*", "", raw_author).strip() or raw_author

        row = {
            "id": bid,
            "slug": b["slug"],
            "stream": b.get("stream", "general-knowledge"),
            "streamName": b.get("stream_name", "General Knowledge"),
            "subtheme": b.get("subtheme", "General"),
            "tags": b.get("tags", []),
            "tier": b.get("tier", 1),
            "priorityRank": b.get("priority_rank", 999),
            "title": clean_title,
            "author": clean_author,
            "focus": b.get("focus", ""),
            "bookClass": b.get("book_class", "local_book"),
            "status": status,
            "sourceMode": b.get("source_mode", "local_file"),
            "sourceFile": b.get("source_file", ""),
            "estimatedOrigChars": int(b.get("estimated_orig_chars", 0)),
            "minTargetChars": int(b.get("min_target_chars", 0)),
            "contentChars": int(st.get("content_chars", 0)),
            "actualChars": int(st.get("actual_chars", 0)),
            "pctOfOriginal": float(st.get("pct_of_original", 0.0)),
            "targetChapters": int(b.get("target_chapters", 0)),
            "chaptersDone": int(st.get("chapters_done", 0)),
            "contentHash": content_hash,
        }
        catalog_books.append(row)
        if status != "verified":
            queue_items.append(
                {
                    "id": bid,
                    "title": b["title"],
                    "status": status,
                    "chaptersDone": row["chaptersDone"],
                    "targetChapters": row["targetChapters"],
                    "pctOfOriginal": row["pctOfOriginal"],
                    "pausedReason": st.get("pausedReason", ""),
                }
            )

    catalog_payload = {
        "totalBooks": len(catalog_books),
        "verifiedBooks": verified_count,
        "sourceFolder": manifest.get("sourceFolder", ""),
        "books": catalog_books,
    }
    file_hashes["catalog.json"] = write_json(OUT_DIR / "catalog.json", catalog_payload)
    file_hashes["taxonomy.json"] = write_json(OUT_DIR / "taxonomy.json", taxonomy)

    pipeline_payload = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "sourceFolder": manifest.get("sourceFolder", ""),
        "quota": quota,
        "summary": {
            "totalBooks": len(catalog_books),
            "verified": verified_count,
            "inProgress": sum(1 for x in catalog_books if x["status"] == "in_progress"),
            "paused": sum(1 for x in catalog_books if x["status"] in ("paused_quota", "paused")),
            "pending": sum(1 for x in catalog_books if x["status"] == "pending"),
            "chaptersDone": sum(x["chaptersDone"] for x in catalog_books),
            "chaptersTotal": sum(x["targetChapters"] for x in catalog_books),
        },
        "queue": queue_items,
    }
    file_hashes["pipeline.json"] = write_json(OUT_DIR / "pipeline.json", pipeline_payload)

    version_payload = {
        "buildVersion": datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S"),
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "verifiedBooks": verified_count,
        "totalBooks": len(catalog_books),
        "files": file_hashes,
    }
    write_json(OUT_DIR / "version.json", version_payload)
    print(f"Exported web data: {len(catalog_books)} book(s), {verified_count} verified, {len(taxonomy['domains'])} domain(s).")


if __name__ == "__main__":
    main()
