#!/usr/bin/env python3
"""Ingest downloaded books from a local folder into BookAtlas source slices.

Strictly local-only:
  - Accepts .epub, .pdf, .txt, and .md files inside --folder.
  - Never fetches books from the internet or creates memory_only entries.
  - Extracts real chapters, computes exact original char counts and >=30% floors.
  - Categorizes books intelligently via categorize_library.classify_text().
"""

from __future__ import annotations

import argparse
import email
from email import policy
import hashlib
import html
import json
import math
import posixpath
import re
import shutil
import subprocess
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from categorize_library import classify_text, rebuild_taxonomy

ROOT = Path(__file__).resolve().parent.parent
SOURCES_DIR = ROOT / "content" / "sources"
MANIFEST_PATH = ROOT / "pipeline" / "manifest.json"
STATE_PATH = ROOT / "pipeline" / "state.json"
EXCLUSIONS_PATH = ROOT / "pipeline" / "getenlightened_exclusions.json"

SUPPORTED_EXTS = {".epub", ".pdf", ".mobi", ".txt", ".md", ".mht", ".mhtml"}
CHAPTER_SPLIT_RE = re.compile(
    r"(?im)^(?:#{1,2}\s+.+|(?:chapter|part)\s+(?:\d+|[ivxlcdm]+)\s*(?:[:.\-—\n]|$).*)$"
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def strip_html(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>", "\n", raw)
    raw = re.sub(r"(?i)</(p|div|h[1-6]|li|tr|blockquote)>", "\n\n", raw)
    raw = re.sub(r"<[^>]+>", " ", raw)
    text = html.unescape(raw)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_epub(path: Path) -> tuple[str, str, list[tuple[str, str]]]:
    """Parse EPUB spine using stdlib zipfile + ElementTree (zero external deps)."""
    with zipfile.ZipFile(path, "r") as zf:
        container_xml = zf.read("META-INF/container.xml")
        c_root = ET.fromstring(container_xml)
        rootfile = c_root.find(".//{urn:oasis:names:tc:opendocument:xmlns:container}rootfile")
        if rootfile is None:
            raise ValueError("EPUB missing rootfile in META-INF/container.xml")
        opf_path = rootfile.attrib["full-path"]
        opf_dir = posixpath.dirname(opf_path)

        opf_root = ET.fromstring(zf.read(opf_path))
        ns = {
            "opf": "http://www.idpf.org/2007/opf",
            "dc": "http://purl.org/dc/elements/1.1/",
        }
        title_el = opf_root.find(".//dc:title", ns)
        author_el = opf_root.find(".//dc:creator", ns)
        title = (title_el.text or "").strip() if title_el is not None else path.stem
        author = (author_el.text or "").strip() if author_el is not None else "Unknown"

        manifest_map: dict[str, str] = {}
        for item in opf_root.findall(".//opf:manifest/opf:item", ns):
            href = item.attrib.get("href", "")
            media = item.attrib.get("media-type", "")
            if "html" in media or href.lower().endswith((".xhtml", ".html", ".htm")):
                full_href = posixpath.normpath(posixpath.join(opf_dir, href))
                manifest_map[item.attrib["id"]] = full_href

        chapters: list[tuple[str, str]] = []
        for idx, itemref in enumerate(opf_root.findall(".//opf:spine/opf:itemref", ns), start=1):
            idref = itemref.attrib.get("idref", "")
            member = manifest_map.get(idref)
            if not member or member not in zf.namelist():
                continue
            raw_html = zf.read(member).decode("utf-8", errors="ignore")
            heading_match = re.search(r"(?is)<h[1-3][^>]*>(.*?)</h[1-3]>", raw_html)
            ch_title = strip_html(heading_match.group(1)) if heading_match else f"Chapter {idx}"
            ch_text = strip_html(raw_html)
            if len(ch_text) >= 400:
                chapters.append((ch_title[:120] or f"Chapter {idx}", ch_text))

        if not chapters:
            raise ValueError("EPUB yielded no readable chapters >= 400 chars")
        return title, author, chapters


def _palmdoc_decompress(data: bytes) -> bytes:
    """Decompress PalmDOC (LZ77) byte stream (zero external deps)."""
    out = bytearray()
    i = 0
    n = len(data)
    while i < n:
        c = data[i]
        i += 1
        if 1 <= c <= 8:
            out.extend(data[i:i + c])
            i += c
        elif c <= 0x7F:
            out.append(c)
        elif c >= 0xC0:
            out.append(0x20)
            out.append(c ^ 0x80)
        else:
            if i >= n:
                break
            c2 = data[i]
            i += 1
            pair = (c << 8) | c2
            dist = (pair >> 3) & 0x07FF
            length = (pair & 0x07) + 3
            if dist == 0 or dist > len(out):
                continue
            for _ in range(length):
                out.append(out[-dist])
    return bytes(out)


def _strip_mobi_trailing_bytes(rec: bytes, extra_flags: int) -> bytes:
    """Strip MOBI trailing record data entries indicated by extra_data_flags."""
    def _varlen_trailing(buf: bytes) -> int:
        val = 0
        shift = 0
        pos = len(buf) - 1
        while pos >= 0 and shift < 28:
            b = buf[pos]
            val |= (b & 0x7F) << shift
            shift += 7
            pos -= 1
            if b & 0x80:
                break
        return val

    if not extra_flags:
        return rec
    end = len(rec)
    flags = extra_flags >> 1
    while flags:
        if flags & 1:
            if end <= 0:
                break
            size = _varlen_trailing(rec[:end])
            if 0 < size <= end:
                end -= size
        flags >>= 1
    if extra_flags & 1 and end > 0:
        mb = (rec[end - 1] & 0x03) + 1
        if mb <= end:
            end -= mb
    return rec[:end]


def _extract_mobi_exth_authors(rec0: bytes, mobi_hdr_len: int, enc: str) -> list[str]:
    exth_off = 16 + mobi_hdr_len
    if exth_off + 12 > len(rec0) or rec0[exth_off:exth_off + 4] != b"EXTH":
        return []
    count = int.from_bytes(rec0[exth_off + 8:exth_off + 12], "big")
    pos = exth_off + 12
    authors: list[str] = []
    for _ in range(count):
        if pos + 8 > len(rec0):
            break
        rtype = int.from_bytes(rec0[pos:pos + 4], "big")
        rlen = int.from_bytes(rec0[pos + 4:pos + 8], "big")
        if rlen < 8 or pos + rlen > len(rec0):
            break
        if rtype == 100:  # author
            val = rec0[pos + 8:pos + rlen].decode(enc, errors="ignore").strip()
            if val:
                authors.append(val)
        pos += rlen
    return authors


def extract_mobi(path: Path) -> tuple[str, str, list[tuple[str, str]]]:
    """Parse unencrypted MOBI / PalmDOC ebook (zero external deps)."""
    data = path.read_bytes()
    if len(data) < 78:
        raise ValueError("MOBI file too short")
    ident = data[60:68]
    if ident not in (b"BOOKMOBI", b"TEXtREAd"):
        raise ValueError(f"Unsupported PalmDB ident: {ident!r}")
    num_rec = int.from_bytes(data[76:78], "big")
    if num_rec < 2 or 78 + num_rec * 8 > len(data):
        raise ValueError("Invalid MOBI record table")

    offsets = [int.from_bytes(data[78 + i * 8:82 + i * 8], "big") for i in range(num_rec)]
    offsets.append(len(data))

    r0 = data[offsets[0]:offsets[1]]
    if len(r0) < 16:
        raise ValueError("MOBI record 0 too short")
    comp = int.from_bytes(r0[0:2], "big")
    text_rec_cnt = int.from_bytes(r0[8:10], "big")
    enc_type = int.from_bytes(r0[10:12], "big")
    if enc_type not in (0, 4096) and int.from_bytes(r0[12:14], "big") != 0:
        raise ValueError("MOBI file appears DRM-encrypted")
    if comp not in (1, 2):
        raise ValueError(f"Unsupported MOBI compression: {comp} (only uncompressed=1 and PalmDOC=2 supported)")

    enc = "cp1252"
    extra_flags = 0
    title = ""
    authors: list[str] = []
    if len(r0) >= 32 and r0[16:20] == b"MOBI":
        mobi_hdr_len = int.from_bytes(r0[20:24], "big")
        text_enc = int.from_bytes(r0[28:32], "big")
        if text_enc == 65001:
            enc = "utf-8"
        if len(r0) >= 92:
            fn_off = int.from_bytes(r0[84:88], "big")
            fn_len = int.from_bytes(r0[88:92], "big")
            if fn_off > 0 and fn_off + fn_len <= len(r0):
                title = r0[fn_off:fn_off + fn_len].decode(enc, errors="ignore").strip()
        if mobi_hdr_len >= 228 and len(r0) >= 244:
            extra_flags = int.from_bytes(r0[242:244], "big")
        if len(r0) >= 16 + mobi_hdr_len + 12:
            authors = _extract_mobi_exth_authors(r0, mobi_hdr_len, enc)

    raw_chunks = bytearray()
    last_idx = min(1 + text_rec_cnt, num_rec)
    for idx in range(1, last_idx):
        rec = data[offsets[idx]:offsets[idx + 1]]
        rec = _strip_mobi_trailing_bytes(rec, extra_flags)
        if comp == 2:
            raw_chunks.extend(_palmdoc_decompress(rec))
        else:
            raw_chunks.extend(rec)

    raw_html = raw_chunks.decode(enc, errors="ignore")
    plain = strip_html(raw_html)
    if len(plain) < 400:
        raise ValueError("MOBI yielded insufficient readable text")

    fb_title, fb_author = infer_title_author(path)
    final_title = title.strip() if title else fb_title
    final_author = ", ".join(authors) if authors else fb_author
    chapters = split_plain_text_into_chapters(plain)
    return final_title, final_author, chapters


def extract_pdf_text(path: Path) -> str:
    """Extract PDF text using pdftotext if available, else pypdf/pymupdf."""
    if shutil.which("pdftotext"):
        res = subprocess.run(
            ["pdftotext", "-layout", str(path), "-"],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout

    try:
        from pypdf import PdfReader  # type: ignore

        reader = PdfReader(str(path))
        return "\n\n".join((page.extract_text() or "") for page in reader.pages)
    except Exception:
        pass

    try:
        import fitz  # type: ignore

        doc = fitz.open(str(path))
        return "\n\n".join(page.get_text("text") for page in doc)
    except Exception:
        pass

    raise RuntimeError(
        "No PDF extractor available. Install poppler-utils (pdftotext), pypdf, or pymupdf."
    )


def _looks_like_toc_block(heading: str, body: str) -> bool:
    """Detect Table of Contents fragments (trailing page numbers, dot leaders, Para/Page tables)."""
    if re.search(r"(?:\.{3,}|\s{2,})\s*\d+\s*-?\s*$", heading):
        return True
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    if not lines:
        return True
    if len(body) < 4000:
        numbered_lines = sum(
            1 for ln in lines if re.search(r"(?:\.{2,}|\s+)\d{1,4}(?:\s*[-–]\s*\d{1,4})?$", ln)
        )
        if numbered_lines / len(lines) >= 0.35:
            return True
    return False


def _looks_like_running_header(body: str) -> bool:
    """Detect PDF running page headers like 'Chapter I: Virtue\n 3 \n...'."""
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    if len(lines) >= 2 and re.match(r"^\d{1,4}$", lines[1]):
        return True
    return False


def _chapter_key(heading: str) -> str:
    """Extract canonical chapter/part identifier (e.g. 'chapter i', 'chapter 3', 'part ii')."""
    flat = re.sub(r"\s+", " ", heading).lower().strip()
    m = re.match(r"^(chapter|part)\s+([ivxlcdm]+|\d+)\b", flat)
    if m:
        return f"{m.group(1)} {m.group(2)}"
    return flat[:60]


def split_plain_text_into_chapters(text: str, fallback_chunk_chars: int = 18000) -> list[tuple[str, str]]:
    text = text.replace("\r\n", "\n").strip()
    matches = list(CHAPTER_SPLIT_RE.finditer(text))
    chapters: list[tuple[str, str]] = []

    if len(matches) >= 2:
        # Filter out TOC entries and running page headers before splitting
        valid_splits: list[tuple[int, str, str]] = []
        last_key = ""
        for i, m in enumerate(matches):
            start = m.start()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            heading = re.sub(r"\s+", " ", m.group(0).lstrip("#").strip())[:120]
            body = text[start:end].strip()

            if _looks_like_toc_block(heading, body):
                continue
            if _looks_like_running_header(body):
                continue
            # Skip short fragments that are almost certainly TOC/header noise
            if len(body) < 1200:
                continue

            ckey = _chapter_key(heading)
            # Deduplicate repeated consecutive chapter headers (e.g. running headers without bare page numbers)
            if ckey and ckey == last_key:
                continue

            valid_splits.append((start, heading, ckey))
            last_key = ckey

        if len(valid_splits) >= 2:
            first_start = valid_splits[0][0]
            prefix = text[:first_start].strip()
            if len(prefix) >= 2000:
                chapters.append(("Front Matter & Introduction", prefix))
            for i, (start, heading, _) in enumerate(valid_splits):
                end = valid_splits[i + 1][0] if i + 1 < len(valid_splits) else len(text)
                body = text[start:end].strip()
                if len(body) >= 350:
                    chapters.append((heading or f"Section {i + 1}", body))

    total_kept = sum(len(b) for _, b in chapters)
    max_share = (max((len(b) for _, b in chapters), default=0) / max(1, len(text)))
    if len(chapters) < 2 or total_kept < len(text) * 0.80 or max_share > 0.35:
        chapters = []
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
        buf: list[str] = []
        buf_len = 0
        sec_idx = 1
        for p in paragraphs:
            buf.append(p)
            buf_len += len(p)
            if buf_len >= fallback_chunk_chars:
                chapters.append((f"Section {sec_idx}", "\n\n".join(buf)))
                buf, buf_len = [], 0
                sec_idx += 1
        if buf:
            chapters.append((f"Section {sec_idx}", "\n\n".join(buf)))

    return chapters or [("Full Text", text)]


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "book"


def strip_number_prefix(text: str) -> str:
    """Strip leading numeric list prefixes like '14. ', '03 - ', '16) ', '02_' (preserving titles like '7 Treasures')."""
    cleaned = re.sub(r"^\s*\d{1,4}\s*[\.\)\-_:]+[\s_]*", "", text or "")
    return re.sub(r"\s+", " ", cleaned).strip()


def infer_title_author(path: Path) -> tuple[str, str]:
    stem = strip_number_prefix(path.stem.replace("_", " "))
    if " - " in stem:
        left, right = stem.split(" - ", 1)
        return strip_number_prefix(right), strip_number_prefix(left)
    return stem, "Unknown"


def load_json(path: Path, default: dict) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def _norm_text(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def load_getenlightened_exclusions() -> list[dict]:
    if EXCLUSIONS_PATH.exists():
        return json.loads(EXCLUSIONS_PATH.read_text(encoding="utf-8")).get("books", [])
    sibling = ROOT.parent / "getenlightened" / "pipeline" / "manifest.json"
    if sibling.exists():
        raw = json.loads(sibling.read_text(encoding="utf-8")).get("books", [])
        return [
            {
                "id": b.get("id"),
                "title": b.get("title", ""),
                "author": b.get("author_or_translator", b.get("author", "")),
                "normTitle": _norm_text(b.get("title", "")),
                "normMainTitle": _norm_text(b.get("title", "").split(":")[0]),
                "normAuthor": _norm_text(b.get("author_or_translator", b.get("author", ""))),
            }
            for b in raw
        ]
    return []


def find_getenlightened_match(title: str, author: str, exclusions: list[dict]) -> dict | None:
    nt = _norm_text(title)
    nmain = _norm_text(title.split(":")[0])
    na = _norm_text(author)
    if not nt:
        return None
    for ex in exclusions:
        et = ex.get("normTitle", "")
        emain = ex.get("normMainTitle", "")
        ea = ex.get("normAuthor", "")
        if nt == et:
            return ex
        if len(nmain) >= 10 and nmain == emain:
            if not na or na == "unknown" or not ea or (na.split()[-1] in ea):
                return ex
    return None


def ingest_folder(folder: Path, force: bool = False) -> dict:
    if not folder.exists() or not folder.is_dir():
        raise FileNotFoundError(f"Books folder not found: {folder}")

    manifest = load_json(MANIFEST_PATH, {"sourceFolder": str(folder), "books": []})
    manifest["sourceFolder"] = str(folder)
    state = load_json(STATE_PATH, {"books": {}})
    exclusions = load_getenlightened_exclusions()

    by_sha: dict[str, dict] = {b.get("source_sha256", ""): b for b in manifest["books"] if b.get("source_sha256")}
    existing_ids = {b["id"] for b in manifest["books"]}
    next_num = len(manifest["books"]) + 1

    files = sorted(
        p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS
    )

    ingested = 0
    skipped = 0
    skipped_getenlightened = 0
    errors: list[str] = []

    for fpath in files:
        try:
            fhash = sha256_file(fpath)
            if not force and fhash in by_sha:
                skipped += 1
                continue

            ext = fpath.suffix.lower()
            if ext == ".epub":
                title, author, chapters = extract_epub(fpath)
            elif ext == ".mobi":
                title, author, chapters = extract_mobi(fpath)
            elif ext == ".pdf":
                title, author = infer_title_author(fpath)
                match_early = find_getenlightened_match(title, author, exclusions)
                if match_early:
                    skipped_getenlightened += 1
                    print(f"[SKIP:GETENLIGHTENED] {fpath.name} matches {match_early['id']}: {match_early['title']}")
                    continue
                raw = extract_pdf_text(fpath)
                chapters = split_plain_text_into_chapters(raw)
            elif ext in (".mht", ".mhtml"):
                title, author = infer_title_author(fpath)
                msg = email.message_from_bytes(fpath.read_bytes(), policy=policy.default)
                html_parts: list[str] = []
                for part in msg.walk():
                    if part.get_content_type() == "text/html":
                        payload = part.get_content()
                        if isinstance(payload, str):
                            html_parts.append(payload)
                if not html_parts:
                    raise ValueError("MHT file contained no text/html parts")
                raw = "\n\n".join(strip_html(hp) for hp in html_parts)
                chapters = split_plain_text_into_chapters(raw)
            else:
                title, author = infer_title_author(fpath)
                match_early = find_getenlightened_match(title, author, exclusions)
                if match_early:
                    skipped_getenlightened += 1
                    print(f"[SKIP:GETENLIGHTENED] {fpath.name} matches {match_early['id']}: {match_early['title']}")
                    continue
                raw = fpath.read_text(encoding="utf-8", errors="ignore")
                chapters = split_plain_text_into_chapters(raw)

            match = find_getenlightened_match(title, author, exclusions)
            if match:
                skipped_getenlightened += 1
                print(f"[SKIP:GETENLIGHTENED] {fpath.name} matches {match['id']}: {match['title']}")
                continue

            if fhash in by_sha:
                bid = by_sha[fhash]["id"]
            else:
                while f"BK-{next_num:03d}" in existing_ids:
                    next_num += 1
                bid = f"BK-{next_num:03d}"
                existing_ids.add(bid)
                next_num += 1

            rel_folder = str(fpath.parent.relative_to(folder)) if fpath.parent != folder else ""
            sample_text = "\n\n".join(c[1][:2500] for c in chapters[:3])
            cat = classify_text(title, author, rel_folder, sample_text)

            bsrc = SOURCES_DIR / bid
            bsrc.mkdir(parents=True, exist_ok=True)
            for stale in bsrc.glob("orig-ch-*.txt"):
                stale.unlink()
            ch_records = []
            total_orig = 0
            for idx, (ch_title, ch_body) in enumerate(chapters, start=1):
                fname = f"orig-ch-{idx:02d}.txt"
                (bsrc / fname).write_text(ch_body, encoding="utf-8")
                orig_chars = len(ch_body)
                total_orig += orig_chars
                ch_records.append(
                    {
                        "order": idx,
                        "title": ch_title,
                        "orig_file": fname,
                        "orig_chars": orig_chars,
                        "min_30pct_chars": math.ceil(orig_chars * 0.30),
                    }
                )

            min_total = math.ceil(total_orig * 0.30)
            src_manifest = {
                "id": bid,
                "title": title,
                "author": author,
                "sourceMode": "local_file",
                "sourceFile": str(fpath.resolve()),
                "sourceExt": ext,
                "sourceSha256": fhash,
                "ingestedAt": datetime.now(timezone.utc).isoformat(),
                "totalOrigChars": total_orig,
                "min30PctChars": min_total,
                "chapters": ch_records,
            }
            (bsrc / "source_manifest.json").write_text(
                json.dumps(src_manifest, indent=2) + "\n", encoding="utf-8"
            )

            entry = {
                "id": bid,
                "slug": slugify(title),
                "stream": cat["domain"],
                "stream_name": cat["domainName"],
                "subtheme": cat["subtopic"],
                "tags": cat["tags"],
                "cross_links": cat["crossLinks"],
                "tier": 1 if total_orig >= 120000 else 2,
                "priority_rank": len(manifest["books"]) + 1,
                "title": title,
                "author": author,
                "focus": f"Chapter-by-chapter >=30% visual summary generated from local {ext.upper().lstrip('.')} ({len(ch_records)} chapters).",
                "book_class": "local_book",
                "source_mode": "local_file",
                "source_file": str(fpath.resolve()),
                "source_sha256": fhash,
                "estimated_orig_chars": total_orig,
                "min_target_chars": min_total,
                "target_chapters": len(ch_records),
            }

            if fhash in by_sha:
                idx_existing = next(i for i, b in enumerate(manifest["books"]) if b["id"] == bid)
                manifest["books"][idx_existing] = entry
            else:
                manifest["books"].append(entry)
                by_sha[fhash] = entry

            state["books"].setdefault(
                bid,
                {
                    "status": "pending",
                    "chapters_done": 0,
                    "content_chars": 0,
                    "actual_chars": 0,
                    "pct_of_original": 0.0,
                },
            )
            ingested += 1
            print(f"[OK] {bid}: {title} ({ext}, {len(ch_records)} ch, {total_orig:,} orig chars -> >= {min_total:,} summary chars) -> {cat['domainName']} / {cat['subtopic']}")
        except Exception as exc:
            msg = f"[ERR] {fpath.name}: {exc}"
            errors.append(msg)
            print(msg)

    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    rebuild_taxonomy()
    return {"found": len(files), "ingested": ingested, "skipped": skipped, "skipped_getenlightened": skipped_getenlightened, "errors": errors}


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest downloaded local books into BookAtlas.")
    parser.add_argument("--folder", required=True, help="Path to local folder containing EPUB/PDF/TXT/MD books")
    parser.add_argument("--force", action="store_true", help="Re-ingest files even if SHA-256 already exists")
    args = parser.parse_args()
    summary = ingest_folder(Path(args.folder).expanduser().resolve(), force=args.force)
    print(f"\nDone: found={summary['found']}, ingested={summary['ingested']}, skipped={summary['skipped']}, skipped_getenlightened={summary['skipped_getenlightened']}, errors={len(summary['errors'])}")


if __name__ == "__main__":
    main()
