#!/usr/bin/env python3
"""Quota-aware pause/resume state manager for the BookAtlas local synthesis pipeline."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUOTA_STATE_PATH = ROOT / "pipeline" / "quota_state.json"
STATE_PATH = ROOT / "pipeline" / "state.json"
MANIFEST_PATH = ROOT / "pipeline" / "manifest.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def default_quota_state() -> dict:
    return {
        "mode": "active",  # active | paused_quota | paused_manual
        "reason": "",
        "retryAfter": "",
        "updatedAt": _now_iso(),
        "chunksSinceResume": 0,
        "lastBookId": "",
        "lastChapter": 0,
        "history": [],
    }


def load_quota_state() -> dict:
    if not QUOTA_STATE_PATH.exists():
        data = default_quota_state()
        save_quota_state(data)
        return data
    return json.loads(QUOTA_STATE_PATH.read_text(encoding="utf-8"))


def save_quota_state(data: dict) -> None:
    QUOTA_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    data["updatedAt"] = _now_iso()
    QUOTA_STATE_PATH.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def pause_pipeline(reason: str, is_quota: bool = False, retry_after: str = "") -> dict:
    qs = load_quota_state()
    qs["mode"] = "paused_quota" if is_quota else "paused_manual"
    qs["reason"] = reason or ("Antigravity quota limit reached" if is_quota else "Paused by user")
    qs["retryAfter"] = retry_after
    qs.setdefault("history", []).append(
        {"event": qs["mode"], "reason": qs["reason"], "at": _now_iso()}
    )
    qs["history"] = qs["history"][-50:]
    save_quota_state(qs)

    if STATE_PATH.exists():
        st = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        changed = False
        for bstate in st.get("books", {}).values():
            if bstate.get("status") == "in_progress":
                bstate["status"] = "paused_quota" if is_quota else "paused"
                bstate["pausedReason"] = qs["reason"]
                changed = True
        if changed:
            STATE_PATH.write_text(json.dumps(st, indent=2) + "\n", encoding="utf-8")
    return qs


def resume_pipeline() -> dict:
    qs = load_quota_state()
    qs["mode"] = "active"
    qs["reason"] = ""
    qs["retryAfter"] = ""
    qs["chunksSinceResume"] = 0
    qs.setdefault("history", []).append({"event": "resumed", "reason": "Manual/auto resume", "at": _now_iso()})
    qs["history"] = qs["history"][-50:]
    save_quota_state(qs)

    if STATE_PATH.exists():
        st = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        changed = False
        for bstate in st.get("books", {}).values():
            if bstate.get("status") in ("paused_quota", "paused"):
                bstate["status"] = "in_progress" if bstate.get("chapters_done", 0) > 0 else "pending"
                bstate.pop("pausedReason", None)
                changed = True
        if changed:
            STATE_PATH.write_text(json.dumps(st, indent=2) + "\n", encoding="utf-8")
    return qs


def print_status() -> None:
    qs = load_quota_state()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.exists() else {"books": []}
    state = json.loads(STATE_PATH.read_text(encoding="utf-8")) if STATE_PATH.exists() else {"books": {}}
    books = manifest.get("books", [])
    sbooks = state.get("books", {})

    counts = {"verified": 0, "in_progress": 0, "paused_quota": 0, "paused": 0, "pending": 0}
    total_ch = 0
    done_ch = 0
    for b in books:
        bs = sbooks.get(b["id"], {})
        st = bs.get("status", "pending")
        counts[st] = counts.get(st, 0) + 1
        total_ch += int(b.get("target_chapters", 0))
        done_ch += int(bs.get("chapters_done", 0))

    print(f"Quota Mode : {qs['mode']}")
    if qs.get("reason"):
        print(f"Reason     : {qs['reason']}")
    if qs.get("retryAfter"):
        print(f"Retry After: {qs['retryAfter']}")
    print(f"Books      : {len(books)} total | {counts['verified']} verified | {counts['in_progress']} in_progress | {counts['paused_quota'] + counts['paused']} paused | {counts['pending']} pending")
    print(f"Chapters   : {done_ch}/{total_ch} completed")


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage BookAtlas quota-aware pause/resume state.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="Show quota and pipeline status")
    p_pause = sub.add_parser("pause", help="Pause generation cleanly after the current chunk")
    p_pause.add_argument("--quota", action="store_true", help="Mark pause as quota-related")
    p_pause.add_argument("--reason", default="", help="Human-readable reason for pausing")
    p_pause.add_argument("--retry-after", default="", help="Optional ISO timestamp or window note")

    sub.add_parser("resume", help="Resume generation from the exact next missing chapter")

    args = parser.parse_args()
    if args.cmd == "status":
        print_status()
    elif args.cmd == "pause":
        qs = pause_pipeline(args.reason, is_quota=args.quota, retry_after=args.retry_after)
        print(f"Pipeline paused ({qs['mode']}): {qs['reason']}")
    elif args.cmd == "resume":
        qs = resume_pipeline()
        print(f"Pipeline resumed ({qs['mode']})")


if __name__ == "__main__":
    main()
